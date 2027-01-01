---
name: lean-team
description: 编排类 skill（user-invoked，仅用户明确要求时启动）。用 agent 团队执行实施计划：主会话做 controller（协调+裁决，不写码），按 S/M/L 分级派遣 implementer / reviewer subagent。触发词：agent team、团队执行、SDD、用团队做、subagent 开发。
invocation: user
---

# Lean Team — 团队执行计划

## 调用层级

编排类（user-invoked）：只在用户拿着计划明确要求团队执行时启动。controller（主会话）**不写码、不修码**——修复一律派 implementer，controller 修复会跳过评审。**唯一例外——机械修补**：仅当改动不改变行为、且确定性工具能复现时（formatter、import 排序、未用 import、注释/文档里的错字），controller 可直接改；其余任何行为改动——包括 reviewer 的任何 finding，再小也算——一律派 implementer。拿不准就派。机械修补必须在 reviewer 看到当前 diff 之前落盘，并记一行 ledger：`Mechanical: <file> <why> <tool>`。

## 铁律

1. **内联交接；git 是记录，一行 ledger 是恢复地图**——需求逐字进派发 prompt，worker 最终回复即报告，reviewer 直接读 `git diff -U3 BASE HEAD`；唯一落盘交接文件是 `.lean-team/<plan 名>/progress.md`（仅 M/L），S 档零落盘。精确值逐字粘贴，不转述
2. **Rulings, not stalls**——只有四件事停下问人：不可逆操作、安全敏感、worktree 外副作用（merge/push）、计划坏到每条路都是猜。其余 controller 裁决并记 ledger
3. **不传模型参数——worker 继承父 agent 的模型**——派发只带内联需求与共享契约路径（`worker.md`），不带模型设定。每条 kickoff 第一行是 `开工前先读 <lean-team 技能目录>/worker.md，再开始任务。`；通用规则只写一份，任务文本仍内联
4. **并行只有两种形态：只读扇出与 worktree lane**——不写盘的 agent（评审、扫描）在一条消息里按互不相交的 range 并发；写盘的 agent 只在各自 worktree 里并发（一个 lane = 一个 worktree = 一个互不相交的文件域 = 一个 implementer）。同一 worktree 里两个写者永远是 bug；整合只由 controller 做

## 第 0 步：执行分级（先宣布，可否决）

- **S（1-2 个机械任务）→ 不起团队**：controller 内联执行（lean-tdd + lean-review 自检），零派遣、零落盘——不建 `.lean-team/`、不写 brief/report/ledger，需求与证据留在会话里
- **M（3-8 个任务）→ 批量模式**：按形状分组（同文件域或同形状；一批 2-4 个任务），**一批一个 implementer + 一个批次 reviewer**，熔断 3 轮，每任务一行 ledger。文件域互不相交且彼此无依赖边的批走**并行 lane**（第 2L 步）
- **L（8+ 任务或高风险）→ 分批循环**：同批量循环，批次顺序执行，熔断 5 轮，每任务一行 ledger。计划能切成 ≥2 个互不相交文件域时，并行 lane 是默认

拿不准取轻的一档；中途规模失控可升档。

## 组合链

- **Java 治理链**——分支已有改动时，把 deslop → mutator → dryer → crapper → 评审 当作一条任务链：`references-CN/java-governance-chain.md`。门禁由 controller 按「门禁批次」跑（一个代码状态一次 Bash 调用），只在**三个检查点**跑（A deslop 后、B 补测后、C G3 及其触发的一切之后）外加至多一次确认复跑；PIT 范围只含纯逻辑类，复跑按改动过的类与上次非 KILLED 的类收窄。改代码归 implementer 批次 G1–G3；第 8 步终审即第 3 步终审

## 第 1 步：Setup（M/L）

1. lean-worktree 建隔离（main 上开工须用户同意）
2. 工作区 `.lean-team/<plan 名>/`（确认 git-ignored）：ledger `progress.md` 首行 `# lean-team ledger — plan: <路径>`。这是 M/L 唯一落盘的交接文件——不写 `task-N-brief.md`、`report.md`、diff 包
3. **ledger 是恢复地图**：有 `Task N: complete` 行的任务绝不重派（会话压缩后信 ledger + git log，不信记忆）。每任务一行，另记 `Mechanical:` / `Gate-unavailable:` / `Ruling:`
4. 读 plan 一次，todo 每任务；L 级做 preflight 冲突扫描（任务间矛盾、plan 与约束矛盾），发现即裁决记入 ledger——同一遍扫描顺带算出 **lane 切分**：文件域互不相交且无依赖边的任务各成一条 lane，拿不准就串行

## 第 2 步：批次循环（M/L）

**批次** = 一个或多个同文件域/同形状的任务，交给一个 implementer。一个批次 = 一次 implementer 派发 → controller 门禁 → 一次批次评审。绝不「每任务一评 + 同代码再来一次全分支评」。

1. 记本批 `BASE=$(git rev-parse HEAD)`；每个任务的文本留作**逐字贴进派发 prompt** 的需求（派发 prompt 是唯一需求源，不落 brief 文件）
2. 为本批派**一个** implementer（模板 `references-CN/implementer-prompt.md`）：所有任务需求逐字贴（编号，每任务一类提交）+ 前置任务接口 + 全局约束 + `worker.md` 路径。kickoff 首行：`开工前先读 <lean-team 技能目录>/worker.md，再开始任务。` **绝不粘贴历史**
3. 以 implementer 最终回复的第一行（`STATUS | commits | tests | findings`）定分支（DONE → 门禁；其余按约处理），简明正文含测试证据，一并传给 reviewer。**回复即报告，不落 report 文件**
4. **确定性门禁是每批的闸门**：controller 把构建/测试/类型检查/lint（Java 分支：PIT / CRAP / dryer / smoke，按需）用**一条 Bash 串联**跑完，只看退出码汇总行。红 → 退回本批 fix loop，不派评审。工具缺失 → 记 `Gate-unavailable:`，**不算通过**
5. 派**一个**批次 reviewer（模板 `references-CN/task-reviewer-prompt.md`）：本批逐字需求 + `BASE` + 全局约束 + implementer 回复 + 门禁退出码；reviewer 自己跑 `git diff -U3 BASE HEAD`（**排除 lock/生成文件**）；**spec ✅（覆盖每个任务）+ 质量 ✅ 双过才算过**
6. Fix loop（≤5 轮，M：≤3 轮）：R1-3 用 SendMessage resume 原 implementer；R4-5 换新鲜 implementer；每轮 = 一次 fix + controller 复跑本批门禁（治理链：检查点之间只跑 `mvn test`，PIT / CRAP 只在下个检查点跑）+ 一次 scoped 复审（`references-CN/re-review-prompt.md`），复审跑 `git diff -U3 <prev> HEAD` 并读 fixer 回复
7. 过熔断未收敛 → controller 逐项裁决：可争议/无下游依赖 → `parked — Ruling:`；**承重**（下游要建在上面/暴露 plan 缺陷）→ 裁决最小解锁改动。静默丢弃禁止
8. 验收后每任务记一行 ledger `Task N: complete`——**没有文件要删，git 历史已是记录**

## 第 2L 步：并行 lane（≥2 个互不相交文件域、跨 lane 无依赖）

**lane** = 一组任务：它碰的文件别的 lane 一个都不碰，也不依赖别的 lane 的任何任务。切分由第 1 步扫描决定；拿不准就串行。串行的第 2 步批次循环仍是默认。

1. 每条 lane 从同一 base 各开一个 worktree（`.worktrees` 须已按 lean-worktree 确认 git-ignored）：`git worktree add .worktrees/lane-<x> -b lane/<plan>-<x> $(git rev-parse HEAD)`
2. **所有 lane 的 implementer 并发派发——一条消息里每条 lane 一个 Agent 调用，后台跑。** 每个 kickoff 带自己的绝对 `{workdir}`（`只在这个目录工作，绝不碰其他 worktree`）、本 lane 任务逐字文本、独占文件域、`worker.md` 首行。一条 lane 一个 implementer——同一 worktree 里绝不两个写者
3. 收齐所有 lane 回复（同一首行契约）。**并发**跑各 lane 的门禁批次——一条消息里每条 lane 一次 Bash 调用；每条 lane 的构建目录各自独立。红 lane 在整合前回**自己的 worktree** 内跑 fix loop
4. **整合只由 controller 做且串行**：按依赖顺序逐 lane `git cherry-pick <base>..<lane-tip>`，cherry-pick 前记 `PREV=$(git rev-parse HEAD)`、后记 `POST=$(git rev-parse HEAD)`。冲突退回该 lane 的 implementer（resume，给冲突文件与目标）——绝不由 controller 手工解语义冲突。整合完在 `POST` 上跑一次门禁批次
5. **评审扇出（只读）**：每条 lane 一个 reviewer，同一条消息并发派发，各带本 lane 逐字需求 + `BASE=<PREV_i>` + `HEAD=<POST_i>` + 本 lane 回复与门禁退出码。绝不在按 lane 评审之外再叠一次全分支评审——同一份代码绝不评两遍
6. 所有 lane 的 findings 合并成**一波 fix**（完整清单给一个 fixer，在整合后的线上）+ 一次 scoped 复审 + 一次门禁复跑
7. 验收后每任务记一行 `Task N: complete`，另记一行 lane：`Lane <x>: <branch> tasks <N..M> PREV..POST <a..b>`

只读扇出在 lane 之外也允许：互不相交 range 或模块的独立评审/扫描放一条消息里并发跑。

## 第 3 步：终审（有条件——绝不重复评同一份 diff）

批次评审已覆盖它所辖的整个 commit range；同一份 diff 绝不评两遍（实跑里 Task 3 review 与全分支 review 相隔 9 秒）。只有在最后一次批次评审之后又有新代码落地、且没有治理链终审覆盖时，才做一次全分支评审（`git diff -U3 $(git merge-base <base> HEAD) HEAD`）——Java 治理链的第 8 步终审就是这一步。**Critical / Important 的 findings** → 只派一波 fix（完整清单给一个 fixer）+ 一次 scoped 复审 + 一次门禁复跑。**Minor 默认 `parked — Ruling:`**（每条带「错了的代价」，第 4 步列给用户）：不换 fix 轮次、不换门禁复跑——实跑里一个 Minor 修复换掉 16.8 分钟和两次全量 PIT。残余按熔断规则裁决，承重的留给用户。

## 第 4 步：收尾

穷举 ledger 里所有 `Ruling:` 条目（每条带"错了的代价"）列给用户——这是代做的决定到达用户的唯一通道。然后进 lean-finish。

## Red Flags

| 念头 | 现实 |
|------|------|
| "我自己改快，派遣是开销" | controller 修复跳过评审。派 implementer |
| "这只是机械修补，我顺手改了" | 只有不改行为且工具可复现的才算；须在 reviewer 看 diff 前落盘并记 ledger |
| "需求太长，让 subagent 读整个 plan" | 精确值逐字贴进派发 prompt。读全 plan 是 42k 字符事故的根源 |
| "再修一轮就会收敛" | 过熔断不收敛 = 结构性失败。裁决 |
| "这个小问题明显是误报，扔掉" | 只在熔断处裁决，且每条都是 ledger 条目 |
| "ledger 记账是开销" | 每任务一行是唯一抗压缩锚点；没有 ledger 的 controller 把已完成任务整个重派过 |
| "内联交接会丢证据" | worker 最终回复即报告，`git log`/`git diff` 是记录；需要扛过压缩的只有那一行 ledger |
| "implementer 自己派了个评审，白赚的" | 重复评审席位。批次评审是唯一的门 |
| "每任务评一次，再全分支评一次更保险" | 一次批次评审已覆盖整段 commit range；同一份 diff 评两遍纯浪费。门禁先挡，每批只评一次 |
| "评审和门禁一起跑" | 门禁是每批的闸门：红门禁直接退回 fixer，不花评审轮次 |
| "一条命令一次 Bash 调用" | 一次验证用 `&&` 串成一条调用；`-q`、长日志写文件、只回 `tail` 与退出码 |
| "把通用规则每轮贴进 kickoff" | 通用规则只在 `worker.md` 写一份；kickoff 首行指向它 |
| "同时派几个 implementer 到同一个 worktree" | 同一 worktree 两个写者会互相覆盖、抢 index 锁。写并发只在各自 lane worktree 里 |
| "lane 自己合并接着干就行" | 整合只由 controller 做（串行 cherry-pick），整合后门禁和 lane range 记账也归它 |
| "只读活也开个 worktree" | 评审与扫描不写盘——一条消息里按不相交 range 扇出；只有写者需要 worktree |
| "趁第一个 reviewer 忙，再来一个看同一段 range" | 同一份 diff 绝不去看两遍。并行评审各看互不相交的 lane range，最后合并成一波 fix |
| "同一个模块里 PIT 和 crapper 同时跑" | 写同一构建目录的门禁串在一条 Bash 链里；只有互不相交的模块才并发 |
| "终审的 Minor 不贵，顺手修了" | Minor 默认 `parked — Ruling:`（带错了的代价）。实跑里一个 Minor 修复换掉 16.8 分钟、一次合并提交和两次全量 PIT |
| "改一点就重跑一遍 PIT" | 变异门禁只在检查点跑（A / B / C 外加一次确认复跑）；小修与补测攒到下一个检查点。检查点之间只跑测试 |
