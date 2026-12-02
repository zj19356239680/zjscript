# S2 整改汇报（2026-12-03）

状态：两项整改完成，待再次独立审核；未提交、未推送，未进入 S3。

## 1. 基线与已有工作区修改

main / `21bfee3b5c2d898a46ad22fd81e7e8b553e755f0`。开始时已有 README.md、docs/development-log.md、tests/run.py 的修改，以及 S2 用例/清单/矩阵/自检/报告/证据等未跟踪成果。全部保留，不重置工作区。

审核负责人写入开发日志的 S2 待整改结论原文保留。未创建提示词文件、未恢复已删除文件。原阶段报告和旧证据继续保留当时的20项自检计数，本报告记录整改后的34项，两者代表不同实测版本。

## 2. 两项整改完成情况

### 超大 timeout

`load_suite()` 先判断精确类型为 int/float，再检查 `0 < timeout <= 60`，最后调用 `math.isfinite`。巨型整数在范围判断时即被拒绝，不再发生整数转浮点溢出。bool/string 在类型判断短路，NaN/Infinity 在范围/有限性检查中被拒绝。没有捕获全部 Exception。

原20项自检保留，新增14项：

| 配置 | 结果 |
|---|---|
| 10**400、-10**400（序列化为实际十进制 JSON 整数） | 退出2，配置错误 |
| 0、61、60.1、true、false、字符串 "1" | 退出2，配置错误 |
| NaN、Infinity、-Infinity | 退出2，配置错误；使用 Python JSON 解析器接受的扩展 token |
| -1 | 原 invalid-timeout 用例继续退出2 |
| 2、2.5、60 | 退出0，两个 ZJ 程序正常执行 |

新增11项非法配置均检查明确 timeout stderr、无 traceback、报告 configuration_error、exit_code=2、cases=[]，并使用隔离目录执行标记确认没有执行程序；3项合法配置核对真实执行、输出、退出码和清理。

### 覆盖矩阵

“作用域与闭包”边界明确分开两种证据：

- 独立计数闭包：`s2.fn` 第11、12、13行，a=1、b=11、a=2。
- 参数遮蔽：`s1.semantics` 第24、25行，局部 x=3、外层仍 x=11。

同时将该行正常行为引用收窄到捕获/词法作用域/后续更新与定义的第17、18、21、23、28行，不再列出不相关算术等断言。

人工抽查记录：

| 抽查项 | 实际断言与处理 |
|---|---|
| 求值顺序 | semantics 第31/32行验证调用头和实参顺序数组；删除无关引用；错误引用指向实际失败表达式；明确 computed-keyword 的行为 |
| while | 第2/3行零次且不改变 n，第10/11行嵌套累计6次，第13行循环定义可见；重复定义的引用从初始化第1行改到失败第2行 |
| array | 第7/9行证明连接浅拷贝：嵌套内容共享但外层长度独立；第12行证明重复子数组共享，无需改引用 |
| write | 第1/2行覆盖写及字符数，第3行回读，第4/5行空文件及相对子路径；清单 files 独立核对内容，无需改引用 |
| unjson | 第8行重复键最后值，第9/10行正负无穷，第12行 NaN 自不等及第13/14行序列化；引用正确，无需修改 |

机器矩阵修改后实际运行 `python tests/render_coverage.py`，重新生成 Markdown。抽查依据是程序断言内容，不是仅凭行号存在；本轮没有声称重新逐条人工审核全部43行。

## 3. 修改文件和实现说明

相对整改开始时的工作区，本轮修改：

- tests/run.py：调整一处 timeout 判断顺序，增加原因注释。
- tests/selftest.py：增加14项配置边界及合法配置验证分支，增加无执行标记和 stderr 检查。
- tests/coverage.json：修正作用域/闭包、求值顺序、while 三行的描述/证据。
- docs/test-coverage.md：由渲染器重新生成，三行变化。
- tests/README.md：当前自检数量和新增边界说明。
- docs/development-log.md：只追加本轮真实记录。
- 新增本报告及4份 phase-2-remediation-* 证据。

zj.py、冻结规范、正式 ZJ 程序和 tests/cases.json 未修改。原阶段报告和旧验证日志/JSON 未改写。

## 4. 实际验证

Windows-11-10.0.26200-SP0 / Python 3.14.4。所有下列命令实际执行：

| 命令 | 退出码 | 结果 |
|---|---:|---|
| python --version | 0 | Python 3.14.4 |
| python tests/render_coverage.py | 0 | 重新生成矩阵 Markdown |
| python tests/run.py | 0 | 186语言 + 5 CLI + 5文档，合计196/196；自检34/34 |
| python -O tests/run.py | 0 | 同样196/196、34/34 |
| git diff --check | 0 | 无空白差异错误，仅换行提示 |
| 下列独立自检命令 | 0 | 34/34通过，含新增配置边界 |

独立自检完整命令（Python 仅调用驱动自检，不导入解释器）：

```sh
python -c 'import sys,json; sys.path.insert(0,"tests"); from selftest import run_selftests; r=run_selftests(); json.dump(r,open("docs/evidence/phase-2-remediation-selftests.json","x",encoding="utf-8"),ensure_ascii=False,indent=2); print("Driver selftests:",sum(x["status"]=="passed" for x in r),"/",len(r)); sys.exit(0 if r and all(x["status"]=="passed" for x in r) else 1)'
```

在 PowerShell 中通过 `$script` 字符串传给 `python -c $script`，原始日志记录脚本文本及退出码。故障注入子进程的非零是预期结果：34项中3项合法配置返回0、8项运行故障返回1、23项配置/报告故障返回2；父自检核对符合预期才标记通过，绝不重复计为正式语言成功。

新证据：

- [完整命令与输出](evidence/phase-2-remediation-validation.txt)
- [普通模式报告](evidence/phase-2-remediation-normal.json)，run_id `a5c5985ce56642da988c11b592edb57b`
- [优化模式报告](evidence/phase-2-remediation-optimized.json)，run_id `1782fa13756346fa9d3a69f41466edaf`
- [单独自检结果](evidence/phase-2-remediation-selftests.json)

报告 timeout_json 保留实际传入的完整整数/浮点文本；observed_report、returncode、stderr、execution_marker_exists 可核对拒绝及未执行行为。两次全量运行及独立自检均实际执行新增边界，没有只做静态分析。

## 5. 未解决问题、风险和偏离

没有已知整改阻断失败，没有语义调整或范围偏离。仅本机 Windows/Python 版本实测，其他平台和版本未执行。有限边界场景不等于穷举所有 JSON 输入；语义引用为人工抽查及自动有效性检查，不宣称自动证明全部行为。

旧报告中的20项是历史事实，保持不改；当前说明与本报告的34项对应新证据。没有性能重测、应用或 PPT 工作。

## 6. 整改验收自查

| 标准 | 状态 | 证据 |
|---|---|---|
| 超大整数不再崩溃 | 通过 | huge-positive/negative 两项：退出2，无 traceback，cases为空，执行标记不存在 |
| 合法和非法 timeout 按契约处理 | 通过 | 11个新增非法、3个新增合法，原 -1 用例保留；两种模式及独立自检均通过 |
| 新自检防止问题回归 | 通过 | 真实 JSON 序列化与真实驱动子进程；统一入口必执行 |
| 覆盖描述对应实际断言 | 通过（本轮整改与抽查范围） | 闭包/遮蔽分别引用，三行修正及 array/write/unjson 人工核对 |
| 普通和优化全量通过 | 通过 | 两份机器报告196正式项、34自检，exit_code=0 |
| 数量与文档报告一致 | 通过 | 说明/整改报告34；旧报告20明确为历史版本 |
| 无语言或解释器变化 | 通过 | zj.py、正式用例清单与整改前快照一致；Git 无解释器差异 |

## 7. Git diff 摘要和待审核事项

Git HEAD 仍为21bfee3；Git 展示的是整个未提交 S2 累计差异，不能将其全部算作本轮整改。相对本轮开始时临时快照的逐行差异为：run.py +2/-1、selftest.py +45/-5、coverage.json +45/-533（删除宽泛无关引用）、生成 Markdown +3/-3、测试说明 +5/-1；另追加日志、新报告及新证据。矩阵仍43行，正式清单仍196项，未删除测试。

整改前旧证据、旧阶段报告、解释器、正式清单已逐字节比较一致；开发日志原有内容作为完整前缀保留（包含审核负责人结论）。请审核负责人重点复验超大整数配置、合法小数和独立闭包引用后决定放行或继续整改。

未提交、未推送，完成后停止，等待再次审核；不进入 S3。
