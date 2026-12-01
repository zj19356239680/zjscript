"""Black-box subprocess tests; every tested program is written in ZJ."""
import pathlib
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]


def run(path, stdin=''):
    with tempfile.TemporaryDirectory() as cwd:
        return subprocess.run([sys.executable, str(ROOT / 'zj.py'), str(path)],
                              input=stdin, text=True, capture_output=True,
                              encoding='utf-8', cwd=cwd, timeout=10)


count = 0
for name, stdin, expected in [('core', '', 'PASS\n'), ('io', 'hello\n', 'hello\n')]:
    result = run(ROOT / 'tests' / (name + '.zj'), stdin)
    assert result.returncode == 0 and result.stdout == expected, result
    count += 1
for path in sorted((ROOT / 'tests' / 'errors').glob('*.zj')):
    result = run(path)
    assert result.returncode == 1 and result.stderr.startswith('ZJ error:'), result
    count += 1
print(f'{count} black-box cases passed')
