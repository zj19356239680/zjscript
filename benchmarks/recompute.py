"""Independent statistical audit and explicitly rooted source fingerprint audit."""
import argparse
import hashlib
import json
import sys
from pathlib import Path, PureWindowsPath, PurePosixPath


def statistics(raw, summary, raw_bytes):
    issues=[];rows=[]
    if not raw['complete'] or raw['profile']!='formal' or raw['exit_code']!=0:issues.append('raw is not complete formal success')
    if summary['raw_sha256']!=hashlib.sha256(raw_bytes).hexdigest():issues.append('raw fingerprint mismatch')
    for spec in raw['workloads']:
        n=spec['input_n']
        # Explicit summation, an alternative to the driver's closed-form references.
        if spec['reference'] not in ('mod97','affine','containers'): raise ValueError('unknown reference')
        expected=sum(i%97 for i in range(n)) if spec['reference']=='mod97' else (
            sum(3*i+7 for i in range(n)) if spec['reference']=='affine' else sum(i%97+1 for i in range(n)))
        matching=[s for s in raw['samples'] if s['workload']==spec['id']]
        if any(s['returncode']!=0 or s['status']!='ok' or s['stdout']!=str(expected)+'\n' or s['stderr'] for s in matching):
            issues.append(spec['id']+': incorrect sample')
        row={'workload':spec['id'],'reference_result':expected,'n':n}
        for language in ('zj','python'):
            values=sorted(s['elapsed_ns'] for s in matching if s['language']==language and s['phase']=='measurement')
            warms=[s for s in matching if s['language']==language and s['phase']=='warmup']
            if len(values)!=raw['parameters']['measurements_each'] or len(values)<5 or len(warms)!=raw['parameters']['warmups_each'] or not warms:
                issues.append(spec['id']+': sample count')
            if not values: raise ValueError('no measurement samples')
            middle=len(values)//2
            median_ns=values[middle] if len(values)%2 else (values[middle-1]+values[middle])/2
            row[language]={'count':len(values),'median_seconds':median_ns/1e9,'min_seconds':values[0]/1e9,'max_seconds':values[-1]/1e9}
        row['ratio_zj_over_python']=row['zj']['median_seconds']/row['python']['median_seconds']
        found=[r for r in summary['rows'] if r['workload']==spec['id']]
        if found!=[row]:issues.append(spec['id']+': statistics mismatch')
        rows.append(row)
    return {'passed': not issues, 'issues': issues, 'independent_rows': rows}


def source_audit(raw, source_root, recorded_root):
    checks = []
    issues = []
    if not recorded_root:
        return {'passed': False, 'issues': ['historical absolute paths require --recorded-root'], 'files': []}
    flavor = PureWindowsPath if PureWindowsPath(recorded_root).drive else PurePosixPath
    origin = flavor(recorded_root)
    if not origin.is_absolute() or '..' in origin.parts:
        return {'passed': False, 'issues': ['--recorded-root must be absolute without parent traversal'], 'files': []}
    if not isinstance(raw.get('sources'), dict) or not raw['sources']:
        return {'passed': False, 'issues': ['missing or empty sources mapping'], 'files': []}
    identities = set()
    for recorded, metadata in raw['sources'].items():
        check = {'recorded_path': recorded, 'relative_path': None, 'actual_path': None,
                 'expected_sha256': metadata.get('sha256') if isinstance(metadata, dict) else None,
                 'actual_sha256': None, 'passed': False}
        try:
            identity = flavor(recorded)
            if not identity.is_absolute() or '..' in identity.parts:
                raise ValueError('source path is not absolute or contains parent traversal')
            relative = identity.relative_to(origin)
            if not relative.parts or any(':' in part or '\\' in part for part in relative.parts):
                raise ValueError('invalid relative source identity')
            check['relative_path'] = relative.as_posix()
            target = source_root.joinpath(*relative.parts).resolve()
            check['actual_path'] = str(target)
            if not target.is_relative_to(source_root):
                raise ValueError('resolved source escapes --source-root')
            if target in identities:
                raise ValueError('duplicate source mapping')
            identities.add(target)
            check['actual_sha256'] = hashlib.sha256(target.read_bytes()).hexdigest()
            if check['actual_sha256'] != check['expected_sha256']:
                raise ValueError('source fingerprint mismatch')
            check['passed'] = True
        except (OSError, ValueError) as exc:
            check['error'] = str(exc)
            issues.append(recorded + ': ' + str(exc))
        checks.append(check)
    return {'passed': not issues, 'issues': issues, 'files': checks}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('raw', type=Path)
    parser.add_argument('summary', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--source-root', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--recorded-root', help='explicit original repository root for historical absolute source identities')
    args = parser.parse_args()
    try:
        stream = args.output.open('x', encoding='utf-8')
    except OSError as exc:
        print('AUDIT OUTPUT ERROR:', exc, file=sys.stderr)
        return 2
    report = {'passed': False, 'exit_code': 1, 'source_root': str(args.source_root.resolve()),
              'recorded_root': args.recorded_root,
              'tool_path': str(Path(__file__).resolve()),
              'tool_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
              'mapping': 'recorded path relative to explicit recorded root, resolved under source root; no fallback',
              'statistics': {'passed': False, 'issues': []},
              'sources': {'passed': False, 'issues': [], 'files': []}}
    with stream:
        try:
            raw_bytes = args.raw.read_bytes()
            raw = json.loads(raw_bytes)
            summary = json.loads(args.summary.read_text(encoding='utf-8'))
            report['raw_sha256'] = hashlib.sha256(raw_bytes).hexdigest()
            try:
                report['statistics'] = statistics(raw, summary, raw_bytes)
            except (KeyError, TypeError, ValueError, IndexError, ZeroDivisionError) as exc:
                report['statistics']['issues'].append('invalid statistical record: ' + str(exc))
            report['sources'] = source_audit(raw, args.source_root.resolve(), args.recorded_root)
            report['passed'] = report['statistics']['passed'] and report['sources']['passed']
        except (OSError, ValueError, TypeError) as exc:
            report['input_error'] = str(exc)
        report['exit_code'] = 0 if report['passed'] else 1
        json.dump(report, stream, ensure_ascii=False, indent=2)
        stream.write('\n')
    print('Statistics:', report['statistics']['passed'], 'Sources:', report['sources']['passed'], 'Overall:', report['passed'])
    if not report['passed']:
        print('AUDIT FAILED:', report.get('input_error', '') or '; '.join(report['statistics']['issues'] + report['sources']['issues']), file=sys.stderr)
    return report['exit_code']


if __name__ == '__main__':
    raise SystemExit(main())
