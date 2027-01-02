---
name: deslop
description: 清理当前分支 diff 里 AI 生成的 Java / Python 代码 slop 并统一风格（旁白注释、防御性死代码、类型逃逸、深嵌套、过度包装、与周边不一致）。触发词：deslop、清 slop、提交前清理、清理 diff 里的 AI 味、代码发胀、去掉 AI 味、review 前自查。
disable-model-invocation: false
user-invocable: true
---

# 清理 AI 代码 slop（Java / Python）

检查当前分支相对**上游分支**的 diff，**只清理本分支新引入的 slop**，不动未改动的存量代码。按 diff 文件后缀分流：`.java` 走下面「Java 靶子 1–6」，`.py` 走「Python 靶子 1–6」（护栏两端通用）。基线只取上游分支，**不默认退回 `main` / `master`**；未设置上游时直接停下问用户，不自行猜基线：

```bash
git rev-parse --abbrev-ref --symbolic-full-name @{upstream}   # 确认上游分支
git diff $(git merge-base HEAD @{upstream}) --stat
```

## Java 靶子（按类排查，只改 diff 里的 `.java` 行）

1. **多余 / 旁白 / 尸体注释**：复述下一行代码的注释（`// 现在查询用户`）；被删代码留下的注释；对自明 record / getter 写 Javadoc；`@param id 用户 id` 式复读；被注释掉的旧实现。
2. **受信路径上的防御性代码**：吞异常或只 log 不处理的 `catch (Exception e)` / `catch (Throwable)`；`catch` 后 `return null` / 空集合掩盖失败；边界（Controller / 反序列化）已校验过的输入在内部方法里再判一遍；对不可能为 null 的注入依赖做 null 兜底（与 `@NullMarked` 相悖）；`try { ... } catch (Exception e) { throw new RuntimeException(e); }` 无信息重包。
3. **绕过类型系统的弱类型 / 强转**：无理由的 `(List<Foo>)`、`@SuppressWarnings("unchecked")`；raw type（`List`、`Map`）；`Map<String, Object>` / `Object` 参数代替具体 DTO；`instanceof` 链 + 硬转替代密封类型 / 多态；用 `(Object)` 逃逸类型检查。
4. **深嵌套**：if-else 金字塔 → guard clause / early return；多层 null 判断 → `Optional` 或空集合默认值（不要为展平发明新抽象）；嵌套循环 / 分支里能提前 `continue` 的展平。
5. **与周边不一致**：logger 用法（`logger` vs `log`、占位符 `{}` vs 字符串拼接、`System.out.println` / `e.printStackTrace()`）、命名、注入方式（构造器 vs 字段）、异常类型、集合返回（`.toList()` vs `Collectors.toList()`）、Lombok 已生成的 getter/setter 仍手写、一次性接口 / 工具类 / 单实现工厂等过度抽象。
6. **Clean Code 局部表达债**（仅限 diff 内新代码，且服从周边既有命名习惯）：
   - 噪音或误导命名：`temp1`/`data`/`info`/`obj` 当正式变量名；不是 `List` 却叫 `xxxList`；同一方法/类里同一概念混用 `get`/`fetch`/`retrieve`（选定一个语义统一）；单字母变量超出极短循环范围。不强制改存量 `I` 前缀或 `Manager` 类名。
   - **私有方法 boolean 标记参数**：`private foo(x, boolean flag)` 内部靠 `if (flag)` 走两套意图 → 拆成两个名字说清行为的私有方法（`public` 方法不动，列入摘要建议）。
   - **直接外露内部可变集合**：`return this.items;` 把内部 `List`/`Map` 直接交给外部增删 → 先 Grep 确认本分支所有调用方没有对接收返回值做 `.add()/.remove()/.sort()`，再改为只读副本/视图；`public` API 若已有外部调用方依赖可变返回值，不改并在摘要提示。

## Python 靶子（按类排查，只改 diff 里的 `.py` 行；解释器优先用项目 `./.venv/bin/python` 或 `./venv/bin/python`，遵守项目 `AGENTS.md`）

1. **Python 旁白注释 / 废话 docstring / 调试尸体**：复述下一行的注释（`# 遍历列表` / `# 现在调用接口`）；内部小函数的 docstring 只复读参数名和类型（`Args: x: The x. Returns: The result.` 且无 Why 信息）；`# TODO: 实现` 但函数已实现完的陈旧标记；被注释掉的旧实现；遗留调试 `print(...)`、`breakpoint()`、`pdb.set_trace()`（CLI 明确输出或项目约定的 logging 不删）。
2. **吞错与 `None` 蔓延（Python 头号 slop）**：
   - `except Exception:`（或裸 `except:`）后 `pass` / `return None` / 只 log 不抛；对外部库新包装一层 `try ... except Exception as e: raise RuntimeError(str(e))` 丢失原堆栈/异常类型（无上下文补充时不重包）。
   - 内部受信类型标注明确的非 Optional 对象上滥用 `getattr(obj, "foo", None)`、`hasattr(...)` 链（把拼写错误/AttributeError 静默变成 `None` 往下传）→ 改直接属性访问（**前提**：确认该属性确实保证存在，如协议/模型字段）。
   - 对业务保证必有的 dict 键用 `.get("key")` 导致返回 `None` 到下游才炸 → 改 `d["key"]`（**前提**：确认上游契约必有该键；配置可选项 `.get("k", default)` 不动）。
   - 兼容导入壳 `try: import x except ImportError: ...`（`x` 已是项目 `pyproject.toml`/`requirements.txt` 声明的硬依赖时）。
3. **绕过类型系统**：无注释说明理由的 `# type: ignore`、`typing.cast(Any, ...)` / `cast(...)`、参数/返回值标 `Any` 或裸 `dict`/`list` 代替项目已有的 dataclass / `TypedDict` / Pydantic 模型；为压 mypy/pyright 报错用 `**kwargs: Any` 逃逸。
4. **Java 移植来的样板与过度抽象**：`get_x()`/`set_x()` 手写访问器包装直接属性（改属性访问前 Grep 确认调用方没有把它当可调用对象传参）；只装 `@staticmethod` 的命名空间工具类（若本次 diff 新引入且调用点仅限本分支可顺手收拢为模块函数，跨文件调用多则不硬拆）；单行转发包装函数 `_do_foo(self, x): return self.foo(x)`；不用必要的单实现 ABC / 抽象工厂壳。
5. **噪音命名、开关参数与可变暴露**：`tmp1`/`data`/`info`/`res` 无单位无含义命名；**私有函数 `_foo(x, flag=True)` 用 boolean 开关走两套逻辑** → 拆成两个名字说清行为的私有函数（公开函数参数不动，进摘要建议）；直接 `return self._items` 外露内部可变 list/dict → 先 Grep 确认调用方不修改返回值再改 `tuple(...)` 或副本。
6. **Python 专属真实 bug（命中时在摘要里明确标为「行为 bug 修复」）**：
   - 可变默认参数 `def f(items=[])` / `cfg={}` → 改为 `items: list | None = None` 体内初始化；
   - 本意判缺失却写 `if x is None` 的反义简化 `x = x or default` 且上下文存在合法 `0`/`False`/`""` 风险（**反向修复 `x or default` 为 `is None` 判断也属于改行为，拿不准保留并在摘要提示，不默改**）。

## 护栏（Java / Python 通用）

- **行为不变**（除修明确 bug：空指针/NPE、资源泄漏、可变默认参数共享脏状态、吞异常导致静默失败）；拿不准是否改行为就保留并在摘要里点出。
- 偏好**小而聚焦**的修改：不顺手重写、不改公共 API / 方法签名（Python 含公开函数参数名与 Pydantic/dataclass 字段名）、不做全文件格式化（**禁止对全文件跑 `black` / `ruff format` / `google-java-format` 制造无关 diff**；项目要求 lint 时只对改动文件做只读检查，修 lint 报错也不得顺手格式化未改动行）。
- **逆操作与内联回退**：清理深嵌套时提炼出的辅助函数若只是一两行无意义转发包装（跳转比逻辑还重），优先内联合回去，不为凑「函数短」增加跳转层。
- **好注释白名单（不删反保）**：解释业务规则「为什么（Why）」、并发/事务边界约束、非显然正则或算法原理、金融/精度口径约定的注释属于高价值信息，**保留**；公共 API 的契约性 Javadoc / 说明参数约束与异常语义的 docstring（非复读类型）也保留。
- 不新增依赖、不改 `pom.xml` / `build.gradle` / `pyproject.toml` / `requirements*.txt` / `uv.lock` / `poetry.lock`。
- **验证**：
  - Java：至少跑一次编译（`mvn -q -DskipTests compile` 或项目对应命令）。
  - Python：先用零依赖语法检查兜底（用项目解释器跑 `<python> -m py_compile <改动文件>`，注意 `py_compile` 会在 `__pycache__` 写 `.pyc`——优先跑 `<python> -c "import ast,sys; [ast.parse(open(p, encoding='utf-8').read(), p) for p in sys.argv[1:]]" <改动文件...>` 零文件落盘）；若项目有对应测试且跑了不改外部库数据，用项目 venv 跑相关 pytest。
  - 若修了行为 bug 或做了任何结构移动（拆私有方法/函数、改返回集合），**必须跑相关单测**（测试跑不起来就如实说明，不许声称「验证通过」）。
- 最终摘要 **1–3 句**：改了哪些文件、清掉了哪几类 slop（如有 Python 可变默认值等 bug 修复单独点出）、编译 / 测试是否通过（如有未动的公开方法建议项，一句话附注）。
