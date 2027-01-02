---
name: dryer
description: 检测并治理 Java/Maven 与 Python 项目中的代码重复：用 jscpd 分三遍扫描精确/改名/近似克隆，再结合变更原因、Rule of Three 与安全规则唯一性闸门决定是否抽象。不调用 Uncle Bob 的 dryer 二进制。当用户提到代码重复、复制粘贴、DRY、消除重复、抽取公共方法/父类、代码坏味道时使用。
disable-model-invocation: false
user-invocable: true
---

# Dryer (Java / Python 双栈版)

用确定性工具找出候选重复代码，但把「合并」的决定权交给**变更原因和业务语义**，防止为了消重造出错误的公共抽象。

## 边界（重要）

- **不要调用 `/usr/local/bin/dryer` 或 Uncle Bob 的 dryer 二进制**。用本技能自带脚本 `scan_dups.py`（内部调用标准 npm 工具 `jscpd` token 级比对，支持 `--lang java` / `--lang python` / `--lang auto`，报告写进临时目录，项目里零残留）。
- 相似度分数（jscpd 的克隆行区间）是**线索不是判决**：哪怕两段代码 100% 相同，下面写明的跳过情形也不能合并。

## 第一步：分三遍扫描，先低噪音后高噪音

`<skill_dir>` 指本 SKILL.md 所在目录。在项目根目录执行：

```bash
# 第 1 遍（默认）：只找精确复制粘贴。误报最低，优先处理
python3 "<skill_dir>/scripts/scan_dups.py" --root . src/main/java

# 指定子模块或包范围
python3 "<skill_dir>/scripts/scan_dups.py" --root . src/main/java/com/company/order

# 第 2 遍：改名克隆（忽略标识符名和字面量，--min-tokens 默认 70）。噪音变大，一次只看一个业务族
python3 "<skill_dir>/scripts/scan_dups.py" --root . --pass 2 src/main/java

# 第 3 遍：近似复制（允许中间改 1 行）。噪音最大，只当线索看
python3 "<skill_dir>/scripts/scan_dups.py" --root . --pass 3 src/main/java
```

- **Python 项目用法**（`pyproject.toml` / `requirements.txt` 存在时 `--lang auto` 会自动选 Python，也可显式传 `--lang python`）：
  ```bash
  python3 "<skill_dir>/scripts/scan_dups.py" --root . --lang python src backend
  python3 "<skill_dir>/scripts/scan_dups.py" --root . --lang python --pass 2 backend/modules/order
  ```
  不传扫描目录时默认扫 `src`（存在则取）否则 `.`；jscpd 只比对 `.py` token。
- 默认阈值 `--min-lines 5`、`--min-tokens 50/70`（适合过滤 Java getter/setter 和短模板噪音），可用 `--min-tokens` 调整；**Python 语法紧凑（def/缩进占位少），同样 5 行代码 token 数比 Java 少，若漏报多可把 `--min-tokens` 降到 30–40**（配合 `--min-lines 5` 守住小函数不滥报的底线）。
- 默认自动忽略 `target/`、`build/`、`generated-sources/`、`.git/` 以及 Python 专用的 `venv/`、`.venv/`、`__pycache__/`、`.tox/`、`.worktrees/`、`*.egg-info/`（不会扫虚拟环境里的第三方库）。退出码：`0` 正常；`3` 达到 `--max-dup-pct` 门禁；**`4` 表示 npx/jscpd 跑不起来（未装 Node、内网离线或拉包失败）**——此时转下面的「离线兜底流程」，**不要反复重试 npx**。

### 离线兜底流程（退出码 4 或无 Node 时）

1. 用 `Grep` 搜重复的业务字面量（协议码、费率字符串、URL、状态码、错误文案）和相同的 `if` 条件片段、重复的方法签名模式；重点对比名字相近的兄弟类（如 `OrderService` / `RefundService`、平行的几个 `Handler`）。
2. 用 `Read` 并排读候选代码段，按**定性标签**归类：`精确` / `改名相似` / `近似`。
3. **绝对禁止编造 Jaccard 百分比或相似度小数**——人工读码没有算指纹，只能报定性判断和具体文件:行号。

## 第二步：每对候选过三道闸门（在动代码前）

先把两边的源码都用 `Read` 读完整，再逐对过闸：

### 闸门 1：是不是「同一个决策 / 同一份知识」？

- 核心问题：**「如果改掉 A 的一个 bug，B 是否也必须做完全相同的修改？」**
- 如果两边今天长得像、但未来可能因不同业务原因各自演化（比如两个不同渠道各自的满减规则只是碰巧都减 20），这是**偶然相似**，保持分开，只记录不合并。

### 闸门 2：出现次数规则（按代码性质区分，不和稀泥）

- **纯结构/样板逻辑相似**：遵循 **Rule of Three（三次法则）**。第 1、2 次出现允许保留重复；**第 3 次**出现时抽象形状才足够清晰，才动手提取。
- **业务不变量、安全规则、权限判断、协议常量、金额/费率计算规则**：不适用「等三次」！**第 2 次出现就必须收敛到唯一权威位置**——漏改一处的代价是资损或安全漏洞。

### 闸门 3：硬跳过清单（命中任一条就跳过，并写明原因）

- DTO / VO / Entity / PO / record / Request / Response 里的字段或样板方法，以及 getter/setter；
- 配置表、路由表、Spring `@Bean` 声明、`pom.xml` 依赖片段；
- 测试 fixture、`@BeforeEach` 测试准备样板（测试代码可读性优先于 DRY）；
- 生成代码（OpenAPI / MapStruct / Protobuf / Lombok / `target/` 下产物）——相似性来自生成模板，改了也会被重新生成覆盖；
- 跨独立限界上下文、跨独立团队维护的模块（为省几行代码引入跨团队共享库依赖是负资产）；
- **提取后参数列表膨胀，或者必须加 `boolean isXxx` / `String mode` 这类行为开关参数才能同时兼容两边**——说明它们本来就不是一回事，立刻停止提取。
- 双方代码片段不足 10 行且不是安全/协议知识，提取后往往还不如内联清楚（避免 `processData` 这种含糊命名）。

## 第三步：安全地消除真正的重复（Tidy First）

1. **先钉住行为**：检查目标代码有没有测试。没有测试或没有断言具体业务输出的，**先写表征测试并跑绿**：
   `mvn -q -Dtest=OrderServiceTest test`（多模块加 `-pl <module>`）。
   不确定测试质量时可配合 `mutator` 技能验证测试能不能抓住变异。
2. **每次只做一处结构性提取**：
   - 优先 `extract method` 成无副作用的私有/静态纯函数（把变化的部分变成参数）；
   - 跨类的同构行为用组合/策略类或工具类，慎用深继承层级（继承耦合比组合更强）；
   - **先消除重复、再跑测试；结构修改绝不夹带业务行为修改**（发现 bug 单独记 issue/单独改）。
3. **改完立即跑测试**，并**用完全相同的脚本参数重跑本技能脚本**确认该克隆对从列表里消失、整体 `dup%` 下降。

## 输出格式（必须分成两张表）

```markdown
### 已消除的重复
| 位置 A | 位置 B | 类型(exact/renamed) | 抽取成什么 | 测试验证命令 | 复扫后剩余克隆数 |
|---|---|---|---|---|---|

### 主动跳过的候选（不是漏报！）
| 位置 A | 位置 B | jscpd 标注行数 | 跳过的具体原因（触发哪条闸门/跳过硬规则） |
|---|---|---|---|
```

最后补一句当前剩余 `dup%` 数字，并说明其中属于「合理重复」的大致来源（如 DTO/测试样板占比），让用户明白「重复率不为 0 通常是健康的」。
