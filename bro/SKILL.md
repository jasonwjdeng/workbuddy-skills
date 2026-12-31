---
name: bro
description: 把 agent 刚发出的上一条回复用平实人话重述一遍，去掉术语和冗长表述，不新增事实、不查代码、不改文件。触发词：/bro、说人话、这说的是啥、太术语了、换成人话再说一遍、刚才那段什么意思。对齐开工前目标请用 /in-your-own-words；清理写作中的 AI 腔请用 /unslop。
invocation: user
disable-model-invocation: true
agent_created: true
---

# Bro — 把上一条回复重说成人话

复述 agent 刚发出的上一条回复：不用术语，说得更简单、更连贯，像一个人对另一个人说话。

移植自 pstack 的 `bro` skill（v0.15.51），是 pstack 里最短的一个技能，正文只有一句话。它不新增事实、不查代码、不改文件，只做表达降维。

## 用法

- 输入是 agent 的上一条回复，输出是同一内容的人话版本。
- 保留原有结论、限定条件与不确定性，只换说法，不增删信息。
- 整条提示打 `/bro` 即可，不需要附加参数。

## 与相邻命令的分工

| 命令 | 复述对象 | 时机 |
|---|---|---|
| `/in-your-own-words` | 用户想达成的目标与要解决的问题 | 开工前 |
| `/bro` | agent 刚发出的上一条回复 | 读不懂时 |
| `/unslop` | 任意文本中的 AI 表达痕迹 | 成稿后 |

pstack 原版的 `/ketchup`（汇报进展与待决项）明确复用 `/bro` 的语气，本机未移植。

原版提示词：

> Restate your last message. Stop using jargon and speak coherently. State it more simply and concisely, like one human talking to another.
