"""Fault injection against the real CLI runner, exclusively in temporary suites."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def run_selftests():
    results = []
    # json.dumps emits the huge integers as full decimal JSON numbers.
    timeout_boundaries = {
        'timeout-huge-positive': (10**400, 2),
        'timeout-huge-negative': (-10**400, 2),
        'timeout-zero': (0, 2),
        'timeout-over-max': (61, 2),
        'timeout-over-max-fraction': (60.1, 2),
        'timeout-true': (True, 2),
        'timeout-false': (False, 2),
        'timeout-string': ('1', 2),
        'timeout-nan': (float('nan'), 2),
        'timeout-infinity': (float('inf'), 2),
        'timeout-negative-infinity': (float('-inf'), 2),
        'timeout-valid-integer': (2, 0),
        'timeout-valid-fraction': (2.5, 0),
        'timeout-valid-max': (60, 0),
    }
    scenarios = ('stdout', 'exit-code', 'error-reason', 'missing-file', 'duplicate-id',
                 'duplicate-path', 'empty-list', 'missing-directory', 'bad-root',
                 'bad-field', 'unknown-field', 'unlisted-file', 'timeout', 'continue',
                 'file-content', 'file-exists', 'file-absent', 'path-escape',
                 'invalid-timeout', 'report-overwrite')
    for name in (*scenarios, *timeout_boundaries):
        entry = {'id': 'driver.' + name, 'status': 'failed'}
        with tempfile.TemporaryDirectory(prefix='zj-driver-') as directory:
            root = Path(directory)
            suite = root / 'cases.json'
            destination = root / 'report.json'
            first = {'id': 'first', 'category': 'language', 'path': 'first.zj',
                     'code': 0, 'stdout': 'first\n', 'stdin': ''}
            second = {'id': 'later', 'category': 'language', 'path': 'later.zj',
                      'code': 0, 'stdout': 'later\n', 'stdin': ''}
            (root / 'first.zj').write_text('[say "first"]\n', encoding='utf-8')
            (root / 'later.zj').write_text('[say "later"]\n', encoding='utf-8')
            data = {'version': 1, 'cases': [first, second]}
            expected_code, expected_issue = 1, ''
            expected_status = 'failed'
            guard = None
            if name in timeout_boundaries:
                value, expected_code = timeout_boundaries[name]
                first['timeout'] = value
                entry['timeout_json'] = json.dumps(value)
                expected_issue = 'timeout must be' if expected_code else ''
                # A marker outside the child's cwd detects execution even if a
                # broken runner accidentally discards its per-case results.
                guard = root / 'executed.txt'
                (root / 'first.zj').write_text(
                    '[write ' + json.dumps(str(guard)) + ' "executed"]\n[say "first"]\n',
                    encoding='utf-8')
            elif name in ('stdout', 'continue'):
                first['stdout'] = 'WRONG\n'; expected_issue = 'stdout:'
            elif name == 'exit-code':
                first.update(code=1, error='fabricated failure', location=[1, 1]); expected_issue='exit code:'
            elif name == 'error-reason':
                (root/'first.zj').write_text('[/ 1 0]\n',encoding='utf-8')
                first.update(code=1, stdout='', error='undefined name: invented', location=[1, 1])
                expected_issue='error reason:'
            elif name == 'missing-file':
                (root/'first.zj').unlink(); expected_code=2; expected_issue='missing case file'
            elif name == 'duplicate-id':
                second['id']='first'; expected_code=2; expected_issue='duplicate ID'
            elif name == 'duplicate-path':
                second['path']='first.zj'; expected_code=2; expected_issue='duplicate path'
            elif name == 'empty-list':
                data['cases']=[]; expected_code=2; expected_issue='empty or invalid cases'
            elif name == 'missing-directory':
                suite=root/'missing/cases.json'; expected_code=2; expected_issue='missing test directory'
            elif name == 'bad-root':
                data=[]; expected_code=2; expected_issue='expected object'
            elif name == 'bad-field':
                first['code']='zero'; expected_code=2; expected_issue='code must be'
            elif name == 'unknown-field':
                first['stdot']='typo'; expected_code=2; expected_issue='unknown fields'
            elif name == 'unlisted-file':
                (root/'orphan.zj').write_text('1',encoding='utf-8'); expected_code=2; expected_issue='unlisted .zj'
            elif name == 'timeout':
                (root/'first.zj').write_text('[while true 1]\n',encoding='utf-8')
                first.update(code=1, stdout='', error='recursion limit exceeded', location=None, timeout=0.5)
                expected_status='timeout'; expected_issue='timeout'
            elif name in ('file-content','file-exists','file-absent'):
                (root/'first.zj').write_text('[write "result.txt" "actual"]\n[say "first"]\n',encoding='utf-8')
                first['files']={'result.txt': {'exists':True,'text':'WRONG'}}
                expected_issue='file content:'
                if name=='file-exists':
                    first['files']={'missing.txt':{'exists':True}};expected_issue='file existence:'
                elif name=='file-absent':
                    first['files']={'result.txt':{'exists':False}};expected_issue='file existence:'
            elif name == 'path-escape':
                first['fixtures']={'../escape.txt':{'kind':'text','value':'blocked'}}
                expected_code=2;expected_issue='path must remain'
            elif name == 'invalid-timeout':
                first['timeout']=-1;expected_code=2;expected_issue='timeout must be'
            elif name == 'report-overwrite':
                destination.write_text('ARCHIVE',encoding='utf-8');expected_code=2
            if name != 'missing-directory':
                suite.write_text(json.dumps(data),encoding='utf-8')
            command = [sys.executable] + (['-'+'O'*sys.flags.optimize] if sys.flags.optimize else []) + [
                str(ROOT/'tests/run.py'), '--suite',str(suite),'--report',str(destination),'--no-selftest']
            try:
                process = subprocess.run(command,encoding='utf-8',capture_output=True,cwd=root,timeout=30)
                entry.update(command=command, returncode=process.returncode,
                             stdout=process.stdout, stderr=process.stderr,
                             expected_exit=expected_code, expected_issue=expected_issue)
                ok = process.returncode == expected_code and 'Traceback' not in process.stderr
                if name == 'report-overwrite':
                    ok = ok and destination.read_text(encoding='utf-8') == 'ARCHIVE' and 'REPORT ERROR' in process.stderr
                else:
                    child = json.loads(destination.read_text(encoding='utf-8'))
                    entry['observed_report'] = child
                    ok = ok and child['exit_code'] == expected_code
                    ok = ok and (('PASS' in process.stdout.splitlines()) == (expected_code == 0))
                    if guard is not None:
                        entry['execution_marker_exists'] = guard.exists()
                        ok = ok and guard.exists() == (expected_code == 0)
                    if expected_code == 2:
                        ok = ok and expected_issue in (child['configuration_error'] or '') and child['cases'] == []
                        ok = ok and expected_issue in process.stderr
                    else:
                        executed=child['cases']
                        ok = ok and len(executed)==2
                        if expected_code == 0:
                            ok = ok and child['configuration_error'] is None
                            ok = ok and all(r['status']=='passed' and r['returncode']==0 and not r['issues'] for r in executed)
                            ok = ok and executed[0]['stdout']=='first\n'
                        else:
                            ok = ok and executed[0]['status']==expected_status
                            ok = ok and any(expected_issue in s for s in executed[0]['issues'])
                        ok = ok and executed[1]['id']=='later' and executed[1]['status']=='passed' and executed[1]['stdout']=='later\n'
                        ok = ok and all(r['cleaned'] and not Path(r['cwd']).exists() for r in executed)
                        ok = ok and executed[0]['cwd'] != executed[1]['cwd']
                entry['status']='passed' if ok else 'failed'
                if not ok:entry['detail']='injected failure was not classified, continued or cleaned as required'
            except (OSError, ValueError, KeyError, IndexError, subprocess.TimeoutExpired) as error:
                entry['detail']=str(error)
        entry['fixture_cleaned']=not Path(directory).exists()
        if not entry['fixture_cleaned']:
            entry['status']='failed';entry['detail']='selftest fixture not cleaned'
        results.append(entry)
    return results
