# 只读探索子 agent 的跨宿主映射

`how` 的核心是「一个只读子 agent 一次探索成型」。各宿主字段不同，按下表替换：

| 宿主 | 调用方式 | 只读保证 |
|---|---|---|
| Cursor（pstack 原版） | `Task` with `subagent_type: generalPurpose`, `readonly: true` | 宿主 `readonly` 字段 |
| WorkBuddy | `Agent` with `subagent_type: "general-purpose"` | brief 中追加 `Do not edit, create, or delete any files; use read-only commands only`，返回后查 `git status` |
| Claude Code | `Agent` with `subagent_type: "Explore"` | `Explore` 保留 `Bash`，brief 中同样写明禁止编辑，并检查 `git status` |
| Codex / Copilot / OpenCode | 启动只读探索子 agent（若宿主无子 agent，则以只读模式单轮探索） | 显式禁止写操作，检查 `git status` |

英文 brief 原文保持不变，它是这个技能里唯一不能随意改写的部分。
