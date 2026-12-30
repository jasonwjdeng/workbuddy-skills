# Python 通用 TDD 与 Clean Code 参考

> `lean-tdd` 的 Python 通用栈补充。检测到 `pyproject.toml` / `requirements.txt` / `setup.py` / `pytest.ini` 时加载。
> 若依赖里另有 vectorbt / pypfopt / akshare / baostock 等量化包，**再叠加阅读** `python-quant.md`（量化数据与回测特化约定）。
> 项目 `AGENTS.md` / `CLAUDE.md` 约定优先级高于本文件。纯重构多步手法引用 `~/.workbuddy/skills/_shared/code-craft/refactor-micro-steps.md`（步骤骨架）与 `~/.workbuddy/skills/_shared/code-craft/python-notes.md`（Python 红线）。

## 1. 解释器与测试命令（最高频踩坑点，先确认再跑）

本机 `PATH` 上的 `python3` 可能是**没有安装 pytest 的托管 Python**（例如 WorkBuddy 托管环境）。直接跑 `pytest` 或 `python3 -m pytest` 常见两种结局：报 `No module named pytest`，或诱使你往错误环境里 `pip install`。

按以下顺序选解释器，找到能用 `python -m pytest --version` 通的那个为止：

1. **项目 `AGENTS.md` 指定命令**（例如某项目规定 `PYTHONPATH=. ./venv/bin/python -m pytest`——必须照做，包括它的 `PYTHONPATH`、DB 隔离与禁写 dev 库约定）。
2. **项目自带虚拟环境**：`./.venv/bin/python -m pytest ...` 或 `./venv/bin/python -m pytest ...`（两个目录名都常见）。
3. **`uv` 管理的项目**：`uv run --no-sync python -m pytest ...`（加 `--no-sync` 避免测试时意外重装/升级项目依赖）。
4. **兜底**：用 `<候选解释器> -m pytest --version` 先探测，找不到再报告用户缺测试环境——**绝不擅自往 WorkBuddy 托管 Python 或 conda base 里 `pip install`**。

其它执行细节：
- **覆盖率**：默认用 `python -m coverage run --source=<包名> -m pytest ...` 再 `python -m coverage json -o <临时路径>`。**不假设有 `pytest-cov`**（`pytest --cov` 仅当确认安装了 `pytest-cov` 才可用）。
- **精准跑目标测试**：`pytest path/to/test_x.py -q -x`（单文件）或 `pytest path/to/test_x.py::test_name -q`（单用例）；`-x` 在 RED 阶段快速见红，全量回归时去掉 `-x`。
- 需要特定工作目录或环境变量（如 `PYTHONPATH=.`）时严格按项目约定带齐。

## 2. RED 写法与 mock 防假绿（Python 特有坑）

- **`patch` 打在「查找处」，不打在「定义处」**：`service.py` 里 `from sources import fetch_price` 后，要 mock 必须 `patch("app.service.fetch_price")`（或 `monkeypatch.setattr("app.service.fetch_price", fake)`），而不是 `patch("app.sources.fetch_price")`——后者改的是原模块，被测代码手里的引用根本没换，测试会**假装通过并真调外部接口**。优先用 `monkeypatch` fixture（测试结束自动还原，不怕泄漏到别的测试）。
- **只 mock 边界**：外部 HTTP/RPC、行情/第三方 SDK、文件/时钟、外部 DB 连接在边界处 mock；内部纯函数和业务对象不 mock，断言**真实返回结果**而不是只断言 `mock.assert_called_once()`（只断言「调过一次」证明不了业务算对没有）。
- **异常断言**：`with pytest.raises(ValueError, match="limit"):` 同时断言异常类型与关键消息，禁止裸 `pytest.raises(Exception)`（什么异常都过，测试形同虚设）。
- **浮点与数值**：用 `pytest.approx(expected, rel=1e-6, abs=1e-9)` 或 `np.testing.assert_allclose`；金额 Decimal 断言值与必要精度。pandas 用 `pd.testing.assert_frame_equal` / `assert_series_equal`。
- **参数化**：输入组合变化用 `@pytest.mark.parametrize` 展开，一个参数用例仍只验证一个行为概念；不要为了凑覆盖率写无意义参数矩阵。
- **测试隔离**：fixture 默认 `function` 作用域，共享可变 fixture（列表、DataFrame、dict）每次测试要拿新副本或临时文件（`tmp_path`）；数据库测试用临时库/`tmp_path` sqlite，**绝不写 dev 库**（遵守项目 AGENTS.md 的库隔离铁律）。

## 3. 纯结构重构：表征测试循环（豁免先红铁律）

仅当**完全不改变业务行为**时适用（已在 `SKILL.md` 铁律里获豁免）：
1. 先写断言**当前真实输出**的表征测试并跑绿，覆盖正常路径 + 边界（空集合、`0`、负数、`None` 可选分支、上下限）与异常分支。
   - 断言可观察输出：返回值、`dataclass` 字段、`.model_dump()`、HTTP 响应 JSON、SQLite 查询行、`pd.testing.assert_frame_equal`。
   - **Golden Master（大型复杂输出）**：对规范化后的稳定快照做比对——JSON 用 `json.dumps(obj, sort_keys=True, ensure_ascii=False)` 固定键序、剔除时间戳/随机 id 等易变字段、列表按稳定键排序——写入 `tests/fixtures/*.json` 比对。**不擅自引入 `syrupy` 等未安装依赖**。
   - 表征测试**断言行为输出，不断言私有函数名或私有调用顺序**，否则重构内部结构时测试假红锁死重构。
2. 需要验证测试网是否真抓得住错时，用 `mutator` 技能的 `manual_mutate.py --test-cmd`（隔离 `/tmp` 副本）抽测 3–5 个关键边界变异，**不要在原项目目录手动改错代码再改回来**。
3. 基线绿后一次只做一个微手法（改名 / 提炼函数 / 内联 / 拆分变量 / 卫语句展平），**每步跑目标测试保持绿**；一旦想改业务规则（如 `>` 改 `>=`）立即停手换「加功能帽」并告知用户。

## 4. Clean Code 的 Python 翻译（GREEN 阶段遵循）

- **命名与组织**：遵循项目 `snake_case` / `PascalCase` 惯例；去噪音命名（`data`/`info`/`tmp1`/`obj` 不作正式名），名字说清单位与含义（`timeout_seconds` 优于 `t`）。
  - **模块即命名空间**：不写只装 `@staticmethod` 的 `StringUtils` 工具类，直接用模块级函数。
  - **普通属性优先**：不写 `get_name()`/`set_name()` 样板，直接 `obj.name`；只有计算派生且无昂贵 IO 时才用 `@property`（**带 DB/RPC 或重计算的 `@property` 是坑**，调用方以为取值很便宜）。
- **类型与接口（DIP 的 Python 版）**：
  - 靠**鸭子类型 + `typing.Protocol`** 表达调用方需要的契约（`Protocol` 由调用方/领域侧定义），**单一实现不建 ABC/抽象基类**（Python 没有 Java「接口+实现分离」的强制必要）。
  - 不用 `Any` 或裸 `dict` 糊住返回结构：固定字段返回 `dataclass` / `TypedDict` / Pydantic 模型（与项目现状一致）。
  - 不滥用 `*args, **kwargs` 做透传包装——能用显式参数写清签名就用显式，包装器签名模糊会让 IDE 提示与 `inspect` 失效。
- **参数与返回值**：
  - **禁新增 `boolean` 行为开关参数**（`def render(data, as_html=False)` 拆成 `render_text` / `render_html` 或策略对象；公开 API 需保持兼容时先加新函数，旧函数委托并提示用户）。
  - 参数总是一起出现（数据泥团）且超过 4 个 → 收进 `@dataclass` / `TypedDict`；参数本来就来自同一对象时直接传对象（保持对象完整），跨层注意不传出带懒加载的 ORM 实体。
  - 空结果返回 `[]` / `()` / `{}` 而不是 `None`；函数入口校验放在边界，受信内部路径不层层重复判 `None`（也不写无意义的 `assert x is not None` 刷屏——Python 里 `-O` 会去掉 assert）。
- **异常与 CQS**：
  - Python 允许 EAFP（先 `try` 后捕异常），但**只捕具体异常**（`except (KeyError, ValueError):`、`except httpx.HTTPError:`），**严禁裸 `except:` 或 `except Exception: return None` 吞错**（`KeyboardInterrupt`/`SystemExit` 也别误捕）。
  - 命令与查询分离（CQS）：改状态的方法返回 `None` 或新状态对象，查询方法不改实例可变状态（`dict.pop` / 带自然副作用的迭代协议除外，不教条硬拆）。
- **Python 专属三大高危写法红线**：
  1. **`or` 默认值陷阱**：`qty = qty or 100` 会把合法的 `0`、`False`、`""` 静默替换成默认值（0 股变 100 股）。缺失判断写 `if qty is None: qty = 100` 或 `qty if qty is not None else 100`。
  2. **可变默认参数**：禁 `def f(items=[])` / `def f(cfg={})`（跨调用共享同一对象累积脏数据）→ 用 `items: list[str] | None = None` 函数体内 `if items is None: items = []`。
  3. **推导式与生成器克制**：单层列表推导（`[f(x) for x in xs if ok(x)]`）替代简单 map/filter 循环很好；**嵌套超 1 层或含多个复杂分支就退回普通 `for` 循环**。纯重构把 `[...]` 改成生成器 `(...)` 会改变求值时机与次数（惰性求值），必须确认单次消费且无副作用才可做。

执行 REFACTOR 多微步时，按需阅读 `~/.workbuddy/skills/_shared/code-craft/python-notes.md` 核对装饰器缓存、ORM session 边界、kwargs 参数名与集合封装的 Python 停止条件。
