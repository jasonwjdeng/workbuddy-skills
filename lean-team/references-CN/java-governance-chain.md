# Java 治理链（deslop → mutator → dryer → crapper）

分支**已有改动**、进入提交前治理时用（README-java-quality §3 场景 C）。它是 lean-team 里的一条任务链，不是新技能。

## 角色分工

| 步骤类型 | 谁跑 | 为什么 |
|---|---|---|
| 门禁扫描——`scan_dups.py`、`crap_report.py`、`pit_mutate.py`、`manual_mutate.py` | **controller** | 不改源码（mutator 只在 /tmp 副本或 JVM 内存里变异）；task-reviewer 不重跑测试，门禁只能握在 controller 手里。只看退出码与报告路径 |
| 改动代码——deslop 清理、补测试、消重提取、降 CC | **implementer**（派发） | 这些都会改代码或结构；controller 的机械修补例外不覆盖它们 |

## 范围设定（controller，任务 1 之前）

1. 确认 `@{upstream}` 存在：`git rev-parse --abbrev-ref @{upstream}`——不存在就停下问人（deslop 也停在这）
2. `BASE=$(git merge-base HEAD @{upstream})`
3. 只看 diff 改过的 main Java 文件：`git diff --name-only BASE HEAD -- '*/src/main/java/*.java'`
4. 每个文件映射到模块根（含 `pom.xml` 的目录）与 FQCN 清单；写到 `.lean-team/<plan>/scope.md`，每模块一行：`MODULE | FQCN,...`
5. 只有这些类（及其包给 dryer、其测试给 mutator）进入链——绝不扩到全仓

## 任务（顺序固定）

| # | 任务 | 谁做 | brief 必须带 | 提交类型 | 门禁（退出码） |
|---|---|---|---|---|---|
| 1 | deslop 清理 | implementer | deslop 靶子；**发现的 bug 只列清单、本任务不修**（例如把吞 `catch` 改成抛出是行为变更） | slop 清理，测试不动 | 模块测试绿 |
| 2 | mutator 基线 | controller | `pit_mutate.py --root <module> --classes '<FQCN,FQCN$*>' --tests '<FQCNTest*>'`（JUnit 4 加 `--junit4`）；基线测试须先绿 | — | `0` 全杀 · `3` SURVIVED 清单 · `2` 中止 → `manual_mutate.py` |
| 3 | 补测试 | implementer | 每个存活一句外行能懂的因果句 + 具体业务断言 | **只改 test** | controller 复跑 2 → `0` |
| 4 | dryer 扫描 | controller | `scan_dups.py --root . --pass 1 <package>`（必要时 `--pass 2`） | — | 候选清单 |
| 5 | 消重 | implementer | 三道闸门（同一知识？几次才抽？硬跳过？）+ 只动与本改动相关的真重复；记下新抽出的公共类 | **纯结构重构**，测试不动 | controller 复跑 2，`--classes` 加上新类 |
| 6 | crapper 扫描 | controller | `crap_report.py --root . --no-run --jacoco-xml <path>`；区分新写/重写方法与只改了几行的老方法 | — | 报告；阈值来自 brief |
| 7 | 降 CC | implementer | 按病因开药（CC ≤ 9 且覆盖低 → 补测试，别拆法；CC ≥ 11 → guard clause、提取、查找表……）+ 反作弊红线；老方法只报告 | **纯结构重构** | controller 复跑 6 → 无退化，再复跑 2 |
| 8 | 终审 | Step 3 reviewer | 全分支 diff + 每条门禁的退出码 | — | PASS / findings |
| 9 | 收尾 | controller | ledger 里的 Ruling（等价判定、门禁降级） | — | → lean-finish |

## 硬约束

- **顺序固定**：deslop 先于 dryer、先于 mutator。过早抽公共类会把 AI 的假抽象合法化；假 guard 会拿到 SURVIVED。
- **三类提交绝不混**：只改测试 / 纯结构重构 / 行为变更。一个任务，一类提交。
- **只看退出码**——不看 PIT 自带的退出状态：`0` 通过 · `1` 参数错 · `2` 中止（不出假数据）· `3` 门禁未过 · `4` 环境不可用 → 按文档降级（如 dryer 走 Grep/Read 兜底）并在 ledger 记 `Gate-unavailable:`——**不算通过**。
- **等价变异体不得自宣**：被逼着把指标变绿的 implementer 不得宣布某变异体等价；属于 controller 的 `Ruling:`（写明错了的代价）或交给用户。
- **阈值进 brief**（全局约束），不写在本文件里：`--max-dup-pct`、`--threshold`、`--threads`、`--min-tokens`。
- **不改 pom**：工具自己注入坐标；diff 里碰到 `pom.xml` 就是 finding。
- controller 在本链里只能套机械修补例外（formatter/import/错字）；deslop、消重、降 CC 一律派发。
