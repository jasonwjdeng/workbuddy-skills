#!/usr/bin/env python3
"""Compute exact per-method CRAP scores for Java/Maven from JaCoCo XML.

Zero third-party dependencies (Python 3.9+ standard library only).
CRAP = CC^2 * (1 - coverage)^3 + CC

CC comes from JaCoCo's COMPLEXITY counter (missed + covered) and coverage from
JaCoCo's INSTRUCTION counter (or LINE with --cov-mode line).
"""
from __future__ import annotations

import argparse
import json
import os
import shlex
import statistics
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

JACOCO_VERSION_DEFAULT = "0.8.16"


def find_mvn_cmd(root: Path, override: str | None) -> list[str]:
    if override:
        return shlex.split(override)
    mvnw = root / "mvnw"
    if mvnw.is_file() and os.access(str(mvnw), os.X_OK):
        return [str(mvnw)]
    return ["mvn"]


def find_jacoco_xmls(root: Path, explicit: list[str]) -> list[Path]:
    if explicit:
        out = []
        for item in explicit:
            p = Path(item)
            if not p.is_absolute():
                p = root / p
            if p.is_file():
                out.append(p.resolve())
            else:
                print(f"ERROR: JaCoCo XML not found: {p}", file=sys.stderr)
                sys.exit(1)
        return sorted(set(out))

    found: list[Path] = []
    for depth in (1, 2, 3):
        pattern = "target/site/jacoco/jacoco.xml" if depth == 1 else "/".join(["*"] * (depth - 1)) + "/target/site/jacoco/jacoco.xml"
        for p in root.glob(pattern):
            rel = p.relative_to(root)
            # Exclude nested target dirs (e.g. target/mutation-workers/...) and backup trees
            pre_target_parts = rel.parts[:-5]
            if any(part in {"target", "build", ".git"} for part in pre_target_parts):
                continue
            found.append(p.resolve())
    return sorted(set(found))


def parse_method_counters(method_el: ET.Element) -> dict[str, tuple[int, int]]:
    counters: dict[str, tuple[int, int]] = {}
    for c in method_el.findall("counter"):
        t = c.get("type", "")
        try:
            counters[t] = (int(c.get("missed", "0")), int(c.get("covered", "0")))
        except ValueError:
            continue
    return counters


def load_methods(xml_paths: list[Path], include_constructors: bool, cov_mode: str, root: Path) -> list[dict]:
    rows: list[dict] = []
    for xp in xml_paths:
        try:
            root_el = ET.parse(str(xp)).getroot()
        except ET.ParseError as exc:
            print(f"ERROR: invalid JaCoCo XML {xp}: {exc}", file=sys.stderr)
            sys.exit(2)
        # xp = <module>/target/site/jacoco/jacoco.xml -> parents[3] is <module>
        module_dir = xp.parents[3]
        try:
            module_label = module_dir.relative_to(root).as_posix() or "."
        except ValueError:
            module_label = module_dir.name

        for pkg in root_el.iter("package"):
            pkg_name = (pkg.get("name") or "").replace("/", ".")
            for cls in pkg.findall("class"):
                cls_internal = cls.get("name") or ""
                cls_dotted = cls_internal.replace("/", ".")
                source_file = cls.get("sourcefilename") or (cls_internal.split("/")[-1].split("$")[0] + ".java")
                for m in cls.findall("method"):
                    name = m.get("name") or ""
                    if name in {"<init>", "<clinit>"} and not include_constructors:
                        continue
                    cs = parse_method_counters(m)
                    im, ic = cs.get("INSTRUCTION", (0, 0))
                    if im + ic <= 0:
                        continue  # abstract / native / no bytecode executed
                    cm, cc_cov = cs.get("COMPLEXITY", (0, 1))
                    cc = cm + cc_cov if (cm + cc_cov) > 0 else 1
                    if cov_mode == "line" and (cs.get("LINE", (0, 0))[0] + cs.get("LINE", (0, 0))[1]) > 0:
                        lm, lc = cs["LINE"]
                        cov_ratio = lc / (lm + lc)
                    else:
                        cov_ratio = ic / (im + ic)
                    crap = (cc * cc) * ((1.0 - cov_ratio) ** 3) + cc
                    line = int(m.get("line") or "0")
                    full_name = f"{cls_dotted}#{name}" if cls_dotted else f"{pkg_name}#{name}"
                    rows.append({
                        "crap": round(crap, 2),
                        "cc": cc,
                        "cov_ratio": round(cov_ratio, 4),
                        "cov_pct": round(cov_ratio * 100.0, 1),
                        "line_cov_pct": round((cs["LINE"][1] / (cs["LINE"][0] + cs["LINE"][1])) * 100.0, 1) if cs.get("LINE") and (cs["LINE"][0] + cs["LINE"][1]) > 0 else None,
                        "class": cls_dotted,
                        "method": name,
                        "desc": m.get("desc") or "",
                        "source_file": source_file,
                        "line": line,
                        "module": module_label,
                    })
    return rows


def matches(row: dict, filters: list[str]) -> bool:
    if not filters:
        return True
    hay1 = f"{row['class']}#{row['method']}".lower()
    hay2 = row["source_file"].lower()
    for f in filters:
        fl = f.lower()
        if fl in hay1 or fl in hay2:
            return True
    return False


def summarize(selected: list[dict]) -> dict:
    if not selected:
        return {"count": 0, "bands": {}, "max_crap": 0.0, "median_crap": 0.0}
    craps = [r["crap"] for r in selected]
    bands = {
        "<5 (low)": sum(1 for v in craps if v < 5),
        "5-15 (moderate)": sum(1 for v in craps if 5 <= v < 15),
        "15-30 (high)": sum(1 for v in craps if 15 <= v < 30),
        ">=30 (critical)": sum(1 for v in craps if v >= 30),
    }
    return {
        "count": len(craps),
        "max_crap": max(craps),
        "median_crap": round(statistics.median(craps), 2),
        "bands": bands,
    }


def normalize_dash_value_args(argv: list[str], options: set[str]) -> list[str]:
    """Allow e.g. --mvn-args '-Dtest=Foo' where the value itself starts with '-'."""
    out: list[str] = []
    i = 0
    while i < len(argv):
        if argv[i] in options and i + 1 < len(argv):
            out.append(f"{argv[i]}={argv[i + 1]}")
            i += 2
        else:
            out.append(argv[i])
            i += 1
    return out


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Java/Maven CRAP report from JaCoCo XML (stdlib only, exact CC from JaCoCo COMPLEXITY counter)."
    )
    ap.add_argument("filters", nargs="*", help="Optional substring filters on 'package.Class#method' or source filename")
    ap.add_argument("--root", default=".", help="Maven project (or module) root directory, default: current directory")
    ap.add_argument("--no-run", "--use-existing-coverage", action="store_true", dest="no_run",
                   help="Do not run Maven; read existing target/site/jacoco/jacoco.xml")
    ap.add_argument("--jacoco-xml", action="append", default=[],
                    help="Explicit jacoco.xml path (repeatable). Implies --no-run unless --run-with-xml is passed")
    ap.add_argument("--cov-mode", choices=["instruction", "line"], default="instruction",
                    help="Coverage metric used in CRAP formula (default: instruction, same basis as JaCoCo bytecode counts)")
    ap.add_argument("--include-constructors", action="store_true", help="Include <init>/<clinit> in the report")
    ap.add_argument("--top", type=int, default=40, help="Max rows to print (default: 40; summary stats always cover all matched)")
    ap.add_argument("--min-crap", type=float, default=0.0, help="Only show methods with CRAP >= this value (default: 0)")
    ap.add_argument("--threshold", type=float, default=None,
                    help="Exit with code 3 if the worst matched CRAP >= this threshold (CI gate)")
    ap.add_argument("--jacoco-version", default=JACOCO_VERSION_DEFAULT, help=f"JaCoCo Maven plugin version (default: {JACOCO_VERSION_DEFAULT})")
    ap.add_argument("--mvn", default=None, help="Custom maven executable/command (default: ./mvnw if executable, else mvn)")
    ap.add_argument("--mvn-args", default="", help="Extra Maven CLI arguments string, e.g. '-Dtest=OrderServiceTest -pl core'")
    ap.add_argument("--json", action="store_true", help="Output JSON instead of a text table")
    args = ap.parse_args(normalize_dash_value_args(sys.argv[1:], {"--mvn-args"}))

    root = Path(args.root).resolve()
    if not root.is_dir():
        print(f"ERROR: root directory does not exist: {root}", file=sys.stderr)
        return 1

    explicit_xml = bool(args.jacoco_xml)
    if not args.no_run and not explicit_xml:
        pom = root / "pom.xml"
        if not pom.is_file():
            print(f"ERROR: pom.xml not found in {root}. Pass --root to a Maven module or --no-run with existing XML.", file=sys.stderr)
            return 1
        ver = args.jacoco_version
        cmd = find_mvn_cmd(root, args.mvn) + [
            "-B", "-q",
            f"org.jacoco:jacoco-maven-plugin:{ver}:prepare-agent",
            "test",
            f"org.jacoco:jacoco-maven-plugin:{ver}:report",
        ]
        if args.mvn_args.strip():
            cmd.extend(shlex.split(args.mvn_args))
        print(f"+ (in {root}) {shlex.join(cmd)}", file=sys.stderr)
        try:
            proc = subprocess.run(cmd, cwd=str(root), capture_output=True, text=True, timeout=1800)
        except subprocess.TimeoutExpired:
            print("ERROR: Maven test + JaCoCo run timed out after 1800s.", file=sys.stderr)
            return 2
        if proc.returncode != 0:
            print("ERROR: Maven test/JaCoCo failed (exit %d). CRAP will NOT be computed from failed/incomplete runs." % proc.returncode, file=sys.stderr)
            tail = "\n".join((proc.stdout + "\n" + proc.stderr).splitlines()[-35:])
            if tail.strip():
                print(tail, file=sys.stderr)
            return 2

    xml_paths = find_jacoco_xmls(root, args.jacoco_xml)
    if not xml_paths:
        print("ERROR: No target/site/jacoco/jacoco.xml found. Run without --no-run, or pass --jacoco-xml <path>.", file=sys.stderr)
        return 2

    rows = [r for r in load_methods(xml_paths, args.include_constructors, args.cov_mode, root) if matches(r, args.filters)]
    rows.sort(key=lambda r: (-r["crap"], -r["cc"], r["class"], r["line"]))
    visible = [r for r in rows if r["crap"] >= args.min_crap]
    stats = summarize(visible)

    if args.json:
        print(json.dumps({
            "root": str(root),
            "cov_mode": args.cov_mode,
            "xml_files": [str(p) for p in xml_paths],
            "summary": stats,
            "methods": visible[:max(args.top, 0)] if args.top else visible,
        }, indent=2, ensure_ascii=False))
    else:
        print(f"CRAP report (root={root}, cov={args.cov_mode} coverage, CC=JaCoCo COMPLEXITY, formula: CC^2*(1-cov)^3+CC)")
        print(f"XML files read: {len(xml_paths)}")
        print(f"Matched methods: {stats['count']} | max CRAP: {stats['max_crap']} | median CRAP: {stats['median_crap']}")
        b = stats["bands"]
        print(f"Bands: <5: {b.get('<5 (low)', 0)} | 5-15: {b.get('5-15 (moderate)', 0)} | 15-30: {b.get('15-30 (high)', 0)} | >=30: {b.get('>=30 (critical)', 0)}")
        if not visible:
            print("No methods matched the filters.")
        else:
            print(f"\n{'CRAP':>7} {'CC':>4} {'Cov%':>6} {'Line%':>6}  Method (file:line)")
            print("-" * 100)
            limit = args.top if args.top > 0 else len(visible)
            for r in visible[:limit]:
                lc = f"{r['line_cov_pct']:.0f}" if r["line_cov_pct"] is not None else "-"
                print(f"{r['crap']:>7.2f} {r['cc']:>4d} {r['cov_pct']:>5.1f}% {lc:>5s}%  {r['class']}#{r['method']} ({r['source_file']}:{r['line']})")
            if len(visible) > limit:
                print(f"... ({len(visible) - limit} more omitted by --top {limit}; re-run with --top 0 to see all)")

    if args.threshold is not None and stats["count"] > 0 and stats["max_crap"] >= args.threshold:
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
