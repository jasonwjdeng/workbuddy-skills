# Java 治理链（deslop → mutator → dryer → crapper）

分支**已有改动**、进入提交前治理时用（README-java-quality §3 场景 C）。它是 lean-team 里的一条任务链，不是新技能。

本链每条派发都以 `开工前先读 <lean-team 技能目录>/worker.md，再开始任务。` 开头。

## 角色分工

| 步骤类型 | 谁跑 | 为什么 |
|---|---|---|
| 门禁扫描——`scan_dups.py`、`crap_report.py`、`pit_mutate.py`、`manual_mutate.py` | **controller**，按门禁批次跑 | 不改源码（mutator 只在 /tmp 副本或 JVM 内存里变异）；batch-reviewer 不重跑测试，门禁只能握在 controller 手里。只看退出码汇总行与门禁自身报告路径 |
| 改动代码——deslop 清理、补测试、消重提取、降 CC | **implementer**（批次 G1–G3 派发） | 这些都会改代码或结构；controller 的机械修补例外不覆盖它们 |

## 范围设定（controller，批次 G1 之前）

1. 确认 `@{upstream}` 存在：`git rev-parse --abbrev-ref @{upstream}`——不存在就停下问人（deslop 也停在这）
2. `BASE=$(git merge-base HEAD @{upstream})`
3. 只看 diff 改过的 main Java 文件：`git diff --name-only BASE HEAD -- '*/src/main/java/*.java'`
4. 每个文件映射到模块根（含 `pom.xml` 的目录）与 FQCN 清单；写到 `.lean-team/<plan>/scope.md`，每模块一行：`MODULE | FQCN,...`
5. 只有这些类（及其包给 dryer、其测试给 mutator）进入链——绝不扩到全仓

## 门禁批次（controller，一个代码状态一次 Bash 调用）

共享同一代码状态的门禁合并成**一条 Bash 调用**，只暴露一行退出码汇总；只读这行和报告路径，不读门禁原始输出：

```bash
python3 "$SK/mutator/scripts/pit_mutate.py" --root <module> --classes '<FQCN,FQCN$*>' --tests '<FQCNTest*>' > /tmp/pit.log 2>&1; p=$?
python3 "$SK/dryer/scripts/scan_dups.py" --root . src/main/java/<pkg> > /tmp/dryer.log 2>&1; d=$?
echo "pit=$p dryer=$d"
```

| 门禁批次 | 在哪个批次之后 | 一次 Bash 里跑什么 | 喂给谁 |
|---|---|---|---|
| A | G1 deslop | 步骤 2 mutator 基线 + 步骤 4 dryer 扫描 | 存活清单 → G2 补测试；候选清单 → G2 消重 |
| B | G2 补测试 + 消重 | 步骤 2 mutator 复跑（`--classes` 加新类）+ 步骤 6 crapper 扫描 | 准入 → G3 降 CC |
| C | G3 降 CC | 步骤 6 crapper 复跑（无退化）+ 步骤 2 mutator 复跑 | 门禁汇总 → 步骤 8 终审 |

`crap_report.py --threshold N` 会自己跑测试 + JaCoCo；已有新鲜 JaCoCo XML 时用 `--no-run --jacoco-xml <path>`。退出码 4（环境不可用）记 `Gate-unavailable:`，**永不算通过**。

## 批次（implementer 派发）

| 批次 | 步骤 | 一次派发里的任务 | 提交 |
|---|---|---|---|
| G1 | 1 | deslop 清理 | slop 清理 |
| G2 | 3 然后 5 | 补测试 → 消重（两个任务，一次派发，按此顺序） | 只改 test，随后纯结构重构——分开提交 |
| G3 | 7 | 降 CC | 纯结构重构 |
| G4 | 8 + 9 | 终审（一次派发）然后收尾 | — |

G2 把两个任务合在一次派发，是因为它们之间只隔着 controller 的一次「步骤 2 复跑」：放到两个提交之后统一跑一次（`--classes` 加新公共类），一次门禁替代两次。

## 这条链里的并行

- **同一模块内顺序固定**——一个模块的步骤绝不重叠。写同一构建目录的门禁（PIT、跑测试的 crapper、smoke）串在一条 Bash 调用里。
- **跨模块**——分支动到的多个模块即互不相交的 lane（`SKILL.md` 第 2L 步）：每模块一个 worktree，各 lane 并发派发，模块内门禁批次串联、模块间并发。只读扫描（`scan_dups.py`）可与另一模块的测试重叠。
- deslop → mutator → dryer 在每个模块内仍有序；里面没有并行的捷径。

## 任务（顺序固定）

| # | 批次 | 任务 | 谁做 | 内联需求必须带 | 提交类型 | 门禁（退出码） |
|---|---|---|---|---|---|---|
| 1 | G1 | deslop 清理 | implementer | deslop 靶子；**发现的 bug 只列清单、本任务不修**（例如把吞 `catch` 改成抛出是行为变更）；**评审或裁决要求保留的代码绝不删**（例如 `System.exit` 之后的显式 `return;`） | slop 清理，测试不动 | 门禁批次 A：模块测试绿 |
| 2 | Gate A | mutator 基线 | controller | `pit_mutate.py --root <module> --classes '<FQCN,FQCN$*>' --tests '<FQCNTest*>'`（JUnit 4 加 `--junit4`）；基线测试须先绿 | — | `0` 全杀 · `3` SURVIVED 清单 · `2` 中止 → `manual_mutate.py` |
| 3 | G2 | 补测试 | implementer | 每个存活一句外行能懂的因果句 + 具体业务断言 | **只改 test** | 门禁批次 B 复跑 2 → `0` |
| 4 | Gate A | dryer 扫描 | controller | `scan_dups.py --root . --pass 1 <package>`（必要时 `--pass 2`） | — | 候选清单 |
| 5 | G2 | 消重 | implementer | 三道闸门（同一知识？几次才抽？硬跳过？）+ 只动与本改动相关的真重复；记下新抽出的公共类 | **纯结构重构**，测试不动 | 门禁批次 B 复跑 2，`--classes` 加上新类 |
| 6 | Gate B | crapper 扫描 | controller | `crap_report.py --root . --no-run --jacoco-xml <path>`；区分新写/重写方法与只改了几行的老方法 | — | 报告；阈值来自内联需求 |
| 7 | G3 | 降 CC | implementer | 按病因开药（CC ≤ 9 且覆盖低 → 补测试，别拆法；CC ≥ 11 → guard clause、提取、查找表……）+ 反作弊红线；老方法只报告 | **纯结构重构** | 门禁批次 C 复跑 6 → 无退化，再复跑 2 |
| 8 | G4 | 终审 | batch-reviewer（第 3 步） | 全分支 diff + 每条门禁的退出码 | — | PASS / findings |
| 9 | G4 | 收尾 | controller | ledger 里的 Ruling（等价判定、门禁降级） | — | → lean-finish |

## 硬约束

- **顺序固定**：deslop 先于 dryer、先于 mutator。过早抽公共类会把 AI 的假抽象合法化；假 guard 会拿到 SURVIVED。
- **三类提交绝不混**：只改测试 / 纯结构重构 / 行为变更。一个任务，一类提交。
- **deslop 绝不删已评审/已裁决的代码**：评审或裁决要求保留的显式 `return;`（如 `System.exit` 之后）不是 slop；只列不删。清理中发现的 bug 也只列清单。
- **只看退出码**——不看 PIT 自带的退出状态：`0` 通过 · `1` 参数错 · `2` 中止（不出假数据）· `3` 门禁未过 · `4` 环境不可用 → 按文档降级（如 dryer 走 Grep/Read 兜底）并在 ledger 记 `Gate-unavailable:`——**不算通过**。
- **等价变异体不得自宣**：被逼着把指标变绿的 implementer 不得宣布某变异体等价；属于 controller 的 `Ruling:`（写明错了的代价）或交给用户。
- **阈值进派发需求**（全局约束），不写在本文件里：`--max-dup-pct`、`--threshold`、`--threads`、`--min-tokens`。
- **不改 pom**：工具自己注入坐标；diff 里碰到 `pom.xml` 就是 finding。
- controller 在本链里只能套机械修补例外（formatter/import/错字）；deslop、消重、降 CC 一律派发。
