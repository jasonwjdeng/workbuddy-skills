#!/usr/bin/env python3
"""Scan Java or Python code duplication using jscpd (via npx) and summarize JSON results.

Stdlib-only wrapper (Python 3.9+). Writes jscpd reports to a temporary directory
so the user's project tree stays clean. Exits 4 when jscpd/npx cannot run, so the
calling agent knows to switch to the manual fallback workflow.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

DEFAULT_JSCPD_VERSION = "5.4.4"
DEFAULT_IGNORE = (
    "**/target/**,**/build/**,**/generated/**,**/generated-sources/**,**/node_modules/**,"
    ".git/**,**/.git/**,**/venv/**,**/.venv/**,**/env/**,**/__pycache__/**,"
    "**/.tox/**,**/.nox/**,**/.worktrees/**,**/.pytest_cache/**,**/*.egg-info/**"
)
BOILERPLATE_FILE_RE = re.compile(r".*(Dto|DTO|VO|Entity|Model|Request|Response|PO)\.java$")
PY_GENERATED_RE = re.compile(r".*(_pb2|_pb2_grpc|_pb2\.pyi)\.py$")
GETTER_SETTER_RE = re.compile(r"^\s*public\s+[\w<>\[\], ?]+\s+(get|is|set)[A-Z]\w*\s*\([^)]*\)\s*\{\s*(return\s+[\w.]+\s*;|this\.\w+\s*=\s*\w+\s*;)?\s*\}\s*$", re.MULTILINE)


def is_boilerplate_like(a_name: str, b_name: str, fragment: str, lang: str) -> list[str]:
    tags: list[str] = []
    if lang == "python":
        if PY_GENERATED_RE.match(a_name) or PY_GENERATED_RE.match(b_name):
            tags.append("protobuf生成代码(_pb2)")
        return tags
    if BOILERPLATE_FILE_RE.match(a_name) or BOILERPLATE_FILE_RE.match(b_name):
        tags.append("dto/model文件名")
    non_empty = [ln for ln in fragment.splitlines() if ln.strip()]
    if 1 <= len(non_empty) <= 5 and len(GETTER_SETTER_RE.findall(fragment)) >= 1:
        tags.append("疑似getter/setter")
    return tags


def main() -> int:
    ap = argparse.ArgumentParser(description="Java/Python duplication scan via jscpd (stdlib wrapper).")
    ap.add_argument("scopes", nargs="*", help="Paths to scan (relative to --root). Default: src/main/java (Java) or src (Python) if present, else .")
    ap.add_argument("--root", default=".", help="Project root directory (default: current dir)")
    ap.add_argument("--lang", choices=["auto", "java", "python"], default="auto",
                    help="Language passed to jscpd --format (default: auto -> java if pom.xml exists, else python if pyproject/requirements present, else java)")
    ap.add_argument("--pass", type=int, choices=[1, 2, 3], default=1, dest="pass_num",
                    help="1=exact clones (default, low noise); 2=renamed clones (--ignore-identifiers); 3=near-miss (--max-gap-lines 1)")
    ap.add_argument("--min-lines", type=int, default=5, help="Minimum clone lines (default: 5)")
    ap.add_argument("--min-tokens", type=int, default=None, help="Minimum clone tokens (default: 50 for pass 1/3, 70 for pass 2)")
    ap.add_argument("--jscpd-version", default=DEFAULT_JSCPD_VERSION, help=f"jscpd version for npx (default: {DEFAULT_JSCPD_VERSION})")
    ap.add_argument("--ignore", default=DEFAULT_IGNORE, help="Comma-separated glob ignore patterns")
    ap.add_argument("--top", type=int, default=50, help="Max clone pairs to print (default: 50)")
    ap.add_argument("--max-dup-pct", type=float, default=None, help="Exit 3 if overall duplicated-lines %% >= this threshold")
    ap.add_argument("--json", action="store_true", help="Print compact JSON summary instead of text")
    args = ap.parse_args()

    root = Path(args.root).resolve()
    if not root.is_dir():
        print(f"ERROR: root does not exist: {root}", file=sys.stderr)
        return 1

    npx = shutil.which("npx")
    if not npx:
        print("FALLBACK_NEEDED: 'npx' not found in PATH. Use the manual read/grep fallback in SKILL.md (do not invent Jaccard scores).", file=sys.stderr)
        return 4

    lang = args.lang
    if lang == "auto":
        if (root / "pom.xml").is_file():
            lang = "java"
        elif (root / "pyproject.toml").is_file() or (root / "requirements.txt").is_file():
            lang = "python"
        else:
            lang = "java"

    if args.scopes:
        scopes = args.scopes
    elif lang == "java":
        scopes = ["src/main/java"] if (root / "src/main/java").is_dir() else ["."]
    else:
        scopes = ["src"] if (root / "src").is_dir() else ["."]
    for s in scopes:
        if not (root / s).exists():
            print(f"ERROR: scope path not found under root: {s}", file=sys.stderr)
            return 1

    pass_defaults = {1: 50, 2: 70, 3: 50}
    min_tokens = args.min_tokens if args.min_tokens is not None else pass_defaults[args.pass_num]

    with tempfile.TemporaryDirectory(prefix="jscpd-skill-") as tmp:
        cmd = [
            npx, "--yes", f"jscpd@{args.jscpd_version}",
            "--reporters", "json",
            "--output", tmp,
            "--format", lang,
            "--min-lines", str(args.min_lines),
            "--min-tokens", str(min_tokens),
            "--ignore", args.ignore,
        ]
        if args.pass_num == 2:
            cmd.append("--ignore-identifiers")
        elif args.pass_num == 3:
            cmd.extend(["--max-gap-lines", "1"])
        cmd.extend(scopes)

        try:
            proc = subprocess.run(cmd, cwd=str(root), capture_output=True, text=True, timeout=300)
        except subprocess.TimeoutExpired:
            print("FALLBACK_NEEDED: jscpd run timed out after 300s. Narrow the scope path and retry, or use manual fallback.", file=sys.stderr)
            return 4

        report_file = Path(tmp) / "jscpd-report.json"
        if not report_file.is_file():
            tail = "\n".join((proc.stdout + "\n" + proc.stderr).splitlines()[-20:])
            print("FALLBACK_NEEDED: jscpd did not produce jscpd-report.json (network/npx failure?).", file=sys.stderr)
            if tail.strip():
                print(tail, file=sys.stderr)
            return 4

        try:
            report = json.loads(report_file.read_text(encoding="utf-8"))
        except Exception as exc:
            print(f"FALLBACK_NEEDED: cannot parse jscpd JSON report: {exc}", file=sys.stderr)
            return 4

    dups = report.get("duplicates", [])
    statistics = report.get("statistics", {})
    total_stats = statistics.get("total", {}) if isinstance(statistics, dict) else {}

    items = []
    for d in dups:
        f1 = d.get("firstFile", {})
        f2 = d.get("secondFile", {})
        n1 = f1.get("name", "")
        n2 = f2.get("name", "")
        frag = d.get("fragment", "")
        items.append({
            "kind": d.get("kind", "exact"),
            "lines": d.get("lines", 0),
            "tokens": d.get("tokens", 0),
            "file1": f"{n1}:{f1.get('start')}-{f1.get('end')}",
            "file2": f"{n2}:{f2.get('start')}-{f2.get('end')}",
            "file1_name": n1,
            "file2_name": n2,
            "tags": is_boilerplate_like(n1, n2, frag, lang),
            "fragment": frag,
        })

    items.sort(key=lambda x: (-x["lines"], -x["tokens"], x["file1"], x["file2"]))
    dup_pct = total_stats.get("percentage")
    if dup_pct is None:
        lines_total = total_stats.get("lines", 0)
        lines_dup = total_stats.get("duplicatedLines", 0)
        dup_pct = round(lines_dup * 100.0 / lines_total, 2) if lines_total else 0.0

    if args.json:
        print(json.dumps({
            "pass": args.pass_num,
            "files_analyzed": total_stats.get("sources", total_stats.get("files")),
            "dup_pct": dup_pct,
            "clones_found": len(items),
            "clones": items[:args.top] if args.top > 0 else items,
        }, indent=2, ensure_ascii=False))
    else:
        pass_label = {1: "exact 精确复制 (最低噪音)", 2: "renamed 忽略变量名后的克隆 (中噪音，需人工甄别)", 3: "near-miss 允许局部改动的近似复制 (高噪音)"}[args.pass_num]
        print(f"jscpd duplication scan ({lang}) | pass {args.pass_num}: {pass_label}")
        print(f"Scopes: {scopes} | min-lines={args.min_lines}, min-tokens={min_tokens}")
        print(f"Files analyzed: {total_stats.get('sources', total_stats.get('files', '?'))} | Overall duplicated lines: {dup_pct}% | Clone pairs found: {len(items)}")
        if not items:
            print("No clone pairs matched under these settings.")
        else:
            shown = items[:args.top] if args.top > 0 else items
            for idx, it in enumerate(shown, 1):
                tag_text = f"  [提示: {', '.join(it['tags'])}]" if it["tags"] else ""
                print(f"{idx:>3}. [{it['kind']}] {it['lines']} lines / {it['tokens']} tokens")
                print(f"     A: {it['file1']}")
                print(f"     B: {it['file2']}{tag_text}")
            if len(items) > len(shown):
                print(f"... ({len(items) - len(shown)} more pairs omitted; use --top 0 or narrow scope to see all)")

    if args.max_dup_pct is not None and isinstance(dup_pct, (int, float)) and dup_pct >= args.max_dup_pct:
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
