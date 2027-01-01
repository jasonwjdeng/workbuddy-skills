import importlib.util
import io
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path


SKILL_DIR = Path(__file__).resolve().parents[1]
SCRIPT_PATH = SKILL_DIR / "scripts" / "check_zh.py"
REFERENCE_PATH = SKILL_DIR / "references" / "zh.md"

spec = importlib.util.spec_from_file_location("check_zh", SCRIPT_PATH)
checker = importlib.util.module_from_spec(spec)
assert spec.loader is not None
sys.modules.setdefault("check_zh", checker)
spec.loader.exec_module(checker)


class CheckZhTest(unittest.TestCase):
    def ids(self, text):
        return [f.rule for f in checker.lint_text(text, "t.md")]

    def test_clean_sentence_has_no_findings(self):
        text = "使用 Git 提交，共 3 个文件。\n"
        self.assertEqual(self.ids(text), [])

    def test_cjk_latin_without_space_is_error(self):
        findings = checker.lint_text("使用Git提交。\n", "t.md")
        self.assertEqual({f.rule for f in findings}, {"E01"})
        self.assertTrue(all(f.severity == "error" for f in findings))

    def test_halfwidth_punctuation_is_error(self):
        ids = self.ids("配置完成,可以启动.\n")
        self.assertEqual(ids, ["E02", "E02"])

    def test_slash_for_or_is_error(self):
        self.assertIn("E03", self.ids("支持创建/删除告警规则。\n"))

    def test_plural_s_suffix_is_error(self):
        self.assertIn("E04", self.ids("删除 file(s) 后重试。\n"))

    def test_cjk_digit_spacing_is_warning(self):
        findings = checker.lint_text("共3个文件。\n", "t.md")
        self.assertIn(("W01", "warning"), [(f.rule, f.severity) for f in findings])

    def test_halfwidth_parens_are_warning(self):
        self.assertIn("W02", self.ids("超时(默认 30 秒)后重试。\n"))

    def test_banned_word_is_warning(self):
        self.assertIn("W03", self.ids("这项能力赋能全链路。\n"))

    def test_light_verb_is_warning(self):
        self.assertIn("W04", self.ids("对配置进行调整。\n"))

    def test_tongguo_lai_is_warning(self):
        self.assertIn("W05", self.ids("通过日志来定位问题。\n"))

    def test_condition_phrase_is_warning(self):
        ids = self.ids("在超时的情况下重试。\n")
        self.assertIn("W06", ids)
        ids = self.ids("当请求失败时重试。\n")
        self.assertIn("W06", ids)

    def test_causal_word_is_warning(self):
        self.assertIn("W07", self.ids("先校验签名，从而拒绝伪造请求。\n"))

    def test_three_de_is_warning(self):
        self.assertIn("W08", self.ids("配置文件里的默认值的加载顺序的问题。\n"))

    def test_nin_is_warning(self):
        self.assertIn("W09", self.ids("您可以先运行脚本。\n"))

    def test_please_in_step_is_warning(self):
        self.assertIn("W10", self.ids("1. 请先执行命令。\n"))

    def test_heading_period_is_warning(self):
        self.assertIn("W11", self.ids("# 日志配置说明。\n"))

    def test_curly_quote_pair_counts_once(self):
        findings = checker.lint_text("默认值是 “30”。\n", "t.md")
        matched = [f for f in findings if f.rule == "W12"]
        self.assertEqual(len(matched), 1)

    def test_inline_code_and_fence_are_skipped(self):
        text = "执行 `使用Git提交` 看看。\n\n```\n在超时的情况下运行 file(s)\n```\n"
        self.assertEqual(self.ids(text), [])

    def test_url_and_html_are_skipped(self):
        text = "参见 <https://example.com/中文,abc> 和 [文档](docs/中文.md)。\n"
        self.assertEqual(self.ids(text), [])

    def test_non_chinese_text_is_skipped(self):
        self.assertEqual(self.ids("Run `make test` and check file(s) in tmp.\n"), [])


class CheckZhCliTest(unittest.TestCase):
    def write(self, tmpdir, text):
        path = Path(tmpdir) / "doc.md"
        path.write_text(text, encoding="utf-8")
        return str(path)

    def run_cli(self, argv):
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = checker.main(argv)
        return code, buf.getvalue()

    def test_error_exits_one(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            code, out = self.run_cli([self.write(tmpdir, "使用Git提交。\n")])
        self.assertEqual(code, 1)
        self.assertIn("E01", out)

    def test_warning_only_exits_zero(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = self.write(tmpdir, "通过日志来定位问题。\n")
            code, _ = self.run_cli([path])
            strict_code, _ = self.run_cli([path, "--strict"])
        self.assertEqual(code, 0)
        self.assertEqual(strict_code, 1)

    def test_json_output_shape(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = self.write(tmpdir, "使用Git提交。\n")
            _, out = self.run_cli([path, "--json"])
        payload = checker.json.loads(out)
        self.assertEqual(payload["errors"], 2)  # 使用|Git 与 Git|提交 各一处
        self.assertEqual(payload["findings"][0]["rule"], "E01")

    def test_missing_file_exits_two(self):
        with redirect_stderr(io.StringIO()):
            code, _ = self.run_cli(["/no/such/file.md"])
        self.assertEqual(code, 2)


class ReferenceZhSelfCheckTest(unittest.TestCase):
    def test_reference_zh_is_clean(self):
        findings = checker.lint(REFERENCE_PATH)
        self.assertEqual(
            [(f.line, f.rule, f.snippet) for f in findings], []
        )

    def test_every_rule_has_one_firing(self):
        bullets = "\n".join(
            [
                "使用Git提交。",
                "配置完成,可以启动.",
                "创建/删除。",
                "file(s) 列表。",
                "共3个。",
                "超时(默认 30 秒)后重试。",
                "这项能力赋能全链路。",
                "对配置进行调整。",
                "通过日志来定位问题。",
                "在超时的情况下重试。",
                "先校验签名，从而拒绝伪造请求。",
                "配置文件里的默认值的加载顺序的问题。",
                "您可以先运行脚本。",
                "1. 请先执行命令。",
                "# 日志配置说明。",
                "默认值是 “30”。",
            ]
        )
        fired = {f.rule for f in checker.lint_text(bullets + "\n", "t.md")}
        declared = {rule.id for rule in checker.RULES}
        self.assertEqual(declared - fired, set())


if __name__ == "__main__":
    unittest.main()
