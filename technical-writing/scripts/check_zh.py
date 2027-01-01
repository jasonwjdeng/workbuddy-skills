#!/usr/bin/env python3
"""Lint a Chinese Markdown document against the technical-writing zh rules.

Usage:
    python3 check_zh.py <doc.md> [<doc2.md> ...] [--json] [--strict]

Errors are mechanical typography problems, judged objectively.
Warnings are wording and sentence-pattern preferences that need human judgement.
Exit code 0 when there is no error, 1 when there is at least one error.
--strict turns every warning into a failure too.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

CJK = "\u4e00-\u9fff"
CJK_RE = re.compile(f"[{CJK}]")
FENCE_RE = re.compile(r"^\s*(?:```|~~~)")
INLINE_CODE_RE = re.compile(r"`[^`\n]*`")
LINK_TARGET_RE = re.compile(r"\]\([^)\n]*\)")
URL_RE = re.compile(r"https?://\S+")
HTML_TAG_RE = re.compile(r"<[^>\n]+>")


@dataclass(frozen=True)
class Rule:
    id: str
    severity: str  # "error" | "warning"
    name: str
    hint: str
    pattern: re.Pattern


@dataclass(frozen=True)
class Finding:
    file: str
    line: int
    col: int
    rule: str
    severity: str
    name: str
    snippet: str
    hint: str


RULES: tuple[Rule, ...] = (
    Rule(
        "E01", "error", "中英文之间缺空格",
        "中文与英文之间加一个空格，如「使用 Git 提交」",
        re.compile(f"[{CJK}][A-Za-z]|[A-Za-z][{CJK}]"),
    ),
    Rule(
        "E02", "error", "中文句子里用了半角标点",
        "中文句子里用全角标点：，；：！？。",
        re.compile(f"[{CJK}][,;:!?]|[{CJK}]\\.(?=\\s|$)"),
    ),
    Rule(
        "E03", "error", "斜杠表示「或」",
        "写出连接词：创建或删除、读写",
        re.compile(f"[{CJK}]/[{CJK}]"),
    ),
    Rule(
        "E04", "error", "用 (s) 表示复数",
        "中文不写复数后缀，直接写「文件」或「多个文件」",
        re.compile(r"[A-Za-z]+\(s\)"),
    ),
    Rule(
        "W01", "warning", "中文与数字之间缺空格",
        "中文与阿拉伯数字之间加一个空格，如「共 3 个」「第 1 章」",
        re.compile(f"[{CJK}][0-9]|[0-9][{CJK}]"),
    ),
    Rule(
        "W02", "warning", "中文句子里用了半角括号",
        "中文句子用全角括号（），纯英文或纯代码内容可留半角",
        re.compile(f"[{CJK}]\\(|\\)[{CJK}]"),
    ),
    Rule(
        "W03", "warning", "空心词或套话",
        "换成动作、数字或事实；能删就删",
        re.compile(
            "赋能|抓手|闭环|助力|深度融合|无缝衔接|开箱即用|丝滑|极致|一键搞定"
            "|众所周知|值得注意的是|需要指出的是|值得一提的是|至关重要|不可或缺"
            "|极大地|全面提升|显著提升"
        ),
    ),
    Rule(
        "W04", "warning", "轻动词",
        "去掉「进行」「做出」「加以」，让动词自己干活：调整配置、验证",
        re.compile(
            f"(?:进行|做出|作出|加以)(?:一次|一个|了)?[^，。；：\\n]{{0,4}}?"
            "(?:操作|处理|配置|检查|修改|调整|优化|分析|验证|评估|排查|管理|测试)"
        ),
    ),
    Rule(
        "W05", "warning", "「通过……来」套壳",
        "删掉「来」，或把目的写成动宾：查看日志定位问题",
        re.compile(f"通过[^，。；\\n]{{1,20}}来"),
    ),
    Rule(
        "W06", "warning", "冗长的条件状语",
        "缩成「超时后」「请求失败时」，条件放句首",
        re.compile(f"在[^，。；\\n]{{1,20}}的情况下|当[^，。；\\n]{{1,20}}(?:的时候|时)"),
    ),
    Rule(
        "W07", "warning", "因果词堆叠",
        "删掉「从而」「进而」「以便」，动作顺序已经表达因果",
        re.compile("从而|进而|以便"),
    ),
    Rule(
        "W08", "warning", "短距离内三个「的」",
        "长定语拆成两句，一句最多一个「的」",
        re.compile(f"(?:的[^，。；：！？、\\n]{{0,6}}){{3}}"),
    ),
    Rule(
        "W09", "warning", "人称用「您」",
        "人称统一用「你」，全文不混用",
        re.compile("您"),
    ),
    Rule(
        "W10", "warning", "步骤句带「请」",
        "步骤句直接写命令，整篇「请」最多一次",
        re.compile(r"^\s*(?:[-*+]|\d+[.、)])\s*请"),
    ),
    Rule(
        "W11", "warning", "标题带句号",
        "标题不加句号",
        re.compile(r"^#{1,6}\s+.*[。.]\s*$"),
    ),
    Rule(
        "W12", "warning", "中文里用弯双引号",
        "引号统一用「」，嵌套用『』",
        re.compile("“[^”\\n]*”|“|”"),
    ),
)


def _blank(match: re.Match) -> str:
    return " " * len(match.group(0))


def clean_line(line: str) -> str:
    """Erase spans that should not be linted, keeping column offsets stable."""
    out = INLINE_CODE_RE.sub(_blank, line)
    out = LINK_TARGET_RE.sub(_blank, out)
    out = URL_RE.sub(_blank, out)
    out = HTML_TAG_RE.sub(_blank, out)
    return out


def _snippet(raw: str, start: int, end: int, pad: int = 8) -> str:
    left = max(0, start - pad)
    right = min(len(raw), end + pad)
    return raw[left:right].strip()


def lint_text(text: str, origin: str = "<text>") -> list[Finding]:
    findings: list[Finding] = []
    in_fence = False
    for lineno, raw in enumerate(text.splitlines(), start=1):
        if FENCE_RE.match(raw):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        cleaned = clean_line(raw)
        if not CJK_RE.search(cleaned):
            continue
        for rule in RULES:
            for match in rule.pattern.finditer(cleaned):
                findings.append(
                    Finding(
                        file=origin,
                        line=lineno,
                        col=match.start() + 1,
                        rule=rule.id,
                        severity=rule.severity,
                        name=rule.name,
                        snippet=_snippet(raw, match.start(), match.end()),
                        hint=rule.hint,
                    )
                )
    return findings


def lint(path: Path) -> list[Finding]:
    return lint_text(path.read_text(encoding="utf-8"), str(path))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Lint Chinese Markdown against the technical-writing zh rules."
    )
    parser.add_argument("paths", nargs="+", metavar="FILE", help="Markdown file to lint")
    parser.add_argument("--json", action="store_true", help="print findings as JSON")
    parser.add_argument(
        "--strict", action="store_true", help="treat warnings as failures"
    )
    args = parser.parse_args(argv)

    findings: list[Finding] = []
    for name in args.paths:
        path = Path(name)
        if not path.is_file():
            print(f"no such file: {name}", file=sys.stderr)
            return 2
        findings.extend(lint(path))

    errors = [f for f in findings if f.severity == "error"]
    warnings = [f for f in findings if f.severity == "warning"]

    if args.json:
        print(
            json.dumps(
                {
                    "findings": [asdict(f) for f in findings],
                    "errors": len(errors),
                    "warnings": len(warnings),
                },
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        for f in findings:
            print(
                f"{f.file}:{f.line}:{f.col}  "
                f"[{f.rule} {f.severity}] {f.name}  「{f.snippet}」  {f.hint}"
            )
        print(
            f"\n{len(findings)} findings: {len(errors)} error, {len(warnings)} warning"
        )

    failed = bool(errors) or (args.strict and bool(warnings))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
