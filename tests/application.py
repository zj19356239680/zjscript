"""Real CLI application workflows; fixture/output verification only, no ZJ imports."""
import argparse
import copy
import datetime
import hashlib
import json
from pathlib import Path
import platform
import re
import subprocess
import sys
import tempfile
import uuid

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / 'tests/application-cases.json'
APP = ROOT / 'apps/task_manager.zj'


class AppConfigError(Exception):
    pass


def require(condition, message):
    if not condition:
        raise AppConfigError(message)


def command():
    return [sys.executable] + (['-' + 'O' * sys.flags.optimize] if sys.flags.optimize else [])


def load_cases():
    try:
        data = json.loads(MANIFEST.read_text(encoding='utf-8'))
        require(isinstance(data, dict) and data.get('version') == 1, 'application manifest: version must be 1')
        cases = data.get('cases')
        require(isinstance(cases, list) and cases, 'application manifest: empty cases')
        ids = set()
        for case in cases:
            require(isinstance(case, dict) and set(case) <= {'id','steps','initial'}, 'application case: invalid fields')
            ident = case.get('id')
            require(isinstance(ident, str) and re.fullmatch(r'[a-z0-9-]+',ident) and ident not in ids, 'application case: invalid/duplicate ID')
            ids.add(ident)
            steps = case.get('steps')
            require(isinstance(steps,list) and steps, ident + ': steps must not be empty')
            initial = case.get('initial',{})
            require(isinstance(initial,dict) and len(initial)<=1 and set(initial)<= {'text','hex','source','directory'}, ident+': invalid fixture')
            for key,value in initial.items():
                require((key=='directory' and value is True) or (key!='directory' and isinstance(value,str)), ident+': invalid fixture value')
                if key=='hex':bytes.fromhex(value)
                if key=='source':
                    source=(ROOT/value).resolve()
                    require(source.is_relative_to((ROOT/'apps/examples').resolve()) and source.is_file(),ident+': source must be an example file')
            for step in steps:
                require(isinstance(step,dict) and {'stdin','code','contains'}<=step.keys() and
                        step.keys() <= {'stdin','code','contains','error','expected_data','unchanged','absent','directory_unchanged'},ident+': invalid step fields')
                require(isinstance(step['stdin'],str) and type(step['code']) is int and step['code'] in (0,1),ident+': invalid input/exit code')
                require(isinstance(step['contains'],list) and all(isinstance(s,str) and s for s in step['contains']),ident+': invalid output expectations')
                require(step['code']==0 or isinstance(step.get('error'),str) and step['error'],ident+': errors need specific reason')
                for flag in ('unchanged','absent','directory_unchanged'):
                    require(flag not in step or type(step[flag]) is bool,ident+': invalid flag')
        demo=next(c for c in cases if c['id']=='demo-crud-restart')
        for index,name in enumerate(('demo-input.txt','reload-input.txt')):
            require(demo['steps'][index]['stdin']==(ROOT/'apps/examples'/name).read_text(encoding='utf-8'), 'demo input drift: '+name)
        return cases
    except (OSError,ValueError,StopIteration) as error:
        raise AppConfigError('application configuration: '+str(error)) from None


def snapshot(path):
    if path.is_file():return path.read_bytes()
    if path.is_dir():return 'directory'
    return None


def verify(actual, expected, path, before):
    issues=[]
    if actual.returncode!=expected['code']:
        issues.append(f'exit: expected {expected["code"]}, got {actual.returncode}')
    cursor=0
    for fragment in expected['contains']:
        position=actual.stdout.find(fragment,cursor)
        if position<0:issues.append('output: missing ordered fragment '+repr(fragment))
        else:cursor=position+len(fragment)
    if expected['code']==0 and actual.stderr:
        issues.append('stderr: expected empty')
    if expected['code']==1:
        if expected['error'] not in actual.stderr:issues.append('error reason: '+expected['error'])
        if not re.match(re.escape('ZJ error: '+str(APP))+r':[1-9][0-9]*:[1-9][0-9]*:',actual.stderr):
            issues.append('error location: missing application filename/line/column')
    if 'Traceback' in actual.stderr:issues.append('unexpected Python traceback')
    after=snapshot(path)
    if expected.get('unchanged') and after!=before:issues.append('original file changed')
    if expected.get('absent') and after is not None:issues.append('unexpected data file')
    if expected.get('directory_unchanged') and (after!='directory' or list(path.iterdir())):
        issues.append('save failure changed original directory')
    if 'expected_data' in expected:
        try:
            saved=json.loads(path.read_text(encoding='utf-8'))
            # Canonical JSON comparison distinguishes true from 1 and 1.0.
            if json.dumps(saved,sort_keys=True,ensure_ascii=True)!=json.dumps(expected['expected_data'],sort_keys=True,ensure_ascii=True):
                issues.append('saved data: differs from independent expected JSON')
        except (OSError,UnicodeError,ValueError) as error:
            issues.append('saved data: unreadable/invalid JSON: '+str(error))
    return issues


def run_scenario(case):
    result={'id':case['id'],'status':'passed','steps':[],'issues':[]}
    with tempfile.TemporaryDirectory(prefix='zj-app-') as directory:
        result['cwd']=directory
        path=Path(directory)/'tasks.json'
        fixture=case.get('initial',{})
        if 'text' in fixture:path.write_text(fixture['text'],encoding='utf-8')
        elif 'hex' in fixture:path.write_bytes(bytes.fromhex(fixture['hex']))
        elif 'source' in fixture:path.write_bytes((ROOT/fixture['source']).read_bytes())
        elif fixture.get('directory'):path.mkdir()
        for index,expected in enumerate(case['steps'],1):
            before=snapshot(path)
            current={'step':index,'command':command()+[str(ROOT/'zj.py'),str(APP)],'stdin':expected['stdin'],'issues':[]}
            try:
                actual=subprocess.run(current['command'],input=expected['stdin'],capture_output=True,
                                      encoding='utf-8',cwd=directory,timeout=10)
                current.update(returncode=actual.returncode,stdout=actual.stdout,stderr=actual.stderr)
                current['issues']=verify(actual,expected,path,before)
                after=snapshot(path)
                current['data_hex']=after.hex() if isinstance(after,bytes) else after
                current['before_sha256']=hashlib.sha256(before).hexdigest() if isinstance(before,bytes) else before
                current['after_sha256']=hashlib.sha256(after).hexdigest() if isinstance(after,bytes) else after
            except subprocess.TimeoutExpired:
                current['issues']=['timeout: application exceeded 10 seconds']
            except (OSError,UnicodeError) as error:
                current['issues']=['process/fixture: '+str(error)]
            current['status']='failed' if current['issues'] else 'passed'
            result['steps'].append(current)
            if current['issues']:
                result['status']='failed'
                result['issues'].extend(f'step {index}: {s}' for s in current['issues'])
    result['cleaned']=not Path(directory).exists()
    if not result['cleaned']:
        result['status']='failed';result['issues'].append('temporary directory not cleaned')
    return result


def run_applications(demo=False,inject=None):
    cases=copy.deepcopy(load_cases())
    if demo:cases=[c for c in cases if c['id']=='demo-crud-restart']
    if inject=='output':cases[0]['steps'][0]['contains'].append('DELIBERATE WRONG OUTPUT EXPECTATION')
    if inject=='data':cases[0]['steps'][0]['expected_data']['next_id']=999999
    results=[]
    for case in cases:
        result=run_scenario(case)
        results.append(result)
        if result['status']!='passed':print('APPLICATION FAILED '+result['id']+': '+'; '.join(result['issues']))
    return results


def run_app_selftests():
    results=[]
    for kind in ('output','data'):
        result={'id':'application-driver-'+kind,'status':'failed'}
        with tempfile.TemporaryDirectory(prefix='zj-app-check-') as directory:
            report=Path(directory)/'report.json'
            cmd=command()+[str(Path(__file__).resolve()),'--inject',kind,'--report',str(report)]
            try:
                actual=subprocess.run(cmd,capture_output=True,encoding='utf-8',timeout=60)
                child=json.loads(report.read_text(encoding='utf-8'))
                observed=child['applications']
                fragment='output:' if kind=='output' else 'saved data:'
                ok=(actual.returncode==1 and child['exit_code']==1 and 'Traceback' not in actual.stderr and
                    len(observed)==len(load_cases()) and observed[0]['status']=='failed' and
                    any(fragment in issue for issue in observed[0]['issues']) and
                    all(r['status']=='passed' for r in observed[1:]) and
                    all(r['cleaned'] and not Path(r['cwd']).exists() for r in observed))
                result.update(status='passed' if ok else 'failed',command=cmd,returncode=actual.returncode,
                              stdout=actual.stdout,stderr=actual.stderr,observed_report=child)
            except (OSError,ValueError,KeyError,subprocess.TimeoutExpired) as error:
                result['issues']=[str(error)]
        results.append(result)
    return results


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--report',type=Path)
    parser.add_argument('--demo',action='store_true')
    parser.add_argument('--inject',choices=('output','data'),help='isolated driver fault injection')
    args=parser.parse_args()
    destination=args.report or Path(tempfile.gettempdir())/'zjscript-test-reports'/('app-'+uuid.uuid4().hex+'.json')
    destination.parent.mkdir(parents=True,exist_ok=True)
    with destination.open('x',encoding='utf-8') as stream:
        report={'started_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'platform':platform.platform(),
                'python':sys.version,'optimize':sys.flags.optimize,'app_sha256':hashlib.sha256(APP.read_bytes()).hexdigest(),
                'manifest_sha256':hashlib.sha256(MANIFEST.read_bytes()).hexdigest(),'applications':[],'configuration_error':None}
        try:
            report['applications']=run_applications(args.demo,args.inject)
            code=0 if all(r['status']=='passed' for r in report['applications']) else 1
        except AppConfigError as error:
            report['configuration_error']=str(error);code=2
        report['exit_code']=code
        json.dump(report,stream,ensure_ascii=False,indent=2)
        stream.write('\n')
    print('Applications:',sum(r['status']=='passed' for r in report['applications']),'/',len(report['applications']))
    print('Report:',destination)
    return code


if __name__=='__main__':
    sys.exit(main())
