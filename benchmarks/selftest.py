"""Isolated fault checks for measurement and summary CLI; not performance claims."""
import argparse
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[1]


def invoke(script, args):
    result=subprocess.run([sys.executable,str(ROOT/'benchmarks'/script),*map(str,args)],
                          capture_output=True,encoding='utf-8',timeout=30)
    return {'command':result.args,'returncode':result.returncode,'stdout':result.stdout,'stderr':result.stderr}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    checks=[]
    with args.output.open('x',encoding='utf-8') as stream:
        with tempfile.TemporaryDirectory(prefix='zj-bench-selftest-') as directory:
            root=Path(directory)
            suite=root/'suite.json'
            suite.write_text(json.dumps({'version':1,'workloads':[{'id':'fixture','algorithm':'isolated fixture',
                'reference':'mod97','n':1,'calibration_n':1,'zj':'fixture.zj','python':'fixture.py'}]}),encoding='utf-8')
            (root/'fixture.py').write_text('print(0)\n',encoding='utf-8')
            for name,program,timeout in [('wrong-output','[say 999]',5),('nonzero-exit','[assert false]',5),('timeout','[while true 1]',0.2)]:
                (root/'fixture.zj').write_text(program,encoding='utf-8')
                output=root/(name+'.json')
                process=invoke('run.py',['--suite',suite,'--output',output,'--timeout',timeout])
                raw=json.loads(output.read_text(encoding='utf-8'))
                reason={'wrong-output':'output_mismatch','nonzero-exit':'nonzero_exit','timeout':'timeout'}[name]
                summary=invoke('summarize.py',[output,'--output',root/(name+'-summary.json')])
                ok=(process['returncode']==1 and raw['exit_code']==1 and not raw['complete'] and
                    not raw['eligible_for_conclusions'] and raw['failure']['kind']==reason and
                    len(raw['samples'])==1 and raw['samples'][0]['failure']==reason and raw['summary'] is None and
                    'FORMAL COMPLETE' not in process['stdout'] and 'Traceback' not in process['stderr'] and
                    summary['returncode']==1 and not (root/(name+'-summary.json')).exists())
                checks.append({'id':name,'passed':ok,'measurement':process,'raw':raw,'summary_attempt':summary})
            (root/'fixture.zj').write_text('[say 0]',encoding='utf-8')
            output=root/'complete.json'
            process=invoke('run.py',['--suite',suite,'--output',output])
            raw=json.loads(output.read_text(encoding='utf-8'))
            stats=root/'complete-summary.json'
            summary=invoke('summarize.py',[output,'--output',stats])
            calculated=json.loads(stats.read_text(encoding='utf-8'))
            ok=process['returncode']==0 and summary['returncode']==0 and len(raw['samples'])==12
            for language in ('zj','python'):
                values=sorted(s['elapsed_ns']/1000000000 for s in raw['samples'] if s['language']==language and s['phase']=='measurement')
                expected={'count':5,'median_seconds':values[2],'min_seconds':values[0],'max_seconds':values[-1]}
                ok=ok and calculated['rows'][0][language]==expected
            expected_ratio=calculated['rows'][0]['zj']['median_seconds']/calculated['rows'][0]['python']['median_seconds']
            ok=ok and calculated['rows'][0]['ratio_zj_over_python']==expected_ratio
            checks.append({'id':'complete-and-independent-recompute','passed':ok,'measurement':process,'raw':raw,'summary':calculated})
            for name in ('truncated','duplicate','bad-output-record','calibration'):
                changed=copy.deepcopy(raw)
                if name=='truncated':changed['samples'].pop()
                elif name=='duplicate':changed['samples'][-1]=copy.deepcopy(changed['samples'][-2])
                elif name=='bad-output-record':changed['samples'][-1]['stdout']='wrong\n'
                else:changed['profile']='calibration';changed['eligible_for_conclusions']=False
                broken=root/(name+'.json');broken.write_text(json.dumps(changed),encoding='utf-8')
                target=root/(name+'-summary.json')
                result=invoke('summarize.py',[broken,'--output',target])
                checks.append({'id':'reject-'+name,'passed':result['returncode']==1 and not target.exists(),
                               'injection':name,'summary_attempt':result})
            sentinel=root/'existing.json';sentinel.write_bytes(b'ARCHIVE')
            result=invoke('run.py',['--suite',suite,'--output',sentinel])
            checks.append({'id':'no-overwrite-raw','passed':result['returncode']==2 and sentinel.read_bytes()==b'ARCHIVE','result':result})
            result=invoke('summarize.py',[output,'--output',sentinel])
            checks.append({'id':'no-overwrite-summary','passed':result['returncode']==1 and sentinel.read_bytes()==b'ARCHIVE','result':result})
        report={'checks':checks,'passed':all(c['passed'] for c in checks),'count':len(checks),'fixture_cleaned':not Path(directory).exists()}
        json.dump(report,stream,ensure_ascii=False,indent=2);stream.write('\n')
    print('Benchmark driver checks:',sum(c['passed'] for c in checks),'/',len(checks))
    return 0 if report['passed'] and report['fixture_cleaned'] else 1


if __name__=='__main__':
    sys.exit(main())
