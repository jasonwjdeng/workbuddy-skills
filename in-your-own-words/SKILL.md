---
name: in-your-own-words
description: 开工前用白话复述「你以为用户要达成的目标，以及要解决的问题」，先与目标对齐再动手，不新增事实、不查代码、不改文件。触发词：/in-your-own-words、先对齐一下目标、用你自己的话说说我要什么、我到底要解决什么问题。读不懂 agent 上一条回复请用 /bro；清理写作中的 AI 腔请用 /unslop。
invocation: user
disable-model-invocation: true
agent_created: true
---

# In your own words — 开工前复述目标

用你自己的话说出：你认为用户想达成什么目标，以及他真正要解决的问题。

移植自 pstack 的 `in-your-own-words` skill（v0.15.51）。原文只有一句话，刻意保持最短：它不是总结，也不是确认清单，而是让双方在开始之前看见同一件事。

## 用法

- 输入是当前对话里用户的诉求，输出是对目标与问题的白话复述。
- 不新增事实、不查代码、不改文件、不给方案。
- 复述完就停，等用户确认或纠偏；纠偏后以用户版本为准再开工。

## 与相邻命令的分工

| 命令 | 复述对象 | 时机 |
|---|---|---|
| `/in-your-own-words` | 用户想达成的目标与要解决的问题 | 开工前 |
| `/unslop` | 任意文本中的 AI 表达痕迹 | 成稿后 |

原版提示词：

> Restate in your own words what you think the user's goals are and what problem they're trying to solve.
