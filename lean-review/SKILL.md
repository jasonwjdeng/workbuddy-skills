---
name: lean-review
description: "Discipline skill (model-invoked — applies automatically before completion claims/commits). Verification before completion and pre-commit review: run fresh verification first, then review the diff by severity. Triggers: review, verify, double-check, ready to commit, almost done, looks finished."
disable-model-invocation: false
user-invocable: true
---

# Lean Review — Evidence Before Claims

## Invocation tier

This is a **discipline skill (model-invoked)**: it applies automatically before completion claims and commits — no explicit user request needed. It never launches orchestration skills (lean-design / lean-implement) on its own — requirement-level gaps found in review get reported as-is, and the user decides whether to re-enter the design flow.

**Iron law: no completion claims without fresh verification evidence.** Confidence ≠ evidence.

## Stack detection (once, before reviewing)

Scan project root for stack markers: `pom.xml`/`build.gradle` → Java, read `references/java-spring-boot.md`; `pyproject.toml`/`requirements.txt`/`setup.py`/`pytest.ini` → Python, **read `references/python-general.md` first**, and if dependencies include quant packages (vectorbt/pypfopt/akshare/baostock, etc.) **also read `python-quant.md`**. Check items by their ⚠️/◆/· pre-graded severity. No marker → skip. The project's AGENTS.md conventions take precedence.

## The gate (before any completion-type claim)

```
1. IDENTIFY: which command proves this claim?
2. RUN: the full command, fresh (not last run's output)
3. READ: full output, exit code, failure counts
4. CHECK: does the output actually support the claim?
   — if not, report the real status with evidence
5. ONLY THEN: make the claim, with evidence
Skipping any step is lying, not verifying.
```

## Claims and their evidence

| Claim | Requires | Not sufficient |
|-------|----------|----------------|
| Tests pass | Test command output: 0 failures | A previous run, "should pass" |
| Build succeeds | Build command: exit 0 | Linter clean (lint ≠ compilation) |
| Bug fixed | The original-symptom command now passes | Code changed (changed ≠ fixed) |
| Regression test works | Red-green cycle verified | Test passed once |
| Agent completed | Your own VCS diff inspection | Agent reports "success" |
| Requirements met | Line-by-line checklist against the spec | All tests green (green ≠ complete) |

**Regression test red-green loop**: write test → run (pass) → revert the fix → run (must FAIL) → restore the fix → run (pass). A "regression test" missing the middle steps is not trustworthy. **Exception for pure structural refactors (behavior unchanged)**: instead of reverting a bug fix, show green tests on the refactored code plus red evidence that the tests catch broken behavior — e.g. a deliberate logic/boundary mutation (in an isolated copy, or reverted immediately after verifying) or killed mutants via `mutator`. Characterization tests pinned green before the refactor and still asserting the same outputs after it are core evidence.

## Pre-commit review (before commit / PR)

Two axes against the **original requirement or design**, reported in one message, ordered by severity:

1. **Compliance**: does the diff faithfully implement the spec? Check line by line, report gaps.
2. **Quality**: violations of project conventions and common sense (error handling, security, naming, test coverage)?

Severity report: **Critical** (blocking — no commit until resolved) / **Major** (fix this round) / **Minor** (follow-up is fine). Report only real findings; never pad the list.

## When to apply (always)

Before any of: success/completion wording, expressions of satisfaction ("Done!", "Great!"), commit, push, PR creation, marking a task complete, or accepting delegated agent work. The rule covers exact phrases, paraphrases, and any implication of success.

## Red Flags

| Thought | Reality |
|---------|---------|
| "Should work now" | RUN the verification |
| "I'm confident" | Confidence ≠ evidence |
| "Just this once" | No exceptions |
| "Linter passed" | Linter ≠ compiler |
| "The agent said success" | Verify the diff independently |
| "Partial check is enough" | Partial proves nothing |
| "I'm tired, let's wrap up" | Exhaustion is not an exemption |
