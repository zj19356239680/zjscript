# 性能实验运行说明（S4）

在仓库根目录运行 `python benchmarks/run.py`，默认执行三组负载，每方预热1次、正式5次，单进程超时60秒；输出到 benchmarks/runs/随机唯一ID.json。已有文件不会覆盖。性能实验不纳入日常 `python tests/run.py`，避免长运行和系统负载影响；共享测试驱动没有修改。

建议显式指定新文件：

```sh
python benchmarks/run.py --output benchmarks/runs/my-formal.json
python benchmarks/summarize.py benchmarks/runs/my-formal.json --output benchmarks/runs/my-summary.json --markdown benchmarks/runs/my-table.md
python benchmarks/recompute.py benchmarks/runs/my-formal.json benchmarks/runs/my-summary.json --recorded-root "<生成该记录时的仓库绝对路径>" --output benchmarks/runs/my-recomputation.json
python benchmarks/selftest.py --output benchmarks/runs/my-selftests.json
```

所有输出名都应尚不存在。汇总/独立复算命令不重新测量。初次运行可用 `--profile calibration --repeats 1`，采用 suite.json 中 calibration_n；校准记录不能生成正式性能表。

## 三种等价负载

| ID | 正式n / 校准n | 两方逐次算法 | 独立参考（计时外） |
|---|---|---|---|
| loop | 100000 / 1000 | i从0到n-1，逐项累加 i%97 | q=floor(n/97)，r=n%97；q×4656+r(r-1)/2 |
| calls | 30000 / 300 | 每轮真实调用 transform(i)=3i+7，再累加 | 3n(n-1)/2+7n |
| containers | 20000 / 200 | 第一轮创建含id/value的结构并追加数组；第二轮索引读取、原位更新value为i%97+1并累加 | loop参考值+n |

六个被测程序位于 workloads/，通过一行标准输入读取n，仅输出最终整数和换行。Python版本也逐次while循环、真实调用、真实分配/读写数组与字典，不使用公式替代工作。所有运算为非负整数，未使用浮点、溢出固定宽度整数或深递归。函数负载使用非递归函数，避免递归深度限制。

## 计时与顺序

`time.perf_counter_ns()` 单调高精度时钟包围一次 subprocess.run，包括进程启动、输入传递、源码读取/编译或解析、执行、输出读取及退出。JSON记录、参考公式计算、环境采集和统计均在计时外。两方用相同 sys.executable；本机该入口是uv启动器，因此它的启动开销也包含在两方结果中。不是纯解释器时间或纯算法时间。

先完成全部预热，再正式测量。每轮按 loop→calls→containers 排序；每一对的先后按 `(round_index+workload_index)%2` 交替，原始 schedule 与 samples 逐项记录真实顺序。奇数5轮不可能让两种先后次数完全相等，不声称消除了全部顺序偏差。

工作目录为一个临时空目录，负载不读写用户数据。每次检查退出0、stdout精确等于独立参考加换行、stderr为空；预热也同样检查。失败即停止后续未执行计划，但保留所有已实测样本和失败信息。超时单独记为timeout、returncode=null。

## 记录、失败与复算

原始schema=1包括UTC/Asia-Shanghai时间、OS/CPU/逻辑核数、Python版本/两个可执行路径、Git基线/分支/dirty及详细状态、源码SHA-256、n/算法/参考、参数、完整命令、stdin、执行顺序、预热/正式标记、纳秒和秒、实际输出/退出码/校验结果、失败信息及临时目录清理状态。CPU读取失败记unknown和原因，不猜测。

- 完整通过退出0，formal才可进入正式汇总；校准即使通过仍不能得出正式结论。
- 被测进程失败/错误输出/超时退出1；配置/输出路径错误退出2。
- 创建原始记录使用排他模式。已有文件不覆盖；此时退出2，仅stderr说明原因，因为不能改动原记录。
- summarize.py 要求完整成功正式样本，检查计划对应、样本唯一性、数量、输出、退出码及单位；拒绝部分样本、失败记录、重复样本和校准。它生成统计JSON及Markdown，均禁止覆盖。
- recompute.py 不导入测量/参考/汇总模块，使用逐项求和重新计算参考值、排序整数纳秒取中位/min/max并独立计算倍率，另检查所有被测源码指纹。当前源码变化后该审计会明确失败，应检出对应版本或按原始快照复核。
- selftest.py 在临时目录使用真实ZJ/Python夹具及真实工具CLI，验证10项：错误输出、非零退出、超时、完整成功及独立复算、截断记录、重复记录、错误输出记录、校准拒绝、原始记录防覆盖、汇总防覆盖。故障子进程的非零是预期结果，不是正式性能样本。

## 本次归档与历史

当前正式数据是 runs/phase-4-formal.json，统计为 phase-4-summary.json/table.md；校准为 phase-4-calibration.json。报告见 [docs/performance.md](../docs/performance.md)。本次仅正式执行一次，没有为选择倍率而重复测量。默认命令再运行会形成新实验，不能替换此轮归档。

原 sum.zj、sum.py、results.json 保持原位不变。history/initial-run.py 和 initial-report.md 原样归档此前驱动/报告，见 history/README.md。旧结果没有源码指纹，不能当作当前版本测量。

## S4 整改：搬迁后的源码审计

统计与源码审计是两个独立结论：报告的 `statistics.passed` 核对原始样本、参考结果及统计；`sources.passed` 核对指定副本的10个源码文件。整体 `passed` 仅在两者都通过时为 true。统计一致不等于当前源码与测量版本一致。报告记录 `source_root`、`recorded_root`、逐文件原路径、相对身份、实际解析路径和预期/实际 SHA-256；另记录整改复算工具自己的路径和哈希。

现有 schema=1 使用历史绝对路径，没有仓库根元数据，必须显式提供 `--recorded-root`。它仅用于从原始路径中移除根前缀，不会读取该目录；不猜同名文件、不推断公共父目录、不回退原仓库。Windows 历史路径用 Windows 路径语义解析，POSIX 根用 POSIX 语义；相对身份在 `--source-root` 下解析，拒绝父目录跳转、根外身份、重复映射以及解析后的根外路径（包括符号链接）。默认待审根为**本次执行的 recompute.py 所属仓库**，与终端当前目录无关。

在原仓库复核本轮归档（输出名必须尚不存在）：

```powershell
python benchmarks/recompute.py benchmarks/runs/phase-4-formal.json benchmarks/runs/phase-4-summary.json --recorded-root 'C:\Users\zhoujian\OneDrive\文档\ZJScript' --output benchmarks/runs/audit-local-new.json
```

在另一个克隆/副本中复核：先将归档数据和测量时10个文件的准确版本放入该副本（本阶段成果仍未提交，单纯克隆基线不足以包含它们），并复制整改后的复算工具；在副本根目录执行：

```powershell
python benchmarks/recompute.py benchmarks/runs/phase-4-formal.json benchmarks/runs/phase-4-summary.json --source-root . --recorded-root 'C:\Users\zhoujian\OneDrive\文档\ZJScript' --output benchmarks/runs/audit-clone-new.json
```

也可从原目录调用工具，使用 `--source-root 'D:\audit\ZJScript'` 指向副本。`--recorded-root` 始终保持归档中的原根，而不是新克隆路径。原机器目录无需存在。缺文件、哈希不符或映射不明返回1，写出失败报告及具体诊断；报告已存在或输出无法创建返回2，旧报告不动。请检查失败报告中的实际路径，使用测量时准确源码快照重新核验；不能改写原始指纹或用新测量掩盖不匹配。

整改没有修改测量驱动 run.py、解释器或负载。`raw.sources` 仍代表被测时文件，`tool_sha256` 代表本次审计工具；两者不混淆。旧 `phase-4-recomputation.json` 保留为历史证据，其搬迁能力存在已确认缺陷；新的整改审计与搬迁自检见 docs/evidence/phase-4-remediation-*。

```powershell
python benchmarks/relocation_selftest.py --output benchmarks/runs/relocation-new.json
python benchmarks/selftest.py --output benchmarks/runs/driver-new.json
```

搬迁自检10项：默认副本根、显式副本根、修改解释器、修改负载、缺文件、缺少历史映射、父路径越界、根外身份、防覆盖、原始数据/统计/源码字节不变。使用真实 CLI、隔离临时副本，原仓库始终存在；不执行正式性能负载。既有测量工具自检另有10项，其小规模夹具不属于正式性能重测。两类自检均未接入日常统一入口。
