# S2 开发汇报：完整黑盒测试体系

日期：2026-12-01。状态：开发完成，待独立审核。完整表示公开契约逐项可追溯，不声称穷尽所有输入。

## 1. 基线与工作区

- 分支：main；实际 HEAD：`21bfee3b5c2d898a46ad22fd81e7e8b553e755f0`，符合预期 21bfee3。
- 开始时 `git status --short` 无变更。未强制重置、提交、推送或改写历史；没有 fetch，不声称核实了远程最新状态。
- 已读取 AGENTS.md、docs/project-plan.md、docs/language.md、zj.py、现有测试及 S1 报告。S2 授权以用户本轮完整任务为准。
- 已删除的 docs/phase-1-prompt.md 保持不存在；未创建阶段提示词文档。原有 S1 程序、清单、规范及证据均保留。

## 2. 完成任务

| S2 要求 | 实现与证据 |
|---|---|
| 契约覆盖矩阵 | 43 行机器矩阵及同步 Markdown；28 个内置操作和 8 种特殊形式逐项列出正常/错误/边界及引用，另列词法、作用域、求值、诊断、CLI、文档主题 |
| ZJ 黑盒补齐 | 原 92 个语言程序保留，新增 94 个阶段语言程序；覆盖宿主兼容、容器引用、嵌套流程、求值顺序、I/O、文件和 JSON 边界 |
| CLI 与文档 | 5 项 CLI（原 4 + BOM）、5 项文档示例；文档快照仍与原文逐块核对，避免静态副本漂移 |
| 驱动加固 | 严格清单/发现校验；每例隔离；失败继续；退出码、完整输出、位置、无 traceback；超时独立失败；文件副作用独立检查；可读摘要及唯一 JSON 报告 |
| 驱动真实自检 | 20 项隔离故障注入，由统一入口执行；检查误预期、配置问题、超时、继续执行、文件检查和报告防覆盖 |
| 文档与真实记录 | 测试使用说明、矩阵与迁移关系、README 项目状态、开发日志、本报告及实际证据 |

所有解释器执行均为独立 CLI 子进程，所执行程序为 .zj。Python 仅负责清单、夹具、调度、核对、报告与驱动自检，没有导入解释器内部函数。未发现需要本阶段修复的解释器缺陷，没有增加语言功能或调整冻结语义。

## 3. 修改文件与实现

| 文件/目录 | 主要内容 |
|---|---|
| tests/run.py | 统一驱动，严格 schema/ID/路径/发现/文档/覆盖校验、隔离执行、继续与汇总、超时、文件副作用、唯一报告及源码 SHA-256 |
| tests/selftest.py | 20 个临时故障场景，调用真实驱动子进程，保留子报告；不修改工作区测试 |
| tests/cases.json | 唯一执行清单，196 项正式检查，具体 stdout/错误原因/位置/夹具/文件预期 |
| tests/phase2/*.zj | 94 个新增语言用例 |
| tests/cli/*.zj | invalid-utf8（原 CLI 检查持久化）和 bom（新增）；非法编码文件故意保留非法字节，用于源码读取错误 |
| tests/documents/*.zj | 原 5 个文档程序的可审阅文件快照，执行前核对文档源码与输出 |
| tests/coverage.json | 机器可验证的 43 行覆盖矩阵 |
| tests/render_coverage.py | 从机器矩阵生成 Markdown；统一入口验证二者一致 |
| docs/test-coverage.md | 每项公开操作、引用行、缺口及 S1→S2 对应关系 |
| tests/README.md | 命令、schema、报告格式/归档、失败行为、自检和限制 |
| README.md | 测试入口说明与项目实际进度，明确 S2 待审、后续工作未完成 |
| docs/development-log.md | 追加真实实施与验证过程 |
| docs/evidence/phase-2-validation.txt | 最终命令、环境、stdout 和退出码原始日志 |
| docs/evidence/phase-2-normal.json | 普通模式完整机器报告（含故障子报告） |
| docs/evidence/phase-2-optimized.json | 优化模式完整机器报告（含故障子报告） |
| docs/phase-2-report.md | 本七部分报告 |

旧清单 tests/phase1-cases.json 未删除也不再次执行；对应关系是 `phase1/<名称>.zj → s1.<名称>`。原 core/io/errors 对应 `original.*`。矩阵引用可复用同一 ID，但驱动只执行清单中唯一的一次。193 个有路径的正式 .zj 文件加 3 项无源程序的 CLI 参数/缺文件检查，共 196 项；自检内部程序不纳入该数字。

## 4. 实际验证

环境：Windows-11-10.0.26200-SP0 / Python 3.14.4，启动入口 `C:\Users\zhoujian\.local\bin\python.exe`。命令在仓库根目录执行；Python 使用本会话可用的批准执行权限。普通模式优化标志为 0，优化模式为 1，标志也传递给解释器和驱动自检子进程。

| 完整命令 | 退出码 | 实际结果 |
|---|---:|---|
| python tests/run.py（改动前基线） | 0 | 原 101 项通过（执行工具记录；未假称归档为最终日志） |
| python --version | 0 | Python 3.14.4 |
| python -c "import platform,sys; print(platform.platform()); print(sys.executable)" | 0 | 环境信息见原始日志 |
| python tests/render_coverage.py | 0 | 生成矩阵，后续统一入口校验其一致性 |
| python tests/run.py | 0 | 语言 186/186，CLI 5/5，文档 5/5；驱动自检 20/20 |
| python -O tests/run.py | 0 | 同样 196 项正式检查及 20 项自检通过 |
| git diff --check | 0 | 无差异空白错误；存在正常 LF/CRLF 提示 |

最终两份报告 ID：

- 普通：`b6c55f5d6e014942b2176c139794a212`，归档 [phase-2-normal.json](evidence/phase-2-normal.json)。
- 优化：`32da3d6e277540b5a01aa270d4f532ef`，归档 [phase-2-optimized.json](evidence/phase-2-optimized.json)。

[原始日志](evidence/phase-2-validation.txt) 记录上述最终命令输出与退出码。普通命令首先写系统临时目录的唯一报告，随后以禁止覆盖的文件复制归档；没有覆盖 S1 证据。最终解释器/驱动 SHA-256 已与归档报告核对一致。

故障自检不是 20 个正常语言成功程序。每次实际制造 8 个预期退出 1 的运行失败场景、12 个预期退出 2 的配置/报告错误场景；自检核对指定失败原因后才通过。超时状态单独记录，绝不接受为预期用户退出 1。所有普通失败场景同时确认第二个程序执行成功；每例临时 cwd 不同且已清理。两份报告的正式失败数、自检失败数均为 0，正式用例未清理目录数均为 0。

20 项自检逐项结果见机器报告 selftests：stdout、exit-code、error-reason、missing-file、duplicate-id、duplicate-path、empty-list、missing-directory、bad-root、bad-field、unknown-field、unlisted-file、timeout、continue、file-content、file-exists、file-absent、path-escape、invalid-timeout、report-overwrite。

开发中一次真实失败为 while-duplicate 的预期列手算错误（15→16），核对源码后修正精确预期；未修改语言行为来迎合测试。其余最终结论均对应上述真实运行。

未执行：其他操作系统/Python 版本、完整资源耗尽与 ACL 故障、极深解析阈值、大整数转换极限组合、交互终端环境、性能重测、应用测试、PPT 检验。

## 5. 未解决问题

- 无已知 S2 阻断失败或语义调整请求。测试不是对所有输入的数学证明；矩阵行号校验只能证明引用存在，审核仍须核查断言是否支持描述。
- 极深解析回退位置及整数转换位数上限依赖宿主，未做全部阈值组合；内存/磁盘耗尽、OS ACL、跨平台和跨版本未验证。具体缺口已在矩阵注明。
- 函数文本包含不稳定地址，只断言非空；错误核对稳定原因/类别子串，不绑定平台专属完整措辞。文本文件比较按文本模式规范化换行，未声称核对平台字节级换行。
- 默认报告存于临时目录，可能被系统清理；本次两份正式报告已单独归档。普通测试不会覆盖历史报告。
- 没有偏离冻结语义；无需解释器修复。应用、性能及 PPT 都仍未完成，不属于 S2 工作。

## 6. 验收自查

| 验收项 | 状态 | 证据 |
|---|---|---|
| 每项公开语法/内置有具体测试 | 通过（开发自查） | coverage.json 的 43 行，test-coverage.md 的 ID/文件/断言行；统一入口校验 36 个操作齐全 |
| 正常/错误/边界合理，不适用有原因 | 通过（开发自查） | 矩阵三类行为及 limits，未为无参数限制的操作制造无意义 arity 错误 |
| 一条命令全部检查并返回正确状态 | 通过 | 两份报告 exit_code=0；故障子驱动实际非零 |
| 普通与优化模式实际通过 | 通过 | 186+5+5 正式项，20 自检；优化标志分别 0/1 |
| 错误预期/清单/超时/文件失败可识别 | 通过 | selftests 全 20 项及其 observed_report |
| 普通失败后继续，汇总准确 | 通过 | continue 及其他运行失败子报告均为 first 失败、later 通过、总体非零 |
| 空清单/重复/孤立/超时不误报成功 | 通过 | empty-list、missing-directory、duplicate-*、unlisted-file、timeout |
| 隔离和清理 | 通过（已测范围） | 每例新 TemporaryDirectory；报告 cleaned=true；自检 fixture_cleaned=true |
| 机器报告、日志、计数一致 | 通过 | 两份报告均正式 196、自检 20、覆盖 43 行；无重复执行旧清单 |
| 未冒称后续阶段完成 | 通过 | README、日志和本报告明确未开展应用/性能/PPT |
| 跨版本/跨平台支持矩阵 | 未验证 | 明确仅本机环境实测，不属于本次通过结论 |

## 7. 待审核事项

已跟踪差异为 README.md、tests/run.py 和 docs/development-log.md；新增文件为上述清单、94 个阶段程序、2 个 CLI 源文件、5 个文档源文件、驱动自检、覆盖矩阵/渲染器、使用说明、报告与 3 份证据。`git diff --stat` 默认不显示这些未跟踪新文件，应与 `git status --short` 一起审阅。

解释器 zj.py、docs/language.md、AGENTS.md、原有测试源/清单、旧证据、benchmarks 均无差异。没有语言语义变更需要批准。请审核负责人重点独立验证清单配置失败、超时后继续、文件副作用、覆盖矩阵引用与 S1 保留关系，再决定通过或整改。

全部改动保持未提交。开发在 S2 停止，等待审核，不自行进入 S3。
