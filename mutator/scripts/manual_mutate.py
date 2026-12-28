#!/usr/bin/env python3
"""Manual guard-mutation runner in an isolated /tmp copy (Java/Maven and generic Python/other).

Never modifies files in the user's project directory. Runs baseline tests first
to verify green and measure duration, then applies ONE mutation at a time in a
private temp copy, restores between mutations, and cleans everything up.

Default mode (no --test-cmd): Java/Maven, requires pom.xml, runs `mvn -q -B -Dtest=<test> test`.
Generic mode (--test-cmd given): requires only an existing --root dir, runs the given
command template (shlex-split, no shell), substituting {test} with item['test'] and
{python} with the resolved project Python interpreter. Prepends temp copy's root and
src/ to PYTHONPATH so editable-installed packages resolve to the mutated copy.

Stdlib only (Python 3.9+). Manifest JSON format (file path or '-' for stdin):
Java example:
[
  {"id": "M1", "file": "src/main/java/com/x/Foo.java", "old": "age >= 18", "new": "age > 18",
   "desc": "boundary >= -> >", "test": "com.x.FooTest"}
]
Python example (with --test-cmd "{python} -m pytest -q {test}"):
[
  {"id": "M1", "file": "backend/core/fees.py", "old": "qty >= limit", "new": "qty > limit",
   "desc": "limit boundary", "test": "backend/tests/test_fees.py::test_limit"}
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

IGNORE_PATTERNS = shutil.ignore_patterns(
    "target", "build", "dist", ".git", ".idea", ".gradle", "node_modules", "*.iml",
    # Python / worktree heavy or path-breaking directories:
    "venv", ".venv", "env", "__pycache__", ".pytest_cache", ".mypy_cache",
    ".ruff_cache", ".tox", ".nox", "*.egg-info", ".worktrees",
)


def resolve_project_python(root: Path, override: str | None) -> str:
    if override:
        resolved = shutil.which(override) if os.sep not in override else override
        if not resolved or not Path(resolved).is_file():
            print(f"ERROR: Python interpreter not found: {override}", file=sys.stderr)
            sys.exit(2)
        return str(Path(resolved).resolve())
    for rel in (".venv/bin/python", "venv/bin/python"):
        cand = root / rel
        if cand.is_file() and os.access(str(cand), os.X_OK):
            return str(cand.resolve())
    return sys.executable


def build_generic_env(work: Path) -> dict:
    env = dict(os.environ)
    prefixes = [str(work)]
    if (work / "src").is_dir():
        prefixes.append(str(work / "src"))
    existing_pp = env.get("PYTHONPATH")
    if existing_pp:
        # Resolve relative PYTHONPATH entries against the temp copy cwd
        for part in existing_pp.split(os.pathsep):
            if part:
                p = Path(part)
                prefixes.append(str(p.resolve()) if p.is_absolute() else str((work / p).resolve()))
    seen: list[str] = []
    for p in prefixes:
        if p not in seen:
            seen.append(p)
    env["PYTHONPATH"] = os.pathsep.join(seen)
    return env


def render_generic_cmd(template_tokens: list[str], test_pattern: str, python_exec: str) -> list[str]:
    return [tok.replace("{python}", python_exec).replace("{test}", test_pattern) for tok in template_tokens]


def run_cmd(cmd: list[str], cwd: Path, timeout_sec: float, env: dict | None = None) -> tuple[int, bool, float, str]:
    started = time.monotonic()
    proc = subprocess.Popen(
        cmd, cwd=str(cwd), env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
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
    ap.add_argument("--root", default=".", help="Project or Maven module root (requires pom.xml unless --test-cmd is given)")
    ap.add_argument("--manifest", default=None, help="Path to JSON manifest file, or '-' to read JSON from stdin")
    ap.add_argument("--test", default=None, help="Default 'test' value used when a manifest item omits 'test' (-Dtest=... for Maven, test path/nodeid for pytest)")
    ap.add_argument("--timeout", type=float, default=None, help="Per-mutant timeout seconds (default: max(45, 5 * baseline_seconds))")
    ap.add_argument("--mvn", default=None, help="Maven command override (default: ./mvnw in temp copy if executable, else mvn)")
    ap.add_argument("--test-cmd", default=None,
                    help='Generic test command template (shlex-split, no shell), e.g. "{python} -m pytest -q {test}". '
                         "Enables non-Maven mode (no pom.xml required). Placeholders {test} and {python} are substituted per token.")
    ap.add_argument("--python", default=None,
                    help="Python interpreter path for {python} in --test-cmd (default: original project's .venv/bin/python or venv/bin/python, else script python)")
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
    generic_mode = args.test_cmd is not None
    template_tokens: list[str] = []
    python_exec = ""
    if generic_mode:
        if not root.is_dir():
            print(f"ERROR: root directory not found: {root}", file=sys.stderr)
            return 2
        template_tokens = shlex.split(args.test_cmd)
        if not template_tokens:
            print("ERROR: --test-cmd is empty after parsing.", file=sys.stderr)
            return 1
        python_exec = resolve_project_python(root, args.python)
    elif not (root / "pom.xml").is_file():
        print(f"ERROR: pom.xml not found in {root} (for Python/non-Maven projects pass --test-cmd)", file=sys.stderr)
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

    tmp_dir = Path(tempfile.mkdtemp(prefix="mut-skill-"))
    work = tmp_dir / "module"
    try:
        shutil.copytree(str(root), str(work), ignore=IGNORE_PATTERNS)
        gen_env = build_generic_env(work) if generic_mode else None

        def cmd_for(test_pattern: str) -> tuple[list[str], dict | None]:
            if generic_mode:
                return render_generic_cmd(template_tokens, test_pattern, python_exec), gen_env
            if args.mvn:
                mvn_base = shlex.split(args.mvn)
            else:
                mvn_base = ["./mvnw"] if (work / "mvnw").is_file() and os.access(str(work / "mvnw"), os.X_OK) else ["mvn"]
            return mvn_base + ["-q", "-B", f"-Dtest={test_pattern}", "test"], None

        # Baseline run (unmutated copy)
        first_test = valid_items[0]["test"]
        base_cmd, base_env = cmd_for(first_test)
        print(f"+ Baseline run in isolated copy: {shlex.join(base_cmd)}", file=sys.stderr)
        code, timed_out, base_sec, out = run_cmd(base_cmd, work, 600, env=base_env)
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
                m_cmd, m_env = cmd_for(item["test"])
                code, timed_out, sec, mout = run_cmd(m_cmd, work, per_timeout, env=m_env)
                low = mout.lower()
                if timed_out:
                    verdict = "TIMEOUT"  # killed by timeout (often infinite loop)
                elif code == 0:
                    verdict = "SURVIVED"
                elif (
                    code == 5  # pytest exit code 5: no tests collected
                    or "no tests ran" in low
                    or "no tests collected" in low
                    or "no tests matching pattern" in low
                    or "no tests to run" in low
                    or "nosuchmethod" in low and "test" not in low
                ):
                    verdict = "INVALID_TEST"  # test runner found 0 tests -> NOT a real kill
                elif (
                    "syntaxerror" in low
                    or "indentationerror" in low
                    or "taberror" in low
                    or "compilation error" in low
                    or "maven-compiler-plugin" in low and "compile" in low
                ):
                    verdict = "KILLED_COMPILE"  # caught by syntax/compiler check, not by test assertion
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
            target_hint = "test patterns (pytest nodeids / files or -Dtest classes)" if generic_mode else "-Dtest patterns"
            print(f"\nWARNING: some mutants ran with NO matching tests collected (pytest exit 5 / Surefire 0 tests), NOT assertion failures. Fix {target_hint} and re-run those!")
        return 3 if survived or invalid_t else 0
    finally:
        shutil.rmtree(str(tmp_dir), ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
