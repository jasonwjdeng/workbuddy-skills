# Python 通用排障参考

> `lean-debug` 的 Python 通用栈补充。检测到 `pyproject.toml` / `requirements.txt` / `setup.py` / `pytest.ini` 或 `.py` 主工程时加载。
> 若依赖含 vectorbt / pypfopt / akshare 等量化包，**叠加阅读** `python-quant.md`。

## 1. 第一嫌疑：解释器、虚拟环境与「导入了哪份代码」

Python bug 有一大半不是逻辑错，而是**跑错了解释器或导错了包副本**。建回路前先用 3 行命令钉死现场：

```bash
<项目解释器> -c "import sys; print(sys.executable); print(sys.version)"
<项目解释器> -c "import <出问题的包名> as m; print(m.__file__)"   # 关键：看加载的是不是工作区这份源码
<项目解释器> -m pytest --version
```

- **解释器优先级**：项目 `AGENTS.md` 指定命令 > `./.venv/bin/python` 或 `./venv/bin/python` > `uv run --no-sync python` > 已验证有 pytest 的解释器。PATH 上的 `python3` 可能是无 pytest 的托管 Python——**不要往托管环境或 conda base `pip install` 装包来「修」导入错误**，先换对解释器或设对 `PYTHONPATH`。
- **editable install 与 `src/` 布局陷阱**：`pip install -e .` 后 `m.__file__` 可能指向 `/tmp` 里另一份拷贝、旧 build 目录或 worktree 目录；`PYTHONPATH` 未含项目根时测试 import 的是已安装旧版包。用 `m.__file__` 一锤定音，不靠猜。
- **依赖版本确认用同一解释器**：查包版本必须 `<项目解释器> -m pip show <包>`，不能跑裸 `pip show`（那是另一个环境的 pip）。

## 2. 构造紧反馈回路（pytest 聚焦）

- **单用例最短回路**：`<venv python> -m pytest path/to/test_foo.py::TestClass::test_case -q -x`；按名筛选 `-k "boundary and not slow"`。若需要 `PYTHONPATH=.`（看 AGENTS.md / README），原样带上。
- **先区分「收集失败 / 导入失败 / 断言失败」**：`ImportError`、`ModuleNotFoundError`、`conftest.py` 报错会在收集阶段就挂（pytest 退出码 2/4），跟业务断言失败（退出码 1）性质完全不同。
- **最小复现 harness**：把依赖收敛成纯输入 → 调纯函数 → 断言输出。外部 HTTP/DB/时间先替换成 `monkeypatch` 或 `unittest.mock.patch`（**打在查找处**：被测模块里引用该名字的命名空间），再逐步缩小到最小失败输入。固定 `random.seed` / `np.random.seed`，时间依赖注入或 mock。
- **卡死与超时回路**：怀疑死锁/死循环/网络永久挂起时，用 `timeout` 或 `pytest-timeout`（若已装）限制时间，并用 `<venv python> -X faulthandler -m pytest ...`（或脚本里 `faulthandler.dump_traceback_later(30, exit=True)`）打印卡死时的完整线程栈——不要干等或只看最后一行日志。
- **临时加断点/打印排障后必清理**：可以用 `breakpoint()`（需交互终端）或临时 `print` 定位，但**修好前必须全部删掉**，最终 diff 不允许残留 `breakpoint()` / `pdb.set_trace()` / 调试 `print`。

## 3. Python 高频 bug 特征与根因方向

| 症状 | 优先排查的根因方向 |
|---|---|
| `TypeError: 'coroutine' object is not subscriptable` 或逻辑静默没执行 | 调用 `async def` 漏了 `await`；Jupyter/IPython 里已有运行中的 event loop 又调 `asyncio.run()`（改用 `await main()` 顶层 await） |
| `RuntimeError: Event loop is closed` / 测试串跑互相影响 | 全局单例 `httpx.AsyncClient` / asyncpg 连接池绑定在已关闭的旧 loop 上；跨测试共享 async fixture 作用域错误 |
| 测试本地过、换个顺序或单跑就挂 | 测试间共享了可变模块级对象 / monkeypatch 没还原（如手动 `module.x = mock` 而没用 `monkeypatch.setattr`）/ 类属性可变默认值被改 |
| `DetachedInstanceError` / `ObjectDeletedError`（SQLAlchemy） | ORM 对象在 `Session` 关闭后才被访问懒加载属性（常见于「先查出来，出了 `with Session` 块再循环处理」）——在 session 内取齐数据或组装 DTO |
| 金额/百分比差一点点、或时而被四舍五入 | `float` 与 `Decimal` 混算；`round()` 的银行家舍入（四舍六入五成双）与业务「四舍五入」预期不符；先格式化字符串再转回数字导致精度丢失 |
| 时区差 8 小时、夏令时跳变 | `datetime.now()`（本地 naive）与 `datetime.utcnow()`（UTC naive，3.12+ 已弃用）混用，或带时区 `aware` 与 `naive` 相减抛 `TypeError`；统一用 `datetime.now(timezone.utc)` |
| pandas 加减后整列变 `NaN`、索引错位 | **pandas 算术按索引自动对齐**：两个来源不同的 `Series` 直接相加会按索引对齐产生 NaN——确认该对齐（先 `reindex`）还是按位置算（`.to_numpy()`）；`df[df.a>0]['b'] = x` 链式赋值没改到原表，改用 `df.loc[df.a>0, 'b'] = x` |
| `dict.get("k")` 返回 `None` 往下传引发一串奇怪报错 | 上游某处键名拼错或类型不同（`1` vs `"1"`），`.get()` 把 KeyError 吞成了 `None`——在边界显式 `d["k"]` 或断言键存在，让错误在源头暴露 |
| 修改函数返回值后别处逻辑跟着变（幽灵 bug） | 共享可变对象别名（函数返回了内部 `list`/`dict` 引用，调用方原地 `append`/`pop`）——用 `id(obj)` 打印确认是否同一对象 |
