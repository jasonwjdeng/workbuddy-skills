---
name: crapper
description: 在 Java/Maven 项目中精确计算每个方法的 CRAP 分数（CC²×(1−cov)³+CC），直接读 JaCoCo XML 自带的 COMPLEXITY 与 INSTRUCTION 计数器，零第三方依赖、不改 pom.xml。当用户提到 CRAP、圈复杂度、方法风险分、复杂度热点、覆盖率风险、方法太复杂欠测试或代码质量门禁时使用。
---

# Crapper (Java/Maven 定制版)

计算并解释 Java 方法的 CRAP 风险分，给出「降复杂度」或「补行为测试」的判断与验证闭环。

## 边界（重要）

- 本技能只用 Maven + JaCoCo XML + 自带的标准库 Python 脚本，**绝不调用 `/usr/local/bin/crapper` 或 Uncle Bob 的 Python 版 crapper/mutator/dryer**（它们是另一套工具，本技能刻意不依赖它们）。
- 脚本只用 Python 3.9+ 标准库，**不执行 pip、不建 venv**。
- 不改用户的 `pom.xml`（JaCoCo 插件坐标通过 Maven 命令行传入）。

## 第一步：跑出精确数据

`<skill_dir>` 指本 SKILL.md 所在目录。用 Bash 运行：

```bash
# 标准用法：在项目（或某个 Maven 模块）根目录跑测试 + JaCoCo 后输出最差方法
python3 "<skill_dir>/scripts/crap_report.py" --root .

# 只看本次改动或某几个类（传类名/方法名/文件名子串过滤，可多个）
python3 "<skill_dir>/scripts/crap_report.py" --root . OrderService Invoice

# 已经跑过测试、XML 已存在时秒出（不重跑 mvn）
python3 "<skill_dir>/scripts/crap_report.py" --root . --no-run

# 只想快速看复杂度与覆盖率，或做门禁
python3 "<skill_dir>/scripts/crap_report.py" --root . --top 20
python3 "<skill_dir>/scripts/crap_report.py" --root . --no-run --threshold 30 --top 20
```

退出码：`0` 正常；`1` 参数/路径错误；`2` **Maven 测试失败或没找到 JaCoCo XML**（测试失败时脚本直接报错退出，绝不会把覆盖率当 0% 硬算）；`3` 最差 CRAP 达到或超过 `--threshold`。

### 多模块与特殊情况

- **多模块项目**：优先对单个目标模块跑 `--root ./module-a`；根目录带 `pom.xml` 全量跑时脚本也会自动汇总 1~3 层子模块的 `target/site/jacoco/jacoco.xml`（自动排除嵌套 worker 目录）。
- **已有 jacoco.xml 在非默认位置**：加 `--jacoco-xml path/to/jacoco.xml`。
- **项目本来就有自定义 JaCoCo 配置（如多模块合并报告 jacoco-merge）**：可让用户先跑项目自己的 `./mvnw verify`，再用 `--no-run --jacoco-xml <路径>` 读取。
- **想按行覆盖率算**：加 `--cov-mode line`（默认 `instruction`，与字节码复杂度同源，更敏感）。

## 第二步：按口径解释数字，不要只看单个分数

CRAP = `CC² × (1 − coverage)³ + CC`：

- 本技能的 CC 来自 **JaCoCo `COMPLEXITY` 计数器**（`missed + covered`），覆盖率默认是指令覆盖率——不是 LLM 手数的估算值，如实报告，不要自己改算。
- **100% 覆盖时 CRAP = CC**；所以 CRAP < 10 实际上要求满覆盖下 `CC ≤ 9`。0% 覆盖时 CRAP = `CC² + CC`（CC=10 就是 110 分）。
- 风险分档（用于排优先级，不是死命令）：
  - `< 5`：低风险，不动。
  - `5–15`：中等，本次改动碰到时顺手改善。
  - `15–30`：高风险，排入补测试或重构计划。
  - `≥ 30`：严重风险，优先处理。

## 第三步：先分清病因，再选药方

对每个 CRAP 超标的函数，先看 `CC` 和 `Cov%` 两列：

1. **CC ≤ 9 但 CRAP 高（通常 Cov% 很低）**：病在**欠测试**，不在结构复杂。
   - 药方是**补断言真实业务行为的测试**，而不是为了降 CRAP 把函数拆碎。
2. **CC ≥ 11（分支本身就多）**：先降 CC，并补齐关键路径测试。
   按以下优先级降 CC（从高到低）：
   1. **Guard Clause 提前返回**：消除嵌套 if，把异常/边界条件提前 return/throw。
   2. **提取命名方法**：每个提取出的私有方法用「做什么（What）」命名，而不是「怎么做（How）」。
   3. **查找表代替分支链**：用 `Map<K, Function<...>>` 或枚举策略替代长 if-else/switch。
   4. **命名谓词**：把 `a != null && a.isActive() && !a.isExpired()` 这类布尔汤收敛成 `isEligibleForRenewal(account)`。
   5. **多态 / 策略模式**：仅当同一类型判断 switch 在 **2 处以上**重复出现时才用。
   6. **摊平循环**：抽出循环体方法，内部用 `continue` 代替层层嵌套。

### 反作弊红线（必须遵守）

- **禁止把多个分支压成一行嵌套三元表达式来「降 CC」或缩小行数**——圈复杂度没变，可读性更差。
- **禁止为了降数字去拆平坦且已 100% 覆盖的 switch/分发方法**：如果拆分后只是把同样的分支挪到别处，或增加跳转成本，保留原样并说明原因。
- 禁止写无断言、恒真断言（如 `assertNotNull` 测基本类型装箱返回值）或只调用不断言的「刷覆盖率测试」。
- 禁止在 `pom.xml` 里加 JaCoCo `<excludes>` 把难测的类藏起来。
- 没有测试保护的函数，重构前必须先写表征测试（Characterization Test：断言它**当前真实的输出**，先跑绿），再动结构。
- 不要顺手改公开 API 签名；结构改动与行为修改分开做、分开提交。

## 第四步：闭环汇报

重构/补测后，用相同过滤条件重跑一次（或 `--no-run` 读新跑的 XML），给出前后对照表：

| 方法 | CRAP 前 → 后 | CC 前 → 后 | Cov% 前 → 后 | 处理手段 | 验证方式（测试命令） |
|---|---|---|---|---|---|

汇报里必须包含：处理了多少个方法、主动跳过哪些（原因）、剩余的高分函数及为什么（例如遗留代码本次不在范围内）。
