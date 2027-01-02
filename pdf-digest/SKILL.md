---
name: pdf-digest
description: 读取 PDF 文档并生成结构化摘要，提取核心观点、关键数据、重要表格和待回答问题。当用户上传 PDF 并要求"总结""提炼要点""梳理重点""核心观点""这份材料讲了啥""读一下这个文档""帮我快速看懂""提取表格或数据"时使用本技能。若 PDF 内容是会议记录且用户要整理成纪要，交由会议纪要技能处理；PDF 的合并、拆分等编辑操作不在本技能范围内。This skill should be used when a user provides a PDF file and asks for a summary, key takeaways, core arguments, data extraction, or a quick read of a long document. Does not handle PDF editing such as merge or split.
version: 1.2.0
display_name: PDF 总结提取
display_name_en: PDF Digest
description_zh: 长篇PDF秒变要点：一句话总结+核心观点+关键数据，每条都标页码可核对。报告、论文、合同都能快速读懂，还支持按问题定向提取。
description_en: Read long PDFs in seconds — one-line summary, core arguments and key data, every point cited with page numbers. Works for reports, papers and contracts, with targeted Q&A extraction.
disable-model-invocation: false
user-invocable: true
---

# PDF Digest

## Overview

把长篇 PDF 压缩成可读的、保留关键信息的结构化摘要。重点不是缩短文字，而是保留决策所需的观点、数据和出处。

## Quick Path（效率优先）

根据用户问法直接选模式，不要每次都走完整流程：

- **"讲了啥 / 快速看懂 / 总结一下"**：直接走快速概览，套用 `assets/summary-template.md` 的简版，一句话总结 + 3–5 条要点。
- **"核心观点 / 详细梳理 / 论文精读"**：走结构化精读，按章节输出，保留论证逻辑。
- **带具体问题**：走定向提取，只答该问题，附页码，不要全文摘要。
- **"提取表格 / 数据"**：只做数据提取，注明单位与口径。

用户未明确时默认快速概览，一次成型后追问是否需要深入。

## Workflow

### Step 1: 读取与预检

用本地 PDF 读取能力（`workbuddy-pdf`）提取文字。确认页数、是否有文字层、文档类型（论文/报告/合同/说明书）。扫描件无文字层时先说明需 OCR。

### Step 2: 生成摘要

- 先给结论再给论据，开头一句话说明"这份文档讲什么、得出什么结论"。
- 保留具体数字、时间、人名、机构名，不用"很多""大幅"等模糊词。
- 每条要点用括号标注来源页码，便于核对。
- 区分"作者观点"与"客观事实"。
- 图表用文字描述核心含义和趋势，不只说"见图"。

### Step 3: 交付与追问

按 `assets/summary-template.md` 输出。结尾给 2–3 个可深入的追问方向。

## Boundaries

- 不编造文档中不存在的数据或结论；信息不足时说明"文档中未提及"。
- 涉及合同、法律条款时，摘要仅供参考，提示核对原文。

## Resources

- `assets/summary-template.md` — 摘要输出模板（含简版与精读版）。
