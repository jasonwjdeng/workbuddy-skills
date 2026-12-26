#!/usr/bin/env python3
"""Run PIT mutation testing for a Java/Maven module without modifying pom.xml.

- If pom.xml already declares pitest-maven: run directly with CLI property overrides.
- Otherwise: generate a temporary pom.mutator.<pid>.xml in the module root (so Maven
  basedir stays correct), inject pitest-maven + pitest-junit5-plugin, run with -f,
  and always remove the temp pom in a finally block.

Uses Python 3.9+ standard library only. PIT mutates bytecode in memory (does not
rewrite .java files on disk).
"""
from __future__ import annotations

import argparse
import io
import os
import re
import shlex
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from pathlib import Path

POM_NS = "http://maven.apache.org/POM/4.0.0"
DEFAULT_PIT_VERSION = "1.31.1"
DEFAULT_JUNIT5_PLUGIN_VERSION = "1.2.3"


def m(tag: str) -> str:
    return f"{{{POM_NS}}}{tag}"


def write_temp_pom(pom_path: Path, out_path: Path, pit_version: str, junit5_version: str, junit4: bool) -> None:
    text = pom_path.read_text(encoding="utf-8")
    for _event, (prefix, uri) in ET.iterparse(io.StringIO(text), events=["start-ns"]):
        try:
            ET.register_namespace(prefix or "", uri)
        except ValueError:
            pass
    tree = ET.parse(io.StringIO(text))
    root = tree.getroot()
    ns = root.tag.split("}")[0][1:] if root.tag.startswith("{") else POM_NS

    def q(tag: str) -> str:
        return f"{{{ns}}}{tag}"

    build = root.find(q("build"))
    if build is None:
        build = ET.SubElement(root, q("build"))
    plugins = build.find(q("plugins"))
    if plugins is None:
        plugins = ET.SubElement(build, q("plugins"))

    plugin = ET.SubElement(plugins, q("plugin"))
    ET.SubElement(plugin, q("groupId")).text = "org.pitest"
    ET.SubElement(plugin, q("artifactId")).text = "pitest-maven"
    ET.SubElement(plugin, q("version")).text = pit_version
    if not junit4:
        deps = ET.SubElement(plugin, q("dependencies"))
        dep = ET.SubElement(deps, q("dependency"))
        ET.SubElement(dep, q("groupId")).text = "org.pitest"
        ET.SubElement(dep, q("artifactId")).text = "pitest-junit5-plugin"
        ET.SubElement(dep, q("version")).text = junit5_version
    cfg = ET.SubElement(plugin, q("configuration"))
    ET.SubElement(cfg, q("timestampedReports")).text = "false"

    tree.write(str(out_path), encoding="utf-8", xml_declaration=True)


def short_mutator(name: str) -> str:
    name = name.rsplit(".", 1)[-1]
    return name.replace("Mutator", "").replace("pkgs", "") or name


def derive_target_tests(classes_expr: str) -> str:
    derived = []
    for part in classes_expr.split(","):
        p = part.strip()
        if not p:
            continue
        base = p.split("$")[0]
        derived.append(base + "*Test")
    return ",".join(dict.fromkeys(derived))


def main() -> int:
    ap = argparse.ArgumentParser(description="PIT runner via temp pom (stdlib only, never modifies pom.xml).")
    ap.add_argument("--root", default=".", help="Maven module root (directory containing pom.xml). Default: .")
    ap.add_argument("--classes", required=True,
                    help="Comma-separated targetClasses globs, e.g. 'com.x.OrderService' or 'com.x.OrderService,com.x.OrderService$*'")
    ap.add_argument("--tests", default=None,
                    help="Comma-separated targetTests globs, e.g. 'com.x.OrderServiceTest*'. Default: derived '<Class>*Test' from --classes")
    ap.add_argument("--threads", type=int, default=2, help="PIT threads (default: 2; conservative for Spring tests)")
    ap.add_argument("--timeout-factor", type=float, default=None, help="PIT timeoutFactor override")
    ap.add_argument("--pit-version", default=DEFAULT_PIT_VERSION, help=f"pitest-maven version for temp pom (default: {DEFAULT_PIT_VERSION})")
    ap.add_argument("--junit5-plugin-version", default=DEFAULT_JUNIT5_PLUGIN_VERSION, help=f"pitest-junit5-plugin version (default: {DEFAULT_JUNIT5_PLUGIN_VERSION})")
    ap.add_argument("--junit4", action="store_true", help="Do not inject pitest-junit5-plugin (for legacy JUnit 4 projects)")
    ap.add_argument("--mvn", default=None, help="Maven command override (default: ./mvnw if executable, else mvn)")
    ap.add_argument("--extra-mvn", default="", help="Extra Maven CLI args string")
    ap.add_argument("--top", type=int, default=40, help="Max survivors to list in detail (default: 40)")
    ap.add_argument("--keep-temp-pom", action="store_true", help="Keep temp pom for debugging (normally deleted)")
    argv = sys.argv[1:]
    norm: list[str] = []
    i = 0
    while i < len(argv):
        if argv[i] == "--extra-mvn" and i + 1 < len(argv):
            norm.append(f"--extra-mvn={argv[i + 1]}")
            i += 2
        else:
            norm.append(argv[i])
            i += 1
    args = ap.parse_args(norm)

    root = Path(args.root).resolve()
    pom_path = root / "pom.xml"
    if not pom_path.is_file():
        print(f"ERROR: pom.xml not found in {root}. Pass --root to the Maven module directory.", file=sys.stderr)
        return 2

    if args.mvn:
        mvn_cmd = shlex.split(args.mvn)
    else:
        mvnw = root / "mvnw"
        mvn_cmd = [str(mvnw)] if mvnw.is_file() and os.access(str(mvnw), os.X_OK) else ["mvn"]
        if mvn_cmd == ["mvn"] and not shutil.which("mvn"):
            print("ERROR: neither ./mvnw nor 'mvn' found in PATH.", file=sys.stderr)
            return 2

    targets = args.tests.strip() if args.tests and args.tests.strip() else derive_target_tests(args.classes)

    report_dir = root / "target" / "pit-reports"
    mutations_xml = report_dir / "mutations.xml"
    # Delete stale XML from any earlier run so we never report old results
    if mutations_xml.exists():
        try:
            mutations_xml.unlink()
        except OSError as exc:
            print(f"ERROR: cannot remove stale {mutations_xml}: {exc}", file=sys.stderr)
            return 2

    pom_in_pom = "pitest-maven" in pom_path.read_text(encoding="utf-8", errors="ignore")
    temp_pom: Path | None = None

    try:
        if pom_in_pom:
            f_args: list[str] = []
            print("Existing pitest-maven plugin found in pom.xml; using project pom directly (no temp pom).", file=sys.stderr)
        else:
            temp_pom = root / f"pom.mutator.{os.getpid()}.xml"
            write_temp_pom(pom_path, temp_pom, args.pit_version, args.junit5_plugin_version, args.junit4)
            f_args = ["-f", temp_pom.name]

        cmd = mvn_cmd + ["-B"] + f_args + [
            "test-compile",
            "org.pitest:pitest-maven:mutationCoverage",
            f"-DtargetClasses={args.classes}",
            f"-DtargetTests={targets}",
            f"-Dthreads={args.threads}",
            "-DtimestampedReports=false",
            "-DoutputFormats=XML,HTML",
        ]
        if args.timeout_factor is not None:
            cmd.append(f"-DtimeoutFactor={args.timeout_factor}")
        if args.extra_mvn.strip():
            cmd.extend(shlex.split(args.extra_mvn))

        print(f"+ (in {root}) {shlex.join(cmd)}", file=sys.stderr)
        print(f"Target classes: {args.classes}\nTarget tests: {targets}", file=sys.stderr)
        try:
            proc = subprocess.run(cmd, cwd=str(root), capture_output=True, text=True, timeout=3600)
        except subprocess.TimeoutExpired:
            print("ERROR: PIT run timed out after 3600s. Narrow --classes scope.", file=sys.stderr)
            return 2

        combined = (proc.stdout or "") + "\n" + (proc.stderr or "")
        if proc.returncode != 0:
            print(f"ERROR: Maven/PIT exited with code {proc.returncode} (baseline test failure, build error, or plugin resolution failure).", file=sys.stderr)
            print("No kill report produced. Last lines:", file=sys.stderr)
            print("\n".join(combined.splitlines()[-45:]), file=sys.stderr)
            return 2

        m_examined = re.findall(r"(\d+)\s+tests examined", combined)
        tests_examined = int(m_examined[-1]) if m_examined else None
        if tests_examined == 0:
            print("ERROR: PIT reported '0 tests examined'. targetTests did NOT match any tests (all mutants would be NO_COVERAGE).", file=sys.stderr)
            print(f"Re-run with explicit --tests 'com.your.pkg.YourClassTest*' (current derived value: {targets}).", file=sys.stderr)
            return 2

        if not mutations_xml.is_file():
            print(f"ERROR: PIT succeeded but {mutations_xml} was not found.", file=sys.stderr)
            print("\n".join(combined.splitlines()[-30:]), file=sys.stderr)
            return 2

        xml_root = ET.parse(str(mutations_xml)).getroot()
        muts = xml_root.findall("mutation")
        status_counts = Counter(x.get("status", "UNKNOWN") for x in muts)

        killed = status_counts.get("KILLED", 0)
        survived = status_counts.get("SURVIVED", 0)
        no_cov = status_counts.get("NO_COVERAGE", 0)
        timed_out = status_counts.get("TIMED_OUT", 0)
        run_err = status_counts.get("RUN_ERROR", 0) + status_counts.get("MEMORY_ERROR", 0)
        executed = killed + survived
        test_strength = round(killed * 100.0 / executed, 1) if executed else 0.0

        print("\n=== PIT Summary ===")
        print(f"Tests examined: {tests_examined if tests_examined is not None else 'see console'} | Total mutants: {len(muts)}")
        print(f"KILLED: {killed} | SURVIVED: {survived} | NO_COVERAGE: {no_cov} | TIMED_OUT: {timed_out} | RUN_ERROR: {run_err}")
        print(f"Test strength = KILLED/(KILLED+SURVIVED) = {test_strength}%  (NO_COVERAGE excluded from denominator; report dir: {report_dir})")

        # Survivors grouped listing
        survivors = [x for x in muts if x.get("status") == "SURVIVED"]
        survivors.sort(key=lambda x: (x.findtext("mutatedClass") or "", int(x.findtext("lineNumber") or "0")))
        if survivors:
            print(f"\n--- SURVIVED mutants ({len(survivors)} total, showing {min(len(survivors), args.top)}) ---")
            for i, x in enumerate(survivors[:args.top], 1):
                cls = x.findtext("mutatedClass") or ""
                meth = x.findtext("mutatedMethod") or ""
                line = x.findtext("lineNumber") or "?"
                desc = (x.findtext("description") or "").strip()
                mut = short_mutator(x.findtext("mutator") or "")
                n_tests = x.get("numberOfTestsRun", "?")
                print(f"{i:>3}. {cls}#{meth} :{line}  [{mut}] (tests that ran but missed it: {n_tests})")
                print(f"     {desc}")

        if no_cov:
            by_method = Counter(f"{x.findtext('mutatedClass')}#{x.findtext('mutatedMethod')}:{x.findtext('lineNumber')}" for x in muts if x.get("status") == "NO_COVERAGE")
            print(f"\n--- NO_COVERAGE summary (top methods, {no_cov} total sites not executed by selected tests) ---")
            for k, v in by_method.most_common(12):
                print(f"  {v:>3} sites  {k}")

        if run_err:
            print(f"\nWARNING: {run_err} mutants ended in RUN_ERROR/MEMORY_ERROR. Inspect before counting them as test kills (may be environment/port/harness issues).")
        for x in [x for x in muts if x.get("status") in ("RUN_ERROR", "MEMORY_ERROR")][:5]:
            print(f"  {x.get('status')}: {x.findtext('mutatedClass')}#{x.findtext('mutatedMethod')} :{x.findtext('lineNumber')} -> {(x.findtext('description') or '')[:100]}")

        return 3 if survived > 0 else 0
    finally:
        if temp_pom is not None and not args.keep_temp_pom and temp_pom.exists():
            try:
                temp_pom.unlink()
                print(f"Cleaned up temporary pom: {temp_pom.name}", file=sys.stderr)
            except OSError as exc:
                print(f"WARNING: failed to delete temp pom {temp_pom}: {exc}", file=sys.stderr)


if __name__ == "__main__":
    sys.exit(main())
