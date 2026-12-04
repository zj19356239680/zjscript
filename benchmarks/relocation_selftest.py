"""Real CLI relocation regressions; never executes the formal workloads."""
import argparse
import copy
import hashlib
import json
import platform
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path, PureWindowsPath

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / 'benchmarks/runs/phase-4-formal.json'
SUMMARY = ROOT / 'benchmarks/runs/phase-4-summary.json'


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    with args.output.open('x', encoding='utf-8') as stream:
        raw = json.loads(RAW.read_bytes())
        # Fixture metadata is explicit for this archived experiment, never guessed by basename.
        recorded_root = r'C:\Users\zhoujian\OneDrive\文档\ZJScript'
        protected = [RAW, SUMMARY, ROOT / 'benchmarks/runs/phase-4-table.md']
        protected += [ROOT.joinpath(*PureWindowsPath(p).relative_to(PureWindowsPath(recorded_root)).parts) for p in raw['sources']]
        before = {str(p): digest(p) for p in protected}
        checks = []
        with tempfile.TemporaryDirectory(prefix='zj-source-audit-') as directory:
            temp = Path(directory)
            clone = temp / 'relocated'
            for p in raw['sources']:
                relative = PureWindowsPath(p).relative_to(PureWindowsPath(recorded_root))
                target = clone.joinpath(*relative.parts)
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(ROOT.joinpath(*relative.parts), target)
            tool = clone / 'benchmarks/recompute.py'
            shutil.copyfile(ROOT / 'benchmarks/recompute.py', tool)
            moved_raw = clone / 'raw.json'; shutil.copyfile(RAW, moved_raw)
            moved_summary = clone / 'summary.json'; shutil.copyfile(SUMMARY, moved_summary)

            def run(name, expected=0, reason=None, extra=None, mapping=True, executable=tool, data=moved_raw, summary=moved_summary, output=None):
                output = output or temp / (name + '.json')
                command = [sys.executable, str(executable), str(data), str(summary), '--output', str(output)]
                if mapping: command += ['--recorded-root', recorded_root]
                if extra: command += extra
                result = subprocess.run(command, cwd=temp, env={**os.environ, 'PYTHONIOENCODING': 'utf-8'}, capture_output=True, text=True, encoding='utf-8', timeout=20)
                report = json.loads(output.read_text(encoding='utf-8')) if expected != 2 else None
                ok = result.returncode == expected and 'Traceback' not in result.stderr
                if report is not None:
                    ok = ok and report['exit_code'] == expected and report['passed'] == (expected == 0)
                    ok = ok and report['statistics']['passed']
                    ok = ok and report['source_root'] == str(clone.resolve())
                    if reason: ok = ok and reason in json.dumps(report['sources'])
                    if expected == 0:
                        ok = ok and len(report['sources']['files']) == len(raw['sources'])
                        ok = ok and all(Path(f['actual_path']).is_relative_to(clone) for f in report['sources']['files'])
                checks.append({'id': name, 'passed': bool(ok), 'command': command, 'returncode': result.returncode,
                               'stdout': result.stdout, 'stderr': result.stderr, 'report': report})

            run('relocated-default-root')
            run('explicit-source-root', executable=ROOT / 'benchmarks/recompute.py', extra=['--source-root', str(clone)])
            for name, relative in [('modified-interpreter', 'zj.py'), ('modified-workload', 'benchmarks/workloads/loop.zj')]:
                path = clone / relative; original = path.read_bytes()
                path.write_bytes(original + b'\n; changed copy\n')
                run(name, 1, 'fingerprint mismatch')
                path.write_bytes(original)
            path = clone / 'zj.py'; original = path.read_bytes(); path.unlink()
            run('missing-interpreter-original-still-exists', 1, 'zj.py')
            path.write_bytes(original)
            run('missing-explicit-historical-mapping', 1, 'require --recorded-root', mapping=False)
            for name, badpath in [('parent-traversal', recorded_root + r'\..\outside\zj.py'),
                                   ('unmapped-source', r'C:\unrelated\zj.py')]:
                changed = copy.deepcopy(raw)
                first = next(iter(changed['sources']))
                changed['sources'][badpath] = changed['sources'].pop(first)
                data = temp / (name + '-raw.json'); data.write_text(json.dumps(changed), encoding='utf-8')
                stat = json.loads(SUMMARY.read_bytes()); stat['raw_sha256'] = digest(data)
                summary = temp / (name + '-summary.json'); summary.write_text(json.dumps(stat), encoding='utf-8')
                run(name, 1, 'parent traversal' if name == 'parent-traversal' else 'not in the subpath', data=data, summary=summary)
            sentinel = temp / 'existing.json'; sentinel.write_bytes(b'ARCHIVED')
            run('existing-report-protected', 2, output=sentinel)
            checks[-1]['passed'] &= sentinel.read_bytes() == b'ARCHIVED'
        after = {str(p): digest(p) for p in protected}
        checks.append({'id': 'original-data-statistics-and-sources-unchanged', 'passed': before == after,
                       'before': before, 'after': after})
        report = {'created': datetime.now(timezone.utc).isoformat(), 'environment': platform.platform(),
                  'python': sys.version, 'checks': checks, 'count': len(checks),
                  'fixture_cleaned': not Path(directory).exists(), 'passed': all(c['passed'] for c in checks)}
        json.dump(report, stream, ensure_ascii=False, indent=2); stream.write('\n')
    print('Relocation checks:', sum(c['passed'] for c in checks), '/', len(checks))
    return 0 if report['passed'] and report['fixture_cleaned'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
