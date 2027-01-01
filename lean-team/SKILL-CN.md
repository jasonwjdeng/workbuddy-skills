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
3. **不传模型参数——worker 继承父 agent 的模型**——派发只带内联需求与共享契约，不带模型设定。将来若真需要按角色分模型，写成一份每个 worker 开工前都读的共享契约文件（pstack 的 `worker.md` 做法），不在每次派发时传参。

## 第 0 步：执行分级（先宣布，可否决）

- **S（1-2 个机械任务）→ 不起团队**：controller 内联执行（lean-tdd + lean-review 自检），零派遣、零落盘——不建 `.lean-team/`、不写 brief/report/ledger，需求与证据留在会话里
- **M（3-8 个任务）→ 批量模式**：按形状分组（同类小改动合并），**一批一个 implementer + 一个 reviewer**，内联交接 + 一行 ledger
- **L（8+ 任务或高风险）→ 完整循环**：内联任务需求 → implementer → 双阶段评审 → fix loop，一行 ledger

拿不准取轻的一档；中途规模失控可升档。

## 组合链

- **Java 治理链**——分支已有改动时，把 deslop → mutator → dryer → crapper → 评审 当作一条任务链：`references-CN/java-governance-chain.md`。门禁由 controller 跑，改代码一律派发。

## 第 1 步：Setup（M/L）

1. lean-worktree 建隔离（main 上开工须用户同意）
2. 工作区 `.lean-team/<plan 名>/`（确认 git-ignored）：ledger `progress.md` 首行 `# lean-team ledger — plan: <路径>`。这是 M/L 唯一落盘的交接文件——不写 `task-N-brief.md`、`report.md`、diff 包
3. **ledger 是恢复地图**：有 `Task N: complete` 行的任务绝不重派（会话压缩后信 ledger + git log，不信记忆）。每任务一行，另记 `Mechanical:` / `Gate-unavailable:` / `Ruling:`
4. 读 plan 一次，todo 每任务；L 级做 preflight 冲突扫描（任务间矛盾、plan 与约束矛盾），发现即裁决记入 ledger

## 第 2 步：任务循环（L 级；M 级按批执行同流程，熔断降为 3 轮）

1. 记 `BASE=$(git rev-parse HEAD)`；任务全文留作**逐字贴进派发 prompt** 的需求（派发 prompt 是唯一需求源，不落 brief 文件）
2. 派 implementer（模板 `references-CN/implementer-prompt.md`）：内联任务需求逐字贴 + 前置任务接口 + 全局约束 + 共享契约路径（如有）。**绝不粘贴历史**
3. 以 implementer 最终回复的第一行（`STATUS | commits | tests | findings`）定分支（DONE → 评审；其余按约处理），简明正文含测试证据，一并传给 reviewer。**回复即报告，不落 report 文件**
4. reviewer 直接跑 `git diff -U3 BASE HEAD`（**排除 lock/生成文件**）；超阈值先给 `git diff -U3 --stat BASE HEAD` 让 reviewer 点名。**不生成 diff 包文件**
5. 派 task-reviewer（模板 `references-CN/task-reviewer-prompt.md`）：给同一份逐字需求 + `BASE` + 全局约束 + implementer 回复；**spec ✅ + 质量 ✅ 双过才算过**
6. Fix loop（≤5 轮）：R1-3 用 SendMessage resume 原 implementer；R4-5 换新鲜 implementer（新 agent、全新上下文）；每轮 = 一次 fix + 一次 scoped re-review（`references-CN/re-review-prompt.md`），复审跑 `git diff -U3 <prev> HEAD` 并读 fixer 回复
7. 5 轮未收敛 → controller 逐项裁决：可争议/无下游依赖 → `parked — Ruling:`；**承重**（下游要建在上面/暴露 plan 缺陷）→ 裁决最小解锁改动。静默丢弃禁止
8. 验收后 ledger 记一行 `Task N: complete`——**没有文件要删，git 历史已是记录**

## 第 3 步：终审（M/L 必做）

`git diff -U3 $(git merge-base <base> HEAD) HEAD` 生成全分支 package，一次派遣。有 findings → **只派一波 fix**（完整清单给一个 fixer，不是一个 finding 一个）+ 一次 scoped 复审；残余按熔断规则裁决，承重的留给用户。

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
| "implementer 自己派了个评审，白赚的" | 重复评审席位。任务评审是唯一的门 |
