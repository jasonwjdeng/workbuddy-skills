# Java / Spring Boot 测试参考

> lean-tdd 的技术栈补充。仅在检测到 Java/Spring 项目时加载。

## 检测标记

`pom.xml` / `build.gradle(.kts)` / `src/main/java` 存在 → 本参考生效。

## 测试分层与命名（遵循项目 AGENTS.md 优先）

- 每模块一个测试文件：`*ServiceTest`（单元，mock 外部服务）、`*IntegrationTest`（集成）
- 单元测试不用 Spring 上下文（纯 JUnit 5 + Mockito）；需要上下文时用**切片**而不是 `@SpringBootTest` 全量：`@WebMvcTest` / `@DataJpaTest` / `@JsonTest`

## RED 的写法

```java
@Test
void rejectsDuplicateNamespace() {
    var repo = mock(ConfigNamespaceRepository.class);
    when(repo.existsByName("payments")).thenReturn(true);
    var service = new NamespaceService(repo);

    assertThatThrownBy(() -> service.create("payments"))
        .isInstanceOf(DuplicateNamespaceException.class);
}
```

- 断言库用 AssertJ，不用 JUnit 原生 assertEquals 链
- 构造器注入直接 `new`，不为了测试引字段注入

## 常见坑（看红/看绿时重点怀疑）

| 症状 | 根因方向 |
|------|----------|
| 测试一写就绿 | 在测已有行为；或切片注解带进了真实 bean 而你想测的正是它（纯重构的表征测试先绿属正常，见 SKILL.md 豁免） |
| 上下文启动 30s+ | 用了 `@SpringBootTest` 全量；换切片 |
| 集成测试 flaky | 数据库没隔离：Testcontainers 每类一个容器 + 每方法清表，别共享脏状态 |
| mock 没生效 | `@MockBean`（上下文内）vs `Mockito.mock()`（纯单元）用混 |
| JPA 相关断言失败 | `equals/hashCode` 没按业务键实现；懒加载在事务外触发 |

## 数据库与迁移

- Repository 层用 `@DataJpaTest` + Testcontainers PostgreSQL（不用 H2，方言差异会撒谎）
- Flyway 迁移脚本要有集成测试：空库 migrate → 断言关键表/约束存在
- 事务边界测试：默认每个测试方法回滚；要测"提交后可见"的行为时显式 `@Commit` 并清理

## 数值与精度

- 金额/配额用 `BigDecimal`，断言用 `isEqualByComparingTo`（忽略 scale）
- 时间相关测试注入 `Clock`，禁止 `LocalDateTime.now()` 散落代码中

## Clean Code 编码写法（GREEN 最小实现与 REFACTOR 阶段遵循）

> 项目 AGENTS.md 与所在包既有风格优先；这些规则约束**本次新写/新改的代码**，不要求顺手重命名存量代码。

- **命名**：揭示意图、可发音可搜索；不用 `temp`/`data`/`info`/`obj` 当正式名，不用误导后缀（非 List 不叫 `xxxList`）。同一概念选定一个动词统一用（`get`/`find`/`create` 按语义区分固定），不混用同义词；类名用名词、方法名用动词，包内已有统一 `I` 前缀或 `Manager` 惯例则入乡随俗不强改。
- **参数**：内部方法禁新增 `boolean flag` 行为开关（拆成两个意图明确的方法）；参数 >4 且总是一起出现（数据泥团）时才封装不可变 `record` 参数对象；参数本来就取自同一对象时优先保持对象完整（传对象本身，但不过度暴露敏感字段或 JPA 关联）。
- **CQS 与副作用**：命令与查询分离——改状态的方法不返回业务状态值，查询方法不改外部可见状态（含偷偷写库）；卫语句提前处理边界与非法入参，不让正常主线埋在 3 层以上缩进里。
- **返回值与 null**：集合查询返回空集合（如 `List.of()`）而不是 `null`（框架 Mapper 契约除外）；不直接 `return this.internalList` 暴露内部可变集合，也不随意对下游可能修改的返回值改用不可变 `Stream.toList()` 而不核对调用方；领域内部不为 `null` 写重复兜底链，用显式 Optional 或边界处一次校验。
- **异常**：不空吞异常、不无信息 `throw new RuntimeException(e)` 重包；抛出时带操作上下文与关键标识（如订单 ID/namespace）；受检/非受检选择服从项目既有规范，不强行一刀切。
