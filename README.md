# workbuddy-skills

个人维护的技能（skill）集合，面向 Claude Code / Codex / OpenCode / WorkBuddy 等支持 `SKILL.md` 约定的宿主。仓库同时包含一套零依赖的技能路由评测（`_evals/`）和跨技能共享的规则源（`_shared/`）。

## 目录结构

```
skills/
├── lean-*/                 10 个个人开发流程 skill
│   ├── SKILL.md            英文版（宿主实际加载）
│   ├── SKILL-CN.md         中文版（人工阅读/对照，不注册为独立技能）
│   ├── references/         英文参考文档
│   └── references-CN/      中文参考文档
├── crapper/  dryer/  mutator/  deslop/  design-doc/
├── ak-output-ladder/  read-aloud-audio/  english-essay-rewrite/ ...
├── _shared/code-craft/     跨技能共享的规则与手法步骤卡（无 SKILL.md，非技能）
├── _evals/                 技能路由评测：case、评分器、单测、基线
├── scripts/
│   └── sync-agent-skills.sh  把受 git 跟踪的技能软链到各宿主的技能目录
└── README-java-quality.md  Java 质量治理流程说明
```

每个技能目录以 `SKILL.md` 为入口，frontmatter 包含 `name`、`description` 与调用控制。除移植自 pstack 的 10 个技能外，其余技能显式声明 `disable-model-invocation: false` 与 `user-invocable: true`（模型可自动触发，也可用 `/<name>` 手动调用；与宿主默认行为等价）。移植自 pstack 的 10 个技能按原版只声明 `disable-model-invocation: true`，仅支持 `/<name>` 手动调用，模型不会自动触发。

## 技能一览

### 开发流程（lean 系列）

| skill | 用途 |
|---|---|
| `lean-design` | 轻量设计前置：分类、批量需求澄清、一次确认后写代码 |
| `lean-worktree` | 开工前建立隔离工作区：检测 → 原生工具 → `git worktree`，跑通基线再开始 |
| `lean-implement` | 按计划逐任务实现，逐任务验证，阻塞就问 |
| `lean-team` | 用 agent 团队执行计划：主会话作 controller，按 S/M/L 派遣 implementer / reviewer |
| `lean-tdd` | 测试驱动开发：先写失败测试，再写最小实现 |
| `lean-debug` | 系统化排障：先构建能变红的反馈回路，再定位根因 |
| `lean-review` | 完成前验证与提交前评审：先跑验证拿证据，再按严重度评审 diff |
| `lean-finish` | 分支收尾：验证测试、检测环境、确认基分支、整合与清理 |
| `lean-research` | 证据优先调研：逐条引用、证据分级、可证伪条件 |
| `lean-learn` | 有状态教学工作区：摸底、最近发展区、苏格拉底式检验、间隔复习 |

典型链路：`lean-design → lean-worktree → lean-tdd → lean-review → lean-finish`；需要多人协作时可用 `lean-team` 执行计划。

### 代码质量与设计

| skill | 用途 |
|---|---|
| `crapper` | 计算 Java/Python 方法 CRAP 分数（圈复杂度 × 覆盖率风险） |
| `dryer` | 重复代码检测与治理（jscpd 三遍扫描 + Rule of Three 闸门） |
| `mutator` | 变异测试验证测试有效性（Java 用 PIT，其他用隔离副本 guard） |
| `deslop` | 清理 diff 中 AI 生成的代码 slop（旁白注释、死代码、过度包装等） |
| `design-doc` | 面向团队评审的轻量 Design Doc 编写与评审 |
| `how` | 只读探索代码库，产出面向资深工程师的架构讲解与心智模型（移植自 pstack v0.15.51，仅手动调用） |
| `why` | 从 commit 与 PR/MR 讨论追溯设计动机，引用原话、标注推断、说明记录未答（移植自 pstack v0.15.51，仅手动调用） |
| `teach` | 调用 how + why 织成按提问者节奏展开的平实讲解，渐进图示、输出即讲解本身（移植自 pstack v0.15.51，仅手动调用） |

治理链示例见 `README-java-quality.md`：`lean-tdd → [deslop → mutator → dryer → crapper] → lean-review → lean-finish`。

### 表达与写作

| skill | 用途 |
|---|---|
| `in-your-own-words` | 开工前用白话复述用户目标与要解决的问题，对齐后再动手（移植自 pstack v0.15.51，仅手动调用） |
| `bro` | 把 agent 上一条回复用平实人话重述，去术语、不增删事实（移植自 pstack v0.15.51，仅手动调用） |
| `unslop` | 按稳定编号的 AI 腔模式清单扫描并改写中英文文本（英文 3–33 / 中文 Z01–Z19 + `slop_zh.py` 扫描器）；`technical-writing` 的模式目录（移植自 pstack v0.15.51，仅手动调用） |
| `technical-writing` | Diátaxis 四模式（结构层）+ 英文表达层（Google 文风、STE、Global English）+ 中文表达层（排版、句式、术语 + `check_zh.py`）（移植自 pstack v0.15.51，仅手动调用） |
| `no-prose` | 把 agent 面向散文转成代码/类型/lint/测试，幸存文本用盲法消融判定去留（移植自 pstack v0.15.51，仅手动调用） |
| `sharpen` | 四问把任务往深里挖而非铺大，重写提示词并要求实验可决处先做原型（移植自 pstack v0.15.51，仅手动调用） |
| `reframe` | 用专业行话与邻近领域术语重写描述，8–12 个术语均需打开链接核实（移植自 pstack v0.15.51，仅手动调用） |
| `human-writing` | 活人感中文长文创作与改稿（上游 [`KKKKKhazix/human-writing`](https://github.com/KKKKhazix/human-writing) v1.2.0，MIT）；先清点材料再动笔，自带 `check_prose.py` 硬规则检查 |

组合：`/in-your-own-words` 开工前对齐 → `/technical-writing` 写作（内部调用 `/unslop`）→ `/no-prose` 精简 agent 规则；代码 diff 的 AI slop 走 `deslop`；中文长文创作走 `human-writing`（其 description 明确公文、合同、技术文档、代码与翻译不用它）。

### 效率与工具

| skill | 用途 |
|---|---|
| `ak-output-ladder` | 把主题升级为可理解介质：受控语言 → SVG 图表 → 交互网页 → 讲解视频 |
| `read-aloud-audio` | 用 macOS 语音合成把文本/Markdown 转成朗读音频（m4a） |
| `english-essay-rewrite` | 英语写作批改与正式/口语双版本改写 |
| `english-speaking-coach` | 英语朗读录音评分、纠音与跟读建议 |
| `x-tweet-fetcher` | 免登录抓取 X/Twitter 推文逐字原文、引用帖、互动数据与原图 |
| `yuque-lakebook-parse` | 解析语雀 `.lakebook` 导出文件为 Markdown/CSV |
| `pdf-digest` | 读取 PDF 并生成结构化摘要：核心观点、关键数据、表格，结论附页码可核对 |

## 安装与使用

把仓库放到宿主的 skills 目录（本机约定为 `~/.workbuddy/skills`）：

```bash
git clone git@github.com:jasonwjdeng/workbuddy-skills.git ~/.workbuddy/skills
```

部分共享文档使用 `~/.workbuddy/skills/_shared/...` 绝对路径引用；若 clone 到其他位置，请按实际路径替换，或用软链接挂载到该位置。宿主只会加载包含 `SKILL.md` 的目录，`_shared/`、`_evals/` 等非技能目录会被忽略。

### 接入各宿主（软链同步）

`scripts/sync-agent-skills.sh` 把本仓库受 git 跟踪的技能以软链挂到各 coding agent 的技能发现目录，仓库保持唯一源，改 `SKILL.md` 即时生效：

| 宿主 | 链接目录 | 说明 |
|---|---|---|
| `codex` | `~/.agents/skills` | Codex / pi / dsh 都会读的共享目录 |
| `pi` | `~/.pi/agent/skills` | |
| `claude` | `~/.claude/skills` | Claude Code |
| `dsh` | `~/.dsh/skills` | 用户级 rank 高于 `~/.agents/skills` |
| `copilot` | `~/.copilot/skills` | GitHub Copilot |
| `codebuddy` | `~/.codebuddy/skills` | 只补受跟踪技能，不动其自有技能 |
| `opencode` | `~/.config/opencode/skills` | 只补受跟踪技能，不动其自有技能 |

```bash
scripts/sync-agent-skills.sh                        # 同步全部已安装宿主
scripts/sync-agent-skills.sh --target pi,claude     # 只同步指定宿主
scripts/sync-agent-skills.sh --check                # 只检查不写入，有漂移时退出码 1
```

- 只同步 git 跟踪的技能；`.gitignore` 里的私有技能不会自动挂过去，既有指向私有技能的软链原样保留
- 宿主不存在时跳过（不建目录、不算漂移）：`codex/pi/claude/dsh/opencode` 找不到同名可执行文件（查 PATH 以及 `~/.bun/bin`、`~/.nvm/versions/node/*/bin`、`~/.local/bin`、`/opt/homebrew/bin` 等常见位置）；`copilot/codebuddy` 是 IDE 扩展型宿主，以 `~/.copilot`、`~/.codebuddy` 配置根目录是否存在为准
- 目标槽位（或 Codex 的 `~/.codex/skills`）里与跟踪技能同名的实体旧副本，会先挪到 `~/.workbuddy/skills-backup/` 再建软链
- 指向本仓库但目标已不存在的悬空软链会被清理
- 新增/删除技能或 `git pull` 之后重跑一次即可（本机仓库的 `post-merge` 钩子已自动调用）

## 评测

`_evals/` 提供确定性的技能路由评测，检查：

- 目录契约（Tier-1）：`name` 与目录名一致、description ≤1024 字符、`../` 引用可解析、`/命令` 指向已装技能
- 每个 `lean-*` skill 是否有对应 case
- 正例 prompt 是否让目标 skill 排进 top_k（rank-1 率受 `baseline.json` 棘轮约束）
- 负例 prompt 是否被声明的 owner 压过
- 不同 skill 的 description 是否存在近似重复

```bash
node _evals/run-evals.js              # 跑全量评测
node _evals/run-evals.js --verbose    # 查看每个 skill 的通过情况
node _evals/run-evals.js --explain "review my diff before commit"
node _evals/run-evals.js --update-baseline
node --test _evals/test/run-evals.test.js
```

当前基线：42 skills（33 个受 git 跟踪 + 9 个 gitignore 私有；含 10 个 `lean-*` target）、17 个 case，91 正例 + 54 负例共 145/145 通过，rank-1 100%；另有 1 条预期 warning：25 个技能暂无 eval case（其中 10 个是仅手动调用的 pstack 移植技能，其余 15 个为 model-invoked，含 9 个 gitignore 私有技能）。评测细节见 [`_evals/README.md`](_evals/README.md)。

> 注意：中文版 `SKILL-CN.md` 不会被宿主注册，也不参与当前评测；评测只加载英文 `SKILL.md`。

## 共享规则源

`_shared/code-craft/` 存放跨技能复用的规则与手法卡：

- `refactor-micro-steps.md`：重构手法微步骤卡（供 `lean-tdd`、`crapper` 等读取）
- `python-notes.md`：Python 项目重构与测试红线
- `README.md`：三本经典（Clean Code / 重构 / PPP）的冲突裁决与落点索引
