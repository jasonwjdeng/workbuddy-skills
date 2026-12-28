#!/usr/bin/env python3
"""Compute per-function CRAP scores for Python using stdlib AST and optional coverage.py JSON.

Zero third-party dependencies (Python 3.9+ standard library only).
CRAP = CC^2 * (1 - coverage)^3 + CC

CC rule — aligned with Uncle Bob's published `crapper` Python counting rules
(crapper/src/crapper/languages/python.py):
  CC starts at 1 per function entry and adds 1 for each:
    - `if` / `elif` (ast.If nodes; in Python AST each `elif` is an `If` in `orelse`)
    - `for` / `async for` (`ast.For` / `ast.AsyncFor`)
    - `while` (`ast.While`)
    - `except` handler (`ast.ExceptHandler`)
    - conditional expression / ternary `a if cond else b` (`ast.IfExp`)
    - each `match` case (`case_clause`, including wildcard `case _:`)
    - each comprehension filter `if ...` (`len(gen.ifs)` per generator;
      comprehension `for` loops themselves add 0, matching Bob's `for_in_clause` exclusion)
    - each `and` / `or` operator (`len(BoolOp.values) - 1`)
  Nested functions (inside another function without an intervening class) are NOT
  separate entries: their decisions are counted inside the enclosing function,
  matching Bob's "nested functions stay inside the enclosing function".
  `class` definitions inside a function are skipped entirely (their methods are
  separate entries with namespace `module.Outer.Inner.Class` style per Bob's
  class-ancestor namespace rule).
  Decorators (`decorator_list`) are outside tree-sitter's `function_definition`
  node, so they are excluded from the CC walk here too.

Entries & namespaces (matching Bob's Python model):
  - module path relative to --root, `.py` stripped, `/__init__` collapsed to package,
    leading `src/` stripped (so `src/pkg/mod.py` -> module `pkg.mod`).
  - namespace = `module` (plus enclosing `Class` names for methods); entry display
    name is `namespace#function_name` (mirrors Java `package.Class#method`).
  - Test files (`test_*.py`, `*_test.py`, `conftest.py`) and virtualenv/build/cache
    directories are skipped by default (pass `--include-tests` to include them).

Coverage & CRAP discipline (hard safety rules):
  - By default (unless `--no-run` or `--coverage-json` is given), runs coverage.py
    with the project's interpreter and pytest/unittest, writing `.coverage` and
    `coverage.json` ONLY inside a system temporary directory (zero residue in repo).
  - NEVER runs `pip install` and NEVER creates venvs. If coverage.py or pytest is
    missing in the chosen interpreter, exits 2 with a clear message.
  - If tests / coverage command exit non-zero or time out, exits 2 immediately and
    NEVER computes CRAP from partial coverage (never treats failed runs as 0%).
  - With coverage data: per-function coverage is measured on executable body lines
    (coverage.py's executed_lines + missing_lines intersected with the function's
    body span, excluding `def` header lines, docstrings, and nested class spans).
    Functions in files absent from coverage.json get 0% coverage (their file was
    never imported/measured by the passing test run) and are explicitly counted
    in the summary note.
  - In CC-only mode (`--no-run` without coverage data): CRAP and coverage are
    reported as N/A — never fabricated.

Exit codes (mirrors Java crap_report.py):
  0 = OK; 1 = argument/path error; 2 = tests/coverage failed or coverage missing;
  3 = max CRAP >= --threshold.
"""
from __future__ import annotations

import argparse
import ast
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import warnings
from pathlib import Path

SKIP_DIRS = {
    ".git", ".hg", ".svn", ".venv", "venv", "env", ".tox", ".nox",
    "node_modules", "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache",
    "build", "dist", "target", ".worktrees", ".workbuddy", "site-packages",
}
_FUNC_TYPES = (ast.FunctionDef, ast.AsyncFunctionDef)
_MATCH_CASE = getattr(ast, "match_case", None)  # None on Python < 3.10


def is_test_file(path: Path) -> bool:
    name = path.name
    return name == "conftest.py" or (name.startswith("test_") and name.endswith(".py")) or name.endswith("_test.py")


def find_source_files(root: Path, include_tests: bool) -> list[Path]:
    out: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(
            d for d in dirnames
            if d not in SKIP_DIRS and not d.endswith(".egg-info") and not d.startswith(".")
        )
        for fn in sorted(filenames):
            if not fn.endswith(".py"):
                continue
            p = Path(dirpath) / fn
            if not include_tests and is_test_file(p):
                continue
            out.append(p.resolve())
    return sorted(out)


def module_name_for(rel_path: str) -> str:
    rel = rel_path.replace(os.sep, "/")
    if rel.startswith("src/"):
        rel = rel[len("src/"):]
    if rel.endswith(".py"):
        rel = rel[:-3]
    if rel.endswith("/__init__"):
        rel = rel[:-len("/__init__")]
    if rel == "__init__":
        return "__init__"
    return rel.replace("/", ".")


def enclosing_class_names(node: ast.AST, parents: dict[ast.AST, ast.AST]) -> list[str]:
    names: list[str] = []
    cur = parents.get(node)
    while cur is not None:
        if isinstance(cur, ast.ClassDef):
            names.append(cur.name)
        cur = parents.get(cur)
    names.reverse()
    return names


def is_entry_function(node: ast.AST, parents: dict[ast.AST, ast.AST]) -> bool:
    """Entry iff the nearest enclosing function/class ancestor is a class (method) or none (top-level)."""
    cur = parents.get(node)
    while cur is not None:
        if isinstance(cur, _FUNC_TYPES):
            return False
        if isinstance(cur, ast.ClassDef):
            return True
        cur = parents.get(cur)
    return True


def function_cc(fn: ast.AST) -> int:
    score = 1
    args = fn.args
    defaults = [d for d in args.defaults if d is not None] + [d for d in args.kw_defaults if d is not None]
    stack: list[ast.AST] = [*fn.body, *defaults]
    while stack:
        n = stack.pop()
        if isinstance(n, ast.ClassDef):
            continue  # classes declared inside a function do not count toward outer CC
        if isinstance(n, (ast.If, ast.For, ast.AsyncFor, ast.While, ast.ExceptHandler, ast.IfExp)):
            score += 1
        elif isinstance(n, ast.BoolOp):
            score += len(n.values) - 1
        elif isinstance(n, (ast.ListComp, ast.SetComp, ast.GeneratorExp, ast.DictComp)):
            for gen in n.generators:
                score += len(gen.ifs)
        if _MATCH_CASE is not None and isinstance(n, _MATCH_CASE):
            score += 1
        stack.extend(ast.iter_child_nodes(n))
    return score


def collect_cc_entries(root: Path, include_tests: bool) -> tuple[list[dict], list[str]]:
    entries: list[dict] = []
    errors: list[str] = []
    for path in find_source_files(root, include_tests):
        rel = str(path.relative_to(root))
        try:
            source = path.read_text(encoding="utf-8")
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                tree = ast.parse(source, filename=rel)
        except (SyntaxError, UnicodeDecodeError) as exc:
            errors.append(f"{rel}: {exc}")
            continue
        module = module_name_for(rel)
        parents = {child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}
        for node in ast.walk(tree):
            if not isinstance(node, _FUNC_TYPES):
                continue
            if not is_entry_function(node, parents):
                continue
            classes = enclosing_class_names(node, parents)
            namespace = ".".join([module, *classes]) if module else ".".join(classes)
            # Body span for line coverage: exclude `def` header lines and nested class bodies
            later_body_stmts = [s.lineno for s in node.body if s.lineno > node.lineno]
            body_start = min(later_body_stmts) if later_body_stmts else node.lineno
            end_line = getattr(node, "end_lineno", node.body[-1].lineno if node.body else node.lineno) or node.lineno
            excluded_ranges = [
                (c.lineno, getattr(c, "end_lineno", c.lineno) or c.lineno)
                for c in ast.walk(node)
                if isinstance(c, ast.ClassDef)
            ]
            entries.append({
                "namespace": namespace,
                "name": node.name,
                "qualname": f"{namespace}#{node.name}" if namespace else node.name,
                "path": rel,
                "abs_path": str(path),
                "start_line": node.lineno,
                "end_line": end_line,
                "span_lines": end_line - node.lineno + 1,
                "cc": function_cc(node),
                "coverage": None,
                "crap": None,
                "cov_detail": None,
                "_body_span": (body_start, end_line),
                "_excluded": excluded_ranges,
            })
    entries.sort(key=lambda e: (e["path"], e["start_line"], e["qualname"]))
    return entries, errors


def find_interpreter(root: Path, override: str | None) -> str:
    if override:
        py = shutil.which(override) if not os.path.isabs(override) else override
        if not py or not Path(py).is_file():
            print(f"ERROR: Python interpreter not found: {override}", file=sys.stderr)
            sys.exit(2)
        return str(Path(py).resolve())
    for rel in (".venv/bin/python", "venv/bin/python"):
        cand = root / rel
        if cand.is_file() and os.access(str(cand), os.X_OK):
            return str(cand.resolve())
    return sys.executable


def module_importable(py: str, module: str) -> bool:
    proc = subprocess.run([py, "-c", f"import {module}"], capture_output=True, text=True, timeout=30)
    return proc.returncode == 0


def detect_runner(root: Path) -> str:
    if (root / "pytest.ini").is_file() or (root / "conftest.py").is_file():
        return "pytest"
    for name in ("pyproject.toml", "setup.cfg", "tox.ini"):
        p = root / name
        if p.is_file() and "pytest" in p.read_text(encoding="utf-8", errors="replace"):
            return "pytest"
    return "pytest"  # default to pytest; verified importable by caller before running


def run_coverage(root: Path, py: str, runner: str, test_args: str, source: str | None, timeout: float) -> dict:
    if not module_importable(py, "coverage"):
        print(
            f"ERROR: coverage.py is not installed in interpreter {py}.\n"
            "Pass --python <interpreter-with-coverage> or --no-run for CC-only. This script never runs pip install.",
            file=sys.stderr,
        )
        sys.exit(2)
    actual_runner = runner
    if runner == "auto":
        actual_runner = detect_runner(root)
    if actual_runner == "pytest" and not module_importable(py, "pytest"):
        print(
            f"ERROR: pytest is not importable in interpreter {py}. Install it in the project env yourself, "
            "use --runner unittest if tests are unittest-based, or use --no-run.",
            file=sys.stderr,
        )
        sys.exit(2)

    extra_args = shlex.split(test_args) if test_args.strip() else []
    with tempfile.TemporaryDirectory(prefix="py-crap-cov-") as tmp:
        data_file = str(Path(tmp) / ".coverage")
        json_file = str(Path(tmp) / "coverage.json")
        env = dict(os.environ, COVERAGE_FILE=data_file)
        cmd = [py, "-m", "coverage", "run", f"--data-file={data_file}"]
        cmd.append(f"--source={source}" if source else f"--source={root}")
        if actual_runner == "pytest":
            cmd.extend(["-m", "pytest", "-p", "no:cacheprovider", *extra_args])
        else:
            cmd.extend(["-m", "unittest", *(extra_args or ["discover"])])

        print(f"+ ({root}) {shlex.join(cmd)}", file=sys.stderr)
        try:
            proc = subprocess.run(cmd, cwd=str(root), env=env, capture_output=True, text=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            print(f"ERROR: coverage test run timed out after {timeout}s. Refusing to compute CRAP from partial coverage.", file=sys.stderr)
            sys.exit(2)
        if proc.returncode != 0:
            tail = "\n".join((proc.stdout + "\n" + proc.stderr).splitlines()[-30:])
            print(
                f"ERROR: tests/coverage failed with exit code {proc.returncode}. Refusing to compute CRAP on a red baseline.",
                file=sys.stderr,
            )
            if tail.strip():
                print(tail, file=sys.stderr)
            sys.exit(2)

        jcmd = [py, "-m", "coverage", "json", f"--data-file={data_file}", "-o", json_file]
        jproc = subprocess.run(jcmd, cwd=str(root), env=env, capture_output=True, text=True, timeout=120)
        if jproc.returncode != 0 or not Path(json_file).is_file():
            print(f"ERROR: `coverage json` failed (exit={jproc.returncode}):\n{jproc.stderr[-1000:]}", file=sys.stderr)
            sys.exit(2)
        return json.loads(Path(json_file).read_text(encoding="utf-8"))


def load_coverage_json(root: Path, path_arg: str) -> dict:
    p = Path(path_arg)
    if not p.is_absolute():
        p = root / p
    if not p.is_file():
        print(f"ERROR: coverage JSON not found: {p}", file=sys.stderr)
        sys.exit(1)
    return json.loads(p.read_text(encoding="utf-8"))


def apply_coverage(entries: list[dict], cov_data: dict, root: Path) -> int:
    file_map: dict[str, dict] = {}
    for raw_path, fdata in cov_data.get("files", {}).items():
        p = Path(raw_path)
        if not p.is_absolute():
            p = root / p
        file_map[str(p.resolve())] = fdata

    zero_cov_func_count = 0
    for e in entries:
        cc = e["cc"]
        fdata = file_map.get(e["abs_path"])
        if fdata is None:
            # Tests passed, but this file never appeared in coverage measurement -> 0% coverage
            cov_ratio = 0.0
            e["coverage"] = 0.0
            e["cov_detail"] = {"covered": 0, "total": 0, "file_in_report": False}
            zero_cov_func_count += 1
        else:
            executed = set(fdata.get("executed_lines", []))
            missing = set(fdata.get("missing_lines", []))
            body_start, end_line = e["_body_span"]
            candidates = sorted(l for l in (executed | missing) if body_start <= l <= end_line)
            candidates = [
                l for l in candidates
                if not any(lo <= l <= hi for lo, hi in e["_excluded"])
            ]
            total = len(candidates)
            covered = sum(1 for l in candidates if l in executed)
            cov_ratio = 1.0 if total == 0 else covered / total
            e["coverage"] = round(cov_ratio * 100.0, 2)
            e["cov_detail"] = {"covered": covered, "total": total, "file_in_report": True}
        # CRAP formula takes coverage as a fraction in [0, 1]; coverage display field is percent 0..100
        e["crap"] = round(cc ** 2 * (1 - cov_ratio) ** 3 + cc, 1)
        assert 1.0 <= e["crap"] <= cc * cc + cc + 1e-6, f"CRAP out of bounds for {e['qualname']}: {e['crap']}"
    return zero_cov_func_count


def main() -> int:
    ap = argparse.ArgumentParser(description="Per-function CRAP scores for Python (stdlib AST + coverage.py JSON).")
    ap.add_argument("filters", nargs="*", help="Optional substring filters on namespace#name, method name, or file path")
    ap.add_argument("--root", default=".", help="Project root directory (default: current directory)")
    ap.add_argument("--no-run", "--use-existing-coverage", action="store_true", dest="no_run",
                    help="Do not run tests/coverage. Compute CC only unless --coverage-json is also given.")
    ap.add_argument("--coverage-json", default=None,
                    help="Read existing coverage.py JSON report and do not run tests (implies --no-run).")
    ap.add_argument("--python", default=None,
                    help="Project Python interpreter for coverage run (default: ./.venv/bin/python, ./venv/bin/python, else script python)")
    ap.add_argument("--runner", choices=["auto", "pytest", "unittest"], default="auto",
                    help="Test runner for coverage run (default: auto -> pytest if project uses it, else unittest)")
    ap.add_argument("--tests", default="",
                    help="Extra arguments / test file paths for the runner (e.g. 'backend/tests/test_fee.py -k fee').")
    ap.add_argument("--source", default=None,
                    help="Value passed to `coverage run --source=...` (default: absolute project root path)")
    ap.add_argument("--include-tests", action="store_true",
                    help="Include test_*.py / *_test.py / conftest.py functions in the table (skipped by default)")
    ap.add_argument("--top", type=int, default=40, help="Max rows to print (default: 40; 0 prints all)")
    ap.add_argument("--min-crap", type=float, default=0.0, help="Only show rows with CRAP >= this value (default: 0)")
    ap.add_argument("--threshold", type=float, default=None, help="Exit 3 if worst CRAP >= threshold (requires coverage)")
    ap.add_argument("--timeout", type=float, default=600.0, help="Timeout seconds for coverage test run (default: 600)")
    ap.add_argument("--json", action="store_true", help="Output JSON instead of text table")
    args = ap.parse_args()

    root = Path(args.root).resolve()
    if not root.is_dir():
        print(f"ERROR: root directory does not exist: {root}", file=sys.stderr)
        return 1

    if args.threshold is not None and args.no_run and not args.coverage_json:
        print("ERROR: --threshold requires coverage data (cannot combine with --no-run without --coverage-json).", file=sys.stderr)
        return 1

    entries, parse_errors = collect_cc_entries(root, args.include_tests)

    if args.filters:
        needles = args.filters
        entries = [
            e for e in entries
            if any(n in e["qualname"] or n in e["name"] or n in e["path"] for n in needles)
        ]

    ran_coverage = False
    zero_cov_count = 0
    if args.coverage_json:
        cov_data = load_coverage_json(root, args.coverage_json)
        zero_cov_count = apply_coverage(entries, cov_data, root)
        ran_coverage = True
    elif not args.no_run:
        py = find_interpreter(root, args.python)
        cov_data = run_coverage(root, py, args.runner, args.tests, args.source, args.timeout)
        zero_cov_count = apply_coverage(entries, cov_data, root)
        ran_coverage = True

    has_crap = ran_coverage and any(e["crap"] is not None for e in entries)
    if args.threshold is not None and not has_crap:
        print("ERROR: --threshold set but no CRAP scores were computed.", file=sys.stderr)
        return 2

    if has_crap:
        shown_pool = [e for e in entries if e["crap"] is not None and e["crap"] >= args.min_crap]
        shown_pool.sort(key=lambda e: (-e["crap"], -e["cc"], e["qualname"]))
    else:
        shown_pool = sorted(entries, key=lambda e: (-e["cc"], e["qualname"]))

    max_crap = max((e["crap"] for e in entries if e["crap"] is not None), default=None)
    summary = {
        "root": str(root),
        "mode": "coverage+cc" if has_crap else "cc_only",
        "functions_total": len(entries),
        "files_with_functions": len({e["path"] for e in entries}),
        "max_crap": max_crap,
        "max_cc": max((e["cc"] for e in entries), default=None),
        "zero_cov_functions_not_in_report": zero_cov_count if has_crap else None,
        "parse_errors": parse_errors,
    }

    if args.json:
        sliced = shown_pool[:args.top] if args.top > 0 else shown_pool
        clean_entries = [{k: v for k, v in e.items() if not k.startswith("_")} for e in sliced]
        print(json.dumps({"summary": summary, "entries": clean_entries}, indent=2, ensure_ascii=False))
    else:
        print(f"Python CRAP report | root: {root}")
        print("CC rule: Bob Python rule (if/elif/for/while/except/case/comp-if/ternary/and-or; nested funcs merged; classes skipped)")
        if has_crap:
            print(f"Mode: coverage.py measured statement-line coverage ({summary['functions_total']} entries in {summary['files_with_functions']} files)")
            if zero_cov_count:
                print(f"Note: {zero_cov_count} functions belong to files absent from coverage.json (never imported/measured) and are scored at 0% coverage.")
        else:
            print(f"Mode: CC only — no coverage data ({summary['functions_total']} entries in {summary['files_with_functions']} files). CRAP not computed.")

        if not shown_pool:
            print("No matching functions found.")
        else:
            print(f"{'CRAP':>7} {'CC':>4} {'Cov%':>7} {'Lines':>6}  Function (namespace#name)                 Location")
            for e in shown_pool[:args.top] if args.top > 0 else shown_pool:
                crap_s = f"{e['crap']:.1f}" if e["crap"] is not None else "-"
                cov_s = f"{e['coverage']:.1f}" if e["coverage"] is not None else "N/A"
                qname = e["qualname"]
                if len(qname) > 58:
                    qname = "…" + qname[-57:]
                print(f"{crap_s:>7} {e['cc']:>4} {cov_s:>7} {e['span_lines']:>6}  {qname:<58}  {e['path']}:{e['start_line']}-{e['end_line']}")
            omitted = max(0, len(shown_pool) - (args.top if args.top > 0 else len(shown_pool)))
            if omitted:
                print(f"... ({omitted} more rows omitted; use --top 0 or filters to narrow scope)")

    if parse_errors:
        print(f"\nWARNING: {len(parse_errors)} file(s) failed to parse (SyntaxError/encoding), skipped:", file=sys.stderr)
        for msg in parse_errors[:10]:
            print(f"  - {msg}", file=sys.stderr)

    if args.threshold is not None and max_crap is not None and max_crap >= args.threshold:
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
