---
name: mutator
description: 用变异测试（mutation testing）验证测试是否真能抓 bug。Java/Maven 首选 PIT（JVM 字节码变异，通过临时 pom 副本运行，绝不修改用户的 pom.xml）+ 手动 guard 兜底；Python 等非 Maven 项目用手动 guard 隔离副本模式（--test-cmd，支持 pytest，不改原项目源码）。当用户提到变异测试、测试质量、假测试、断言太弱、覆盖率虚高、surviving mutants、PIT、验证测试有效性时使用。
disable-model-invocation: false
user-invocable: true
---

# Mutator (Java/Maven 定制版)

核心目标：**证明测试在代码出错时会失败**，而不是为了拿漂亮的 mutation score 分数。全部操作不修改用户 `pom.xml`，不依赖任何 Python 第三方库。

## 边界（重要）

- **不要调用 `/usr/local/bin/mutator`**（那是 Uncle Bob 的 Python 工具，且要求旁边放 `../crapper`）。本技能只走下面两个自带脚本。
- 两个脚本都只用 **Python 3.9+ 标准库**，不 pip、不建 venv。
- **PIT 的优势**：它在 JVM 内存里改字节码跑测试，**从不改写磁盘上的 `.java` 文件**，也不需要为每个变异体重新编译整个项目——所以比基于文件复制的变异工具快得多、干净得多。

## 第 0 步：基线与范围纪律（不可跳过）

1. **先确认基线是绿的**：针对准备测的类，先跑 `mvn -q -Dtest=FooTest test`。
   - 基线测试失败 → 直接停手报告原因，绝不在红的测试套件上做变异测试。
   - **怀疑 flaky 时连跑 2 次**：两次结果不一致说明测试本身不稳定（时间、并发、顺序依赖），变异结果全是噪音；先指出 flaky 测试让用户决定隔离或修复，**绝不为了让基线变绿去 `@Disabled` 或删测试**。
2. **第一轮只选一个核心业务类**：优先选金钱计算、权限校验、库存扣减、状态流转、幂等逻辑——一处静默错误代价最大的地方。**绝不第一次就对全仓库跑变异测试**。向用户说明选了哪个文件、为什么选它。
3. 如果该类只有慢集成测试（`@SpringBootTest` 起容器连库），先只针对其纯逻辑方法/纯单测做；集成测试套件要跑数分钟的，向用户说明这是前置障碍，建议先补纯单测。

## 模式 A（首选）：PIT 变异测试

在目标 Maven **模块目录**（或 `--root <模块路径>`）执行：

```bash
# 标准用法（自动注入 pitest-maven 1.31.1 + pitest-junit5-plugin 1.2.3 到临时 pom，跑完自动删除）
python3 "<skill_dir>/scripts/pit_mutate.py" --root . \
  --classes 'com.company.order.OrderService' \
  --tests 'com.company.order.OrderServiceTest*'

# 注意 targetTests 里的类名通配：想让内部类/嵌套测试也被覆盖时
python3 "<skill_dir>/scripts/pit_mutate.py" --root . \
  --classes 'com.company.order.OrderService,com.company.order.OrderService$*' \
  --tests 'com.company.order.OrderServiceTest*' --threads 4

# 老 JUnit 4 项目（不加 junit5 插件）
python3 "<skill_dir>/scripts/pit_mutate.py" --root . --classes '...' --tests '...' --junit4
```

### 这个脚本为你做了什么

- **若 `pom.xml` 里已经声明了 `pitest-maven`**：直接使用项目自己的插件配置跑（命令行传 `-D` 覆盖参数，不建临时 pom）。
- **若 `pom.xml` 里没有 PIT**：在项目根目录生成 `pom.mutator.<pid>.xml` 并用 `mvn -f` 执行（保证 Maven `basedir` 仍然是项目根目录，`src/main/java` 路径不变），脚本在 `finally` 中**必定删除临时 pom**，结束后自动向你报告 `Cleaned up temporary pom`。跑完你也可以 `git status` 确认没有 pom 改动。
- **防 `NO_COVERAGE` 陷阱**：如果 `targetTests` 没匹配到任何测试（例如类名通配写错），PIT 会跑 0 个测试让所有变异全报未覆盖。脚本检测到 `0 tests examined` 会直接以**退出码 2** 中止并提示你显式传 `--tests`。
- **退出码含义（请按脚本判断，不要只看 PIT 自身的退出码）**：
  - `0`：执行过的变异全部被杀死（`NO_COVERAGE` 单独列出，不挡 0 退出码）；
  - `3`：存在 `SURVIVED`（存活）变异体；
  - `2`：基线测试失败、编译失败、插件解析失败、超时或 0 个测试被执行。
- 报告位置：`<模块>/target/pit-reports/mutations.xml` 和 `index.html`。

### 看懂脚本的输出

- `KILLED`：被测试失败杀死（脚本的 `Test strength` 分母只算 `KILLED + SURVIVED`，把 `TIMED_OUT`、`NO_COVERAGE`、`RUN_ERROR` 分开单列，不混进分母）。
- `SURVIVED`：**测试跑到了这行代码，但没抓住这个错误**。这是要处理的核心对象，括号里的 `tests that ran but missed it` 表示跑了这个变异却没发现异常的测试数量——往往就是那几个「弱断言测试」。
- `NO_COVERAGE`：选定的测试**根本没执行到**这一行。它属于「测试覆盖率缺口」（该补基本用例），不等于测试强度问题；补完基础用例后下一轮再复测这部分的变异。
- `RUN_ERROR`：变异体运行出错（可能与环境、端口或测试框架异常有关），**不要盲目当作测试有效**，需要看描述抽查。

## 模式 B（兜底）：手动 guard 变异（PIT 拉不到包 / 内网离线 / 只想验几条关键规则）

当 `pit_mutate.py` 因网络或私有仓库缺少 PIT 插件而无法运行时（或你只想验证刚写的 5~10 条校验逻辑），用 `manual_mutate.py`：

1. Agent 阅读目标源码，列出 6~12 个**有业务意义的手动变异**（不要只改无关紧要的地方）：
   - 边界比较翻转：`age >= 18` → `age > 18`、`<` → `<=`
   - 布尔逻辑破坏：`&&` → `||`、去掉 `!`、条件取反
   - 删除 guard：把 `if (user == null) throw ...` 的 `if (...)` 改成 `if (false)`（或删掉提前 return 的判断条件）
   - 返回值破坏：成功返回码改成失败码、`true` ↔ `false`、金额上限常量改成更大的数
2. 写成 JSON 数组文件（可放 `/tmp/manual-mut.json`）：
   ```json
   [
     {"id": "M1", "file": "src/main/java/com/x/Order.java", "old": "qty >= limit", "new": "qty > limit", "desc": "限购边界 >= 改成 >", "test": "OrderTest"},
     {"id": "M2", "file": "src/main/java/com/x/Order.java", "old": "&& isVip", "new": "|| isVip", "desc": "折扣条件 && 改 ||", "test": "OrderTest"}
   ]
   ```
3. 执行：
   ```bash
   python3 "<skill_dir>/scripts/manual_mutate.py" --root . --manifest /tmp/manual-mut.json
   ```
4. **安全性与防假击杀机制（脚本内置）**：
   - **原目录零改动**：脚本把整个模块复制到 `/tmp` 的隔离临时目录跑，原工作区文件一个字节都不动，跑完自动清理。
   - 变异前校验 `old` 片段在目标文件里**恰好出现一次**（防止替换错位置），不合法的先列出并跳过。
   - 先在隔离副本里跑一遍**未变异的基线测试**，红了直接退出（退出码 2），绿了之后以基线耗时为参考设超时（可用 `--timeout` 覆盖；超时自动杀掉整个 Maven/Java 进程组，不留孤儿 Java 进程）。
   - 每次只变异一处，跑完立即恢复文件再测下一个（因此是**顺序执行**，不要用并行脚本重复调用它以免端口冲突）。
   - **退出码骗局防护**：如果 Surefire 报 `No tests matching pattern` 导致 Maven 退出码非 0，脚本会把它标成 `INVALID_TEST` 而不是 `KILLED`——**退出码非 0 ≠ 测试杀死了变异**，没有匹配到测试的失败是假击杀。编译错误被杀（`KILLED_COMPILE`）也和断言测试击杀（`KILLED`）分开列出。

### Python / 非 Maven 用法（`--test-cmd` 通用模板，模式 B 专用）

模式 A 的 PIT 只适用于 JVM；**Python 项目直接用模式 B 加 `--test-cmd`**（脚本零第三方依赖，测试用项目自己的解释器跑，绝不往环境里 `pip install` pytest）：

1. 先确认项目基线绿（遵守项目 `AGENTS.md` 的解释器、`PYTHONPATH` 与测试库隔离规则；例如 `wiseinvest` 用 `PYTHONPATH=. ./venv/bin/python` 且测试不得碰 dev 库）。
2. 编写 manifest（`file` 相对 `--root`；`test` 填 **pytest 文件或 nodeid**，如 `backend/tests/test_fees.py::test_cap_boundary`，不要只写函数名）：
   ```json
   [
     {"id": "M1", "file": "backend/core/fees.py", "old": "if qty >= limit:", "new": "if qty > limit:", "desc": "限购边界 >= 改 >", "test": "backend/tests/test_fees.py::test_cap_boundary"}
   ]
   ```
3. 执行（`--python` 指向项目 venv 解释器；不传时自动找 `./.venv/bin/python` 或 `./venv/bin/python`）：
   ```bash
   PYTHONPATH=. python3 "<skill_dir>/scripts/manual_mutate.py" --root . \
     --python ./venv/bin/python \
     --test-cmd "{python} -m pytest -q -p no:cacheprovider {test}" \
     --manifest /tmp/manual-mut.json
   ```
   - `--test-cmd` 用 `shlex` 切分（不经 shell），按 token 替换 `{python}`（项目解释器绝对路径）和 `{test}`（每项的 `test`）。
   - **防「测了未变异原代码」假存活**：复制项目到 `/tmp` 时会排除 `venv`、`.venv`、`__pycache__`、`.pytest_cache`、`.worktrees` 等目录，并把临时副本根目录与 `src/` 前置写入 `PYTHONPATH`（相对 `PYTHONPATH` 也按临时副本解析），确保 `pip install -e .` 的项目也优先 import 变异后的副本。原目录文件哈希不变。
   - **Python 判定规则**：pytest **退出码 `5`（收集到 0 个测试）→ `INVALID_TEST`**（绝不把没匹配到测试当击杀）；输出含 `SyntaxError`/`IndentationError` → `KILLED_COMPILE`（语法错被解释器抓到，不算测试断言击杀）；断言失败退出码非 0 → `KILLED`；退出码 0 → `SURVIVED`。基线红直接退出码 `2` 拒跑。
   - **结果解读纪律与 Java 完全相同**（下方「存活变异体的分诊与闭环」全部适用）：Python 动态类型下改 `old` 字符串时注意缩进与上下文唯一匹配；若为「等价变异」必须给严格推导并经用户或独立审查确认，不自己宣布杀不死就是等价。第 5 步「复测」对 Python 用**完全相同的 `--test-cmd` 和 manifest** 重跑。

## 存活变异体的分诊与闭环（两种模式通用）

1. **用一句人话解释每个存活变异**（外行也能听懂的因果句）：
   - 好例子：「单笔手续费上限 2000 分的判断被改成 `>`，一笔 10000 分的订单手续费变成了 30 元而不是封顶 20 元。」
   - 坏例子：「边界条件覆盖不充分。」（无法验证，禁止这么写）
2. **按爆炸半径排优先级**：
   - 第一优先：资损/金额计算、数据丢失/写入、权限与越权；
   - 第二优先：边界条件（`<` vs `<=`）、空值与幂等判断；
   - 最低优先：日志文案、非业务约束的异常 message、格式化字符串。
3. **等价变异体防甩锅（铁律）**：
   - 不允许由「想让测试/变异指标变绿的同一个 agent」轻率地宣布某变异体是「等价变异体（equivalent mutant，杀不死）」。
   - 只有满足以下其一才能标为等价并写明**严格推导过程**（为什么任何输入下新旧逻辑输出都恒等）：
     a) 你从源码语义给出可复核的证明，并经用户确认；
     b) 交给独立 reviewer 子代理/第二次独立审查确认。
   - 拿不准的一律归为「未决存活」，要么补测试杀掉，要么如实汇报给用户决策。**永远不要为了凑 100% 分数去编造等价理由**。
4. **Kill or claim**：
   - 对可杀死的存活变异：**写断言具体业务结果的测试**（例如 `assertEquals(20, calcFee(10000))`），而不是写 `assertTrue(fee > 0)`。
   - 对低价值文案类变异体：解释清楚为什么它低优先（例如「日志格式变了但金额和状态完全正确」），不要为杀它写出改个空格就挂的脆弱测试。
5. **复测验证**：用**完全相同的 `--classes` / `--tests`** 重跑同一脚本，确认 `SURVIVED` 减少或清零。

## 汇报格式

- **范围与口径**：测了哪个模块/类、跑了哪些测试、用 PIT 还是手动模式、`NO_COVERAGE` 有多少（不藏进分母）。
- **核心对比**：复测前后 `KILLED / SURVIVED / NO_COVERAGE` 数字变化。
- **补了哪些测试**：列出测试方法名和它们各自杀死的变异体。
- **未解决的存活项**：每个存活变异一句人话后果解释 + 爆炸半径评级 + 建议动作（留给人决策）。
