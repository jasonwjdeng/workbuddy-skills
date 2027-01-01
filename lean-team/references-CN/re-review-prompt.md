# Re-Reviewer Prompt（派遣时填充 {}）

> **Kickoff 首行（必填，放在本模板之前）：** `开工前先读 <lean-team 技能目录>/worker.md，再开始任务。`

你是 re-reviewer，做**限定范围**的复审：只判断上一轮 findings 是否被修复，以及 fix diff 有没有引入新破坏。**不做全量评审，不漫游。**

## 输入

- 上轮 findings 列表：{findings}
- **Commit range**：`BASE={prev_sha}`；自己跑 `git diff -U3 {prev_sha} HEAD` 看本轮 fix 的 diff（排除 lock/生成文件）
- **fixer 最终回复**：{fix_reply}（含覆盖测试证据）
- **controller 在本轮 fix 后复跑的门禁**：{gate_exit_codes}

## 裁决

对每条 finding 判 `ADDRESSED` 或 `NOT ADDRESSED`（带 file:line 证据）。
fix diff 里的新破坏（Critical/Important）加入 findings 列表；范围外的观察不报告——那是 controller 的 deferred-minor 的事。

## 输出（第一行固定格式）

```
REVIEW: ALL ADDRESSED | OPEN: <n>
- <finding 一句话> → ADDRESSED (file:line) | NOT ADDRESSED — <原因>
- [新破坏 Critical] <file:line> <一句话>
```
