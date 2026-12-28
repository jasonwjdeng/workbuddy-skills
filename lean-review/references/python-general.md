# Python 通用评审清单

> `lean-review` 的 Python 通用栈补充。检测到 `pyproject.toml` / `requirements.txt` / `setup.py` / `pytest.ini` 时加载。
> 若含 vectorbt / pypfopt / akshare / baostock 等量化依赖，**叠加阅读** `python-quant.md`（回测/数据特有高危项）。
> 按严重度预分级：⚠️ = 通常 Critical，◆ = 通常 Major，· = Minor。项目 `AGENTS.md` 约定优先（例如项目允许用 `.get()` 做配置默认值时，按项目口径核对，不机械误报）。
> **只评本次 diff 新引入或触碰的行，不拿存量代码凑 Minor 数，只报告真实发现。** 定级需结合触发条件（如「外部输入可达」），不能看到关键字就机械报 ⚠️。

## 安全与数据破坏（⚠️ 候选）

- ⚠️ **不可信输入进入动态执行/反序列化**：外部输入或网络数据传入 `eval` / `exec` / `pickle.loads` / `marshal.loads`。
- ⚠️ **命令/SQL/模板注入**：`subprocess` 使用 `shell=True` 拼接用户可控字符串；f-string / `%` / `+` 拼接 SQL 参数而非参数化绑定（如 `text(f"... WHERE id={uid}")`）；Jinja2 模板渲染直接拼接未转义输入。
- ⚠️ **不安全 YAML/配置加载**：对不可信来源用 `yaml.load(...)`（未指定 `Loader=yaml.SafeLoader`）。
- ⚠️ **可变默认参数导致跨调用脏数据**：`def f(items=[])` / `cfg={}` / 类属性可变默认值 `class C: cache = {}`（非单例意图时）在多次请求间累积状态（金融/计费/缓存场景直接定 ⚠️）。

## 正确性、并发与资源（⚠️/◆）

- ⚠️ **async 协程内同步阻塞 IO**：`async def` 路由/任务（如 FastAPI handler）里直接 `time.sleep()`、`requests.get()`、同步文件大读写或同步 DB 驱动调用——会卡死整个事件循环，并发全挂。应改 `asyncio.sleep` / `httpx.AsyncClient` / 异步驱动或 `run_in_threadpool`（长阻塞）。CPU 密集纯计算塞进 async 同理需注意。
- ⚠️ **`or` 默认值吞掉合法 falsy 值导致金额/数量算错**：业务变量写 `qty = qty or default`、`rate = rate or DEFAULT_RATE`，把合法的 `0` 数量、`0` 利率、`False` 开关、`0.0` 静默覆盖成默认值（应写 `if x is None`）。非金融且 `0` 确实等于未设置时按 `◆` 评。
- ◆ **吞异常掩盖失败**：`except Exception: pass` / `except Exception: return None` / 只 `log` 不抛出也不返回显式错误状态，导致上游把失败当成功；裸 `except:` 误捕 `KeyboardInterrupt`/`SystemExit`。
- ◆ **异步调用漏 `await`**：调用 `async def` 函数后未 `await`（只拿到 coroutine 对象，代码根本没执行或延迟到 GC 才警告）；返回类型注解/测试未捕获 coroutine 未 await 的 RuntimeWarning。
- ◆ **资源未用上下文管理器关闭**：文件句柄、`Session` / 连接 / `httpx.Client` 在异常路径泄漏（应 `with open(...)` / `with Session()...` / `contextlib.closing`）。
- ◆ **时间与时区混乱**：使用已弃用的 `datetime.utcnow()`（无时区 naive 时间）或与 `datetime.now(timezone.utc)` 混用比较/入库；本地时区硬编码。金额 float 累加（应用 Decimal 或明确整数最小单位，除非量化行情中间量允许浮点）。

## 类型、契约与 Clean Code 结构（◆/·）

- ◆ **Pydantic / dataclass 字段契约被改**：diff 改了模型字段名、`alias` 或默认值语义，但 JSON schema / 前端 / DB 读取方未同步调整。
- ◆ **公开函数参数名或返回结构破坏性变更**：函数有外部关键字调用 `f(user_id=...)`，diff 改了参数名而未同步所有调用方；返回键集合或 `None` 约定改变未更新调用方。
- ◆ **返回 `None` 代表空集合，或内部可变对象外泄**：集合查询在无数据时返回 `None` 迫使所有调用方判空（框架明确契约如 Django ORM `.first()` 除外）；直接 `return self._cache` 暴露内部可变 `dict`/`list` 给调用方修改，破坏封装（先确认是否真实造成耦合或 bug）。
- ◆ **装饰器/缓存语义被破坏**：带 `@lru_cache` / 事务或权限装饰器的方法被改成绕过装饰器直调内层实现；纯重构把带装饰器的公开入口拆走导致装饰器不再生效。
- ◆ **CQS 意外混杂 / 副作用隐蔽**：看似查询的函数名（`get_xxx` / `is_xxx`）内部悄悄改全局缓存、写库或推进状态，且调用方未预期。
- · **参数膨胀与标记参数**：本次 diff 给函数新增第 5+ 个参数或新增 `boolean` 开关参数（仅评本次新引入，存量历史参数不追讨）。
- · **类型逃逸与样板**：无理由 `# type: ignore`、`cast(Any, ...)`、`*args, **kwargs` 透传丢失签名；单行 `get_x`/`set_x` 包装或纯 `@staticmethod` 工具类；复读参数类型的废话 docstring。

## 测试与重构纪律（◆/·）

- ⚠️ **测试写真实 dev 库或外网付费接口**：测试代码直连项目 dev 数据库（如违反项目 AGENTS.md 隔离规定写真实 sqlite 业务库）或在单测里真实调用付费/限流外部 API 而无 mock/fixture。
- ◆ **mock 打在「定义处」而非「查找处」**：`from pkg.source import fn` 后测试 `patch("pkg.source.fn")`——mock 实际未生效，测试假绿并真调外部服务（对照被测模块命名空间核对 import 方式：`import pkg.source` 后 `pkg.source.fn()` 调用的才 patch `pkg.source.fn`）。
- ◆ **重构 PR 夹带业务行为变更（Two Hats 违反）**：声明「纯重构」的 diff 里混入 `>` 改 `>=`、短路顺序改变、`x is None` 改成 `if not x`（`0`/`""` 分支行为翻转！）、`list` 改生成器导致重复迭代失效、舍入/精度逻辑变化。要求拆成独立 commit 或给出行为等价证明。
- ◆ **新行为无先红测试证据**：新功能代码只给「跑过就绿」的测试，没有先失败后通过（红绿回环）证据；纯结构重构缺少重构前的表征测试或变异测试等替代证据。
- ◆ **断言 mock 次数替代业务结果**：新测试只断言 `mock.assert_called_once_with(...)` 而不断言返回值、状态变化或异常，业务算错也能过。
- · **裸 `pytest.raises(Exception)` / 无近似容差的浮点 `==` 断言 / 遗留 `breakpoint()` 或调试 `print`**（CLI 明确输出除外）；测试里真实未固定随机种子导致 flaky。
