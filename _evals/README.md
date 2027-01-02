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
node --test ~/.workbuddy/skills/_evals/test/run-evals.test.js                  # 17 个单元/冒烟测试
```

退出码：`0` 通过，`1` 评测失败，`2` 用法错误。

其它选项：`--skills-dir <dir>`（对 `~/.workbuddy/skills-backup/...` 快照跑对比）、`--cases-dir <dir>`、`--baseline <file>`、`--mirror` / `--no-mirror`（强制开/关中英双胞胎隔离；默认自动探测，只有目录里同时存在 `-CN` 双胞胎时才启用）、`--json`。

## 目录

```
_evals/
├── run-evals.js            CLI
├── baseline.json           rank-1 棘轮：{ min_rank1, updated, positives, rank1 }
├── lib/
│   ├── frontmatter.js      SKILL.md frontmatter 读取（引号/冒号/块标量/CRLF）
│   ├── tokenizer.js        英文词干化 + 中文二元组分词 + TF‑IDF 排序 + 语言判定
│   └── evaluate.js         纯逻辑：覆盖检查、正/负例、碰撞检测、rank-1 下限
├── cases/<skill>.json      10 个 lean-* + 7 个 model 工具技能（deslop/crapper/dryer/mutator/x-tweet-fetcher/yuque-lakebook-parse/english-speaking-coach）
└── test/run-evals.test.js  node:test 单元/冒烟测试
```

## 检查项

| 检查 | 规则 |
|---|---|
| 目录契约 | `name` == 目录名；`invocation` 必填且为 `model`/`user`；`user` 必带 `disable-model-invocation: true`，`model` 不得带；description ≤ 1024 字符；`../` 链接可解析；反引号 `/命令` 必须指向已装技能（否则 warning） |
| 覆盖 | 每个 `lean-*` skill 必须有 `cases/<name>.json`；case 的 `skill_name` 必须等于文件名；至少 3 正例 + 2 负例；有 case 的非 `lean-*` 技能同样受检 |
| 提示词质量 | 正例 prompt 的 token 有 ≥90% 直接来自 description 时 warning（防止把触发词整句抄进 case）；≥4 个 token 才判 |
| 盲区提示 | 合并成一条 warning 列出「`invocation: model` 但没有 case」的技能 |
| 正例 | prompt 必须让目标 skill 排进 `top_k`（默认 3）且得分 > 0。只有排 #1 才计入 rank‑1 率；落在 top_k 内但非 #1 会以 `·` 列出并扣 rank‑1 |
| 负例 | 目标 skill 不得排 #1（防描述过宽）。若带 `owner`，则该 `owner` 必须排在目标之前且得分 > 0（防止「两边都没命中」的空过） |
| 碰撞 | 目录内任意两两 description 余弦 ≥ 0.75 报错，≥ 0.50 警告 |
| 棘轮 | rank‑1 率低于 `baseline.json` 的 `min_rank1` 报错 |

参与**竞争**的是 `~/.workbuddy/skills/*/SKILL.md` 全部 42 个 skill（均带可读 description）。`lean-*` 强制要 case；其它 model 技能可选补 case（补了就以同样严格度受检），没有 case 的 `invocation: user` 技能（design-doc、unslop、bro…）和本地私有技能作为干扰项/负例 owner 参与。

## 与上游不同的两点适配

1. **中文分词**：英文走上游同款流程（停用词、轻词干、别名折叠 `configs→configuration`）；CJK 按**二元组**（`c:调研`、`c:查一`）入词表，并过滤 `怎么/帮我/一下/这个/处理` 这类提问填充词。中英混写（`修复bug`）两路都切。
2. **中英双胞胎隔离（mirror twins，默认自动探测）**：早期目录曾同时安装 `lean-debug-CN`（中文描述）和 `lean-debug`（英文描述）两个独立 skill，纯词法下中文 prompt 带英文借词会误触发英文版，因此按 prompt 语言（CJK 字符占比 ≥ 20% 判为中）只让同语言的一半参与 `lean-*` 竞争。合并后目录里已没有双胞胎，但隔离若继续生效，中文 prompt 会把所有英文描述的 `lean-*` 整体踢出竞争（`--explain` 会显示 mutator 排 #1 而不是 lean-debug）。所以 `--mirror` 改为默认 `auto`：仅当 `hasMirrorTwins()` 检测到存在 `-CN` 孪生时才开启，可用 `--mirror` / `--no-mirror` 强制。

## case 文件格式

```json
{
  "skill_name": "lean-review",
  "language": "en",
  "trigger": {
    "positive": [
      { "prompt": "I'm done, review my changes before commit", "top_k": 3 }
    ],
    "negative": [
      { "prompt": "write a design doc for the team review: FR, NFR, rollout and rollback", "owner": "design-doc" }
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
5. 描述是跨 agent 共享的：`~/.agents/skills`、`~/.pi/agent/skills`、`~/.claude/skills`、`~/.dsh/skills`、`~/.copilot/skills`、`~/.codebuddy/skills`、`~/.config/opencode/skills` 都是软链，改 `~/.workbuddy/skills/<name>/SKILL.md` 即同步生效（`scripts/sync-agent-skills.sh`）。

## 当前基线（2027-01-02）

- 42 skills（33 个受 git 跟踪 + 9 个 gitignore 私有；10 个 `lean-*` target）/ 17 case files / 91 正例 + 54 负例：**145/145 通过，0 error，1 warning**
- **rank‑1 = 91/91 = 100%**，`baseline.json: min_rank1 = 100`，并记录 `skills_count: 42` 用作目录漂移告警
- 唯一 warning：11 个 model-invoked 技能没有 case —— 9 个 gitignore 私有技能（hk-annual-report-pdf-extract、lynxce-daily-trending、mx-stocks-screener、selfcontained-html-report、smartedu-download、stock-thesis-update、token-consumption-monitor、token-usage、token-usage-tracker）不入库，给它们写 case 会随技能被移除而变成悬空错误，故留作提示；受跟踪的 `human-writing`、`pdf-digest` 暂未补 case
- 中文版内容保留在各 skill 的 `SKILL-CN.md`（不注册为独立技能）；2026-12-31 起 `lean-*` 的 `SKILL.md` 已补中文口语正例（含用户日常会说的英文借词）
- 沿革：首次跑通时是 99/102 = 97%，3 条 `deep dive` 类 `lean-research-CN` 正例（`查一下目前主流的向量数据库怎么选型，做个 deep dive`、`research 一下 PE 分位数据各家为什么算出来不一样`、`deep dive into vector database pricing`）全部输给本地安装的 `deep-research-engine`——它名字里 literally 有 `deep` + `research`，词法上天然占住这两个分词，属真实目录重叠。该 skill 随后从 `~/.workbuddy/skills` 移除（它本就在 `.gitignore` 里、不在本仓库），3 条立刻回到 #1，基线随之刷新为 100%。3 条 case 的 `note` 保留这段历史，prompt 留作回归用例。

## 本轮评测发现并已修的 description 缺口（2026-12-29，中文版现已合并为 `SKILL-CN.md`）

备份在 `~/.workbuddy/skills-backup/20261229-evals/`（4 个整目录 + `lean-design.description.orig.txt` 原文行）。只动了 description，正文未改：

| skill | 发现 | 改动 |
|---|---|---|
| `lean-debug`（中文版） | 「接口超时 / 启动失败」类 prompt 零命中（描述只有「测试失败、构建失败」） | 场景加「接口超时、启动失败、请求异常」，触发词加「超时」 |
| `lean-tdd`（中文版） | 「test first：…」零命中（英文版有 `test first`，中文版没有） | 中文触发词补 `test first` |
| `lean-research`（中文版） | 「尽调」「结论」「选型」对不上（描述是「尽职调查」，二元组切不出「尽调」）；"deep dive/选型" 输给 deep-research-engine | 加「明确结论」「适用行业分析、竞品对比、选型调研、尽调」及触发词「尽调、深度研究」 |
| `lean-research` | "competitive landscape" 被 deslop 的 `AI` 抢；"vendor" 对不上 | 加 "structured research report"、"industry analysis, competitive landscape, vendor comparison, market and company research" |
| `lean-design`（中文版） | 「需求」类 prompt 输给 design-doc（其描述高密度出现「需求/方案」） | 「批量澄清」→「批量需求澄清」 |

## 局限

- 纯词法，判不了同义改写（「跑不通」≈「报错」）和否定（「不用团队」）；同义改写多的 prompt 会失真，因此 case 尽量覆盖「触发词直说」和「自然口语」两类句式，失分时先看 `--explain`。
- Tier‑3 行为评测（headless agent 实跑 + 判分）未搬：成本是 token 且依赖具体宿主 CLI。本目录只做确定性 Tier‑1（schema/覆盖，内嵌在 evaluate 里）和 Tier‑2。
- 中英文内容已合并到同一 skill 目录，但只有英文 `SKILL.md` 注册为技能；中文 prompt 的触发评测不在本套件范围内。
- 覆盖是硬性的只有 `lean-*`；模型可自动触发的其它技能通过 `cases/<name>.json` 按需纳入（目前补了 7 个工具/流程技能），未写的只给一条汇总 warning，不代表它们没有描述问题。
- `invocation: user` 的技能在宿主侧不会被自动触发，但词法评测仍把它们放进候选池（宿主门禁不在本套件建模范围内）；遇到这类技能靠前抢分时先看它是否是 `disable-model-invocation`。
