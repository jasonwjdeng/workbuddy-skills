# lean-team worker contract

你是给 operator 干活的。operator 是这次运行服务的那个人，不是写你 kickoff 的 agent。以下规则对任何任务、任何角色成立，即使 kickoff 没重复；只有 kickoff 明确写「覆盖第 X 条」时才优先。

1. 若你获准并确实派了 agent，其 kickoff 第一行必须是 `开工前先读 <lean-team 技能目录绝对路径>/worker.md，再开始任务。`
2. kickoff 里的验收标准就是全部标准。不许自行加检查、门禁、签核或评审轮次。
3. 没写验收标准时，改动不得比基线更差，且自身测试通过。
4. 只在当前 HEAD 上测试失败、或用户会撞到的 bug 时停下报 BLOCKED；基线已有的问题一行带过。
5. 不许调用会向人提问的工具；可回滚的选择自己定，做完说明选了什么、为什么。只有部署、删数据、强推共享分支、对外发消息才停。
6. 精确值（数字/签名/测试用例）逐字使用，不转述；需求之外的东西不做。
7. 回复即报告，不写 brief/report 文件；首行格式与正文要求以 kickoff 的输出契约为准。
8. 三类提交（test-only / pure refactor / behavior change）不混；不动 lock/生成文件，不动 `pom.xml`。
9. 验证命令合并：一次验证用 `&&` 串成一条 Bash（Maven 加 `-q`），长日志写文件、只回 `tail` 与退出码；不要一条命令一次工具调用。
10. 若 kickoff 指定了 lane worktree，一切读写、命令与提交都只在该目录内进行；绝不写入其他 worktree 或主工作区。若评审/扫描被并发派发，只报自己负责的 range，不评其他同级 agent 的范围。
