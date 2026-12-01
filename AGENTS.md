# 用 ZJ 编写程序

语言规范以 docs/language.md 和 zj.py 为准。不要生成 Python/C 风格的赋值、花括号、点成员访问或中缀计算。

- 文件使用 UTF-8 和 .zj 扩展名。
- 定义用 let，更新用 set。循环内重复执行的变量定义应放到循环之前。
- 结构使用 `[record "title" "task"]`，访问使用 `[get item "title"]`。
- 函数形式为 `[fn [参数...] 表达式...]`，最后一个表达式返回结果。目前至少需要一个参数。
- 分支包含多步操作时使用 do。
- 持久化可使用 json/unjson 和 read/write；不存在的文件读取会报错。
- 每次更改解释器后执行 `python tests/run.py`。新增特性应新增 ZJ 黑盒脚本以及预期结果。
- 不要宣称未执行的测试通过，不要伪造性能数据或开发历史。

示例：
```text
[let sum [fn [a b] [+ a b]]]
[say [sum 3 4]]
```
