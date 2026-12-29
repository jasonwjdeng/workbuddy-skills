# Skill routing evals（lean 系列触发评测）

借鉴 [addyosmani/agent-skills](https://github.com/addyosmani/agent-skills) 的 Tier‑2（确定性、零依赖、可进 CI）路由评测，为本机 `~/.workbuddy/skills` 的中英双语目录做了适配。它回答两个问题：

1. **描述里有没有用户真会说的词**——正例 prompt 能否让对应 skill 排进 top_k；排到 #1 的比率是被 ratchet 盯住的指标。
2. **两个 skill 是否在抢同一批词**——负例 prompt 的 `owner` 必须压过本 skill；任意两份 description 不能近似重复。

它是**词法代理**（TF‑IDF 余弦，对 name 加权 2× + description），不是语义模型。测失败通常意味着「改 description」，偶尔意味着「这条 prompt 本身在词法上就有歧义」。上游说明：[evals/README.md](https://github.com/addyosmani/agent-skills/blob/main/evals/README.md)。

## 快速开始

```bash
node ~/.workbuddy/skills/_evals/run-evals.js              # 跑全量（会读 baseline.json 的 rank-1 下限）
node ~/.workbuddy/skills/_evals/run-evals.js --verbose    # 附每个 skill 的正/负例通过表
node ~/.workbuddy/skills/_evals/run-evals.js --explain "这个 bug 帮我修一下"   # 看单条 prompt 的排名与命中的词
node ~/.workbuddy/skills/_evals/run-evals.js --update-baseline                 # 把当前 rank-1 写入 baseline（有 error 会拒绝）
node ~/.workbuddy/skills/_evals/run-evals.js --min-rank1 95                    # 临时覆盖下限
node --test ~/.workbuddy/skills/_evals/test/run-evals.test.js                  # 13 个单元/冒烟测试
```

退出码：`0` 通过，`1` 评测失败，`2` 用法错误。

其它选项：`--skills-dir <dir>`（对 `~/.workbuddy/skills-backup/...` 快照跑对比）、`--cases-dir <dir>`、`--baseline <file>`、`--no-mirror`（关闭中英双胞胎隔离，见下）、`--json`。

## 目录

```
_evals/
├── run-evals.js            CLI
├── baseline.json           rank-1 棘轮：{ min_rank1, updated, positives, rank1 }
├── lib/
│   ├── frontmatter.js      SKILL.md frontmatter 读取（引号/冒号/块标量/CRLF）
│   ├── tokenizer.js        英文词干化 + 中文二元组分词 + TF‑IDF 排序 + 语言判定
│   └── evaluate.js         纯逻辑：覆盖检查、正/负例、碰撞检测、rank-1 下限
├── cases/<skill>.json      20 个 lean-* 各一份（10 中文 + 10 英文）
└── test/run-evals.test.js  node:test 单元/冒烟测试
```

## 检查项

| 检查 | 规则 |
|---|---|
| 覆盖 | 每个 `lean-*` skill 必须有 `cases/<name>.json`；case 的 `skill_name` 必须等于文件名；至少 3 正例 + 2 负例 |
| 正例 | prompt 必须让目标 skill 排进 `top_k`（默认 3）且得分 > 0。只有排 #1 才计入 rank‑1 率；落在 top_k 内但非 #1 会以 `·` 列出并扣 rank‑1 |
| 负例 | 目标 skill 不得排 #1（防描述过宽）。若带 `owner`，则该 `owner` 必须排在目标之前且得分 > 0（防止「两边都没命中」的空过） |
| 碰撞 | 目录内任意两两 description 余弦 ≥ 0.75 报错，≥ 0.50 警告 |
| 棘轮 | rank‑1 率低于 `baseline.json` 的 `min_rank1` 报错 |

参与**竞争**的是 `~/.workbuddy/skills/*/SKILL.md` 全部 38 个 skill（37 个有可读 description）。只有 `lean-*` 需要自己的 case；其它 skill（design-doc、deslop、crapper、deep-research-engine…）是干扰项/负例 owner。

## 与上游不同的两点适配

1. **中文分词**：英文走上游同款流程（停用词、轻词干、别名折叠 `configs→configuration`）；CJK 按**二元组**（`c:调研`、`c:查一`）入词表，并过滤 `怎么/帮我/一下/这个/处理` 这类提问填充词。中英混写（`修复bug`）两路都切。
2. **中英双胞胎隔离（mirror twins）**：本目录同时装了 `lean-debug`（中文描述）和 `lean-debug-en`（英文描述），语义完全相同。纯词法里，一句中文 prompt 只要带一个英文借词（`worktree`、`review`、`diff`），就会顺着共享的 ASCII 词跑进英文版导致翻盘。所以默认按 prompt 语言（CJK 字符占比 ≥ 20% 判为中）**只让同语言的那一半参与 `lean-*` 竞争**；非 `lean-*` 的 skill 两种语言都参与。`--no-mirror` 可关闭——关掉后当前目录的结果是 90% / 2 error（9 条正例被 `-en` 双胞胎抢走，例如「test first：…」把 lean-tdd 挤到 #6），这就是隔离存在的理由。

## case 文件格式

```json
{
  "skill_name": "lean-review",
  "language": "zh",
  "trigger": {
    "positive": [
      { "prompt": "我做完了，提交前帮我检查一下有没有问题", "top_k": 3 }
    ],
    "negative": [
      { "prompt": "帮我评审一下这份团队 Design Doc，看看方案有没有漏洞", "owner": "design-doc" }
    ]
  }
}
```

- `language`、`note`（写个例备注）是给人看的，评测不读。
- `prompt` 写**用户真会打出来的话**，不要为了过测把 description 的触发词原样抄进去——那样测的就是抄写能力。
- 负例别把目标 skill 的触发词写进去（如给 lean-team 写负例「不用起团队」）——词法代理读不懂否定词，这是 prompt 的问题不是 skill 的问题。

## 失败时怎么办

1. 跑 `--explain "<失败的 prompt>"`，看是谁抢了 #1、靠哪些词抢的。
2. `shares no vocabulary` / 排不到 #1 → **补 description**：把用户真在说的那个词加进去（同义触发词、适用场景、缩写），尽量放在「触发词：…」或「Use for …」句里，别堆砌。
3. `ranked #1 for a negative prompt` / `does not outrank` → 两个 skill 描述重叠。改更窄的那个，或把负例改成语义上更明确属于 owner 的说法；若确实是同一件事的两个 skill（见下），需要人决定归属。
4. 改完重跑；率掉了就 `--update-baseline` 显式接受新基线（`--force` 才允许带 error 写基线）。
5. 描述是跨 agent 共享的：`~/.agents/skills`、`~/.copilot/skills` 是软链，改 `~/.workbuddy/skills/<name>/SKILL.md` 即同步生效。

## 当前基线（2026-12-29）

- 38 skills（20 个 target）/ 20 case files / 102 正例 + 80 负例：**182/182 通过，0 error，0 warning**
- **rank‑1 = 99/102 = 97%**，`baseline.json: min_rank1 = 97`
- 3 条未拿 #1（都在 top‑3 内，均在 `lean-research` / `lean-research-en`）：
  - `查一下目前主流的向量数据库怎么选型，做个 deep dive`
  - `research 一下 PE 分位数据各家为什么算出来不一样`
  - `deep dive into vector database pricing`
  全部输给 `deep-research-engine`（名字里 literally 有 `deep` + `research`，词法上天然占住这两个分词）。**这是真实的目录重叠**：两个调研 skill 触发语打架。可选处置：若不用它，从 `~/.workbuddy/skills` 移除/停用；若保留，接受 lean-research 在 "deep dive" 句式上排 #2，并把它们的关注点写得更分开。case 里已用 `note` 标注。

## 本轮评测发现并已修的 description 缺口（2026-12-29）

备份在 `~/.workbuddy/skills-backup/20261229-evals/`（4 个整目录 + `lean-design.description.orig.txt` 原文行）。只动了 description，正文未改：

| skill | 发现 | 改动 |
|---|---|---|
| `lean-debug` | 「接口超时 / 启动失败」类 prompt 零命中（描述只有「测试失败、构建失败」） | 场景加「接口超时、启动失败、请求异常」，触发词加「超时」 |
| `lean-tdd` | 「test first：…」零命中（英文版有 `test first`，中文版没有） | 中文触发词补 `test first` |
| `lean-research` | 「尽调」「结论」「选型」对不上（描述是「尽职调查」，二元组切不出「尽调」）；"deep dive/选型" 输给 deep-research-engine | 加「明确结论」「适用行业分析、竞品对比、选型调研、尽调」及触发词「尽调、深度研究」 |
| `lean-research-en` | "competitive landscape" 被 deslop 的 `AI` 抢；"vendor" 对不上 | 加 "structured research report"、"industry analysis, competitive landscape, vendor comparison, market and company research" |
| `lean-design` | 「需求」类 prompt 输给 design-doc（其描述高密度出现「需求/方案」） | 「批量澄清」→「批量需求澄清」 |

## 局限

- 纯词法，判不了同义改写（「跑不通」≈「报错」）和否定（「不用团队」）；同义改写多的 prompt 会失真，因此 case 尽量覆盖「触发词直说」和「自然口语」两类句式，失分时先看 `--explain`。
- Tier‑3 行为评测（headless agent 实跑 + 判分）未搬：成本是 token 且依赖具体宿主 CLI。本目录只做确定性 Tier‑1（schema/覆盖，内嵌在 evaluate 里）和 Tier‑2。
- `-en` 与中文版是镜像；跨语言的问题（中文 prompt 是否会误触发英文版）不由本评测负责。
- 只对 `lean-*` 要求覆盖；其它 skill 只作为竞争者参与，不代表它们没有描述问题。
