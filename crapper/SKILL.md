---
name: crapper
description: 在 Java/Maven 与 Python 项目中精确计算每个方法/函数的 CRAP 分数（CC²×(1−cov)³+CC）。Java 读 JaCoCo XML 自带计数器；Python 用纯标准库 AST 算 CC + coverage.py JSON 算覆盖率，均零额外依赖、不改构建文件。当用户提到 CRAP、圈复杂度、方法风险分、复杂度热点、覆盖率风险、方法太复杂欠测试或代码质量门禁时使用。
disable-model-invocation: false
user-invocable: true
---

# Crapper (Java / Python 双栈)

计算并解释 Java 方法或 Python 函数的 CRAP 风险分，给出「降复杂度」或「补行为测试」的判断与验证闭环。

- **Java / Maven 项目**（`pom.xml` 存在）→ 走下方 `## 第一步` 的 `scripts/crap_report.py`（JaCoCo 指令覆盖率口径）。
- **Python 项目**（无 `pom.xml` 且有 `pyproject.toml`/`requirements.txt`/`setup.py`/`.py`）→ 跳到下方 **`## Python 项目入口`**，用 `scripts/py_crap_report.py`（纯标准库 AST + coverage.py，与 Java 的 JaCoCo 指令口径不同，汇报时必须说明口径）。

## 边界（重要）

- 本技能只用 Maven + JaCoCo XML + 自带的标准库 Python 脚本，**绝不调用 `/usr/local/bin/crapper` 或 Uncle Bob 的 Python 版 crapper/mutator/dryer**（它们是另一套工具，本技能刻意不依赖它们）。
- 脚本只用 Python 3.9+ 标准库，**不执行 pip、不建 venv**。
- 不改用户的 `pom.xml`（JaCoCo 插件坐标通过 Maven 命令行传入）。

## 第一步：跑出精确数据

`<skill_dir>` 指本 SKILL.md 所在目录。用 Bash 运行：

```bash
# 标准用法：在项目（或某个 Maven 模块）根目录跑测试 + JaCoCo 后输出最差方法
python3 "<skill_dir>/scripts/crap_report.py" --root .

# 只看本次改动或某几个类（传类名/方法名/文件名子串过滤，可多个）
python3 "<skill_dir>/scripts/crap_report.py" --root . OrderService Invoice

# 已经跑过测试、XML 已存在时秒出（不重跑 mvn）
python3 "<skill_dir>/scripts/crap_report.py" --root . --no-run

# 只想快速看复杂度与覆盖率，或做门禁
python3 "<skill_dir>/scripts/crap_report.py" --root . --top 20
python3 "<skill_dir>/scripts/crap_report.py" --root . --no-run --threshold 30 --top 20
```

退出码：`0` 正常；`1` 参数/路径错误；`2` **Maven 测试失败或没找到 JaCoCo XML**（测试失败时脚本直接报错退出，绝不会把覆盖率当 0% 硬算）；`3` 最差 CRAP 达到或超过 `--threshold`。

### 多模块与特殊情况

- **多模块项目**：优先对单个目标模块跑 `--root ./module-a`；根目录带 `pom.xml` 全量跑时脚本也会自动汇总 1~3 层子模块的 `target/site/jacoco/jacoco.xml`（自动排除嵌套 worker 目录）。
- **已有 jacoco.xml 在非默认位置**：加 `--jacoco-xml path/to/jacoco.xml`。
- **项目本来就有自定义 JaCoCo 配置（如多模块合并报告 jacoco-merge）**：可让用户先跑项目自己的 `./mvnw verify`，再用 `--no-run --jacoco-xml <路径>` 读取。
- **想按行覆盖率算**：加 `--cov-mode line`（默认 `instruction`，与字节码复杂度同源，更敏感）。

## Python 项目入口（py_crap_report.py）

脚本只用 Python 3.9+ 标准库（AST 解析）+ 项目解释器里的 `coverage.py`；**绝不 pip install、不建 venv、不改 `pyproject.toml`/lock 文件、不往项目目录写任何 `.coverage`/`coverage.json`/`.pytest_cache` 文件**（全部在 `/tmp` 临时目录生成，跑完即删）。

```bash
PY_SCRIPT="<skill_dir>/scripts/py_crap_report.py"   # <skill_dir> 换成本 SKILL.md 所在目录绝对路径

# 1) 标准用法：自动找 ./.venv/bin/python 或 ./venv/bin/python 跑 coverage run + pytest/unittest，输出 CRAP 最差 Top 40
python3 "$PY_SCRIPT" --root . --source .    # --source 建议按项目源码目录传（如 ./src 或 ./backend）

# 2) 指定解释器与测试范围（遵守项目 AGENTS.md 的 PYTHONPATH、测试 DB 隔离等硬规则）
PYTHONPATH=. python3 "$PY_SCRIPT" --root . --python ./venv/bin/python --source backend --tests "backend/tests/test_fee.py"

# 3) 只想秒出 CC 与函数行数（不跑测试、不算 CRAP，显示为 '-' / N/A）
python3 "$PY_SCRIPT" --root . --no-run --top 30

# 4) 已有现成的 coverage.py JSON 报告时直接读取（不重跑测试）
python3 "$PY_SCRIPT" --root . --coverage-json path/to/coverage.json --top 30

# 5) 质量门禁：最差 CRAP >= 30 时退出码为 3
python3 "$PY_SCRIPT" --root . --source . --threshold 30
```

**口径与退出码（必须如实汇报）**：
- **CC 口径**：纯 AST 静态计算（对齐 Bob 公开的 Python 规则）：基础 1 + `if`/`elif`/`for`/`async for`/`while`/`except` handler/每个 `match` case（含通配）/推导式 `if` 过滤/三元 + 每个 `and`/`or`；**嵌套函数并入外层函数不单独列条目，类定义内部不计入外层**；推导式循环本身不计、只计过滤 `if`。默认不含 `test_*.py`/`conftest.py`（加 `--include-tests` 才含）。
- **覆盖率口径**：coverage.py 的**函数体语句行覆盖率**（`executed_lines` / (`executed_lines` + `missing_lines`)，剔除函数 `def` 头行、docstring 与嵌套类行），与 Java 的 JaCoCo 指令覆盖率不同。
- 测试通过但某文件完全没被测试 import/执行到（不在 `coverage.json` 里）时，其函数按 **0% 覆盖**计入 CRAP，脚本会显式打印这类函数的数量。
- 退出码：`0` 正常；`1` 参数错误（含 `--no-run` 纯 CC 模式误传 `--threshold`）；`2` **测试跑失败 / 缺 coverage.py / 缺 pytest**——测试红时直接拒绝计算 CRAP（**绝不按 0% 覆盖率硬算出虚高 CRAP**，也不自动 `pip install` 修环境），按报错提示让用户指定含 coverage/pytest 的项目解释器或改用 `--no-run`；`3` 最差 CRAP 达到 `--threshold`。

**Python 降 CC 补充红线（叠加在下方六板斧上）**：
- 六板斧的 Stepdown、内联回退、查找表优先于多态等原则通用；步骤卡改读 `~/.workbuddy/skills/_shared/code-craft/python-notes.md`（配合同目录 `refactor-micro-steps.md` 的步骤骨架），里面写明了 Python 的 `@lru_cache`/装饰器触发、SQLAlchemy session 懒加载边界、kwargs 参数名兼容与 `x or default` 误伤 `0` 的红线。
- 查找表（板斧 3）在 Python 里用模块级 `dict` 映射到函数/方法，注意用 `lambda` 或函数对象延迟执行，不要把 `do_a()` 调用结果立即算好放进字典；字典 `get(key, default_fn)` 的默认值表达式也会提前求值，别踩。
- 禁把 `or` 默认值简化加到判空上改变 `0`/`False` 分支；禁为了降 CC 把逻辑塞进多层嵌套三元或 `lambda` 绕开本脚本统计（算作弊）。反作弊红线同样适用于 Python（不往 `pyproject.toml` 塞 `coverage` omit 藏类）。

## 第二步：按口径解释数字，不要只看单个分数

CRAP = `CC² × (1 − coverage)³ + CC`：

- 本技能的 CC 来自 **JaCoCo `COMPLEXITY` 计数器**（`missed + covered`），覆盖率默认是指令覆盖率——不是 LLM 手数的估算值，如实报告，不要自己改算。
- **100% 覆盖时 CRAP = CC**；所以 CRAP < 10 实际上要求满覆盖下 `CC ≤ 9`。0% 覆盖时 CRAP = `CC² + CC`（CC=10 就是 110 分）。
- 风险分档（用于排优先级，不是死命令）：
  - `< 5`：低风险，不动。
  - `5–15`：中等，本次改动碰到时顺手改善。
  - `15–30`：高风险，排入补测试或重构计划。
  - `≥ 30`：严重风险，优先处理。

## 第三步：先分清病因，再选药方

对每个 CRAP 超标的函数，先看 `CC` 和 `Cov%` 两列：

1. **CC ≤ 9 但 CRAP 高（通常 Cov% 很低）**：病在**欠测试**，不在结构复杂。
   - 药方是**补断言真实业务行为的测试**，而不是为了降 CRAP 把函数拆碎。
2. **CC ≥ 11（分支本身就多）**：先降 CC，并补齐关键路径测试。
   按以下优先级降 CC（从高到低）。执行时配 Fowler 微步骤与停止条件（详细步骤卡统一读 `~/.workbuddy/skills/_shared/code-craft/refactor-micro-steps.md`，按需查对应小节，不通读）：
   1. **Guard Clause 提前返回**：消除嵌套 if，把异常/边界条件提前 return/throw。
      - 小步骤：一次只提一个前置条件到顶部，跑测试绿后再提下一个；对应 Fowler「以卫语句取代嵌套条件表达式」。
      - 红线：提前 return 的返回值/异常必须与原 else 分支完全等价；确认提前 return 不会跳过必须执行的资源清理（优先用 try-with-resources）；不在这一步同时用 `||` 合并多个返回码不同的分支。
   2. **提取命名方法**：每个提取出的私有方法用「做什么（What）」命名，而不是「怎么做（How）」。
      - 小步骤：对应 Fowler「提炼函数」。只提取与调用处**不同抽象层级**、能起独立业务意图名字的块；先复制到新私有方法 → 编译测试 → 替换调用点 → 再跑测试。
      - 停止条件：提取后传参列表比原逻辑更难读（局部变量进出太多）说明边界选错，先「以查询取代临时变量」理顺局部变量再提；提取体若只是 1–2 行无复用转发、调用处反而更费解，**内联合回去**（防 Lazy Element 碎函数）。
      - 红线：带 `@Transactional` / `@Async` / `@Cacheable` 的公开方法可提炼内部普通私有计算函数，但**禁止把代理注解行为挪到本类另一个方法用 `this.` 自调用**（代理失效）；禁止未经确认跨 Bean 搬移。
   3. **查找表代替分支链**：用 `Map<K, Function<...>>` 或枚举策略替代长 if-else/switch。
      - 小步骤：优先做 **Map / 枚举的数据表驱动**（纯值映射先放常量表）；只有各分支行为差异确实需要独立封装对象时才进一步抽策略接口。
      - 红线：表项映射的值不要写成带副作用的方法立即求值（会把原本只执行一个分支变成所有分支都算一遍），用 `Supplier`/`Function` 延迟求值。
   4. **命名谓词**：把 `a != null && a.isActive() && !a.isExpired()` 这类布尔汤收敛成 `isEligibleForRenewal(account)`。
      - 小步骤：对应 Fowler「分解条件表达式」——先只提炼条件为谓词方法跑测试，再按需提炼 then/else 块。
      - 红线：**保持 `&&` / `||` 原有短路顺序**，不要把含方法调用的条件先算成局部 `boolean` 变量（会把原本被短路跳过的 IO/RPC 变成必执行）。
   5. **多态 / 策略模式**：仅当同一类型判断 switch 在 **2 处以上**重复出现时才用（且已确认上面第 3 板斧「查找表」不足以清晰表达）。
      - 红线：不为降单个方法的 CC 新建「接口 + 抽象工厂 + 一堆空子类」样板；公开签名与 Spring Bean 装配默认不变。
   6. **摊平循环**：抽出循环体方法，内部用 `continue` 代替层层嵌套。
      - 红线：抽出循环体时确认循环变量与外部累加器语义不变；不要为了改 `stream().map()` 管道而丢掉原有的异常包装或顺序副作用。

3. **CRAP 高但非 CC 病因（参数臃肿 / 职责错位 / 跨类耦合）**：如果方法 CC 不高甚至 ≤ 9，但阅读困难来自参数列表过长、数据泥团、方法明显放错类（依恋情结）或跨类职责纠缠——**不在本技能里硬拆分支降 CC**。记入汇报的「结构建议」栏，交由用户确认后作为独立任务处理（单函数内部结构重排走 `lean-tdd` 表征测试循环；跨类结构调整先经 `lean-design` 拆成独立计划任务）。

### 反作弊红线（必须遵守）

- **禁止把多个分支压成一行嵌套三元表达式来「降 CC」或缩小行数**——圈复杂度没变，可读性更差。
- **禁止为了降数字去拆平坦且已 100% 覆盖的 switch/分发方法**：如果拆分后只是把同样的分支挪到别处，或增加跳转成本，保留原样并说明原因。
- 禁止写无断言、恒真断言（如 `assertNotNull` 测基本类型装箱返回值）或只调用不断言的「刷覆盖率测试」。
- 禁止在 `pom.xml` 里加 JaCoCo `<excludes>` 把难测的类藏起来。
- 没有测试保护的函数，重构前必须先写表征测试（Characterization Test：断言它**当前真实的输出**，先跑绿），再动结构。
- 不要顺手改公开 API 签名；结构改动与行为修改分开做、分开提交。
- **不借降 CC 偷改行为**：不改 `>`/`>=` 比较边界，不改变浮点/BigDecimal 舍入顺序与模式，不把「返回空集合」擅自改成「返回 null」或反之（除非全调用点核实并声明）；每次小步改完跑测试红时只回退当前这一步，不改测试断言去适应新代码。

## 第四步：闭环汇报

重构/补测后，用相同过滤条件重跑一次（或 `--no-run` 读新跑的 XML），给出前后对照表：

| 方法 | CRAP 前 → 后 | CC 前 → 后 | Cov% 前 → 后 | 处理手段 | 验证方式（测试命令） |
|---|---|---|---|---|---|

汇报里必须包含：处理了多少个方法、主动跳过哪些（原因）、剩余的高分函数及为什么（例如遗留代码本次不在范围内）。
