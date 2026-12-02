"""Render the human-readable matrix from its validated machine source."""
from pathlib import Path
import json

ROOT = Path(__file__).resolve().parents[1]


def render():
    rows = json.loads((ROOT / 'tests/coverage.json').read_text(encoding='utf-8'))
    cases = json.loads((ROOT / 'tests/cases.json').read_text(encoding='utf-8'))['cases']
    byid = {c['id']: c for c in cases}
    header='''# S2 公开语言契约覆盖矩阵

    本表以 docs/language.md 的 S1 契约为准。机器源为 tests/coverage.json；统一入口校验操作齐全、ID、文件、行号和文档示例同步。每个引用为 `用例 ID → 文件:断言/表达式行`；一个程序中的多个断言只统计为一个语言用例。错误位置及 stdout 预期在 tests/cases.json 中独立声明。

    正常/错误/边界列用于说明行为，不要求同一程序只能属于一列。多列复用同一 ID 不重复执行。CLI-only 引用没有 .zj 文件（它测试无参数/缺文件启动）；非法编码源也以 .zj 保存。

    | 特性/操作 | 正常行为与引用 | 错误行为与引用 | 边界与引用 | 缺口/限制 |
    |---|---|---|---|---|
    '''
    def cell(item):
        grouped={}
        for ref in item['refs']:grouped.setdefault(ref['id'],[]).append(ref['line'])
        links=[]
        for ident,lines in grouped.items():
            c=byid[ident]
            if 'path' in c:links.append(f"`{ident}` → [{c['path']}](../tests/{c['path']}) : {','.join(str(n) for n in lines)}")
            else:links.append(f'`{ident}` → CLI 参数，见 cases.json')
        return item['description']+'<br>'+'<br>'.join(links)
    text=header+'\n'.join('| '+' | '.join([r['feature']]+[cell(r[k]) for k in ('normal','error','boundary')]+[r['limits']])+' |' for r in rows)+'\n'
    text+='''
    ## 未覆盖与不适用的统一说明

    - 不穷举整数大小、Unicode 全字符、容器深度及所有宿主报错措辞；明确覆盖代表性合法、非法和边界输入。
    - 内存耗尽、磁盘耗尽、权限 ACL、交互终端编码、所有 Python 版本和操作系统未验证。不把环境相关故障编造为稳定结果。
    - 无数量约束的 array/say/do/and/or 不制造不存在的 arity 错误；错误参数表达式在通用求值传播中覆盖。函数 str 地址只检查文本非空。
    - 循环容器 JSON 错误已测，契约不承诺循环结构比较成功；不测试未承诺的成功行为。
    - 语言没有模块、静态类型或资源沙箱，不把这些未实现功能列为已覆盖。

    ## S1 → S2 对应关系

    - 原 core/io：原文件未改，ID 为 original.core / original.io；原 errors/*.zj 对应 original.<文件名>，保留原具体原因断言并补精确位置。
    - 原 phase1/*.zj：原文件与旧 phase1-cases.json 未改，新 ID 为 s1.<文件名>；80 项一一迁移到 cases.json，旧清单仅作历史对应，不再次执行或统计。
    - 原 4 个 CLI 检查：cli.no-args / cli.extra-args / cli.missing / cli.invalid-utf8。新增 cli.bom。
    - 原 5 个文档检查：doc.language-1..4 / doc.agents-1；现在保存为 documents/*.zj，并校验文档源码/预期一致，不弱化原覆盖。
    - 每次报告分别统计 language / cli / document / selftests；自检内部的故障 ZJ 程序不重复计入正式语言用例。
    '''
    return '\n'.join(line[4:] if line.startswith('    ') else line for line in text.splitlines()).rstrip() + '\n'

if __name__ == '__main__':
    (ROOT / 'docs/test-coverage.md').write_text(render(), encoding='utf-8')
