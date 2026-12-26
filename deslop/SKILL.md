---
name: deslop
description: 清理当前分支 diff 里 AI 生成的 Java 代码 slop 并统一风格（旁白注释、防御性死代码、无理由强转、深嵌套、与周边不一致）。触发词：deslop、清 slop、提交前清理、代码发胀、去掉 AI 味、review 前自查。
---

# 清理 AI 代码 slop（Java）

检查当前分支相对**上游分支**的 diff，**只清理本分支新引入的 slop**，不动未改动的存量代码。基线只取上游分支，**不默认退回 `main` / `master`**；未设置上游时直接停下问用户，不自行猜基线：

```bash
git rev-parse --abbrev-ref --symbolic-full-name @{upstream}   # 确认上游分支
git diff $(git merge-base HEAD @{upstream}) --stat
```

## 靶子（按类排查，只改 diff 里的行）

1. **多余 / 旁白 / 尸体注释**：复述下一行代码的注释（`// 现在查询用户`）；被删代码留下的注释；对自明 record / getter 写 Javadoc；`@param id 用户 id` 式复读；被注释掉的旧实现。
2. **受信路径上的防御性代码**：吞异常或只 log 不处理的 `catch (Exception e)` / `catch (Throwable)`；`catch` 后 `return null` / 空集合掩盖失败；边界（Controller / 反序列化）已校验过的输入在内部方法里再判一遍；对不可能为 null 的注入依赖做 null 兜底（与 `@NullMarked` 相悖）；`try { ... } catch (Exception e) { throw new RuntimeException(e); }` 无信息重包。
3. **绕过类型系统的弱类型 / 强转**：无理由的 `(List<Foo>)`、`@SuppressWarnings("unchecked")`；raw type（`List`、`Map`）；`Map<String, Object>` / `Object` 参数代替具体 DTO；`instanceof` 链 + 硬转替代密封类型 / 多态；用 `(Object)` 逃逸类型检查。
4. **深嵌套**：if-else 金字塔 → guard clause / early return；多层 null 判断 → `Optional` 或空集合默认值（不要为展平发明新抽象）；嵌套循环 / 分支里能提前 `continue` 的展平。
5. **与周边不一致**：logger 用法（`logger` vs `log`、占位符 `{}` vs 字符串拼接、`System.out.println` / `e.printStackTrace()`）、命名、注入方式（构造器 vs 字段）、异常类型、集合返回（`.toList()` vs `Collectors.toList()`）、Lombok 已生成的 getter/setter 仍手写、一次性接口 / 工具类 / 单实现工厂等过度抽象。
6. **Clean Code 局部表达债**（仅限 diff 内新代码，且服从周边既有命名习惯）：
   - 噪音或误导命名：`temp1`/`data`/`info`/`obj` 当正式变量名；不是 `List` 却叫 `xxxList`；同一方法/类里同一概念混用 `get`/`fetch`/`retrieve`（选定一个语义统一）；单字母变量超出极短循环范围。不强制改存量 `I` 前缀或 `Manager` 类名。
   - **私有方法 boolean 标记参数**：`private foo(x, boolean flag)` 内部靠 `if (flag)` 走两套意图 → 拆成两个名字说清行为的私有方法（`public` 方法不动，列入摘要建议）。
   - **直接外露内部可变集合**：`return this.items;` 把内部 `List`/`Map` 直接交给外部增删 → 先 Grep 确认本分支所有调用方没有对接收返回值做 `.add()/.remove()/.sort()`，再改为只读副本/视图；`public` API 若已有外部调用方依赖可变返回值，不改并在摘要提示。

## 护栏

- **行为不变**（除修明确 bug：NPE、资源泄漏、吞异常导致静默失败）；拿不准是否改行为就保留并在摘要里点出。
- 偏好**小而聚焦**的修改：不顺手重写、不改公共 API / 方法签名、不做全文件格式化（避免产生无关 diff）。
- **逆操作与内联回退**：清理深嵌套时提炼出的辅助函数若只是一两行无意义转发包装（跳转比逻辑还重），优先内联合回去，不为凑「函数短」增加跳转层。
- **好注释白名单（不删反保）**：解释业务规则「为什么（Why）」、并发/事务边界约束、非显然正则或算法原理的注释属于高价值信息，**保留**；公共 API 的契约性 Javadoc（非复读 `@param`）也保留。
- 不新增依赖、不改 `pom.xml` / `build.gradle`。
- 改完至少跑一次编译（`mvn -q -DskipTests compile` 或项目对应命令）；若修了行为 bug 或做了任何结构移动（拆私有方法、改返回集合），跑相关单测。
- 最终摘要 **1–3 句**：改了哪些文件、清掉了哪几类 slop、编译 / 测试是否通过（如有未动的公开方法建议项，一句话附注）。
