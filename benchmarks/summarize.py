"""Validate complete raw records and deterministically recompute formal statistics."""
import argparse
import hashlib
import json
from pathlib import Path
import statistics
import sys

from references import reference


def summarize(raw):
    if (raw.get('schema')!=1 or raw.get('profile')!='formal' or raw.get('complete') is not True
            or raw.get('eligible_for_conclusions') is not True or raw.get('exit_code')!=0 or raw.get('failure') is not None):
        raise ValueError('not a successful complete formal experiment')
    parameters=raw['parameters'];warmups=parameters['warmups_each'];repeats=parameters['measurements_each']
    if type(warmups) is not int or warmups<1 or type(repeats) is not int or repeats<5:
        raise ValueError('insufficient warmups or measurements')
    specs=raw['workloads'];samples=raw['samples'];schedule=raw['schedule']
    if not specs or len(samples)!=len(specs)*2*(warmups+repeats) or len(schedule)!=len(samples):
        raise ValueError('incomplete sample set')
    if len({s['id'] for s in specs})!=len(specs):raise ValueError('duplicate workload')
    by_id={s['id']:s for s in specs};seen=set()
    for ordinal,(planned,sample) in enumerate(zip(schedule,samples),1):
        key=(sample['workload'],sample['language'],sample['phase'],sample['round'])
        if key in seen:raise ValueError('duplicate sample')
        seen.add(key)
        if sample['ordinal']!=ordinal or any(sample[k]!=planned[k] for k in ('ordinal','workload','language','phase','round')):
            raise ValueError('sample order differs from recorded schedule')
        spec=by_id[sample['workload']]
        if (sample['language'] not in ('zj','python') or sample['phase'] not in ('warmup','measurement') or
                type(sample['round']) is not int or not 1<=sample['round']<=(warmups if sample['phase']=='warmup' else repeats)):
            raise ValueError('invalid sample identity')
        expected=str(reference(spec['reference'],spec['input_n']))+'\n'
        if (sample['status']!='ok' or sample['returncode']!=0 or sample['stdout']!=expected or sample['stderr']!=''
                or sample['output_valid'] is not True or sample['expected_stdout']!=expected):
            raise ValueError('failed or incorrect sample')
        if type(sample['elapsed_ns']) is not int or sample['elapsed_ns']<=0:
            raise ValueError('invalid duration')
        if sample['elapsed_seconds']!=sample['elapsed_ns']/1000000000:raise ValueError('inconsistent time units')
    rows=[]
    for spec in specs:
        row={'workload':spec['id'],'n':spec['input_n'],'reference_result':reference(spec['reference'],spec['input_n'])}
        for language in ('zj','python'):
            values=[s['elapsed_ns']/1000000000 for s in samples if s['workload']==spec['id'] and s['language']==language and s['phase']=='measurement']
            if len(values)!=repeats:raise ValueError('missing measurements')
            row[language]={'count':len(values),'median_seconds':statistics.median(values),'min_seconds':min(values),'max_seconds':max(values)}
        row['ratio_zj_over_python']=row['zj']['median_seconds']/row['python']['median_seconds']
        rows.append(row)
    return {'raw_run_id':raw['run_id'],'unit':'seconds','ratio_formula':'median(ZJ seconds) / median(Python seconds)','rows':rows}


def table(summary):
    lines=['| 负载 | n | 校验结果 | ZJ 中位数 s | ZJ 最小–最大 s | Python 中位数 s | Python 最小–最大 s | ZJ/Python |',
           '|---|---:|---:|---:|---|---:|---|---:|']
    for row in summary['rows']:
        z,p=row['zj'],row['python']
        lines.append(f"| {row['workload']} | {row['n']} | {row['reference_result']} | {z['median_seconds']:.6f} | {z['min_seconds']:.6f}–{z['max_seconds']:.6f} | {p['median_seconds']:.6f} | {p['min_seconds']:.6f}–{p['max_seconds']:.6f} | {row['ratio_zj_over_python']:.2f} |")
    return '\n'.join(lines)+'\n'


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('raw',type=Path);parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--markdown',type=Path)
    args=parser.parse_args()
    try:
        raw_bytes=args.raw.read_bytes();result=summarize(json.loads(raw_bytes.decode('utf-8')))
        result['raw_sha256']=hashlib.sha256(raw_bytes).hexdigest()
        if args.output.exists() or args.markdown and args.markdown.exists():raise ValueError('output already exists; no overwrite')
        with args.output.open('x',encoding='utf-8') as f:json.dump(result,f,ensure_ascii=False,indent=2);f.write('\n')
        if args.markdown:
            with args.markdown.open('x',encoding='utf-8') as f:f.write(table(result))
        print(table(result));return 0
    except (OSError,ValueError,KeyError,TypeError) as error:
        print('SUMMARY REJECTED: '+str(error),file=sys.stderr);return 1


if __name__=='__main__':
    sys.exit(main())
