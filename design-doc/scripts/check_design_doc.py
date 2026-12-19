#!/usr/bin/env python3
"""Lint a lightweight Design Doc (Markdown) against the design-doc skill rules.

Usage:
    python3 check_design_doc.py <design-doc.md> [--json]

Exit code 0 = no errors (warnings allowed), 1 = has errors.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from decimal import Decimal
from pathlib import Path

SECTION_ORDER = [
    (1, "目标", ("目标", "非目标")),
    (2, "功能需求", ("功能",)),
    (3, "非功能需求", ("非功能", "NFR")),
    (4, "高层设计", ("高层设计",)),
    (5, "逻辑设计", ("逻辑设计",)),
    (6, "影响分析与回滚", ("影响分析",)),
    (7, "验收", ("验收",)),
    (8, "开放问题", ("开放问题",)),
    (9, "实施拆分与 DoD", ("实施", "DoD")),
]

REQUIRED_HEADER_FIELDS = ["文档状态", "版本", "日期", "作者", "结论先行"]
OPTIONAL_HEADER_FIELDS = ["评审人", "实施人", "关联"]

PLACEHOLDER_RE = re.compile(r"(?<![A-Za-z0-9_])<[^<>\n]{1,40}>|TODO|TBD|FIXME|待补充|待补齐|待填写")
VAGUE_WORDS = ["友好", "尽量", "视情况", "应该没问题", "高性能", "快速响应", "安全可靠", "大概", "差不多"]
ID_RE = re.compile(r"(?<![A-Za-z0-9_])(?:FR|NFR)-\d+(?![A-Za-z0-9_])")
FR_ROW_RE = re.compile(r"^\|\s*(FR-\d+)\s*\|")
NFR_ROW_RE = re.compile(r"^\|\s*(NFR-\d+)\s*\|")
IMPACT_ROWS = ["决策门类", "爆炸半径", "改动清单", "发布与开关", "回滚方案"]


class Report:
    def __init__(self) -> None:
        self.errors: list[str] = []
        self.warnings: list[str] = []

    def err(self, msg: str) -> None:
        self.errors.append(msg)

    def warn(self, msg: str) -> None:
        self.warnings.append(msg)


def strip_fences(text: str) -> str:
    return re.sub(r"```.*?```", "", text, flags=re.S)


def strip_inline_code(text: str) -> str:
    return re.sub(r"`[^`\n]*`", "", text)


def split_md_row(line: str) -> list[str]:
    core = line.strip()
    if core.startswith("|"):
        core = core[1:]
    if core.endswith("|") and not core.endswith(r"\|"):
        core = core[:-1]
    return [cell.strip() for cell in re.split(r"(?<!\\)\|", core)]


def split_sections(text: str) -> tuple[dict[int, str], list[tuple[int, str]]]:
    headings: list[tuple[int, str, int]] = []
    lines = text.splitlines()
    for i, line in enumerate(lines):
        m = re.match(r"^##\s+(\d+)\.\s*(.+?)\s*$", line)
        if m:
            headings.append((int(m.group(1)), m.group(2), i))
    sections: dict[int, str] = {}
    for idx, (num, _title, start) in enumerate(headings):
        end = headings[idx + 1][2] if idx + 1 < len(headings) else len(lines)
        sections[num] = "\n".join(lines[start + 1 : end])
    return sections, [(n, t) for n, t, _ in headings]


def is_separator_row(line: str) -> bool:
    cells = split_md_row(line)
    return bool(cells) and all(re.fullmatch(r":?-+:?", cell.strip()) for cell in cells)


def extract_tables(text: str) -> list[list[str]]:
    tables: list[list[str]] = []
    current: list[str] = []
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("|"):
            current.append(stripped)
            continue
        if current:
            tables.append(current)
            current = []
    if current:
        tables.append(current)
    return tables


def header_status(head: str) -> str:
    match = re.search(r"\*\*文档状态\*\*\s*[：:]\s*([^｜|\n]+)", head)
    return match.group(1).strip() if match else ""


def check_header(text: str, r: Report) -> None:
    head = text.split("## ", 1)[0]
    for field in REQUIRED_HEADER_FIELDS:
        if field not in head:
            r.err(f"头部缺少必填字段：{field}")
    for field in OPTIONAL_HEADER_FIELDS:
        if field not in head:
            r.warn(f"头部缺少字段（按需）：{field}")
    if "结论先行" in head:
        for kw in ["目标", "范围", "估点", "关键决策"]:
            if kw not in head.split("结论先行", 1)[1]:
                r.warn(f"头部「结论先行」建议包含：{kw}")


def check_sections(sections: dict[int, str], headings: list[tuple[int, str]], r: Report) -> None:
    found = [n for n, _ in headings]
    expected = [x[0] for x in SECTION_ORDER]
    if found != expected:
        missing = [n for n in expected if n not in found]
        extra = [n for n in found if n not in expected]
        if missing:
            r.err(f"章节缺失：§{', §'.join(map(str, missing))}（应为 §1–§9 九节）")
        if extra:
            r.err(f"出现意外编号章节：§{', §'.join(map(str, extra))}")
        if not missing and not extra and found != expected:
            r.err(f"章节顺序或重复异常：{found}")
    for num, _label, kws in SECTION_ORDER:
        if num in sections:
            title = next((t for n, t in headings if n == num), "")
            if not any(k in title for k in kws):
                r.err(f"§{num} 标题应包含「{kws[0]}」，当前为「{title}」")


def check_placeholders(text: str, r: Report) -> None:
    hits = []
    for i, line in enumerate(text.splitlines(), 1):
        prose = strip_inline_code(line)
        if PLACEHOLDER_RE.search(prose):
            hits.append(f"L{i}: {line.strip()[:80]}")
    for h in hits[:5]:
        r.err(f"残留占位符：{h}")
    if len(hits) > 5:
        r.err(f"……另有 {len(hits) - 5} 处占位符未替换")


def check_requirements(sections: dict[int, str], full_text: str, r: Report) -> tuple[set[str], set[str], set[str]]:
    fr_ids: set[str] = set()
    nfr_ids: set[str] = set()
    p0_fr_ids: set[str] = set()

    sec2 = sections.get(2, "")
    fr_rows = []
    for line in sec2.splitlines():
        m = FR_ROW_RE.match(line)
        if m:
            cells = split_md_row(line)
            if m.group(1) in fr_ids:
                r.err(f"FR 编号重复：{m.group(1)}")
            fr_ids.add(m.group(1))
            fr_rows.append((m.group(1), cells))
    if not fr_rows:
        r.err("§2 未找到 FR 表格行（应以 `| FR-01 |` 开头）")
    for fid, cells in fr_rows:
        if len(cells) < 7:
            r.err(f"{fid} 表格列数不足（需 7 列：编号/需求/触发/行为/优先级/验收/来源），当前 {len(cells)}")
            continue
        priority, acceptance, source = cells[4], cells[5], cells[6]
        if priority == "P0":
            p0_fr_ids.add(fid)
        if priority not in ("P0", "P1", "P2"):
            r.warn(f"{fid} 优先级应为 P0/P1/P2，当前「{priority}」")
        if len(acceptance) < 8:
            r.err(f"{fid} 缺少可判定验收标准（验收列过短）")
        if not source or source in ("-", "—"):
            if priority == "P0":
                r.err(f"P0 {fid} 缺少需求来源")
            else:
                r.warn(f"{fid} 缺少需求来源")
        if "MUST" not in cells[3] and "当" not in cells[2]:
            r.warn(f"{fid} 系统行为建议写成「当…系统 MUST…」")
    if "业务不变量" not in sec2:
        r.err("§2 缺少「业务不变量」一行（没有可写「无，原因：…」）")

    sec3 = sections.get(3, "")
    nfr_rows = []
    for line in sec3.splitlines():
        m = NFR_ROW_RE.match(line)
        if m:
            cells = split_md_row(line)
            if m.group(1) in nfr_ids:
                r.err(f"NFR 编号重复：{m.group(1)}")
            nfr_ids.add(m.group(1))
            nfr_rows.append((m.group(1), cells))
    if not nfr_rows and "不适用" not in sec3 and "无" not in sec3:
        r.warn("§3 未找到 NFR 行，且未说明不适用类别")
    for nid, cells in nfr_rows:
        if len(cells) < 6:
            r.err(f"{nid} 表格列数不足（需 6 列：编号/类别/目标值/测量口径/验证时点/优先级）")
            continue
        if cells[5] != "P0":
            r.err(f"{nid} 优先级应为 P0（NFR 只留 P0），当前「{cells[5]}」")
        for idx, name in ((2, "目标值"), (3, "测量口径"), (4, "验证时点")):
            if len(cells[idx]) < 2:
                r.err(f"{nid} 缺少三件套之一：{name}")
        if "性能" in cells[1]:
            measurement = cells[3]
            checks = (
                ("环境", r"(?:\d+\s*[CG]|\d+\s*核|预发|生产|测试环境)",),
                ("数据规模", r"\d+\s*(?:万|千|亿)?[^\n，；、]{0,8}(?:行|条|记录|用户|样本)",),
                ("持续时长或样本量", r"(?:持续|\d+\s*(?:秒|分钟|小时|次)|样本量)",),
            )
            for label, pattern in checks:
                if not re.search(pattern, measurement):
                    r.warn(f"{nid} 测量口径缺少{label}")

    # undefined references anywhere
    defined = fr_ids | nfr_ids
    body = strip_inline_code(strip_fences(full_text))
    used_ids = {m.group(0) for m in ID_RE.finditer(body)}
    for uid in sorted(used_ids - defined):
        r.err(f"引用了未定义的编号：{uid}")

    # P0 FR must appear in §7 acceptance
    sec7 = sections.get(7, "")
    for fid, cells in fr_rows:
        if len(cells) >= 7 and cells[4] == "P0" and fid not in sec7:
            r.err(f"P0 {fid} 在 §7 验收中无对应用例")

    # §4/§5/§9 should reference IDs
    for num in (4, 5, 9):
        sec = sections.get(num, "")
        if sec and not ID_RE.search(sec):
            r.warn(f"§{num} 未回指任何 FR / NFR 编号")
    return fr_ids, nfr_ids, p0_fr_ids


def check_logic(sections: dict[int, str], p0_fr_ids: set[str], r: Report) -> None:
    sec5 = sections.get(5, "")
    blocks = re.findall(r"```(?:text|txt|plain)?\n(.*?)```", sec5, flags=re.S)
    if not blocks:
        r.err("§5 未找到主流程伪代码代码块")
    else:
        lines = [l for l in blocks[0].splitlines() if l.strip()]
        if len(lines) > 15:
            r.warn(f"§5 主流程伪代码 {len(lines)} 行，超过 15 行建议")

    tables = extract_tables(sec5)
    exception_table = None
    for table in tables:
        if not table:
            continue
        header = split_md_row(table[0])
        if header and header[0] == "关联 FR":
            exception_table = table
            break
    linked_fr_ids: set[str] = set()
    if exception_table is not None:
        for line in exception_table[1:]:
            if is_separator_row(line):
                continue
            cells = split_md_row(line)
            if cells:
                linked_fr_ids.update(m.group(0) for m in ID_RE.finditer(cells[0]))
    elif p0_fr_ids:
        r.err("§5 边界异常表缺少「关联 FR」列")
    elif "无，原因" not in sec5 and "不涉及" not in sec5:
        r.err("§5 缺少边界异常表；无 P0 FR 且确无异常面时可写「无，原因：…」")

    for fid in sorted(p0_fr_ids - linked_fr_ids):
        r.err(f"§5 P0 {fid} 缺少关联的异常路径")
    if "幂等" not in sec5:
        r.warn("§5 缺少「幂等与并发」一行（不涉及也要写明理由）")


def check_impact(sections: dict[int, str], r: Report) -> None:
    sec6 = sections.get(6, "")
    row_map: dict[str, list[str]] = {}
    for line in sec6.splitlines():
        if not line.strip().startswith("|") or re.match(r"^\|\s*-", line.strip()):
            continue
        cells = split_md_row(line)
        if cells and cells[0] in IMPACT_ROWS:
            row_map[cells[0]] = cells
    for label in IMPACT_ROWS:
        if label not in row_map:
            r.err(f"§6 影响分析缺少行：{label}")
            continue
        cells = row_map[label]
        if len(cells) < 3 or len(cells[1]) < 2 or len(cells[2]) < 2:
            r.err(f"§6「{label}」需同时填写「结论」与「依据 / 动作」")


def check_acceptance_and_dod(
    sections: dict[int, str],
    p0_fr_ids: set[str],
    nfr_ids: set[str],
    full_text: str,
    r: Report,
) -> None:
    sec7 = sections.get(7, "")
    ac_ids: set[str] = set()
    p0_with_exception_case: set[str] = set()
    nfr_with_acceptance: set[str] = set()
    for line in sec7.splitlines():
        m = re.match(r"^\|\s*(AC-\d+)\s*\|", line)
        if not m:
            continue
        if m.group(1) in ac_ids:
            r.err(f"验收用例编号重复：{m.group(1)}")
        ac_ids.add(m.group(1))
        cells = split_md_row(line)
        if len(cells) < 2:
            continue
        for ref_match in ID_RE.finditer(cells[1]):
            ref = ref_match.group(0)
            if ref.startswith("NFR-"):
                nfr_with_acceptance.add(ref)
            elif len(cells) >= 3 and "异常" in cells[2]:
                p0_with_exception_case.add(ref)
    for fid in sorted(p0_fr_ids - p0_with_exception_case):
        r.err(f"§7 P0 {fid} 缺少异常路径验收用例")
    for nid in sorted(nfr_ids - nfr_with_acceptance):
        r.err(f"§7 {nid} 缺少验收用例")
    if "上线观察" not in sec7:
        r.warn("§7 建议包含「上线观察」（看哪些指标 / 什么信号算异常）")
    sec8 = sections.get(8, "")
    if not sec8.strip():
        r.err("§8 开放问题为空（无则写「无」）")
    status = header_status(full_text.split("## ", 1)[0])
    if "已定稿" in status:
        for line in sec8.splitlines():
            if not line.strip().startswith("|") or is_separator_row(line):
                continue
            cells = split_md_row(line)
            if len(cells) >= 3 and cells[0] != "#" and cells[2] == "是":
                r.err("存在阻塞定稿的开放问题，文档状态不得标为「已定稿（可实施）」")
                break
    sec9 = sections.get(9, "")
    if "DoD" not in sec9:
        r.err("§9 缺少 DoD")
    task_rows = [l for l in sec9.splitlines() if re.match(r"^\|\s*\d+\s*\|", l)]
    if not task_rows:
        r.err("§9 未找到任务拆分表（行首应为 `| 1 |`）")
    estimates: list[Decimal] = []
    task_ref_ids: set[str] = set()
    for line in task_rows:
        cells = split_md_row(line)
        ref = cells[4] if len(cells) >= 6 else ""
        ref_ids = {m.group(0) for m in ID_RE.finditer(ref)}
        task_ref_ids.update(ref_ids)
        if not ref_ids:
            r.err(f"§9 任务「{cells[1] if len(cells) > 1 else '?'}」未回指 FR / NFR 编号")
        if len(cells) >= 6:
            estimate = re.fullmatch(r"(\d+(?:\.\d+)?)\s*(?:d|人日)", cells[5])
            if estimate:
                estimates.append(Decimal(estimate.group(1)))
    for nid in sorted(nfr_ids - task_ref_ids):
        r.err(f"§9 {nid} 未被任何实施任务回指")
    header_estimate = re.search(
        r"估点\s*[：:]\s*(\d+(?:\.\d+)?)\s*人日",
        full_text.split("## ", 1)[0],
    )
    if header_estimate and estimates:
        expected = Decimal(header_estimate.group(1))
        total = sum(estimates, Decimal("0"))
        if total != expected:
            r.err(f"§9 估点合计 {total.normalize()} d 与头部估点 {expected.normalize()} 人日不一致")


def check_vague_words(full_text: str, r: Report) -> None:
    body = strip_inline_code(strip_fences(full_text))
    for i, line in enumerate(body.splitlines(), 1):
        for w in VAGUE_WORDS:
            if w in line:
                r.warn(f"疑似不可判定词「{w}」（源文件约 L{i}）：{line.strip()[:60]}")


def lint(path: Path) -> Report:
    r = Report()
    if not path.exists():
        r.err(f"文件不存在：{path}")
        return r
    text = path.read_text(encoding="utf-8")
    if not text.strip():
        r.err("文件为空")
        return r
    sections, headings = split_sections(text)
    check_header(text, r)
    check_sections(sections, headings, r)
    check_placeholders(text, r)
    _fr_ids, nfr_ids, p0_fr_ids = check_requirements(sections, text, r)
    check_logic(sections, p0_fr_ids, r)
    check_impact(sections, r)
    check_acceptance_and_dod(sections, p0_fr_ids, nfr_ids, text, r)
    check_vague_words(text, r)
    return r


def main() -> int:
    ap = argparse.ArgumentParser(description="Lint a lightweight Design Doc (Markdown).")
    ap.add_argument("file", help="Path to the design doc markdown file")
    ap.add_argument("--json", action="store_true", help="Output result as JSON")
    args = ap.parse_args()

    r = lint(Path(args.file))
    if args.json:
        print(json.dumps({"errors": r.errors, "warnings": r.warnings}, ensure_ascii=False, indent=2))
    else:
        if r.errors:
            print(f"ERRORS ({len(r.errors)}):")
            for e in r.errors:
                print("  - " + e)
        if r.warnings:
            print(f"WARNINGS ({len(r.warnings)}):")
            for w in r.warnings:
                print("  - " + w)
        if not r.errors and not r.warnings:
            print("OK: no issues found")
        elif not r.errors:
            print("PASS (warnings only)")
        else:
            print("FAIL")
    return 1 if r.errors else 0


if __name__ == "__main__":
    sys.exit(main())
