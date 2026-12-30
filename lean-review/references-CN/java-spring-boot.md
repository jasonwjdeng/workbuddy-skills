# Java / Spring Boot 评审清单

> lean-review 的技术栈补充。检测到 `pom.xml` / `build.gradle(.kts)` 时加载。
> 按严重度预分级：⚠️ = 通常 Critical，◆ = 通常 Major，· = Minor。

## JPA / 数据层

- ⚠️ `@Transactional` 自调用失效（同类内部调用绕过代理）
- ⚠️ 事务方法内做了远程调用/慢 IO（长事务占连接）
- ◆ 懒加载在事务外触发（`LazyInitializationException` 或 silently 在视图层打开 session）
- ◆ N+1：循环里查库/访问懒加载关联，应 join fetch 或批量查询
- ◆ 实体 `equals/hashCode` 用可变字段或未按业务键实现（进 Set/Map 就出错）
- ◆ 迁移脚本无回滚路径/不向后兼容（先加后删两阶段？）；大表 DDL 没考虑锁
- · 该 `readOnly = true` 的查询事务没标

## Web / API

- ⚠️ 输入未校验直接进 SQL/JPQL 拼接（一律参数化）
- ⚠️ 接口破坏性变更没版本化（删字段、改语义、改错误码）
- ◆ 错误处理把内部异常栈/敏感信息泄给客户端
- ◆ 分页缺失或无上限（`List<X>` 全量返回）
- · 幂等性：重试安全的写接口有没有去重键

## 数值 / 时间

- ⚠️ 金额用 `double`/`float`（必须 BigDecimal）
- ◆ `LocalDateTime.now()` 散落各处无法测试；时区假设隐式（应 UTC + 显式 ZoneId）
- · 除法未处理除零/未定义舍入模式

## 并发 / 资源

- ⚠️ 共享可变状态无同步（单例 bean 里的实例字段）
- ◆ 线程池无界队列/无拒绝策略；连接池耗尽路径没测
- ◆ 锁粒度：`synchronized` 包住 IO；乐观锁重试缺失

## 测试

- ◆ 新代码路径无对应测试（对照 lean-tdd 完成清单）
- ◆ 集成测试共享脏状态（无隔离清表）
- · mock 断言替代了真实行为断言

## 结构与设计契约（PPP / Clean Code / Fowler）

> 以下仅评**本次 diff 新引入或本次触碰的代码行**，绝不拿未改动的存量代码凑 Minor 数；项目 AGENTS.md 与包内既有命名惯例优先。

- ⚠️ **纯结构重构夹带业务行为变更**：声称为重构的改动里混入了 `>`/`>=` 边界变化、`&&`/`||` 短路求值顺序变化、BigDecimal 舍入模式/精度变化、异常类型或返回 null/空集合约定变化，或把新功能与结构重排揉在一起无法审阅
- ⚠️ **降复杂度/拆函数破坏 Spring 代理**：为拆短函数把 `@Transactional` / `@Async` / `@Cacheable` 逻辑挪成 `this.` 内部自调用或跨 Bean 随意移动（导致事务/切面失效）
- ◆ **LSP 违反 / 被拒绝的遗赠**：子类 override 父类方法后抛 `UnsupportedOperationException`、忽略父类核心约定或加强前置条件（优先改组合/委托而非硬继承）
- ◆ **CQS 与封装破坏**：公开查询方法悄悄修改共享状态或写库；直接返回内部可变 `List`/`Map` 让外部绕过校验增删；普通集合查询返回 `null` 迫使每个调用方判空（MyBatis Mapper / JPA 查询等框架既定契约边界除外）
- ◆ **抽象层级混杂（Stepdown）**：高层业务编排方法内直接混入大段 SQL 拼接、JSON 字符串拼装或低层格式细节；但注意——若拆函数能消除跳转噪音（一两行转发包装），不强制拆，按 Lazy Element 判据允许内联
- · **本次 diff 新增的参数与命名小债**：给方法新增第 5 个及以上参数、引入新 `boolean` 行为开关参数（若是存量参数未动则不报）；新引入 `data`/`temp`/`xxxList`（非 List）等误导命名
