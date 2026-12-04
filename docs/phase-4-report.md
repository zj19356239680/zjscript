# S4 开发汇报：可复现性能实验与报告

日期：2026-12-04，状态：开发完成，待独立审核。未提交、未推送，未进入S5。

## 1. 基线与工作区

- main / `9c877a3cac7bb59db6d0d3ca8adda1424e9f117c`，符合预期9c877a3；开始时工作区干净。
- 读取并遵守AGENTS.md、项目计划、冻结规范和旧性能资料；没有强制重置、改写历史或创建提示词。
- 旧求和程序和results.json未改；旧驱动、旧报告原样归档。所有既有S1—S3证据和审核记录保留，仅追加本轮记录。
- 测量时工作区包含本阶段未提交修改，原始记录明确dirty=true及具体文件列表；用被测源码SHA-256定位实际版本，不把未提交实现冒充干净基线。

## 2. 完成任务

完成三组等价ZJ/Python负载、独立正确性参考、自动计时入口、环境/源码/顺序追踪、完整原始样本、严格统计汇总、独立复算、10项隔离故障验证、报告和运行说明。保留旧实验，仅针对当前解释器重新测量。

不修改解释器、语言语义或应用，不为倍率做专项优化；性能测试没有加入日常全量测试，共享测试驱动未修改。

## 3. 修改文件与实验设计

- benchmarks/workloads/loop.zj/.py：i=0..n-1逐项累加i%97，n=100000。
- benchmarks/workloads/calls.zj/.py：每轮真实调用transform(i)=3i+7并累加，n=30000，不内联、不用公式替代函数。
- benchmarks/workloads/containers.zj/.py：创建n个结构并追加数组，再索引读取/原位更新value/累加，n=20000。
- benchmarks/suite.json、references.py：固定规模、算法描述和计时外公式参考。
- benchmarks/run.py：新测量入口，保留每次完整子进程墙钟、退出/输出/顺序/环境/指纹，禁止覆盖。
- benchmarks/summarize.py：核验完整正式样本后生成统计JSON及Markdown。
- benchmarks/recompute.py：不导入前三个计算模块，另用逐项求和和整数纳秒排序独立复核。
- benchmarks/selftest.py：10项隔离真实CLI故障检查。
- benchmarks/history/：旧驱动/报告原样归档及适用版本说明。
- benchmarks/runs/phase-4-*：校准、正式原始记录、统计和表格。
- benchmarks/README.md、docs/performance.md、README.md、开发日志和本报告：复现方法、真实结论和当前进度。

参考值：令q=floor(n/97)、r=n%97，loop=q×4656+r(r-1)/2；calls=3n(n-1)/2+7n；containers=loop+n。结果依次4799685、1350165000、979289。公式只用于驱动校验，不在被测Python中替代逐次算法。

计时使用perf_counter_ns，包围subprocess.run，包含Python/uv入口启动、stdin、源码读取/解析或编译、算法执行、最终输出和退出。参考、环境采集、统计不计时；不是纯解释器或纯算法耗时。

每类每方预热1次、正式5次，单次超时60秒。先全体预热再按轮次运行三负载，pair先后随轮次/负载索引交替。小规模校准采用1000/300/200，每方预热1次试测1次，通过后未调整正式规模。正式实验只有一批，无删样、无为追求倍率重测。

## 4. 实际验证与结果

环境：Windows-11-10.0.26200-SP0；Intel Core i7-13700HX，24逻辑处理器；CPython3.14.4 64-bit。入口为 `C:\Users\zhoujian\.local\bin\python.exe`，实际基础解释器路径及完整版本见raw.environment。正式开始时间为2026-12-04T00:28:42.179892+08:00，原始记录同时保留UTC。

| 实际命令 | 退出码 | 结果 |
|---|---:|---|
| python benchmarks/run.py --profile calibration --repeats 1 --output benchmarks/runs/phase-4-calibration.json | 0 | 三类双方各预热/试测1次，12条校准记录通过 |
| python benchmarks/selftest.py --output docs/evidence/phase-4-driver-selftests.json | 0 | 10/10故障/完整性/复算/防覆盖检查通过 |
| python benchmarks/run.py --output benchmarks/runs/phase-4-formal.json | 0 | 6预热+30正式记录全部校验通过 |
| python benchmarks/summarize.py benchmarks/runs/phase-4-formal.json --output benchmarks/runs/phase-4-summary.json --markdown benchmarks/runs/phase-4-table.md | 0（重试后） | 生成下表；首次沙箱阻止Python启动，失败保留在日志，重试未重测性能 |
| python benchmarks/recompute.py benchmarks/runs/phase-4-formal.json benchmarks/runs/phase-4-summary.json --output docs/evidence/phase-4-recomputation.json | 0 | 三组统计与独立参考一致，全部被测源码指纹一致 |
| python tests/run.py | 0 | 186语言、5CLI、5文档、34原自检、34应用、2应用自检全部通过 |
| git diff --check | 0 | 无空白差异错误，可能提示LF/CRLF转换 |

每个统计格包含5个正式样本，预热不参与。单位全部为秒；倍率使用未舍入的中位数相除，表格只做显示舍入。

| 负载 | ZJ中位数 | ZJ最小–最大 | Python中位数 | Python最小–最大 | ZJ/Python |
|---|---:|---|---:|---|---:|
| loop | 0.767080 | 0.751942–0.771990 | 0.055632 | 0.050603–0.057770 | 13.79 |
| calls | 0.387000 | 0.378897–0.400433 | 0.051250 | 0.047316–0.053581 | 7.55 |
| containers | 0.535273 | 0.525309–0.549631 | 0.057148 | 0.054126–0.060134 | 9.37 |

证据：

- [正式原始记录](../benchmarks/runs/phase-4-formal.json)，run_id `73d1bf2273684cee84d7e696e5f96697`。
- [统计JSON](../benchmarks/runs/phase-4-summary.json)、[自动表格](../benchmarks/runs/phase-4-table.md)、[校准记录](../benchmarks/runs/phase-4-calibration.json)。
- [独立复算](evidence/phase-4-recomputation.json)、[工具自检](evidence/phase-4-driver-selftests.json)、[实际日志](evidence/phase-4-validation.txt)、[项目回归](evidence/phase-4-regression.json)。

工具自检中的错误输出、非零退出和超时均使测量驱动退出1，保存失败记录且不能汇总；伪造完整标志的截断/重复/错误输出记录和校准均被汇总工具拒绝；已有raw/summary文件保持原字节。完整临时夹具另外验证统计复算。这些是预期故障，不计入当前负载的正式36条样本。

## 5. 未解决问题、风险与偏离

- 无已知S4阻断失败，无语言/应用变更请求；正式规模未偏离设计。
- 单台机器、单批次、每组5次，未锁CPU频率/亲和性或隔离所有后台程序，奇数轮次存在无法完全平衡的顺序差异。
- Python进程约0.05秒，启动成本可能影响倍率；未测空进程基线，不能量化该贡献。
- AST遍历/环境查找/调度开销是机制推测，本轮无profiling，不能归因某一瓶颈。未测内存、CPU利用率、纯执行时间、跨平台/版本性能。
- 旧数据首次随首版9bf52d3入库，但缺运行源码指纹；只能标为S1前历史实验，不能严格证明旧测量时工作区。旧12.19倍不与本次数据合并，也不声称版本优化或退化。
- 未改共享测试驱动，因此本阶段未额外执行 `python -O tests/run.py`；明确未执行。没有PPT或S5工作。

## 6. 验收自查

| 标准 | 状态 | 证据 |
|---|---|---|
| 三类ZJ/Python算法及输入等价 | 通过（源码自查） | 六个workloads程序，均逐次while、调用及真实容器操作 |
| 每次结果符合独立参考 | 通过 | 36条正式批次记录及12条校准记录；独立求和复核 |
| 每方每类≥5次正式实测 | 通过 | 每组5次，共30正式；6条预热单独保留 |
| 口径、顺序、环境清楚 | 通过 | raw.scope/environment/schedule/samples，双时区及CPU实际读取 |
| 源码可追溯 | 通过 | 基线+dirty清单+所有被测源码SHA-256，独立审计一致 |
| 表格倍率可复算 | 通过 | summarize自动表格与独立recompute一致 |
| 错误/失败/超时不误报成功 | 通过 | 10项隔离CLI自检及拒绝汇总证据 |
| 历史保留、无夸大结论 | 通过 | 旧数据不变、归档blob核对、报告明确局限 |
| 既有全量回归 | 通过 | phase-4-regression.json各分类全通过 |
| 跨平台/纯执行/内存等 | 未验证 | 不包含在本阶段性能结论中 |

## 7. 待审核事项

已跟踪变化为 benchmarks/run.py、docs/performance.md、README.md、docs/development-log.md；新增六个负载、配置/参考/统计/复算/自检工具、说明/历史归档、原始数据/表格和阶段证据。git diff --stat不包含未跟踪新文件，需连同git status --short核查。

解释器、语言规范、应用和共享测试驱动均未变；旧results.json和原sum程序未变。旧驱动/报告归档与原HEAD对应规范化Git blob一致。

复现使用 `python benchmarks/run.py --output benchmarks/runs/新名称.json`；仅复算可使用本报告列出的summarize/recompute命令并换新输出名，不必重测。请审核负责人复核算法等价、指纹、计时边界、所有样本及独立统计。没有需要批准的设计扩展。

完成后停止S4，等待审核；不提交、不推送、不进入S5。

## 后续整改说明（2026-12-04）

本文保留首次实施时的命令及结果。独立审核随后发现旧复算工具读取原绝对路径，无法正确核验搬迁副本；旧复算通过不代表搬迁审计通过。新工具要求历史记录显式指定 `--recorded-root`，操作见 benchmarks/README.md；整改范围、真实验证及新版证据见 [整改验证记录](evidence/phase-4-remediation-validation.json)。原正式数据和统计未重测、未替换。
