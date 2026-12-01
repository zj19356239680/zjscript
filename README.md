# ZJScript

ZJ 是采用方括号前缀表达式的解释型教学语言。解释器由 Python 实现，直接遍历语法树，不使用 eval/exec。

需要 Python 3.10 或以上版本，无第三方依赖。

```sh
python zj.py tests/core.zj
python tests/run.py
python benchmarks/run.py
```

当前实现和测试属于第一版，尚未完成全部作业交付物。应用程序、系统介绍 PPT 和完整验收材料仍待完善。

语法见 docs/language.md，Agent 指南见 AGENTS.md，性能结果见 benchmarks/results.json。
