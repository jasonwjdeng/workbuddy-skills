---
name: unslop
description: 按稳定编号的 AI 腔模式清单扫描并改写中英文文本，保留原意与语气；英文清单在 references/en.md（编号 3–33），中文清单在 references/zh.md（编号 Z01–Z19）并配有可运行的扫描器。可单独用于 /unslop，也被 technical-writing 等写作技能引用为模式目录。触发词：/unslop、去 AI 味、去掉 AI 腔、把这段英文改得像人写的、把这段中文改得像人写的、清掉套话和破折号、去掉客服腔。清理 Java/Python 代码 diff 里的 AI slop 请用 deslop。
invocation: user
disable-model-invocation: true
agent_created: true
---

# Unslop — AI 腔模式清单

扫描模式，然后改写。保留原意，匹配目标语气。

移植自 pstack 的 `unslop` skill（v0.15.51）。**规则编号是稳定 ID，其他技能与本地笔记直接引用这些编号；删除规则会留下空号，不要重排。**

## 先选语言

| 文本语言 | 读哪份 | 怎么扫 |
|---|---|---|
| 英文 | [`references/en.md`](references/en.md)，编号 3–33 | 按清单人工扫，无脚本 |
| 中文 | [`references/zh.md`](references/zh.md)，编号 `Z01`–`Z19` | `scripts/slop_zh.py` |
| 中英混排 | 按句子语言各自走一份 | 中文段落跑扫描器 |

- 英文编号是数字，中文编号是 `Z` 开头，两套互不占用。
- 语言无关的格式与结构条目对中文同样成立：9、10、11、14、15、16、18、22、23、25、27、28、29、30、33。中文专属对应见 zh.md 第四节。
- 中文排版（中英文空格、全角标点、斜杠、复数后缀）不归本技能，归 [`technical-writing` 中文层](../technical-writing/references/zh.md)。

## 资源

- [`references/en.md`](references/en.md) — 英文清单，pstack 原文照录。
- [`references/zh.md`](references/zh.md) — 中文清单 `Z01`–`Z19`、词表、与英文编号的对照、改写原则。
- [`scripts/slop_zh.py`](scripts/slop_zh.py) — 中文扫描器，零依赖。`python3 "$HOME/.workbuddy/skills/unslop/scripts/slop_zh.py" <file>`；命中退出码 1，无命中 0，文件不存在 2；`--json` 输出机器可读结果。
- [`tests/test_slop_zh.py`](tests/test_slop_zh.py) — 扫描器回归测试；改词表或正则前先补失败用例，跑 `python3 -m unittest discover -s tests`。

## 本地适配

- 词表只服务对应语言：英文词表不套中文，中文词表不套英文。
- 与 [`deslop`](../deslop/SKILL.md) 分工不变：`deslop` 管 Java/Python 代码 diff 里的旁白注释、死代码与过度包装；`unslop` 管文档、回复与写作里的表达模式。
- 与 [`technical-writing`](../technical-writing/SKILL.md) 组合：后者要求对其触及的每篇文档套用本技能。英文文档走 `technical-writing` 英文层 + 本技能英文清单；中文文档走 `technical-writing` 中文层 + 本技能中文清单。
