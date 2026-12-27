# Java/Maven 代码质量三件套使用手册（dryer / crapper / mutator）

面向 Java 21 / Maven / JUnit 5（兼容 JUnit 4 开关）的自建 Agent 技能包，专治 AI 写代码时的三类问题：**抄出重复、写出复杂又欠测的方法、写「全绿但抓不住 bug」的假测试**。

- **主本位置**：`~/.workbuddy/skills/` 下的 `dryer/`、`crapper/`、`mutator/`。
- **已部署到**（均为拷贝副本，非软链）：`~/.workbuddy/skills/`、`~/.claude/skills/`、`~/.codex/skills/`、`~/.config/opencode/skills/`。
- **生效方式**：WorkBuddy / Claude Code 新开会话后自动按 `description` 加载；直接说「用 dryer 查重复」「用 crapper 算 CRAP」「用 mutator 测这个类」即可触发。
- **硬边界（三技能共同遵守）**：
  1. **零 pip / 零 Python 第三方包**：脚本只用 Python 3.9+ 标准库（macOS 自带 `/usr/bin/python3` 即可）。
  2. **绝不修改用户的 `pom.xml` / `build.gradle`**：JaCoCo 与 PIT 通过命令行插件坐标或临时 `pom.mutator.<pid>.xml`（跑完必删）注入。
  3. **绝不调用 `/usr/local/bin/{dryer,crapper,mutator}`**（那是 Uncle Bob 的 Python 版工具，属另一套体系）。

---

## 1. 一页速查：手动敲脚本（不经过 Agent 也能用）

在目标 Maven **模块根目录**（含 `pom.xml`）执行；设 `SK=~/.workbuddy/skills`（用 Claude/Codex 时也可指到对应目录，脚本内容相同）。

```bash
SK=~/.workbuddy/skills

# dryer —— 查重复（内部调 npx jscpd@5.4.4，报告写系统临时目录，项目零残留）
python3 "$SK/dryer/scripts/scan_dups.py" --root . src/main/java
python3 "$SK/dryer/scripts/scan_dups.py" --root . --pass 2 src/main/java/com/x/order   # 第2遍：改名克隆
python3 "$SK/dryer/scripts/scan_dups.py" --root . --max-dup-pct 5 src/main/java       # 重复行占比 ≥5% 时 exit 3

# crapper —— 算精确 CRAP（读 JaCoCo XML 原生 COMPLEXITY 与 INSTRUCTION 计数器）
python3 "$SK/crapper/scripts/crap_report.py" --root .                                  # 跑测试+JaCoCo 0.8.16 后全量算
python3 "$SK/crapper/scripts/crap_report.py" --root . OrderService Invoice             # 类名/方法名/文件名子串过滤
python3 "$SK/crapper/scripts/crap_report.py" --root . --no-run OrderService            # 不重跑 mvn，秒读已有 XML
python3 "$SK/crapper/scripts/crap_report.py" --root . --no-run --threshold 30 --top 20 # 最差 CRAP ≥30 时 exit 3

# mutator 模式 A —— PIT 精准变异（JVM 内存改字节码，不改磁盘 .java）
python3 "$SK/mutator/scripts/pit_mutate.py" --root . \
  --classes 'com.x.OrderService,com.x.OrderService$*' \
  --tests 'com.x.OrderServiceTest*' --threads 4

# mutator 模式 B —— 手动 guard 变异兜底（复制模块到 /tmp 隔离副本顺序执行，原目录零改动）
python3 "$SK/mutator/scripts/manual_mutate.py" --root . --manifest /tmp/mut.json --test OrderServiceTest
```

### 退出码对照（做门禁只看脚本退出码，别看 PIT 原生命令）

| 脚本 | `0` | 特殊码 | `2`（失败中止，不出假数据） | `3`（门禁未过） | `4`（环境不可用） |
|---|---|---|---|---|---|
| `scan_dups.py` | 正常出报告（含发现重复） | `1` 参数错/路径错 | — | 重复行 `dup% ≥ --max-dup-pct` | npx/拉包失败或无 Node → **转 Grep/Read 兜底，别反复重试 npx** |
| `crap_report.py` | 正常；指定阈值则未超 | `1` 参数/路径错 | Maven 测试失败或未找到 XML（**绝不按 0% 覆盖率硬算**） | 最差 CRAP `≥ --threshold`（结果数 >0 时） | — |
| `pit_mutate.py` | 执行变异全杀（`NO_COVERAGE` 不挡 0） | — | 基线失败/编译失败/插件拉不到/**0 tests examined**（`--tests` 没匹配上） | 存在 `SURVIVED` | — |
| `manual_mutate.py` | 全杀（含编译杀/超时杀）且无无效测试 | `1` JSON 非法或预检后无合法变异可跑 | 隔离副本基线测试红/超时/找不到 `pom.xml` | 有 `SURVIVED` **或有 `INVALID_TEST`**（`-Dtest` 没匹配到测试的假击杀） | — |

---

## 2. 各技能怎么用才不出错

### 2.1 dryer：报告只是线索，合并要过三道闸门
- **三遍扫描节奏**：默认 `--pass 1`（exact，默认 `--min-tokens 50`）→ 想看改名克隆再 `--pass 2`（`--ignore-identifiers`，默认 `--min-tokens 70`）→ `--pass 3` 近似克隆只当线索（允许中间差 1 行，噪音最大）。默认 `--min-lines 5`，自动忽略 `target/`、`generated-sources/` 等。
- **每对克隆先读完整源码再过三道闸**：
  1. **同一知识？**「改 A 的 bug 是否必须同步改 B？」两边只是碰巧长得像、未来按各自业务演化 → 不合并。
  2. **几次才抽？**普通结构样板遵循 **Rule of Three（第 3 次才抽）**；**业务不变量、安全/权限规则、协议常量、金额费率计算第 2 次就必须收敛**。
  3. **硬跳过**：DTO/Entity/record/getter/setter、配置表/`@Bean`、测试 fixture/`@BeforeEach`、Lombok/MapStruct/OpenAPI 生成代码、跨团队/跨限界上下文模块、**需要加 `boolean isXxx`/`mode` 开关参数才能兼容的提取**、非安全类 <10 行小片段。
- 产出要求分两张表：「已消除的重复」与「主动跳过的候选（附触发哪条规则）」。`dup%` 不为 0 通常是健康的。

### 2.2 crapper：先看 `CC` 和 `Cov%` 两列，分清病因再开药
- 公式 `CRAP = CC²×(1−cov)³+CC`；**100% 覆盖时 CRAP = CC**，所以 CRAP < 10 等价于满覆盖下 `CC ≤ 9`。默认按指令覆盖率（`--cov-mode instruction`），可加 `--cov-mode line`、`--include-constructors`、`--json`。
- 分档参考：`<5` 不动；`5–15` 本次改到顺手改善；`15–30` 排期处理；`≥30` 优先处理。
- **病因与药方**：
  - `CC ≤ 9` 但 CRAP 高（Cov% 低）→ **欠测试**，补断言具体业务输出的测试，别把方法拆碎。
  - `CC ≥ 11` → 按优先级降分支：Guard Clause 提前返回 → 提取命名私有方法（What 命名）→ 查找表 `Map<K, Function>` / 枚举策略 → 命名谓词（`isEligibleForRenewal`）→ 多态/策略（仅当同一 switch 出现 ≥2 处）→ 循环内用 `continue` 摊平。
- **反作弊红线**：禁止嵌套三元压一行骗指标；禁止硬拆平坦且 100% 覆盖的 switch；禁止写无断言/`assertNotNull` 刷覆盖率；禁止往 `pom.xml` 加 JaCoCo `<excludes>` 藏难测类。
- **实用参数**：多模块优先对子模块跑 `--root ./module-a`；项目自带 JaCoCo 配置时先跑自己的 `./mvnw verify` 再 `--no-run --jacoco-xml <路径>`；附加 Maven 参数直接写 `--mvn-args "-Dtest=FooTest -pl core"`（脚本已做 `-D` 开头的参数值预处理，不会被 argparse 吃掉）。

### 2.3 mutator：验证「代码出错时测试会红」
- **范围纪律**：基线先跑绿（怀疑 flaky 连跑 2 次，不一致先修 flaky，绝不 `@Disabled`）；第一轮只选一个核心类（钱、权限、库存、状态机、幂等），绝不第一天全仓跑。内部类/Lambda 多的类把 `com.x.Foo$*` 一起放进 `--classes`。
- **模式 A（PIT，首选）**：
  - 项目 `pom.xml` 已有 `pitest-maven` 就直接复用原配置；没有则在模块根生成 `pom.mutator.<pid>.xml` 用 `mvn -f` 执行，`finally` 必删。显式传 `-DoutputFormats=XML,HTML`（PIT 1.31 默认只出 HTML，且有存活也返回 exit 0，脚本自己解析 XML 定退出码）。
  - 老 **JUnit 4** 项目加 `--junit4`（不注入 `pitest-junit5-plugin:1.2.3`）。默认 `--threads 2`（对 Spring 测试保守安全）。
  - 结果分类：`SURVIVED`（跑到了但没抓住 → 重点处理）；`NO_COVERAGE`（测试没执行到这行 → 补基本用例，不计入 Test strength 分母）；`RUN_ERROR`（环境/框架异常 → 抽查，别当测试有效）；`KILLED` 分母口径为 `KILLED/(KILLED+SURVIVED)`。报告在 `<模块>/target/pit-reports/index.html` 与 `mutations.xml`。
- **模式 B（手动 guard，零插件兜底）**：
  - 清单 JSON 写到 `/tmp/mut.json`（或用 `--manifest -` 从管道读）：
    ```json
    [
      {"id": "M1", "file": "src/main/java/com/x/Order.java", "old": "qty >= limit", "new": "qty > limit", "desc": "限购边界 >= 改 >", "test": "OrderTest"},
      {"id": "M2", "file": "src/main/java/com/x/Order.java", "old": "&& isVip", "new": "|| isVip", "desc": "折扣条件 && 改 ||"}
    ]
    ```
  - 注意：每条必须给 `"test"` 或统一传 `--test`（都不给会被跳过）；`"old"` 在原文件中必须**恰好出现一次**，否则预检跳过（全部跳过则 exit 1）。脚本**只用第一条合法变异的 test pattern 跑隔离副本基线**——若各项测试类不同，基线只验证了第一条那个，跑完后请再补跑一次全量相关测试确认。
  - 状态区分：`KILLED`（断言杀死）/ `KILLED_COMPILE`（编译器杀死）/ `TIMEOUT`（超时杀，默认单条超时 `max(45, 5×基线秒数)`，`--timeout` 可调）/ `SURVIVED` / `INVALID_TEST`（Surefire 没找到测试导致的假失败，**绝不冒充 KILLED**，出现它同样 exit 3）。
- **存活处理铁律**：每个存活写一句外行能懂的因果句（禁止「边界覆盖不充分」这种空话）；按资损/数据丢失/越权 > 边界空值幂等 > 日志文案排优先级；**等价变异体防甩锅**——想让指标变绿的同一个 agent 不得自行宣布「等价」，要么给严格恒等证明+用户确认，要么交独立 reviewer 确认，拿不准一律记「未决存活」。

---

## 3. 组合工作流：什么时候用谁、谁先谁后

### 场景 A：写新需求（TDD 增量流）
**TDD（先写失败测试再实现跑绿） → dryer → crapper → mutator（只测核心新规则类）**
- dryer 查有没有从隔壁 Service 抄片段；crapper 只看本次新写的类（目标 `CRAP < 10`）；mutator 对内网/快验场景直接用手动 guard 模式验刚写的 5~10 条校验。

### 场景 B：老代码重构 / 技术债（闭环流）
**基线跑绿 → mutator 验安全网并补测试 → dryer 消重 → crapper 降风险 → mutator/crapper 同参数复测 → 分开提交**
- 顺序原因：消重和降 CC 会动结构，得先证明测试能抓 bug；4 处重复分支先收敛成 1 个方法后，调用方 CC 自然下降、要补的测试也从 4 份变 1 份。
- dryer 抽出的**新公共类**要加进最后一轮 mutator 的 `--classes`（重复收敛后单点爆炸半径变大）。

### 场景 C：配合现有 `deslop`（AI 分支提交前）
完整顺序（外层纪律链）：

```
lean-tdd → 【deslop → mutator → dryer → crapper】 → lean-review → lean-finish
```

边界与冲突规则（防止技能互相打架）：
1. **范围统一圈在 diff**：先确认 `@{upstream}` 存在（deslop 没上游会停下问人），算 `BASE=$(git merge-base HEAD @{upstream})`，只把 diff 里改过的 main Java 文件映射成「模块根 + FQCN」传给三件套。
2. **先 deslop 后 dryer**：deslop 靶子 #5 会删掉一次性接口/单实现工厂、靶子 #3 会把 `Map<String,Object>`/硬转换成具体 DTO。若先跑 dryer，会把 AI 的假抽象抽成公共父类「合法化」。
3. **先 deslop 后 mutator**：deslop 靶子 #2 会删掉不可达的假防御（如对注入非空 Bean 再判 null）。若先跑 mutator，会对这些假 guard 报 `SURVIVED`，诱使你写垃圾测试去保护死代码。deslop 删完后，mutator 只测剩下的真业务 guard。
4. **crapper 区分新方法与老方法**：本分支**新写/重写**的方法 CRAP 超标就治理；**只改了零星几行的存量老方法**（crapper 分高源于未改动的老代码），只报告分数 + 让 deslop 顺手做 guard 展平，**不在这个分支大拆大改**（守住 deslop 不动存量、小 diff 的护栏）。
5. **deslop 的「修 bug 例外」必须拆出去**：deslop 允许顺手修 NPE、吞异常导致静默失败等 bug，但改 `catch` 吞异常为抛异常是**真实行为变更**（可能让原本 200 的请求变 500、触发上游重试/熔断）。必须单独列清单经用户确认 → 单独 commit → 写红绿回环回归测试（或交给 mutator 验断言强度）→ 在 PR 描述显式声明行为变化。deslop 自带的 `mvn -q -DskipTests compile` 只够兜纯格式清理，动了 `catch`/判空/强转必须跑相关 `mvn test`。
6. **让 mutator 当 crapper 的反作弊执法器**：crapper 补测降下 CRAP 后复跑一次 mutator——用 `assertNotNull` 刷出来的假覆盖会立刻暴露为 `SURVIVED`。

### 一段可直接复制的 Prompt（给 Agent 自动跑场景 C）
> 按【deslop → mutator → dryer → crapper → lean-review】顺序做本分支提交前治理。先确认 `@{upstream}` 并取 merge-base，把所有后续检查圈在 diff 改过的 main Java 类及对应包内：
> ① 用 deslop 清理纯 slop，改完跑相关模块单测；发现的吞异常等 bug 修复**只列清单不改代码**（等我确认后单独 commit）。
> ② 用 mutator（PIT 优先，拉不到包改 manual_mutate.py）测 diff 涉及的核心业务类，对高危 SURVIVED 补具体断言并单独 commit 测试。
> ③ 用 dryer `--pass 1` 查这些类所在包的重复，过三道闸门只消与本改动相关的真重复（跳过 DTO/测试样板），纯结构提取跑绿单独 commit。
> ④ 用 crapper 只看本次改动的类（有 jacoco.xml 加 `--no-run`）：新写/重写的方法超标按病因治理；只改了几行的老方法只报告不拆。新抽出的公共类加进 mutator 最后复测一次。全程不改 pom.xml，最后交给 lean-review 带证据评审。

三种 commit 严格分开：**补测试（只改 test）/ 纯结构重构（测试不动）/ 行为 bug 修复**——混在一起提交就无法证明「测试变绿」是因为没改坏，而不是把测试改松了。

---

## 4. 依赖与内网 / 公司私服降级方案

| 环节 | 默认需要什么 | 拉不到 / 内网受限时怎么办 |
|---|---|---|
| `dryer` 扫描 | `node` + `npx` 拉取 `jscpd@5.4.4`（默认走你的 npm registry） | 脚本返回 `exit 4` → 转 SKILL.md 的离线兜底：`Grep` 搜业务字面量/协议码/相同 if 片段 + `Read` 并排比对，只报 `精确/改名相似/近似` 定性标签和 `文件:行号`，**禁止编造 Jaccard 小数** |
| `crapper` 覆盖率 | Maven 仓库可拉 `org.jacoco:jacoco-maven-plugin:0.8.16`（默认 Central/阿里云/公司私服代理 Central 即可） | 若公司私服也封了命令行坐标或已有自定义 JaCoCo 聚合配置：先用项目自带方式 `./mvnw verify` 跑出 `jacoco.xml`，再跑 `crap_report.py --no-run --jacoco-xml <路径>`；测试本身失败（`exit 2`）先修测试，不许绕过 |
| `mutator` 模式 A | Maven 仓库可拉 `pitest-maven:1.31.1` + `pitest-junit5-plugin:1.2.3` | 私服没有 PIT 时脚本返回 `exit 2`（看报错区分是私服 404 还是基线红）→ 直接用模式 B `manual_mutate.py`（只用 `mvn -Dtest=... test`） |

---

## 5. 常见问题速查

- **Q：改了 `~/.workbuddy/skills/` 里的脚本，Claude Code 里没变化？**
  四处是拷贝副本。改完主本后同步（注意 `rsync` 源路径带尾斜杠，切勿用裸 `cp -R dir dst` 拷进已存在的 `dst` 导致嵌套成 `dryer/dryer`）：
  ```bash
  for n in dryer crapper mutator; do
    for d in ~/.claude/skills ~/.codex/skills ~/.config/opencode/skills; do
      rsync -a "$HOME/.workbuddy/skills/$n/" "$d/$n/"
    done
  done
  cp ~/.workbuddy/skills/README-java-quality.md ~/.claude/skills/
  cp ~/.workbuddy/skills/README-java-quality.md ~/.codex/skills/
  cp ~/.workbuddy/skills/README-java-quality.md ~/.config/opencode/skills/
  ```
- **Q：PIT 显示 `0 tests examined` 然后脚本报 exit 2？**
  `--tests` 通配没匹配到测试类。确认全限定包名、`Test` 后缀，需要覆盖嵌套测试时用 `'com.x.FooTest*'`（星号包住内部类），而不是 `'com.x.FooTest'`。
- **Q：`mutator` 跑完 `git status` 有东西？**
  正常应只剩 `target/pit-reports/`（`target/` 通常在 `.gitignore` 里），以及你自己改的代码/测试。源码和 `pom.xml` 若有变动说明不是本技能改的，用 `git diff` 排查。
- **Q：为什么不把 CRAP 一律卡 `<10`、重复率卡 `0`？**
  CRAP `<10` 要求满覆盖下 `CC ≤ 9`（对 switch 分发类很苛刻）；重复率 `0` 会逼你对 DTO 和测试样板做错误抽象。门禁建议卡「新增/改动部分 + 高阈值兜底（如 CRAP 30）」，而不是全仓一刀切。
