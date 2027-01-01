---
name: technical-writing
description: 分层技术写作标准，入口只做选层与结构：Diátaxis 四模式（结构层）；英文表达层（Google 开发者文风、STE 受控语言、Global English 消歧）在 references/en.md；中文表达层（排版、句式、术语、标题结构 + 可运行的检查器）在 references/zh.md。触发词：/technical-writing、写文档、改 README、写 RFC、写 PR 描述、写 commit message、评审技术文档、写中文文档、改中文 README、写中文设计文档、这条写得太绕。
invocation: user
disable-model-invocation: true
agent_created: true
---

# Technical writing — 分层技术写作标准

让疲惫的工程师第一遍就看懂。

移植自 pstack 的 `technical-writing` skill（v0.15.51）。英文规则原文拆到 [`references/en.md`](references/en.md)，中文层在 [`references/zh.md`](references/zh.md)，语言无关的结构层留在本文件。

## 先选层

| 文档语言 | 读哪份 | 交付检查 |
|---|---|---|
| 英文 | [`references/en.md`](references/en.md) | 对照 `unslop` 清单自查 |
| 中文 | [`references/zh.md`](references/zh.md) | 跑 `scripts/check_zh.py`，error 清零 |
| 中英双语 | 两份都读；术语表两边对齐，一个概念在两种语言里各只有一个名字 | 中文侧跑检查器 |

- 中文的 PR 描述与 commit message 也走中文层；仓库惯例是英文就写英文。
- 英文的 PR 描述与 commit message 走 en.md 的 Voice and repo specifics。

## 结构层：先定模式（Diátaxis）

One document, one mode. Don't mix modes. Split and link instead.

- **Tutorial: learning by doing.** Say what the learner will build. Every step produces a visible result, and you say what they should see. Explanation gets one clause and a link.
- **How-to: steps to a goal.** Solve the reader's problem. Assume competence. Action only. Allow forks. Name the guide by the task.
- **Reference: facts for lookup.** Only describe. Be dry, complete, and sure. Mirror the structure of the thing described.
- **Explanation: understanding and why.** One bounded topic. Give context: design decisions, history, constraints, alternatives. Opinion is allowed here and nowhere else.

中英文文档都先按这四条定模式，再进对应的表达层。

## 资源

- [`references/en.md`](references/en.md) — 英文表达层：用词、句子节奏、Google 开发者文风、STE 受控语言、Global English 消歧、仓库与声音约定（unslop、PR、commit、代码缩进）。
- [`references/zh.md`](references/zh.md) — 中文层：继承与失效对照、排版、句式、术语、标题与结构、改写示例。
- [`scripts/check_zh.py`](scripts/check_zh.py) — 中文检查器，零依赖。`python3 "$HOME/.workbuddy/skills/technical-writing/scripts/check_zh.py" <file.md>`；error 是排版标点的客观错误，必须清零；warning 是用词句式建议，逐条判断；`--strict` 把 warning 也算失败，`--json` 输出机器可读结果。
- [`tests/test_check_zh.py`](tests/test_check_zh.py) — 检查器回归测试；改检查器前先补失败用例，跑 `python3 -m unittest discover -s tests`。

## 本地适配

- 英文层里的 **unslop** 引用在本机已成立：[`unslop`](../unslop/SKILL.md)。英文词表只服务英文；中文 AI 腔清单在 unslop 的 [中文层](../unslop/references/zh.md)，本文 [zh.md](references/zh.md) 与检查器里的词表是文档场景的快捷子集。
- STE 受控语言部分与本机 [`ak-output-ladder`](../ak-output-ladder/SKILL.md) 的第一级（ASD-STE100）同源；中文只有句法纪律（一句一动作、条件前置、一词一义），没有受控词汇表。
- 写设计文档时与 [`design-doc`](../design-doc/SKILL.md) 组合：后者管结构与评审流程，本技能管句段与文风。
