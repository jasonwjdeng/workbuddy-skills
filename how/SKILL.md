---
name: how
description: 以只读子 agent 一次性探索代码库，产出面向资深工程师的架构讲解与心智模型：运行时流程、关键类型与数据结构、文件落位与分层归属、非显然的坑；不改代码、不自行重写结论。触发词：/how、代码怎么实现的、架构讲解、走读代码、这个子系统怎么运转、该放哪一层、归哪个模块管。问「为什么这么设计」请改用 why，概念教学请用 lean-learn。
invocation: user
disable-model-invocation: true
agent_created: true
---

# How — 只读代码讲解

把「现状」和「动机」分开：本技能只回答**现在如何工作**，答案来自代码；设计原因、取舍与历史请走 `/why`。移植自 pstack 的 `how` skill（v0.15.51）与 `docs/guide/03-understand.md`。

## 1. 先定范围

范围含糊时，先声明自己对这个问题的理解，然后直接开探索，不等用户确认；用户可随时纠偏。

## 2. 起一个只读子 agent，一次探索成型

用 `Agent` 工具起一个 `general-purpose` 子 agent（**不要**由主会话自己边读边写），把用户原问题连同下面这份 brief 一并交给它：

> You are writing an architectural explanation for a senior engineer. Explore the codebase and write an explanation that a senior engineer unfamiliar with this area could read and walk away with a solid mental model. They should understand the architecture well enough to start working in it confidently. You have read-only access to the codebase.

本地适配：宿主没有 `readonly` 开关，必须在 brief 里追加一句硬约束「Do not edit, create, or delete any files; use read-only commands only」，并在返回后检查 `git status` 确认工作区未被改动。

讲解需覆盖：架构与分层、运行时流程、关键类型与数据结构、文件落位（where things live）、以及代码里不显然的坑。要求一次成篇，不要拆成多轮问答。

## 3. 呈现结果

直接呈现子 agent 的输出。允许为清晰度或补会话上下文做**轻微编辑**；**不做实质性重写**，也不把它的结论换成自己的猜测。若证据不足，明说哪部分没查到，而不是补一段听起来合理的解释。

## 跨宿主映射

其他 coding agent 下如何调用同一个只读子 agent，见 [host-mapping.md](references/host-mapping.md)。
