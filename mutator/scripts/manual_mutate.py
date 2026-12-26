#!/usr/bin/env python3
"""Manual guard-mutation runner for Java/Maven in an isolated /tmp copy.

Never modifies files in the user's project directory. Runs baseline tests first
to verify green and measure duration, then applies ONE mutation at a time in a
private temp copy, restores between mutations, and cleans everything up.

Stdlib only (Python 3.9+). Manifest JSON format (file path or '-' for stdin):
[
  {"id": "M1", "file": "src/main/java/com/x/Foo.java", "old": "age >= 18", "new": "age > 18",
   "desc": "boundary >= -> >", "test": "com.x.FooTest"}
]
"""
from __future__ import annotations

import argparse
import json
import os
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

IGNORE_PATTERNS = shutil.ignore_patterns("target", "build", ".git", ".idea", ".gradle", "node_modules", "*.iml")


def run_cmd(cmd: list[str], cwd: Path, timeout_sec: float) -> tuple[int, bool, float, str]:
    started = time.monotonic()
    proc = subprocess.Popen(
        cmd, cwd=str(cwd), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, start_new_session=True,
    )
    timed_out = False
    try:
        out, _ = proc.communicate(timeout=timeout_sec)
    except subprocess.TimeoutExpired:
        timed_out = True
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass
        out, _ = proc.communicate()
    return proc.returncode if proc.returncode is not None else -9, timed_out, time.monotonic() - started, out or ""


def main() -> int:
    ap = argparse.ArgumentParser(description="Manual guard mutation in an isolated /tmp copy (never touches original files).")
    ap.add_argument("--root", default=".", help="Maven module root (contains pom.xml)")
    ap.add_argument("--manifest", default=None, help="Path to JSON manifest file, or '-' to read JSON from stdin")
    ap.add_argument("--test", default=None, help="Default -Dtest=... pattern used when a manifest item omits 'test'")
    ap.add_argument("--timeout", type=float, default=None, help="Per-mutant timeout seconds (default: max(45, 5 * baseline_seconds))")
    ap.add_argument("--mvn", default=None, help="Maven command override (default: ./mvnw in temp copy if executable, else mvn)")
    args = ap.parse_args()

    if not args.manifest and not sys.stdin.isatty():
        raw = sys.stdin.read()
    elif args.manifest == "-":
        raw = sys.stdin.read()
    elif args.manifest:
        raw = Path(args.manifest).read_text(encoding="utf-8")
    else:
        print("ERROR: provide --manifest <file|-> (or pipe JSON manifest to stdin).", file=sys.stderr)
        return 1

    try:
        items = json.loads(raw)
        assert isinstance(items, list) and items
    except Exception as exc:
        print(f"ERROR: invalid manifest JSON: {exc}", file=sys.stderr)
        return 1

    root = Path(args.root).resolve()
    if not (root / "pom.xml").is_file():
        print(f"ERROR: pom.xml not found in {root}", file=sys.stderr)
        return 2

    # Validate all mutations against original files BEFORE running anything
    valid_items = []
    skipped_invalid = []
    for idx, item in enumerate(items, 1):
        rel_file = item.get("file", "")
        old = item.get("old", "")
        new = item.get("new", "")
        label = item.get("id") or f"M{idx}"
        src = root / rel_file
        if not src.is_file() or not old:
            skipped_invalid.append((label, f"file missing or empty 'old': {rel_file}"))
            continue
        content = src.read_text(encoding="utf-8")
        cnt = content.count(old)
        if cnt != 1:
            skipped_invalid.append((label, f"'old' snippet occurs {cnt} times in {rel_file} (must occur exactly once to avoid mutating wrong place)"))
            continue
        test_pattern = item.get("test") or args.test
        if not test_pattern:
            skipped_invalid.append((label, "no 'test' specified in item and no --test given (refusing to run whole suite blindly)"))
            continue
        valid_items.append({"label": label, "file": rel_file, "old": old, "new": new, "desc": item.get("desc", ""), "test": test_pattern})

    for label, why in skipped_invalid:
        print(f"SKIP INVALID {label}: {why}", file=sys.stderr)

    if not valid_items:
        print("ERROR: no valid mutations to run after validation.", file=sys.stderr)
        return 1

    tmp_dir = Path(tempfile.mkdtemp(prefix="jm-manual-mut-"))
    work = tmp_dir / "module"
    try:
        shutil.copytree(str(root), str(work), ignore=IGNORE_PATTERNS)
        if args.mvn:
            mvn_base = shlex.split(args.mvn)
        else:
            mvn_base = ["./mvnw"] if (work / "mvnw").is_file() and os.access(str(work / "mvnw"), os.X_OK) else ["mvn"]

        # Baseline run (unmutated copy)
        first_test = valid_items[0]["test"]
        print(f"+ Baseline run in isolated copy: mvn -q -B -Dtest={first_test} test", file=sys.stderr)
        code, timed_out, base_sec, out = run_cmd(mvn_base + ["-q", "-B", f"-Dtest={first_test}", "test"], work, 600)
        if timed_out or code != 0:
            print(f"ERROR: baseline tests failed (exit={code}, timeout={timed_out}). Refusing to mutation-test a red baseline.", file=sys.stderr)
            print("\n".join(out.splitlines()[-30:]), file=sys.stderr)
            return 2
        print(f"Baseline GREEN in {base_sec:.1f}s.", file=sys.stderr)

        per_timeout = args.timeout if args.timeout is not None else max(45.0, base_sec * 5.0)
        results = []
        # Run sequential mutants grouped by test pattern only for clarity (still restore file between runs)
        for item in valid_items:
            target_file = work / item["file"]
            original_text = target_file.read_text(encoding="utf-8")
            try:
                target_file.write_text(original_text.replace(item["old"], item["new"], 1), encoding="utf-8")
                code, timed_out, sec, mout = run_cmd(
                    mvn_base + ["-q", "-B", f"-Dtest={item['test']}", "test"],
                    work, per_timeout,
                )
                low = mout.lower()
                if timed_out:
                    verdict = "TIMEOUT"  # killed by timeout (often infinite loop)
                elif code == 0:
                    verdict = "SURVIVED"
                elif "no tests matching pattern" in low or "no tests to run" in low or "nosuchmethod" in low and "test" not in low:
                    verdict = "INVALID_TEST"  # Surefire found 0 tests -> NOT a real kill
                elif "compilation error" in low or "maven-compiler-plugin" in low and "compile" in low:
                    verdict = "KILLED_COMPILE"  # caught by compiler, not by test assertion
                else:
                    verdict = "KILLED"
            finally:
                target_file.write_text(original_text, encoding="utf-8")

            results.append({**item, "verdict": verdict, "seconds": round(sec, 1)})

        killed = sum(1 for r in results if r["verdict"] == "KILLED")
        compile_k = sum(1 for r in results if r["verdict"] == "KILLED_COMPILE")
        timeout_k = sum(1 for r in results if r["verdict"] == "TIMEOUT")
        survived = [r for r in results if r["verdict"] == "SURVIVED"]
        invalid_t = sum(1 for r in results if r["verdict"] == "INVALID_TEST")

        print("\n=== Manual Mutation Summary ===")
        print(f"Valid mutants run: {len(results)} | KILLED(test): {killed} | KILLED(compile): {compile_k} | TIMEOUT: {timeout_k} | SURVIVED: {len(survived)} | INVALID_TEST_PATTERN: {invalid_t} | skipped-before-run: {len(skipped_invalid)}")
        print(f"{'Verdict':<16} {'ID':<8} {'Time':>6}  File / Mutation")
        for r in results:
            print(f"{r['verdict']:<16} {r['label']:<8} {r['seconds']:>5.1f}s  {r['file']} | {r['desc'] or (r['old'] + ' -> ' + r['new'])}")
            if r["verdict"] == "SURVIVED":
                print(f"                     snippet: {r['old']}  ==>  {r['new']}   (tests: {r['test']})")

        if invalid_t:
            print("\nWARNING: some mutants returned exit 1 because NO tests matched -Dtest pattern, NOT because assertions failed. Fix test class names and re-run those!")
        return 3 if survived or invalid_t else 0
    finally:
        shutil.rmtree(str(tmp_dir), ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
