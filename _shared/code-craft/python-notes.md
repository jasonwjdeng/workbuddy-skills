# Python 微步重构与行为等价红线（配套 `refactor-micro-steps.md`）

> 适用对象：在 Python 项目（含量化、FastAPI/Flask Web、CLI、纯库代码）中执行 `lean-tdd` 表征测试循环、`crapper` 降 CC、纯结构重构时。
> 本文件与 `refactor-micro-steps.md` 配套阅读：14 张微步卡的「前置条件 → 最小步骤 → 逆操作回退」骨架不变，本文替换其中的 **Java/Spring 专属红线**为 Python 等价红线。
> 冲突优先级宪法不变：**外部行为与公开契约不变 > 项目 AGENTS.md/CLAUDE.md > 测试安全网 > Two Hats/最小 diff > YAGNI > 手法小步 > 表达洁癖**。

## 1. Python 特有行为等价红线（每一步改动前核对）

- **调用契约藏在参数名里（kwargs 兼容）**：Python 调用方常用关键字参数 `create_order(user_id=1, qty=2)`。改函数**参数名**（对应 Fowler「改函数声明」）与改方法名一样属于公开签名变更——先 Grep 找全 `param_name=` 调用点；公开函数参数名默认不改，除非用户确认或已完成所有调用点同步迁移。
- **Pydantic / dataclass / TypedDict 字段即契约**：模型字段名、`alias`、Pydantic `Field(...)` 约束、`model_config`（如 `populate_by_name`）决定了 JSON/HTTP/DB 序列化键名。纯重构**禁止改字段名或随意删 alias**，其地位等同于 Java 的 `@JsonProperty` / public DTO 字段。
- **装饰器与框架边界（对标 Spring AOP 自调用陷阱）**：
  - 被装饰器包裹的函数（如 FastAPI 路由装饰器 `@app.get`、`@functools.lru_cache`、自定义权限/重试/事务装饰器、`@contextmanager`），装饰器逻辑由**外部调用 `wrapper(...)` 时**触发；在原函数体内改为直接调用内层未包装逻辑、或把原函数拆成另一个函数再内部直调，会**跳过或改变装饰器触发时机与缓存 key**。
  - `@lru_cache` / `@cache` 注意两点：改函数签名/参数结构会改变缓存 key 元组；把方法挪进另一个类/实例会改变 `self` 哈希与生命周期（甚至造成实例无法回收的内存泄漏）。
  - 不为「提炼纯函数」把带装饰器的公开入口改成内部直调而不保留外层包装入口。
- **求值次数、短路顺序与生成器惰性**：
  - 表达式含函数调用（DB 查询、HTTP/RPC、文件读写、`random`、计数器自增、`datetime.now()`）时，**禁止**为「以查询取代临时变量」把变量换成多处重复调用的表达式——Python 里 `@property` 也可能查库！
  - 把列表改成**生成器表达式**（`[...]` → `(...)`）会把**立即求值变成惰性求值**：一旦消费者迭代两次、或在源数据被修改后才迭代、或依赖执行顺序抛异常，行为就变了。纯重构只有在确认「单次消费、源数据不变、无异常顺序依赖」时才用生成器替代列表推导。
  - 合并条件（`if a and b`）改变短路求值顺序，条件里有函数调用时先拆步骤验证。
- **SQLAlchemy / ORM 事务与懒加载边界（对标 JPA 懒加载）**：
  - Session 关闭后（`with Session() as s:` 块外或请求结束后）访问 ORM 实体的**懒加载关系属性**会抛 `DetachedInstanceError`。「拆分阶段（Split Phase）」在 Python 里必须把**所有 ORM 字段与关联的读取放在 session/事务有效块内完成**，产出的中间结果用 `dataclass` / `TypedDict` / `tuple` 纯数据传递，**不要把还带着懒加载引用的 ORM Entity 传出事务边界**。
  - 不在纯重构里改 Session 的 `commit()` / `rollback()` / `flush()` 时机（影响回滚语义与自增主键回填），也不动 `expire_on_commit` 语义。
- **可变对象与 `None` 语义**：
  - 返回内部 `list`/`dict` 前改为 `tuple(...)` 或只读副本前，先 Grep 确认调用方没有 `.append()/.sort()/[k]=v` 写入。
  - 大 DataFrame / NumPy 数组**不要无脑 `.copy()`**（内存与性能成本剧增，且 `copy` 与 `view` 语义不同）；若约定返回只读结果，用文档/命名说明或在写操作处验证，避免制造性能回归。
  - 把「返回 `None`」改成返回特例对象/Null Object 前，先检查调用方有没有 `if x is None` 或 `if not x`：空列表 `[]` 在 `not x` 下为真，但自定义 Null Object 默认 truthy——`if not result:` 分支行为会翻转！
- **`or` 默认值红线（Python 高频事故源）**：`qty = qty or 100` 会把合法的 `0`、`False`、`""`、空列表全部替换成默认值。只有 `None` 才代表缺失时，必须写 `if qty is None: qty = 100`（或 `qty if qty is not None else 100`）。**重构把 `if x is None` 简化成 `x or default` 属于改行为，严禁顺手做。**
- **pandas / 数值确定性**：不要顺手重排浮点累加/求和顺序或把 `np.sum` 换成 Python `sum`（浮点舍入与 NaN 传播行为不同）；不要改动 `sort_values` 的稳定性参数。

## 2. 14 张微步卡的 Python 落地速查

| 微步卡 | Python 写法 | 额外停止条件 / 反例 |
|---|---|---|
| 提炼函数 Extract Function | 提炼为模块级私有函数 `_calc_xxx(...)` 或类内方法 | 提取体只是 1 行无复用转发则内联回退；不破坏装饰器入口 |
| 内联函数 Inline Function | 内联回纯调用处，删去包装 | 若原函数带装饰器（`@pytest.fixture` / 路由 / 缓存）禁止内联掉 |
| 以查询取代临时变量 Replace Temp with Query | 无参/带参小函数或只读 `@property` | `@property` 体含 DB/RPC/计算昂贵或副作用时禁替换（每次访问都执行） |
| 拆分变量 Split Variable | `raw_text` 与 `parsed_cfg` 拆成两个变量 | 同一变量在循环里反复累加属于设计本身，不要乱拆 |
| 以卫语句取代嵌套条件 | `if err: return ...` / `raise ...`（提前返回或抛出） | 一次只提一个守卫条件跑测试；函数有 `try/finally` 或上下文管理器资源释放顺序时注意提前 return 的语义一致 |
| 分解条件表达式 | 把复杂判断提炼成命名良好的布尔函数 `is_eligible(order)` | 保持 `and`/`or` 短路顺序与求值次数 |
| 合并条件表达式 | 合并同后果条件分支 | 含副作用/异常可能性的条件不合并 |
| 拆分阶段 Split Phase | 纯计算函数返回 `dataclass`/`NamedTuple`/`TypedDict` 中间产物，格式化/IO 放第二阶段 | 中间产物在 session 内组装完毕，不携带懒加载 ORM 引用 |
| 引入参数对象 Introduce Parameter Object | `@dataclass(frozen=True)` / Pydantic model / `TypedDict` | 参数总是一起出现才收；不要为了少参数造只有 2 个字段只用一次的壳 |
| 保持对象完整 Preserve Whole Object | 调用处直接传 `order` 而不是 `order.price, order.qty` | 跨层传递 ORM Entity 到纯函数层时注意懒加载与耦合——有时传纯 `dataclass` 快照比传 ORM 对象更安全 |
| 移除标记参数 Remove Flag Argument | 拆 `calc_vip_price()` / `calc_std_price()` | 仅对私有函数直接拆；公开函数参数名和签名默认保留或先加新函数让旧函数委托 |
| 分离查询与修改 CQS | 查询函数不修改实例可变属性/外部状态 | Python 常见「获取或创建 `get_or_create`」天然是混合体，不为凑 CQS 硬拆导致两次查询竞态 |
| 封装集合 Encapsulate Collection | 返回 `tuple(items)` 或 `list(items)` 副本，增删走专门方法 | Grep 确认调用方没改返回列表；DataFrame 返回不滥用深拷贝 |
| 工厂函数/封装变量 | 模块级常量改函数内局部或实例属性；构造逻辑收进工厂函数/类方法 `@classmethod` | 模块级全局可变单例（缓存/注册表）慎改；不用 Java 式 Singleton 类壳 |
