# Code Craft 共享规则源（非技能目录）

> 存放从《Clean Code》《重构》（Fowler）《敏捷软件开发：原则、模式与实践》（PPP）提取的**跨技能共用规则与冲突裁决**。
> 本目录**故意不含 `SKILL.md`**：它是随 `workbuddy-skills` 仓库 git 版本管理的纯规则源，不注册为独立技能、不被自动触发。
> 规则以内嵌方式落在各现有技能的 `SKILL.md` 或 `references/` 中；本目录只保存**会被多处引用、不宜复制多份的长文本**（如手法步骤卡）与统一裁决口径。

## 引用路径约定

- 本机绝对路径：`~/.workbuddy/skills/_shared/code-craft/<文件名>`（各技能 `SKILL.md` 引用时统一写此绝对路径，Claude Code / Codex / OpenCode / WorkBuddy 均可直接 `Read`）。
- 若仓库被 clone 到其他根目录，把 `~/.workbuddy/skills` 替换为该仓库根目录即可；禁止在本目录之外的技能文件里整段复制 `refactor-micro-steps.md` 或 `python-notes.md` 的内容（防霰弹式漂移）。
- **按语言选用微步卡**：Java 项目读 `refactor-micro-steps.md`（含 Java/Spring 红线）；Python 项目同时参考 `refactor-micro-steps.md` 的步骤骨架与 **`python-notes.md`**（Python 等价红线与逐卡替换口径）。

## 冲突优先级宪法（所有内嵌补充统一服从）

由高到低，高优先级无条件压过低优先级：

1. **外部可观察行为与公开契约不变**（HTTP/JSON 字段、DB 写入结果、消息格式、异常对调用方的语义）。
2. **项目 `AGENTS.md` / `CLAUDE.md` / 公司规范 > 所在包既有风格一致**。
3. **测试安全网先行**（新行为先红后绿；纯结构重构先用表征测试钉住现状，逐步保持绿）。
4. **Two Hats / 最小 diff**（重构帽与加功能帽分开；结构改动与行为改动分开 commit，不混入计划外清理）。
5. **YAGNI / 简单设计**（通过测试 > 无重复 > 表意图 > 少类少方法；去重的优先级高于拆更多小类）。
6. **Fowler 小步手法与逆操作**（一次一微步、每步验证；拆出噪音包装立即内联回退）。
7. **Clean Code 表达偏好与 PPP 抽象倾向**（函数行数、接口数量、命名洁癖不得凌驾以上各条）。

## Java / Spring 行为等价红线（任何重构/清理均不可越过）

- **AOP 代理边界**：带 `@Transactional` / `@Async` / `@Cacheable` 或自定义切面注解的方法，不得为了提炼纯函数而改成 `this.xxx()` 内部自调用（代理失效）；不得未经确认跨 Bean 搬移或改为 `static` 工具方法。
- **求值次数与短路顺序**：表达式含方法调用（IO / RPC / DB 查询 / 自增计数 / 随机数 / `now()`）时，禁止用「以查询取代临时变量」、提取公共子表达式或合并条件表达式改变其求值次数或顺序。
- **公开契约默认冻结**：`public` / 对外接口方法签名、DTO/VO/Entity 字段名与 getter 名、`@JsonProperty`、Spring Bean 名称默认不改。去标记参数等改动仅限 `private` 内部方法；公开方法确需调整须走旧签名重载委托 + `@Deprecated` 过渡并经用户确认。
- **可变集合外泄与不可变化**：不直接返回内部可变 `List`/`Map` 引用；将返回改为不可变集合（`.toList()` / `List.copyOf()`）前先确认所有调用方不会对返回值调用 `add/remove/sort`。
- **JPA 边界**：懒加载属性与关联访问不得因「拆分阶段 / 挪到 Stream 管道」而逃到事务边界外执行；不在 JPA Entity 上机械套用值对象转换破坏脏检查。

## 主动否决 / 降权清单（防止模型脱离内嵌规则去背原书教条）

| 原书条款 | 裁决（不提取或降权） |
|---|---|
| 函数必须 <20 行；类名 25 个单词说不清就拆；限制 1 层缩进 | **降权为参考直觉，不作硬指标**。判据改为「抽象层级一致（Stepdown）+ 能否起独立业务意图的名字」；禁止压成嵌套三元或拆出碎函数刷行数。 |
| 废弃受检异常；接口禁 `I` 前缀；类名禁 `Manager` | **不提取**。服从项目规范与所在包既有惯例；已有统一 `I`/`Manager` 命名时不强改存量类名。 |
| 注释是坏代码的失败补偿 | **部分吸收**。清旁白复读注释与注释掉的死代码；保留 Why（业务规则理由）、并发/事务约束、复杂正则/算法说明、公共 API 契约 Javadoc。 |
| 内部一律不返回 null，处处用 Null Object | **限缩吸收**。集合查询不返回 `null`（返回空集合）；只有「无」状态判断在业务中蔓延（≥3 处同类空分支）时才引入特例/Null Object，不遍地建子类。 |
| 为 OCP / DIP 给服务配接口、留抽象工厂钩子 | **明确否决机械执行**。接口由调用方角色与真实变化轴驱动；单一实现不默认配接口或抽象工厂（与 `deslop` 的过度抽象清理口径一致）。 |
| DRY 见重复就提取 | **服从 `dryer` 三闸门**：长得像 ≠ 一起变；纯结构重复守 Rule of Three，业务/安全不变量第 2 次收敛；禁造 boolean 开关参数强融。 |

## 内嵌落点索引（改动现有技能时对照）

> 落地进度：Java 最小内核补丁于 2026-12-26 完成（`lean-tdd`、`lean-review`、`crapper`、`deslop` 及中文版）；Python 兼容扩展于 2026-12-28 落地（`lean-tdd`、`lean-review`、`lean-debug` 新增 `python-general.md`，`deslop` 双栈，`crapper`/`mutator`/`dryer` 脚本双栈）。`lean-design` 与 `lean-implement`（含中文版 `SKILL-CN.md`）的 T1/T2 计划内重构接力仍为待选项。

| 现有技能 | 吸收的三本书增量 | 引用的共享文件 |
|---|---|---|
| `lean-design`（含中文版 `SKILL-CN.md`） | SRP 变化轴、DIP 接口非必需闸门、模式引入三闸门（表驱动 > 策略 > 工厂）、T1 结构准备 / T2 行为变更任务拆分（待落地） | `refactor-micro-steps.md` |
| `lean-tdd`（含中文版 `SKILL-CN.md`） | Java：表征测试循环与 Clean Code 编码细则（`java-spring-boot.md`）；Python：`python-general.md`（解释器铁律、pytest 防假绿、Clean Code Python 版、`or`/可变默认参数红线） | `refactor-micro-steps.md`（Java）；`python-notes.md`（Python） |
| `crapper` | 降 CC 六板斧补 Fowler 微步骤与 Lazy Element 内联回退；非 CC 结构病因不硬拆；Python 侧用自带 `py_crap_report.py` | `refactor-micro-steps.md` / `python-notes.md` |
| `deslop` | Java + Python 双栈局部表达债靶子、内联回退与 Why 注释白名单 | 不引用长卡（SKILL.md 内自洽） |
| `lean-implement`（含中文版 `SKILL-CN.md`） | 计划内纯重构任务 SOP（待落地） | `refactor-micro-steps.md` |
| `lean-review`（含中文版 `SKILL-CN.md`） | Java：`java-spring-boot.md` 结构契约分级；Python：`python-general.md`（⚠️/◆/· 安全、吞错、mock、async、契约分级） | 不引用长卡（清单内自洽） |
| `dryer` / `mutator` | 三闸门与测试网验证原则不变；脚本扩展支持 Python（jscpd `--lang python`、`manual_mutate.py --test-cmd`） | 不引用 |

## Python 工具链补充红线

- **绝不调用 `/usr/local/bin/{crapper,dryer,mutator}`**（Bob 大叔原版二进制）：它们会自动往项目 venv 或 PATH python 里 `pip install coverage/pytest`，测试未跑通时按 0% 覆盖率算 CRAP（虚高），并在项目根写 `.metrics/` 与 `target/mutation-workers/`。Python 与 Java 均只用各技能自带脚本。
- **环境零污染**：任何脚本缺依赖时报告缺失并退出，绝不自动 `pip install` 或往 WorkBuddy 托管 Python、conda base 里装包；覆盖率与临时 pom/manifest 一律放系统临时目录，跑完即清。
