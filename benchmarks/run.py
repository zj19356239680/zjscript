"""Measure complete subprocess wall time; never overwrite raw evidence."""
import argparse
import datetime as dt
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import subprocess
import sys
import tempfile
import time
import uuid

from references import reference

ROOT = Path(__file__).resolve().parents[1]


def clock_stamp():
    now = dt.datetime.now(dt.timezone.utc)
    return {'utc': now.isoformat(), 'asia_shanghai': now.astimezone(dt.timezone(dt.timedelta(hours=8))).isoformat()}


def git_info():
    result = {}
    for label, args in [('commit', ['rev-parse','HEAD']), ('branch',['branch','--show-current']),
                        ('status',['status','--porcelain=v1','--untracked-files=all'])]:
        try:
            process = subprocess.run(['git',*args],cwd=ROOT,capture_output=True,encoding='utf-8',timeout=10)
            result[label] = process.stdout.strip() if process.returncode == 0 else 'unknown'
            result[label+'_diagnostic'] = process.stderr.strip()
        except (OSError, subprocess.TimeoutExpired) as error:
            result[label] = 'unknown';result[label+'_diagnostic'] = str(error)
    result['dirty'] = None if result['status']=='unknown' else bool(result['status'])
    return result


def environment():
    cpu, diagnostic = 'unknown', ''
    if sys.platform == 'win32':
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r'HARDWARE\DESCRIPTION\System\CentralProcessor\0') as key:
                cpu = winreg.QueryValueEx(key,'ProcessorNameString')[0].strip()
        except OSError as error:
            diagnostic = str(error)
    else:
        cpu = platform.processor() or 'unknown'
    return {'os':platform.platform(),'cpu':cpu,'cpu_diagnostic':diagnostic,
            'logical_cpus':os.cpu_count(),'python_version':sys.version,
            'python_implementation':platform.python_implementation(),'python_executable':sys.executable,
            'python_base_executable':getattr(sys,'_base_executable','unknown'),
            'driver_optimize':sys.flags.optimize,'git':git_info(),
            'timer':vars(time.get_clock_info('perf_counter'))}


def load_suite(path):
    data=json.loads(path.read_text(encoding='utf-8-sig'))
    if not isinstance(data,dict) or data.get('version')!=1 or not isinstance(data.get('workloads'),list) or not data['workloads']:
        raise ValueError('suite requires version=1 and nonempty workloads')
    ids=set()
    for spec in data['workloads']:
        required={'id','algorithm','reference','n','calibration_n','zj','python'}
        if not isinstance(spec,dict) or set(spec)!=required:
            raise ValueError('workload fields must be '+str(sorted(required)))
        if not isinstance(spec['id'],str) or not spec['id'] or spec['id'] in ids:
            raise ValueError('invalid or duplicate workload ID')
        ids.add(spec['id'])
        if not isinstance(spec['algorithm'],str) or not spec['algorithm']:
            raise ValueError('algorithm must be described')
        for field in ('n','calibration_n'):
            if type(spec[field]) is not int or not 1 <= spec[field] <= 10000000:
                raise ValueError(field+' must be integer in [1,10000000]')
        reference(spec['reference'],1)
        for language,suffix in [('zj','.zj'),('python','.py')]:
            value=spec[language]
            if not isinstance(value,str):raise ValueError('source path must be string')
            source=(path.parent/value).resolve()
            if not source.is_relative_to(path.parent.resolve()) or source.suffix!=suffix or not source.is_file():
                raise ValueError('invalid source path: '+value)
            spec[language]=str(source)
    return data['workloads']


def make_schedule(specs, warmups, repeats):
    schedule=[]
    for phase, count in [('warmup',warmups),('measurement',repeats)]:
        for round_index in range(count):
            # Alternate pair order per round and stagger the first language by workload.
            for index,spec in enumerate(specs):
                languages=('zj','python') if (round_index+index)%2==0 else ('python','zj')
                for language in languages:
                    schedule.append({'ordinal':len(schedule)+1,'phase':phase,'round':round_index+1,
                                     'workload':spec['id'],'language':language})
    return schedule


def execute(command, stdin, expected, cwd, timeout):
    record={'command':command,'stdin':stdin,'expected_stdout':expected,'started':clock_stamp(),
            'returncode':None,'stdout':'','stderr':'','status':'failed','output_valid':False,'failure':None}
    start=time.perf_counter_ns()
    try:
        process=subprocess.run(command,input=stdin,cwd=cwd,capture_output=True,encoding='utf-8',timeout=timeout)
        end=time.perf_counter_ns()
        record.update(returncode=process.returncode,stdout=process.stdout,stderr=process.stderr)
        record['output_valid']=process.stdout==expected and process.stderr==''
        if process.returncode!=0:record['failure']='nonzero_exit'
        elif not record['output_valid']:record['failure']='output_mismatch'
        else:record['status']='ok'
    except subprocess.TimeoutExpired as error:
        end=time.perf_counter_ns()
        def decoded(value):return value.decode('utf-8',errors='replace') if isinstance(value,bytes) else value or ''
        record.update(status='timeout',failure='timeout',stdout=decoded(error.stdout),stderr=decoded(error.stderr))
    except (OSError,UnicodeError) as error:
        end=time.perf_counter_ns()
        record.update(failure='process_error',diagnostic=str(error))
    record['elapsed_ns']=end-start
    record['elapsed_seconds']=(end-start)/1000000000
    return record


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--suite',type=Path,default=ROOT/'benchmarks/suite.json')
    parser.add_argument('--output',type=Path)
    parser.add_argument('--profile',choices=('formal','calibration'),default='formal')
    parser.add_argument('--warmups',type=int,default=1)
    parser.add_argument('--repeats',type=int,default=5)
    parser.add_argument('--timeout',type=float,default=60)
    args=parser.parse_args()
    destination=args.output or ROOT/'benchmarks/runs'/(uuid.uuid4().hex+'.json')
    try:
        destination.parent.mkdir(parents=True,exist_ok=True)
        stream=destination.open('x',encoding='utf-8')
    except OSError as error:
        print('OUTPUT ERROR: '+str(error),file=sys.stderr);return 2
    report={'schema':1,'run_id':uuid.uuid4().hex,'started':clock_stamp(),'profile':args.profile,
            'scope':'complete subprocess wall time including startup, input, source read/parse, execution, output and exit',
            'environment':environment(),'sources':{},'workloads':[],'schedule':[],'samples':[],
            'complete':False,'eligible_for_conclusions':False,'failure':None,'summary':None}
    code=1
    try:
        if args.warmups<1 or args.repeats<1 or (args.profile=='formal' and args.repeats<5):
            raise ValueError('warmups>=1; formal repeats>=5; calibration repeats>=1 required')
        if not (0<args.timeout<=600 and math.isfinite(args.timeout)):
            raise ValueError('timeout must be finite in (0,600]')
        specs=load_suite(args.suite.resolve())
        source_paths=[ROOT/'zj.py',Path(__file__).resolve(),ROOT/'benchmarks/references.py',args.suite.resolve()]
        for spec in specs:
            source_paths.extend([Path(spec['zj']),Path(spec['python'])])
            spec['input_n']=spec['n'] if args.profile=='formal' else spec['calibration_n']
            spec['reference_result']=reference(spec['reference'],spec['input_n'])
            spec['expected_stdout']=str(spec['reference_result'])+'\n'
        for path in source_paths:
            report['sources'][str(path)]={'sha256':hashlib.sha256(path.read_bytes()).hexdigest()}
        report['workloads']=specs
        report['parameters']={'warmups_each':args.warmups,'measurements_each':args.repeats,'timeout_seconds':args.timeout}
        report['schedule']=make_schedule(specs,args.warmups,args.repeats)
        by_id={s['id']:s for s in specs}
        with tempfile.TemporaryDirectory(prefix='zj-benchmark-') as directory:
            report['cwd']=directory
            for planned in report['schedule']:
                spec=by_id[planned['workload']]
                command=[sys.executable]+([str(ROOT/'zj.py'),spec['zj']] if planned['language']=='zj' else [spec['python']])
                record=execute(command,str(spec['input_n'])+'\n',spec['expected_stdout'],directory,args.timeout)
                record.update(planned)
                report['samples'].append(record)
                print(f"{record['ordinal']:02d} {record['phase']} {record['workload']} {record['language']} {record['elapsed_seconds']:.6f}s {record['status']}",flush=True)
                if record['status']!='ok':
                    report['failure']={'kind':record['failure'],'ordinal':record['ordinal']}
                    break
        report['cwd_cleaned']=not Path(directory).exists()
        report['complete']=len(report['samples'])==len(report['schedule']) and all(s['status']=='ok' for s in report['samples'])
        report['eligible_for_conclusions']=report['complete'] and args.profile=='formal'
        code=0 if report['complete'] else 1
    except (OSError,ValueError) as error:
        report['failure']={'kind':'configuration_error','diagnostic':str(error)};code=2
    finally:
        report['exit_code']=code;report['finished']=clock_stamp()
        with stream:
            json.dump(report,stream,ensure_ascii=False,indent=2);stream.write('\n')
    print(('FORMAL COMPLETE' if args.profile=='formal' else 'CALIBRATION COMPLETE') if code==0 else 'EXPERIMENT FAILED')
    print('Raw record: '+str(destination.resolve()))
    return code


if __name__=='__main__':
    sys.exit(main())
