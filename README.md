# ZJScript

ZJ 是采用方括号前缀表达式的解释型教学语言。解释器由 Python 实现，直接遍历语法树，不使用 eval/exec。

需要 Python 3.10 或以上版本，无第三方依赖。

```sh
python zj.py tests/core.zj
python tests/run.py
python benchmarks/run.py
```

S1 语言契约与 S2 黑盒测试体系均已审核通过。`python tests/run.py` 同时运行语言/CLI/文档检查和隔离驱动自检；报告写入唯一的新文件，不覆盖历史证据。使用方式见 [测试说明](tests/README.md)，逐项契约对应见 [覆盖矩阵](docs/test-coverage.md)。S3 的纯 ZJ 命令行任务管理器已审核通过，见 [应用说明](apps/README.md)。统一入口另含应用工作流和应用驱动故障自检。S4当前版本的三类性能实验已审核通过，见 [性能报告](docs/performance.md)。项目尚未全部交付：系统介绍 PPT 和最终验收仍待完成。

语法见 docs/language.md，Agent 指南见 AGENTS.md，当前性能结果见 docs/performance.md；benchmarks/results.json 仅为首版历史数据。
