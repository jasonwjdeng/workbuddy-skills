---
name: unslop
description: 按稳定编号的 AI 腔模式清单扫描并改写英文文本，保留原意与语气；可单独用于 /unslop，也被 technical-writing 等写作技能引用为模式目录。触发词：/unslop、去 AI 味、去掉 AI 腔、把这段英文改得像人写的、清掉套话和破折号。清理 Java/Python 代码 diff 里的 AI slop 请用 deslop。
invocation: user
disable-model-invocation: true
agent_created: true
---

# Unslop — 英文 AI 腔模式清单

扫描下面的模式，然后改写。保留原意，匹配目标语气。

移植自 pstack 的 `unslop` skill（v0.15.51）。**规则编号是稳定 ID，其他技能与本地笔记直接引用这些编号；删除规则会留下空号，不要重排。**

## 规则清单

3. No trailing "-ing" phrases that add no fact ("highlighting...", "ensuring...").
5. No vague attributions ("experts believe"). Name the source or delete.
7. No AI vocabulary: additionally, crucial, delve, enhance, foster, landscape, pivotal, showcase, testament, underscore, vibrant.
8. Say "is" or "has", not "serves as", "stands as", "boasts", "features".
9. No "not just X, but Y". State the point.
10. Don't force ideas into threes.
11. One name per thing. Repeat it.
12. No "from X to Y" unless X and Y sit on a real scale.
13. No em dashes, en dashes, or hyphens used as dashes, and no parentheses in their place. Use a period or a comma.
14. A colon goes before a list or an example, never mid-sentence as a connector.
15. Don't bold every proper noun or acronym.
16. No bold label and colon that restates its line ("**Performance:** Performance improved..."). A bold lead-in that ends in a period and adds new detail is fine.
17. Sentence case headings.
18. No decorative emojis.
19. Straight quotes.
20. No chatbot phrases ("I hope this helps!", "Let me know if...").
22. No praise or agreement openers. Respond directly.
23. Cut filler. "In order to" becomes "to". Delete "it is important to note that".
24. One hedge at most: "may".
25. No generic conclusions. State specific plans or facts.
26. No abstract metaphor nouns: substrate, wedge, vector, nexus, primitive, harness, surface, scaffolding, paradigm, ratchet, north star, flywheel. Use the concrete word.
27. Say what it does, not how it feels. Name the mechanism or the number. Cut a sentence that could appear unchanged in another project's docs.
28. One idea per sentence. Split a sentence the reader has to reread.
29. Active voice. Name the actor unless it is unknown or doesn't matter.
30. Cut adverbs or use a stronger verb. Give the number.
31. Use the plain word: "use", not "utilize" or "leverage".
32. No metaphor, aphorism, personified code, or figurative verb where a literal phrase exists.
33. Write whole sentences with their articles and verbs. Spell out arrows and abbreviations.

## 本地适配

- 词表针对**英文**文本。中文文本不要硬套英文词表；与语言无关的格式和结构条目（9、10、11、14、15、16、18、20、22、23、25、27、28、33）仍可参照，中文专属痕迹另按中文写作规则处理。
- 与 [`deslop`](../deslop/SKILL.md) 分工：`deslop` 管 Java/Python 代码 diff 里的旁白注释、死代码与过度包装；`unslop` 管文档、回复与英文写作里的表达模式。
- 与 [`technical-writing`](../technical-writing/SKILL.md) 组合：后者明确要求对其触及的每篇文档套用本技能。
