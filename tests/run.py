"""CLI black-box regressions. Programs are ZJ; Python only schedules/checks."""
import json
import pathlib
import re
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]


def run(path=None, stdin='', args=None):
    with tempfile.TemporaryDirectory() as cwd:
        return subprocess.run([sys.executable, str(ROOT / 'zj.py')]
                              + (args if args is not None else [str(path)]),
                              input=stdin, text=True, capture_output=True,
                              encoding='utf-8', cwd=cwd, timeout=10)


def check(result, code, stdout='', fragments=()):
    if (result.returncode != code or result.stdout != stdout
            or (code == 0 and result.stderr)
            or 'Traceback' in result.stderr
            or any(fragment not in result.stderr for fragment in fragments)):
        raise RuntimeError(f'unexpected result: {result!r}; expected code={code}, '
                           f'stdout={stdout!r}, stderr contains={fragments!r}')


def main():
    count = 0
    for name, stdin, expected in [('core', '', 'PASS\n'), ('io', 'hello\n', 'hello\n')]:
        check(run(ROOT / 'tests' / (name + '.zj'), stdin), 0, expected)
        count += 1
    original = {'arity': '+ requires 2 arguments; got 1', 'assert': 'assertion failed',
                'binding': 'undefined name: missing', 'call': 'value is not callable',
                'duplicate': 'duplicate binding: a', 'index': 'get: IndexError:',
                'record': 'record requires key/value pairs', 'syntax': 'missing ]',
                'undefined': 'undefined name: missing', 'zero': '/: ZeroDivisionError:'}
    paths = sorted((ROOT / 'tests/errors').glob('*.zj'))
    if {p.stem for p in paths} != set(original):
        raise RuntimeError('original regression files missing or lack expectations')
    for path in paths:
        check(run(path), 1, fragments=('ZJ error: '+str(path)+':1:', original[path.stem]))
        count += 1
    print(f'Original regressions: {count}/12 passed')
    cases = json.loads((ROOT / 'tests/phase1-cases.json').read_text(encoding='utf-8'))
    if not cases or {c['path'] for c in cases} != {
            p.relative_to(ROOT / 'tests').as_posix() for p in (ROOT / 'tests/phase1').glob('*.zj')}:
        raise RuntimeError('phase1 case manifest does not match ZJ programs')
    for case in cases:
        path = ROOT / 'tests' / case['path']
        fragments = []
        if case['error']:
            location = str(path) + ':'
            if case['line'] is not None:
                location += f"{case['line']}:{case['column']}:"
            fragments = ['ZJ error: '+location, case['error']]
        check(run(path, case['stdin']), 1 if case['error'] else 0,
              case['stdout'], fragments)
        count += 1
    print(f'Phase 1 regressions: {len(cases)} passed')
    for args in ([], ['one.zj', 'two.zj']):
        check(run(args=args), 2, fragments=('usage: python zj.py file.zj',))
        count += 1
    check(run(args=['missing.zj']), 1, fragments=('ZJ error: missing.zj:1:1: source read:',))
    count += 1
    # Explicit fixture for invalid UTF-8 source (not executable Python code).
    with tempfile.TemporaryDirectory() as directory:
        path = pathlib.Path(directory) / 'invalid-utf8.zj'
        path.write_bytes(b'\xff')
        check(run(path), 1, fragments=(str(path)+':1:1: source read:',))
        count += 1
    print('CLI checks: 4 passed')
    examples = 0
    for document in ('docs/language.md', 'AGENTS.md'):
        text = (ROOT / document).read_text(encoding='utf-8')
        for source, expected in re.findall(r'```text\n(.*?)\n```\n<!-- stdout: (.*?) -->', text, re.S):
            with tempfile.TemporaryDirectory() as directory:
                path = pathlib.Path(directory) / 'document-example.zj'
                path.write_text(source, encoding='utf-8')
                check(run(path), 0, json.loads(expected))
            examples += 1
            count += 1
    if examples != 5:
        raise RuntimeError(f'expected 5 documented examples; found {examples}')
    print(f'Document examples: {examples} passed')
    print(f'{count} black-box cases passed')


if __name__ == '__main__':
    main()
