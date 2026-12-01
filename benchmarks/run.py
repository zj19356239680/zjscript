import json
import pathlib
import platform
import statistics
import subprocess
import sys
import time

root = pathlib.Path(__file__).resolve().parents[1]
results = {}
outputs = []
for name, command in [('ZJ', [sys.executable, str(root/'zj.py'), str(root/'benchmarks/sum.zj')]),
                      ('Python', [sys.executable, str(root/'benchmarks/sum.py')])]:
    subprocess.run(command, check=True, capture_output=True)
    times = []
    for _ in range(5):
        start = time.perf_counter()
        result = subprocess.run(command, check=True, capture_output=True, text=True)
        times.append(time.perf_counter() - start)
        outputs.append(result.stdout)
    results[name] = {'seconds': times, 'median': statistics.median(times)}
assert len(set(outputs)) == 1
report = {'platform': platform.platform(), 'python': sys.version, 'results': results,
          'output': outputs[0], 'ratio': results['ZJ']['median']/results['Python']['median']}
(root/'benchmarks/results.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
print(json.dumps(report, indent=2))
