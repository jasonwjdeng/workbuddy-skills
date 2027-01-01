#!/usr/bin/env python3
"""Scan Chinese text for AI-slop patterns (unslop zh catalog, Z01-Z19).

Usage:
    python3 slop_zh.py <file> [<file2> ...] [--json]

Exit code 0 = no finding, 1 = at least one finding, 2 = bad input.
Inline code, fenced code blocks, link targets, URLs and HTML tags are skipped,
so quoting a slop phrase as an example does not trip the scanner.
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
    name: str
    hint: str
    pattern: re.Pattern


@dataclass(frozen=True)
class Finding:
    file: str
    line: int
    col: int
    rule: str
    name: str
    snippet: str
    hint: str


RULES: tuple[Rule, ...] = (
    Rule(
        "Z01", "空心大词",
        "写具体动作或可核对的结果，删掉大词",
        re.compile(
            "赋能|抓手|闭环|助力|打造|深耕|全方位|多维度|深度融合|无缝衔接"
            "|开箱即用|丝滑|极致|一键搞定|体系化|生态化|革命性|颠覆性"
        ),
    ),
    Rule(
        "Z02", "无数字的夸大",
        "给数字或事实；没有数字就删掉修饰",
        re.compile(
            "大幅提升|大幅提高|极大(?:地)?提升|全面提升|质的飞跃|事半功倍"
            "|立竿见影|前所未有|史无前例|至关重要|不可或缺|举足轻重|首屈一指"
        ),
    ),
    Rule(
        "Z03", "套话提示语",
        "删掉，直接说事",
        re.compile(
            "值得注意的是|需要指出的是|值得一提的是|值得关注的是|众所周知"
            "|不可否认|毋庸置疑|显而易见|不难发现|可以看到的是"
        ),
    ),
    Rule(
        "Z04", "总结过渡套词",
        "删掉，结论放首句，理由跟后面",
        re.compile("综上所述|总而言之|总的来说|总体而言|一言以蔽之|换句话说|简而言之|概括来说"),
    ),
    Rule(
        "Z05", "抽象黑话",
        "换成具体机制或可验证的说法",
        re.compile("底层逻辑|顶层设计|组合拳|认知升级|方法论沉淀|价值闭环|降维打击"),
    ),
    Rule(
        "Z06", "客服腔与 AI 助理腔",
        "删掉；对话收尾直接停在事实或下一步",
        re.compile(
            "希望这(?:对你|能对你|对您)(?:有所帮助|有帮助)?|如有(?:任何)?(?:问题|疑问)"
            "|随时(?:告诉|问)我|很高兴(?:为|帮)(?:您|你)|当然可以[！!]?|这是一个很好的问题"
            "|好问题[！!]|让我(?:来)?(?:帮|为)(?:您|你)|如果你还有(?:其他|任何)"
        ),
    ),
    Rule(
        "Z07", "口号式使动",
        "写读者要做的动作或可核对的结果",
        re.compile("一键(?:搞定|开启|实现)|告别[^，。\\n]{1,10}|让[^，。\\n]{1,12}(?:不再是|变得简单|触手可及|唾手可得)"),
    ),
    Rule(
        "Z08", "对举句式",
        "直接说后半句；A 与 B 的对举只留真正需要的那半",
        re.compile("不是[^。；\\n]{1,20}?而是"),
    ),
    Rule(
        "Z10", "递进叠加",
        "砍成一句事实，不用「不仅…而且…」叠上去",
        re.compile("不仅[^。；\\n]{1,15}(?:而且|更是|还)|既[^。；\\n]{1,12}又[^。；\\n]{1,12}(?:更|还)"),
    ),
    Rule(
        "Z11", "序词串场",
        "真列表用编号列表，正文里不用序词串场",
        re.compile("(?:^|[。；\\n])\\s*(?:首先|其次|再次|最后|第一|第二|第三)[，、,]"),
    ),
    Rule(
        "Z12", "自问自答开场",
        "直接给结论或读者要做的动作",
        re.compile("你是否|你是不是|你有没有|是不是经常|有没有想过|为什么说[^？?\\n]{0,12}[？?]"),
    ),
    Rule(
        "Z13", "升华结尾",
        "删掉；写具体后果、下一步或不做会怎样",
        re.compile("这不仅是[^。\\n]{1,15}更是|某种意义(?:上|而言)|背后的本质|真正的[^，。\\n]{1,8}是[^，。\\n]{1,10}|这告诉我们"),
    ),
    Rule(
        "Z14", "破折号插入语",
        "改句号、逗号或括号，一段最多留一处",
        re.compile("——[^—\\n]{1,40}——"),
    ),
    Rule(
        "Z15", "万能冒号",
        "改成句号；冒号只引列表或例子",
        re.compile("(?:关键是|这意味着|重点是|结论是)[：:]"),
    ),
    Rule(
        "Z16", "「让我们」「带你」",
        "直接祈使或陈述；点名施动者",
        re.compile("让我们|带(?:你|您)(?:走进|了解|看看|一起)"),
    ),
    Rule(
        "Z17", "被动堆叠",
        "点名施动者：谁在做这个动作",
        re.compile("被[^，。；\\n]{1,8}所|得到了?[^，。；\\n]{0,6}(?:提升|改善|优化|增强)"),
    ),
    Rule(
        "Z18", "轻动词",
        "去掉「进行」「做出」「加以」，让动词自己干活",
        re.compile(
            "(?:进行|做出|作出|加以)(?:一次|一个|了)?[^，。；：\\n]{0,4}?"
            "(?:操作|处理|配置|检查|修改|调整|优化|分析|验证|评估|排查|管理|测试|提升|改善)"
        ),
    ),
    Rule(
        "Z19", "三个「的」连用",
        "长定语拆成两句，一句最多一个「的」",
        re.compile("(?:的[^，。；：！？、\\n]{0,6}){3}"),
    ),
)


def _blank(match: re.Match) -> str:
    return " " * len(match.group(0))


def clean_line(line: str) -> str:
    """Erase spans that should not be scanned, keeping column offsets stable."""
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
        description="Scan Chinese text for AI-slop patterns (unslop Z01-Z19)."
    )
    parser.add_argument("paths", nargs="+", metavar="FILE", help="file to scan")
    parser.add_argument("--json", action="store_true", help="print findings as JSON")
    args = parser.parse_args(argv)

    findings: list[Finding] = []
    for name in args.paths:
        path = Path(name)
        if not path.is_file():
            print(f"no such file: {name}", file=sys.stderr)
            return 2
        findings.extend(lint(path))

    if args.json:
        print(
            json.dumps(
                {"findings": [asdict(f) for f in findings], "total": len(findings)},
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        for f in findings:
            print(f"{f.file}:{f.line}:{f.col}  [{f.rule}] {f.name}  「{f.snippet}」  {f.hint}")
        print(f"\n{len(findings)} findings")

    return 1 if findings else 0


if __name__ == "__main__":
    raise SystemExit(main())
