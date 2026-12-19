import importlib.util
import re
import tempfile
import unittest
from pathlib import Path


SKILL_DIR = Path(__file__).resolve().parents[1]
SCRIPT_PATH = SKILL_DIR / "scripts" / "check_design_doc.py"
EXAMPLE_PATH = SKILL_DIR / "references" / "example.md"

spec = importlib.util.spec_from_file_location("check_design_doc", SCRIPT_PATH)
checker = importlib.util.module_from_spec(spec)
assert spec.loader is not None
spec.loader.exec_module(checker)


class CheckDesignDocTest(unittest.TestCase):
    def lint_text(self, text):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "design.md"
            path.write_text(text, encoding="utf-8")
            return checker.lint(path)

    def test_duplicate_fr_id_is_error(self):
        text = EXAMPLE_PATH.read_text(encoding="utf-8").replace(
            "| FR-02 | 并发下不超限且不误报达上限",
            "| FR-01 | 并发下不超限且不误报达上限",
            1,
        )

        report = self.lint_text(text)

        self.assertTrue(
            any("重复" in error and "FR-01" in error for error in report.errors),
            report.errors,
        )

    def test_duplicate_nfr_id_is_error(self):
        text = EXAMPLE_PATH.read_text(encoding="utf-8").replace(
            "| NFR-02 | 一致性",
            "| NFR-01 | 一致性",
            1,
        )

        report = self.lint_text(text)

        self.assertTrue(
            any("重复" in error and "NFR-01" in error for error in report.errors),
            report.errors,
        )

    def test_each_p0_fr_must_have_linked_exception_in_logic(self):
        text = (
            EXAMPLE_PATH.read_text(encoding="utf-8")
            .replace("| FR-02 | 已领", "| FR-01 | 已领")
            .replace("| FR-02 | 连续 2 次唯一键冲突", "| FR-01 | 连续 2 次唯一键冲突")
            .replace("| FR-01 / FR-02 | 回滚后重新上线时存在", "| FR-01 | 回滚后重新上线时存在")
        )

        report = self.lint_text(text)

        self.assertTrue(
            any(
                "§5" in error and "FR-02" in error and "异常" in error
                for error in report.errors
            ),
            report.errors,
        )

    def test_placeholders_ignore_inline_code_but_still_check_prose(self):
        text = EXAMPLE_PATH.read_text(encoding="utf-8").replace(
            "- **模块**：",
            "- **既有类型**：`List<String>` 仅作类型说明。\n- **模块**：",
            1,
        ).replace(
            "## 8. 开放问题",
            "待补充：这里仍应被识别。\n\n## 8. 开放问题",
            1,
        )

        report = self.lint_text(text)

        self.assertTrue(
            any("待补充" in error for error in report.errors),
            report.errors,
        )
        self.assertFalse(
            any("List" in error or "String" in error for error in report.errors),
            report.errors,
        )

    def test_undefined_id_next_to_chinese_text_is_detected(self):
        text = EXAMPLE_PATH.read_text(encoding="utf-8").replace(
            "→ 对应 FR-01、FR-02。",
            "→ 对应FR-99。",
            1,
        )

        report = self.lint_text(text)

        self.assertIn("引用了未定义的编号：FR-99", report.errors)

    def test_duplicate_acceptance_case_id_is_error(self):
        text = EXAMPLE_PATH.read_text(encoding="utf-8").replace(
            "| AC-02 | FR-01 |",
            "| AC-01 | FR-01 |",
            1,
        )

        report = self.lint_text(text)

        self.assertTrue(
            any("重复" in error and "AC-01" in error for error in report.errors),
            report.errors,
        )

    def test_each_p0_fr_must_have_exception_acceptance_case(self):
        text = (
            EXAMPLE_PATH.read_text(encoding="utf-8")
            .replace(
                "| AC-03 | FR-02 | 异常 / 并发集成 |",
                "| AC-03 | FR-02 | 正常 / 并发集成 |",
                1,
            )
            .replace(
                "| AC-05 | FR-02 | 异常 / 故障注入 |",
                "| AC-05 | FR-02 | 正常 / 故障注入 |",
                1,
            )
        )

        report = self.lint_text(text)

        self.assertTrue(
            any(
                "§7" in error and "FR-02" in error and "异常" in error
                for error in report.errors
            ),
            report.errors,
        )

    def test_blocking_open_question_prevents_final_status(self):
        text = EXAMPLE_PATH.read_text(encoding="utf-8").replace(
            "无（存量限额与 count 口径已确认，退券不在本期）。",
            """| # | 问题 | 阻塞定稿？ | 需谁决策 | 截止 | 默认走法 |
|---|---|---|---|---|---|
| Q1 | 回滚期超限数据如何处理 | 是 | TL | 2026-12-19 | 人工对账后重跑回填 |""",
            1,
        )

        report = self.lint_text(text)

        self.assertTrue(
            any("阻塞" in error and "定稿" in error for error in report.errors),
            report.errors,
        )

    def test_implementation_task_without_requirement_reference_is_error(self):
        text = EXAMPLE_PATH.read_text(encoding="utf-8").replace(
            "| FR-01 / FR-02 | 0.5 d |",
            "| — | 0.5 d |",
            1,
        )

        report = self.lint_text(text)

        self.assertTrue(
            any("DDL" in error and "未回指" in error for error in report.errors),
            report.errors,
        )

    def test_p0_fr_without_source_is_error(self):
        text = EXAMPLE_PATH.read_text(encoding="utf-8").replace(
            " | REQ-231 |",
            " | — |",
            1,
        )

        report = self.lint_text(text)

        self.assertTrue(
            any("FR-01" in error and "来源" in error for error in report.errors),
            report.errors,
        )

    def test_task_estimate_sum_must_match_header(self):
        text = EXAMPLE_PATH.read_text(encoding="utf-8").replace(
            "| 1 | DDL + 回填脚本 + 唯一索引 + 回滚演练 | 无 | Flyway 迁移脚本 + 演练记录 | FR-01 / FR-02 | 0.5 d |",
            "| 1 | DDL + 回填脚本 + 唯一索引 + 回滚演练 | 无 | Flyway 迁移脚本 + 演练记录 | FR-01 / FR-02 | 0.25 d |",
            1,
        )

        report = self.lint_text(text)

        self.assertTrue(
            any("估点" in error and "合计" in error for error in report.errors),
            report.errors,
        )

    def test_escaped_pipe_inside_table_cell_does_not_shift_columns(self):
        text = EXAMPLE_PATH.read_text(encoding="utf-8").replace(
            "，券有效且库存 > 0 | 系统 MUST",
            "，券有效 \\| 库存 > 0 | 系统 MUST",
            1,
        )

        report = self.lint_text(text)

        self.assertFalse(
            any("优先级" in warning for warning in report.warnings),
            report.warnings,
        )
        self.assertFalse(
            any("验收" in error for error in report.errors),
            report.errors,
        )

    def test_performance_nfr_measurement_requires_environment_and_scale(self):
        text = EXAMPLE_PATH.read_text(encoding="utf-8").replace(
            "预发 4C8G、120 万领取行；k6 持续 5 分钟 + APM",
            "k6 + APM",
            1,
        )

        report = self.lint_text(text)

        self.assertTrue(
            any(
                "NFR-01" in warning and "测量口径" in warning and "环境" in warning
                for warning in report.warnings
            ),
            report.warnings,
        )

    def test_placeholder_inside_pseudocode_is_detected(self):
        text = EXAMPLE_PATH.read_text(encoding="utf-8").replace(
            "function claim(userId, couponId):",
            "function <claim>(userId, couponId):",
            1,
        )

        report = self.lint_text(text)

        self.assertTrue(
            any("<claim>" in error for error in report.errors),
            report.errors,
        )

    def test_blocking_question_with_draft_status_allows_status_note(self):
        text = EXAMPLE_PATH.read_text(encoding="utf-8").replace(
            "> **文档状态**：已定稿（可实施）",
            "> **文档状态**：草案",
            1,
        ).replace(
            "无（存量限额与 count 口径已确认，退券不在本期）。",
            """| # | 问题 | 阻塞定稿？ | 需谁决策 | 截止 | 默认走法 |
|---|---|---|---|---|---|
| Q1 | 回滚期超限数据如何处理 | 是 | TL | 2026-12-19 | 人工对账 |

存在阻塞项，故不得标为「已定稿（可实施）」，保持草案。""",
            1,
        )

        report = self.lint_text(text)

        self.assertEqual(report.errors, [])

    def test_other_logic_tables_before_exception_table_do_not_break_links(self):
        prefix = """**状态迁移表**

| 状态 | 事件 | 下一状态 |
|---|---|---|
| 待领取 | claim | 已领取 |

**决策表**

| 条件 | 决策 | 依据 |
|---|---|---|
| 已领 = 2 | 拒绝 | FR-01 |

"""
        text = EXAMPLE_PATH.read_text(encoding="utf-8").replace(
            "| 关联 FR | 场景 |",
            prefix + "| 关联 FR | 场景 |",
            1,
        )

        report = self.lint_text(text)

        self.assertFalse(
            any("§5" in error for error in report.errors),
            report.errors,
        )

    def test_each_nfr_must_have_acceptance_case(self):
        text = "\n".join(
            line
            for line in EXAMPLE_PATH.read_text(encoding="utf-8").splitlines()
            if not re.match(r"^\|\s*AC-\d+\s*\|\s*NFR-", line)
        )

        report = self.lint_text(text)

        for nid in ("NFR-01", "NFR-02"):
            self.assertTrue(
                any("§7" in error and nid in error and "验收用例" in error for error in report.errors),
                report.errors,
            )

    def test_each_nfr_must_be_referenced_by_implementation_task(self):
        text = EXAMPLE_PATH.read_text(encoding="utf-8").replace(
            "| NFR-01 / NFR-02 | 0.5 d |",
            "| FR-01 | 0.5 d |",
            1,
        )

        report = self.lint_text(text)

        for nid in ("NFR-01", "NFR-02"):
            self.assertTrue(
                any("§9" in error and nid in error and "任务" in error for error in report.errors),
                report.errors,
            )

    def test_no_p0_fr_allows_no_exception_table(self):
        out = []
        skipping = False
        for line in EXAMPLE_PATH.read_text(encoding="utf-8").splitlines():
            stripped = line.strip()
            if stripped.startswith("| 关联 FR |"):
                if not skipping:
                    out.append("无，原因：仅校验逻辑改动，无新增异常面。")
                skipping = True
                continue
            if skipping:
                if stripped.startswith("|"):
                    continue
                skipping = False
            out.append(line.replace("| P0 | 给定", "| P1 | 给定"))
        text = "\n".join(out) + "\n"

        report = self.lint_text(text)

        self.assertEqual(report.errors, [])

    def test_reference_example_has_no_findings(self):
        report = checker.lint(EXAMPLE_PATH)

        self.assertEqual(report.errors, [])
        self.assertEqual(report.warnings, [])


if __name__ == "__main__":
    unittest.main()
