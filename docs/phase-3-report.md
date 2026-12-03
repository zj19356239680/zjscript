# S3 开发汇报：纯 ZJ 命令行任务管理器

日期：2026-12-03。状态：开发完成，待独立审核；没有提交、推送或进入 S4。

## 1. 基线与工作区

- 实际分支 main，基线 `3fe2d5bab1042bffefc62bf68be371343e491687`，符合预期3fe2d5b。
- 开始时工作区干净；读取 AGENTS.md、docs/project-plan.md、docs/language.md、tests/README.md 并核对解释器能力。没有强制重置或改写历史，也没有创建或恢复提示词文件。
- 原有 S1/S2 规范、用例、覆盖矩阵、驱动自检、审核记录和旧证据保留。只追加 S3 记录和新证据。

## 2. 完成任务

| S3/作业应用要求 | 实现及主要应用场景 |
|---|---|
| 核心业务由不少于200行 ZJ 实现 | task_manager.zj，291有效行；Python仅解释器、夹具/测试调度核对/报告和计数 |
| 新增、列表、详情、修改、删除 | 标题/说明/优先级/状态，稳定ID，DELETE确认；demo-crud-restart |
| 搜索、筛选、统计 | 标题或说明区分大小写子串，状态与优先级交集，总数/分布；search-filter-statistics、empty-and-no-match |
| 普通输入错误、取消和返回 | 菜单/编号/字段重试，不存在ID返回菜单，取消不产生部分修改；invalid-input-retry、cancel-and-return、length-boundaries |
| 稳定唯一ID | next_id持久化、删除不重排不复用；demo-crud-restart、delete-id-not-reused-after-reload、id-exhausted |
| JSON保存及新进程恢复 | 每次SAVE确认、启动L加载；完整字段独立核对，中文/转义往返；special-characters-roundtrip |
| 文件错误及原数据保护 | 加载只读，失败退出1；missing-file、corrupt-json、invalid-utf8、missing-field、invalid-data-* |
| 未保存退出、EOF、帮助 | DISCARD确认或返回菜单；EOF诊断退出1且不自动保存；unsaved-exit-return-discard、eof-*、演示h |
| 演示/说明/计数/记录 | apps/README.md、examples、计数工具、阶段报告及全新验证证据 |

## 3. 修改文件与主要实现

### 数据模型和业务

根 JSON 对象为 format="zj-tasks-v1"、next_id、tasks；每项任务恰有 id/title/description/priority/status 五字段。任务数组只是存储顺序，查找和操作按 ID；删除重建数组但不修改其他 ID，计数器不回退。ID范围1至999999999；next_id可到1000000000，此时拒绝新增。新建会话属于新数据集，ID从1开始，覆盖旧文件仍需明确确认。

输入验证、数据校验、搜索扫描、统计计数、CRUD和菜单均在 ZJ。函数拆分包含有界十进制检查、文本/选项/ID提示、任务查找、独立业务函数等；循环重复变量提前定义。修改一次提交一个字段；新增全部输入有效才分配ID和插入。

冻结语言没有异常捕获、type或文件存在性。应用对 JSON 值使用重新序列化首字符分类，再检查字段与数值范围；这只是应用私有函数，不新增语言原语。缺字段保留有键名和源码位置的 get/KeyError 诊断；其他结构错误先输出数据说明再断言失败退出1。所有校验通过前不替换会话状态。

### 持久化和失败行为

数据文件固定为启动目录的 tasks.json。N新建不读不写；L只读加载。每次保存都提示可能覆盖旧文件（包括空集合），只有SAVE才调用 write。删除只有DELETE才生效，未保存退出只有DISCARD才离开，其他输入取消/返回。

缺文件、UTF-8错误、JSON/结构错误、EOF都诊断退出1，**不是应用内恢复**。加载失败不写文件；EOF不自动保存。保存用普通覆盖写，写失败退出1，**不承诺原文件完整性、原子保存、断电恢复或并发写保护**。

### 文件清单

- apps/task_manager.zj：核心ZJ应用。
- apps/README.md：启动、菜单、输入、格式、限制、演示步骤。
- apps/examples/demo.json、demo-input.txt、reload-input.txt：真实演示数据及两次进程输入。
- tests/application.py、tests/application-cases.json：34个独立工作流、37进程步骤；两个应用驱动故障自检。
- tests/run.py：19行范围的集成差异（+17/-2），默认清单运行应用测试并分别汇总；原S2校验不变。
- tools/count_zj.py：可复现源码计数，不统计括号填充行。
- README.md、tests/README.md：项目进度与统一测试说明。
- docs/development-log.md、docs/phase-3-report.md：真实记录和本报告。
- docs/evidence/phase-3-*：6份新验证日志/报告/计数证据，不覆盖旧阶段文件。

### 规模

| 项目 | 实测行数 |
|---|---:|
| 物理行 | 308 |
| 空白行 | 8 |
| 纯注释行 | 9 |
| 纯括号行 | 0 |
| 有效代码行 | 291 |

有效行排除空白、纯注释及纯括号行；工具识别字符串外的行尾注释。应用有实际验证、业务和交互职责，无填充常量或纯括号拆行；测试、样例、文档和Python工具不计入。

## 4. 实际验证

环境 Windows-11-10.0.26200-SP0 / Python 3.14.4；基线固定如上。所有命令均从仓库根目录执行，应用数据操作在独立临时目录（同场景多进程共享目录），未使用真实用户任务文件。

| 完整命令 | 退出码 | 实际结果 |
|---|---:|---|
| python --version | 0 | Python 3.14.4 |
| python tests/application.py --demo --report docs/evidence/phase-3-demo.json | 0 | 完整演示1/1工作流，两次真实CLI进程 |
| python tests/application.py --report docs/evidence/phase-3-applications.json | 0 | 34/34场景，37进程步骤；0失败，全部临时目录已清理 |
| python tools/count_zj.py | 0 | 308物理/291有效行；计数结果归档 |
| python tests/run.py | 0 | 186语言、5 CLI、5文档、34原自检、34应用、2应用自检全部通过 |
| python -O tests/run.py | 0 | 同上全部通过；优化标志传递给子进程 |
| git diff --check | 0 | 无空白差异错误，仅LF/CRLF提示 |

原始日志：[phase-3-validation.txt](evidence/phase-3-validation.txt)。计数：[phase-3-line-count.json](evidence/phase-3-line-count.json)。普通与优化报告分别为 [phase-3-normal.json](evidence/phase-3-normal.json)、[phase-3-optimized.json](evidence/phase-3-optimized.json)，运行ID分别 `3db1408c701844f48077f620876fc080` 和 `b4bcfddfd68147f38a8d92c3f3c3a8c1`。

跨进程证据见 [phase-3-demo.json](evidence/phase-3-demo.json)：第一进程完成新增、查看、内容/优先级/状态修改、搜索/筛选/统计、取消删除、确认删除、再新增、保存退出；第二进程重新启动并L加载。独立JSON预期为任务ID 1和3、next_id=4，任务1标题“学习 ZJ v2”、中优先级、完成状态。保存后与第二进程加载后的文件SHA-256均为 `2e1f9e4419264b1ac2beca509647b50d9662b7a2c9dbc32127358b2d94a77234`。

错误与保护证据见 [phase-3-applications.json](evidence/phase-3-applications.json)：缺文件保持不存在；损坏JSON/非法编码/错误类型/重复ID/缺字段/不合法枚举等均退出1且原始字节不变；新建/取消保存不覆盖旧文件，显式SAVE才允许空集合覆盖。脏会话EOF和删除确认EOF不改原文件；普通错误输入可重试并保存正确结果。保存失败的实际夹具为 tasks.json 是目录（不依赖ACL），报告退出1且目录未变化。

测试端不只核对“成功”：每步核对退出码、顺序关键输出、stderr与错误位置、完整JSON所有字段及精确类型、必要原文件字节/前后哈希。报告保留完整stdin/stdout/stderr及保存内容十六进制。

应用驱动新增两种故障注入在两次统一入口中实际执行：修改内存预期输出/保存JSON，各子驱动退出1、首场景被检出失败、后续33场景继续通过，临时目录清理。父自检2/2通过；这些故障运行不重复算作34个正式应用场景，也不称为正常应用成功。

## 5. 未解决问题、风险与偏离

- 没有已知S3阻断失败；没有语言扩展请求或未经批准的语义变更。
- 文件/结构错误与EOF不能应用内恢复，必须重新启动；未保存内存内容会丢失，文档与帮助均事先说明。
- 普通覆盖写可能部分失败，未实现原子保存/备份/断电恢复/多会话锁；不要同时编辑同一文件，保存前自行备份重要数据。
- 任务文本交互录入为单行；加载文件可含多行说明。标题的空白判定明确为ASCII空格/制表/回车/换行；搜索区分大小写。/cancel为保留输入。
- 仅Windows 11 / Python 3.14.4实测；其他版本/平台、磁盘耗尽/断电/全部ACL/并发写未验证。未进行性能测量或制作PPT，不声称完整作业已交付。

## 6. 验收自查

| 标准 | 状态 | 证据 |
|---|---|---|
| 核心业务纯ZJ | 通过（开发自查） | task_manager.zj；Python仅测试/计数，无解释器扩展 |
| ≥200有效行且实际功能 | 通过 | count_zj：291有效，0纯括号；对应完整功能函数 |
| CRUD、搜索筛选、统计、帮助退出 | 通过 | 完整演示、search-filter-statistics等场景 |
| ID稳定唯一/普通错误可重试 | 通过 | 删除后新增及跨进程ID，非法输入重试、取消场景 |
| 新进程恢复 | 通过 | demo-crud-restart、special-characters-roundtrip、delete-id-not-reused-after-reload |
| 文件/数据错误明确且不静默覆盖 | 通过（已测范围） | 错误加载/原始字节对比、新会话取消保存/显式空覆盖 |
| 自动测试发现失败且不污染数据 | 通过 | 两个真实故障注入；34场景临时目录全部清理 |
| S2全量回归 | 通过 | 两种模式186/5/5/34均通过 |
| 使用说明/计数/证据一致 | 通过 | apps/README、计数JSON、日志与两份统一报告 |
| 未实施语言扩展 | 通过 | zj.py、docs/language.md和S2规范/清单/矩阵无差异 |
| 跨平台与原子保存/断电恢复 | 未验证/未实现 | 明确不作为本阶段通过结论 |

## 7. 待审核事项

全部成果保持未提交。已跟踪差异为 README.md、tests/run.py、tests/README.md、docs/development-log.md；新增应用、样例、工作流测试、计数工具、报告及6份证据。Git diff --stat 不计未跟踪文件，审核需同时查看 git status --short。

独立运行方式：`python tests/application.py --demo`（安全临时完整演示）、`python tests/application.py`（全部应用场景）、`python tests/run.py`（项目全部测试）、`python tools/count_zj.py`（规模核对）。人工交互在专用数据目录执行绝对路径的 zj.py 与 apps/task_manager.zj；步骤见 apps/README.md。

请审核负责人重点检查291行的实际业务职责、JSON私有校验的边界、文件错误退出约定、跨进程及取消/原文件保护证据，以及统一入口是否保留S2保障。没有需批准的语言扩展。完成后停止S3，等待审核，不进入S4。
