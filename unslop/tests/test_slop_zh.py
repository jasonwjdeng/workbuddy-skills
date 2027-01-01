import importlib.util
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path


SKILL_DIR = Path(__file__).resolve().parents[1]
SCRIPT_PATH = SKILL_DIR / "scripts" / "slop_zh.py"
ZH_DOC = SKILL_DIR / "references" / "zh.md"
EN_DOC = SKILL_DIR / "references" / "en.md"

spec = importlib.util.spec_from_file_location("slop_zh", SCRIPT_PATH)
slop = importlib.util.module_from_spec(spec)
assert spec.loader is not None
sys.modules.setdefault("slop_zh", slop)
spec.loader.exec_module(slop)

FIXTURES = {
    "Z01": "这项能力赋能全链路。",
    "Z02": "性能大幅提升。",
    "Z03": "值得注意的是，日志会滚动。",
    "Z04": "综上所述，方案可行。",
    "Z05": "先搭顶层设计再谈细节。",
    "Z06": "希望这能对你有所帮助！",
    "Z07": "一键搞定部署。",
    "Z08": "不是配置问题，而是版本问题。",
    "Z10": "不仅报了错，而且还拖慢了构建。",
    "Z11": "首先，装依赖。",
    "Z12": "你是否遇到过配置不生效？",
    "Z13": "这不仅是工具升级，更是思维转变。",
    "Z14": "改完配置——记得重启——再跑一次。",
    "Z15": "关键是：先停流量。",
    "Z16": "让我们来看看日志。",
    "Z17": "吞吐量得到了显著提升。",
    "Z18": "对此进行了优化。",
    "Z19": "配置文件里的默认值的加载顺序的问题。",
}


class SlopZhTest(unittest.TestCase):
    def ids(self, text):
        return [f.rule for f in slop.lint_text(text, "t.md")]

    def test_clean_sentence_has_no_findings(self):
        self.assertEqual(self.ids("改完配置后重启服务，日志回到滚动状态。\n"), [])

    def test_each_fixture_fires_its_rule(self):
        for rule_id, text in FIXTURES.items():
            with self.subTest(rule_id=rule_id):
                self.assertIn(rule_id, self.ids(text + "\n"))

    def test_declared_rules_are_all_covered(self):
        declared = {rule.id for rule in slop.RULES}
        self.assertEqual(declared - set(FIXTURES), set())

    def test_z09_is_manual_only(self):
        self.assertNotIn("Z09", {rule.id for rule in slop.RULES})
        self.assertIn("Z09", ZH_DOC.read_text(encoding="utf-8"))

    def test_inline_code_and_fence_are_skipped(self):
        text = "执行 `赋能业务` 看看。\n\n```\n此外值得注意的是还有代码\n```\n"
        self.assertEqual(self.ids(text), [])

    def test_url_and_link_target_are_skipped(self):
        text = "见 <https://example.com/赋能> 与 [文档](docs/闭环.md)。\n"
        self.assertEqual(self.ids(text), [])

    def test_non_chinese_text_is_skipped(self):
        self.assertEqual(self.ids("Hopefully this helps with the enhancement.\n"), [])

    def test_zh_doc_is_self_clean(self):
        self.assertEqual(slop.lint(ZH_DOC), [])

    def test_en_doc_has_no_findings(self):
        self.assertEqual(slop.lint(EN_DOC), [])


class SlopZhCliTest(unittest.TestCase):
    def write(self, tmpdir, text):
        path = Path(tmpdir) / "text.md"
        path.write_text(text, encoding="utf-8")
        return str(path)

    def run_cli(self, argv):
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = slop.main(argv)
        return code, buf.getvalue()

    def test_findings_exit_one(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            code, out = self.run_cli([self.write(tmpdir, "希望这能对你有所帮助！\n")])
        self.assertEqual(code, 1)
        self.assertIn("Z06", out)

    def test_clean_exits_zero(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            code, out = self.run_cli([self.write(tmpdir, "日志每 100 MB 滚动一次。\n")])
        self.assertEqual(code, 0)
        self.assertIn("0 findings", out)

    def test_json_output_shape(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = self.write(tmpdir, "一键搞定部署。\n")
            _, out = self.run_cli([path, "--json"])
        payload = json.loads(out)
        self.assertEqual(payload["total"], len(payload["findings"]))
        self.assertTrue(any(f["rule"] == "Z07" for f in payload["findings"]))

    def test_missing_file_exits_two(self):
        with redirect_stderr(io.StringIO()):
            code, _ = self.run_cli(["/no/such/file.md"])
        self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()
