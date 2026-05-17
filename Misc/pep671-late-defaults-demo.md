# CPython PEP 671 Late-Bound Defaults Demo

本文档记录这个 demo 分支如何在 CPython 3.14.3 上实现 PEP 671 风格的
late-bound defaults 语法：

```python
def f(x=>[], end=>len(seq)):
    ...
```

这是一个演示级实现，目标是把语法、AST、编译器和运行时完整打通，并通过
CPython 全量回归测试验证没有明显破坏现有行为。

## 解决的问题

Python 现有默认参数使用 `=`，默认值在函数定义时求值一次。这个设计稳定、
高效，但会带来两个常见痛点：

1. 可变默认值容易被所有调用共享。
2. 默认值不能自然依赖本次调用里的前序参数。

例如：

```python
def add(item, values=[]):
    values.append(item)
    return values
```

直觉上像是“没传 `values` 时给一个空列表”，实际却是“定义函数时创建一个
列表，之后所有调用共享”。常见 workaround 是用 `None` 当哨兵：

```python
def add(item, values=None):
    if values is None:
        values = []
    values.append(item)
    return values
```

PEP 671 风格的 `=>` 让真实意图可以写在签名里：

```python
def add(item, values=>[]):
    values.append(item)
    return values
```

含义是：只有调用者省略 `values` 时，才在本次函数调用中现场计算 `[]`。

## 真实测试代码场景

CPython 自己的 importlib 单元测试里有一个 helper：

```python
def run_test(self, test, create=None, *, compile_=None, unlink=None):
    if create is None:
        create = {test}
    ...
```

这里 `None` 并不是业务默认值，而是“调用者没传 `create`”的标记。真实默认值
其实依赖前面的 `test` 参数，并且应该每次调用创建一个新的 set。用 late
default 表达会更接近意图：

```python
def run_test(self, test, create=>{test}, *, compile_=None, unlink=None):
    ...
```

这个例子同时覆盖了 late default 的两个核心价值：默认值是可变对象，且依赖
本次调用里的前序参数。

参考位置：

- `Lib/test/test_importlib/source/test_finder.py`
- `pep671_late_defaults_summary.html`

## 实现范围

本分支支持：

- 普通同步 `def`。
- positional、positional-or-keyword、keyword-only 参数上的 `=>`。
- `=` 和 `=>` 混合使用。
- late default 在函数调用时、且仅在参数被省略时求值。
- late default 在函数作用域内求值，因此可以引用前面的参数、闭包和全局变量。
- 显式传参会跳过对应 late default 的求值。
- late default 表达式抛出的异常按正常调用路径传播。

本 demo 明确不支持：

- `lambda` 中的 `=>`。
- `async def` 中的 `=>`。
- generator function 中的 `=>`。
- 完整 PEP 级别的 introspection 语义。

另外，本 demo 使用私有 sentinel 在 `__defaults__` / `__kwdefaults__` 中占位。
因此用户直接查看这两个属性时，可能看到 sentinel。这是本演示接受的限制。

## 实现路径

这次修改按 CPython 的完整前端到运行时链路推进：

1. Tokenizer
   - 新增 `EQUALGREATER` token，让词法层识别 `=>`。
   - 更新 token 相关生成产物和 `Lib/token.py`。

2. Grammar
   - 修改 `Grammar/python.gram`，允许普通 `def` 参数使用 late default。
   - 保持 `lambda`、`async def` 等路径在 demo 范围外。

3. AST
   - 在 `Parser/Python.asdl` 中新增 `LateDefault(expr value)`。
   - 更新 AST 生成产物、unparse 和相关测试。

4. Symbol Table
   - 遍历 late default 表达式，使闭包、全局、局部引用关系被正确分析。
   - demo 中对 generator / async def 进行限制检查。

5. Compiler
   - 定义函数时仍然为 late default 参数写入 sentinel。
   - 为函数入口生成 prologue：检查参数槽位是否仍未绑定，如果是，就在函数作用域
     中计算 late default，并写入对应 fast local。
   - late default 内部读取本地名时使用 checked fast-local 语义，前向引用或自引用
     会抛出 `UnboundLocalError`。

6. Runtime
   - 调用绑定阶段遇到 sentinel 默认值时，不把 sentinel 暴露成普通局部变量，而是
     让对应 fast local 保持未绑定，由函数入口 prologue 负责填充。
   - 新增内部检查路径支持 prologue 判断 fast local 是否未绑定。

## 开发和验证流程

本 demo 先用本地构建快速反馈，再以 `ssh my-server` 上的全量回归作为验收。

本地定向验证曾运行：

```bash
./python.exe -m test -j0 test_late_defaults test_grammar test_ast \
    test_tokenize test_syntax test_inspect test_dis test_embed
```

结果：通过。

远端权威验证环境：

- 主机：`my-server`
- 架构：aarch64
- 构建：`./configure --with-pydebug && make -j8`
- OpenSSL 环境：使用 vanilla OpenSSL 1.1.1w 的 `LD_LIBRARY_PATH`

远端全量回归命令：

```bash
LD_LIBRARY_PATH=/opt/openssl-1.1.1w-vanilla/lib ./python -m test -j8
```

结果：

- 468 tests OK
- 14 skipped
- 11 resource-denied
- 0 failures
- 用时约 5m19s

过程中曾遇到两类问题：

- 实现问题：`test_embed` 暴露了 sentinel 清理和 frozen main 生成产物过期问题，已修复。
- 环境问题：远端系统 OpenSSL 带非标准补丁导致 `test_ssl` 失败。切换到 vanilla
  OpenSSL 1.1.1w 后 `test_ssl` 和全量回归通过。

## 现场演示命令

在本仓库构建产物目录中运行：

```bash
./python.exe -c $'def add(x, items=>[]):\n    items.append(x)\n    return items\n\na=add(1)\nb=add(2)\nprint(a, b, a is b)'
```

期望输出：

```text
[1] [2] False
```

这说明省略 `items` 时，每次调用都会新建一个列表。

用系统 Python 对比：

```bash
python3 -c $'def add(x, items=>[]):\n    items.append(x)\n    return items\n\na=add(1)\nb=add(2)\nprint(a, b, a is b)'
```

旧版本 CPython 预期在解析阶段报 `SyntaxError`。

## 结论

这个分支展示了 late-bound defaults 如何贯穿 CPython 的语法、AST、符号表、
编译器和运行时。它不是完整 PEP 合入实现，但已经足够用于解释 PEP 671 解决的
真实问题、展示语义差异，并通过 CPython 全量回归验证 demo 没有明显破坏现有
行为。
