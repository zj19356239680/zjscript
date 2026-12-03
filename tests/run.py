"""ZJ CLI black-box runner. No interpreter imports; standard library only."""
import argparse
import datetime
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import re
import subprocess
import sys
import tempfile
import time
import uuid

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SUITE = ROOT / 'tests/cases.json'


class ConfigError(Exception):
    pass


def need(condition, message):
    if not condition:
        raise ConfigError(message)


def relative(root, value, label):
    need(isinstance(value, str) and bool(value), label + ': expected relative path')
    p = Path(value)
    need(not p.is_absolute() and not p.drive and '..' not in p.parts,
         label + ': path must remain inside its root')
    resolved = (root / p).resolve()
    need(resolved.is_relative_to(root.resolve()) and resolved != root.resolve(),
         label + ': path escapes root')
    return resolved


def keys(value, required, optional, label):
    need(isinstance(value, dict), label + ': expected object')
    need(required <= value.keys(), label + ': missing fields ' + str(sorted(required - value.keys())))
    need(value.keys() <= required | optional,
         label + ': unknown fields ' + str(sorted(value.keys() - required - optional)))


def load_json(path):
    try:
        return json.loads(path.read_text(encoding='utf-8-sig'))
    except (OSError, UnicodeError, ValueError) as error:
        raise ConfigError(f'{path}: cannot read JSON: {error}') from None


def load_suite(path):
    root = path.parent.resolve()
    need(root.is_dir(), 'missing test directory: ' + str(root))
    data = load_json(path)
    keys(data, {'version', 'cases'}, set(), 'suite')
    need(type(data['version']) is int and data['version'] == 1, 'suite: version must be 1')
    need(isinstance(data['cases'], list) and data['cases'], 'suite: empty or invalid cases list')
    ids, paths = set(), set()
    for index, case in enumerate(data['cases']):
        label = f'cases[{index}]'
        keys(case, {'id', 'category', 'code', 'stdout', 'stdin'},
             {'path', 'args', 'error', 'location', 'fixtures', 'files', 'timeout', 'document'}, label)
        ident = case['id']
        need(isinstance(ident, str) and re.fullmatch(r'[a-z0-9][a-z0-9._-]*', ident), label + ': invalid id')
        need(ident not in ids, 'duplicate ID: ' + ident)
        ids.add(ident)
        label = ident
        need(case['category'] in ('language', 'cli', 'document'), label + ': invalid category')
        need(type(case['code']) is int and case['code'] in (0, 1, 2), label + ': code must be 0, 1 or 2')
        for field in ('stdout', 'stdin'):
            need(isinstance(case[field], str), label + ': ' + field + ' must be string')
        need(('path' in case) != ('args' in case), label + ': exactly one of path/args required')
        if 'path' in case:
            source = relative(root, case['path'], label)
            need(source.suffix == '.zj', label + ': program must be .zj')
            need(source not in paths, 'duplicate path: ' + case['path'])
            paths.add(source)
            need(source.is_file(), label + ': missing case file: ' + case['path'])
        else:
            need(case['category'] == 'cli', label + ': args only allowed for CLI checks')
            need(isinstance(case['args'], list) and all(isinstance(a, str) for a in case['args']),
                 label + ': args must be string list')
            for arg in case['args']:
                relative(root, arg, label + '.args')
        if case['code'] == 0:
            need('error' not in case and 'location' not in case, label + ': success cannot declare error')
        else:
            need(isinstance(case.get('error'), str) and bool(case['error'].strip()),
                 label + ': error must be a nonempty specific reason')
            need(case['error'].strip() not in ('ZJ error', 'ZJ error:'), label + ': generic error reason forbidden')
            if 'path' in case:
                loc = case.get('location')
                need(loc is None or (isinstance(loc, list) and len(loc) == 2 and
                     all(type(n) is int and n > 0 for n in loc)), label + ': invalid location')
                need('location' in case, label + ': location required (null permits variable recursion depth)')
            else:
                need('location' not in case, label + ': CLI args use error text for location')
        timeout = case.get('timeout', 10)
        # Range-check integers before any float conversion (e.g. 10**400).
        need(type(timeout) in (int, float) and 0 < timeout <= 60 and math.isfinite(timeout),
             label + ': timeout must be finite and in (0, 60]')
        for field in ('fixtures', 'files'):
            entries = case.get(field, {})
            need(isinstance(entries, dict), label + ': ' + field + ' must be object')
            seen = set()
            for name, spec in entries.items():
                target = relative(root, name, label + '.' + field)
                need(target not in seen, label + ': duplicate fixture/file target')
                seen.add(target)
                if field == 'fixtures':
                    keys(spec, {'kind', 'value'}, set(), label + '.' + field)
                    need(spec['kind'] in ('text', 'hex', 'directory') and isinstance(spec['value'], str),
                         label + ': invalid fixture')
                    if spec['kind'] == 'hex':
                        try:
                            bytes.fromhex(spec['value'])
                        except ValueError:
                            raise ConfigError(label + ': invalid fixture hex') from None
                else:
                    keys(spec, {'exists'}, {'text'}, label + '.' + field)
                    need(type(spec['exists']) is bool, label + ': exists must be boolean')
                    need('text' not in spec or (spec['exists'] and isinstance(spec['text'], str)),
                         label + ': text requires exists=true and string content')
        if 'document' in case:
            doc = case['document']
            keys(doc, {'path', 'block'}, set(), label + '.document')
            need('path' in case and case['category'] == 'document', label + ': document requires .zj path')
            document = relative(ROOT, doc['path'], label + '.document')
            need(type(doc['block']) is int and doc['block'] > 0, label + ': invalid document block')
            try:
                text = document.read_text(encoding='utf-8-sig')
                blocks = re.findall(r'```text\n(.*?)\n```\n<!-- stdout: (.*?) -->', text, re.S)
                need(doc['block'] <= len(blocks), label + ': missing documented example')
                source, expected = blocks[doc['block'] - 1]
                need((root / case['path']).read_text(encoding='utf-8-sig').rstrip('\n') == source,
                     label + ': documented source drift')
                need(case['stdout'] == json.loads(expected), label + ': documented stdout drift')
            except (OSError, UnicodeError, ValueError) as error:
                raise ConfigError(label + ': invalid document: ' + str(error)) from None
    discovered = {p.resolve() for p in root.rglob('*.zj')}
    need(discovered == paths, 'unlisted .zj files (no expectations): ' +
         ', '.join(str(p.relative_to(root)) for p in sorted(discovered - paths)))
    return data['cases']


def check_coverage(cases):
    rows = load_json(ROOT / 'tests/coverage.json')
    need(isinstance(rows, list) and rows, 'coverage: empty or invalid matrix')
    by_id = {c['id']: c for c in cases}
    features = set()
    for row in rows:
        keys(row, {'feature', 'normal', 'error', 'boundary', 'limits'}, set(), 'coverage')
        need(isinstance(row['feature'], str) and row['feature'] not in features, 'coverage: duplicate/invalid feature')
        features.add(row['feature'])
        need(isinstance(row['limits'], str), 'coverage: limits must be string')
        for kind in ('normal', 'error', 'boundary'):
            item = row[kind]
            keys(item, {'description', 'refs'}, set(), 'coverage.' + kind)
            need(isinstance(item['description'], str) and item['description'], 'coverage: missing explanation')
            need(isinstance(item['refs'], list), 'coverage: refs must be list')
            need(item['refs'] or item['description'].startswith('不适用'), 'coverage: absent refs need 不适用 explanation')
            for ref in item['refs']:
                keys(ref, {'id', 'line'}, set(), 'coverage.ref')
                need(ref['id'] in by_id, 'coverage: unknown case ' + str(ref['id']))
                case = by_id[ref['id']]
                if 'path' in case:
                    need(type(ref['line']) is int and ref['line'] > 0, 'coverage: line must be positive')
                    source = (DEFAULT_SUITE.parent / case['path']).read_bytes().decode('utf-8-sig', errors='replace')
                    need(ref['line'] <= len(source.splitlines()), 'coverage: line outside source ' + ref['id'])
                else:
                    need(ref['line'] is None, 'coverage: CLI-only reference must use null line')
    required = set('let set fn if while do and or + - * / % = != < > <= >= not array record get put push pop len int str say ask read write json unjson assert'.split())
    need(required <= features, 'coverage: missing public operations: ' + str(sorted(required - features)))
    # Detect documentation-example loss as well as stale individual references.
    for name in ('docs/language.md', 'AGENTS.md'):
        text = (ROOT / name).read_text(encoding='utf-8-sig')
        total = len(re.findall(r'^```text$', text, re.M))
        blocks = [c['document']['block'] for c in cases if c.get('document', {}).get('path') == name]
        need(sorted(blocks) == list(range(1, total + 1)), 'coverage: missing/duplicate documentation blocks: ' + name)
    from render_coverage import render
    need((ROOT / 'docs/test-coverage.md').read_text(encoding='utf-8') == render(),
         'coverage: Markdown drift; run python tests/render_coverage.py')
    return len(rows)


def python_command():
    return [sys.executable] + (['-' + 'O' * sys.flags.optimize] if sys.flags.optimize else [])


def run_case(case, root):
    started = time.monotonic()
    result = {'id': case['id'], 'category': case['category'], 'status': 'failed', 'issues': []}
    with tempfile.TemporaryDirectory(prefix='zj-case-') as directory:
        cwd = Path(directory)
        result['cwd'] = directory
        try:
            for name, spec in case.get('fixtures', {}).items():
                target = relative(cwd, name, case['id'])
                target.parent.mkdir(parents=True, exist_ok=True)
                if spec['kind'] == 'directory':
                    target.mkdir()
                elif spec['kind'] == 'hex':
                    target.write_bytes(bytes.fromhex(spec['value']))
                else:
                    target.write_text(spec['value'], encoding='utf-8')
            args = [str((root / case['path']).resolve())] if 'path' in case else case['args']
            command = python_command() + [str(ROOT / 'zj.py')] + args
            result['command'] = command
            actual = subprocess.run(command, input=case['stdin'], encoding='utf-8',
                                    text=True, capture_output=True, cwd=cwd,
                                    timeout=case.get('timeout', 10))
            result.update(returncode=actual.returncode, stdout=actual.stdout, stderr=actual.stderr)
            if actual.returncode != case['code']:
                result['issues'].append(f'exit code: expected {case["code"]}, got {actual.returncode}')
            if actual.stdout != case['stdout']:
                result['issues'].append(f'stdout: expected {case["stdout"]!r}, got {actual.stdout!r}')
            if case['code'] == 0:
                if actual.stderr:
                    result['issues'].append('stderr: expected empty, got ' + repr(actual.stderr))
            else:
                if case['error'] not in actual.stderr:
                    result['issues'].append('error reason: missing ' + repr(case['error']))
                if 'path' in case:
                    prefix = 'ZJ error: ' + str((root / case['path']).resolve()) + ':'
                    loc = case['location']
                    pattern = re.escape(prefix) + (f'{loc[0]}:{loc[1]}:' if loc else r'[1-9][0-9]*:[1-9][0-9]*:')
                    if not re.match(pattern, actual.stderr):
                        result['issues'].append('error location: expected ' + pattern)
            if 'Traceback' in actual.stderr:
                result['issues'].append('unexpected Python traceback')
            for name, expected in case.get('files', {}).items():
                target = relative(cwd, name, case['id'])
                if target.exists() != expected['exists'] or (expected['exists'] and not target.is_file()):
                    result['issues'].append('file existence: ' + name)
                elif expected['exists'] and 'text' in expected:
                    if target.read_text(encoding='utf-8') != expected['text']:
                        result['issues'].append('file content: ' + name)
            if not result['issues']:
                result['status'] = 'passed'
        except subprocess.TimeoutExpired as error:
            result.update(status='timeout', issues=['timeout'], returncode=None,
                          stdout=(error.stdout or b'').decode('utf-8', errors='replace') if isinstance(error.stdout, bytes) else (error.stdout or ''),
                          stderr=(error.stderr or b'').decode('utf-8', errors='replace') if isinstance(error.stderr, bytes) else (error.stderr or ''))
        except (OSError, UnicodeError) as error:
            result['issues'].append('process/fixture failure: ' + str(error))
    result['cleaned'] = not Path(directory).exists()
    if not result['cleaned']:
        result['status'] = 'failed'
        result['issues'].append('temporary directory not cleaned')
    result['seconds'] = round(time.monotonic() - started, 4)
    return result


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--suite', type=Path, default=DEFAULT_SUITE)
    parser.add_argument('--report', type=Path, help='new JSON report path; never overwrite')
    parser.add_argument('--no-selftest', action='store_true', help='isolation/debug use only')
    args = parser.parse_args()
    run_id = uuid.uuid4().hex
    destination = args.report or Path(tempfile.gettempdir()) / 'zjscript-test-reports' / (run_id + '.json')
    # Reserve before executing anything. An archived report can never be overwritten.
    try:
        destination.parent.mkdir(parents=True, exist_ok=True)
        stream = destination.open('x', encoding='utf-8')
    except OSError as error:
        print('REPORT ERROR: ' + str(error), file=sys.stderr)
        return 2
    report = {'version': 1, 'run_id': run_id, 'started_utc': datetime.datetime.now(datetime.timezone.utc).isoformat(),
              'platform': platform.platform(), 'python': sys.version, 'executable': sys.executable,
              'optimize': sys.flags.optimize, 'suite': str(args.suite.resolve()),
              'interpreter_sha256': hashlib.sha256((ROOT / 'zj.py').read_bytes()).hexdigest(),
              'cases': [], 'selftests': [], 'applications': [], 'application_selftests': [], 'configuration_error': None}
    report['driver_sha256'] = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    report['selftest_sha256'] = hashlib.sha256((ROOT / 'tests/selftest.py').read_bytes()).hexdigest()
    code = 1
    try:
        cases = load_suite(args.suite.resolve())
        report['source_hashes'] = {c['path']: hashlib.sha256((args.suite.resolve().parent / c['path']).read_bytes()).hexdigest() for c in cases if 'path' in c}
        report['suite_sha256'] = hashlib.sha256(args.suite.read_bytes()).hexdigest()
        report['coverage_rows'] = check_coverage(cases) if args.suite.resolve() == DEFAULT_SUITE else None
        for case in cases:
            result = run_case(case, args.suite.resolve().parent)
            report['cases'].append(result)
            if result['status'] != 'passed':
                print(f'{result["status"].upper()} {case["id"]}: ' + '; '.join(result['issues']))
        if args.suite.resolve() == DEFAULT_SUITE:
            from application import run_applications, run_app_selftests, AppConfigError
            try:
                report['applications'] = run_applications()
                for name in ('apps/task_manager.zj', 'tests/application.py', 'tests/application-cases.json'):
                    report.setdefault('application_hashes', {})[name] = hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
                if not args.no_selftest:
                    report['application_selftests'] = run_app_selftests()
                    for result in report['application_selftests']:
                        if result['status'] != 'passed':
                            print('APPLICATION SELFTEST FAILED ' + result['id'])
            except AppConfigError as error:
                raise ConfigError(str(error)) from None
        if not args.no_selftest:
            from selftest import run_selftests
            report['selftests'] = run_selftests()
            for result in report['selftests']:
                if result['status'] != 'passed':
                    print('SELFTEST FAILED ' + result['id'] + ': ' + result.get('detail', ''))
        code = 0 if all(r['status'] == 'passed' for r in report['cases'] + report['selftests'] + report['applications'] + report['application_selftests']) else 1
    except ConfigError as error:
        report['configuration_error'] = str(error)
        print('CONFIG ERROR: ' + str(error), file=sys.stderr)
        code = 2
    finally:
        report['exit_code'] = code
        report['summary'] = {kind: {'total': sum(r['category'] == kind for r in report['cases']),
                                   'passed': sum(r['category'] == kind and r['status'] == 'passed' for r in report['cases'])}
                             for kind in ('language', 'cli', 'document')}
        report['summary']['selftests'] = {'total': len(report['selftests']), 'passed': sum(r['status'] == 'passed' for r in report['selftests'])}
        for kind in ('applications', 'application_selftests'):
            report['summary'][kind] = {'total': len(report[kind]), 'passed': sum(r['status'] == 'passed' for r in report[kind])}
        report['finished_utc'] = datetime.datetime.now(datetime.timezone.utc).isoformat()
        with stream:
            json.dump(report, stream, ensure_ascii=False, indent=2)
            stream.write('\n')
        print('Summary: ' + json.dumps(report['summary']))
        print('Report: ' + str(destination.resolve()))
    print('PASS' if code == 0 else 'FAIL')
    return code


if __name__ == '__main__':
    sys.exit(main())
