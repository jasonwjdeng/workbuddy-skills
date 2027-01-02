---
name: lean-tdd
description: "Discipline skill (model-invoked — applies automatically when the task fits). Test-driven development workflow: use when implementing any feature, fixing a bug, refactoring, or changing behavior — write a failing test before production code. Triggers: tdd, write tests, test first, implement, refactor."
disable-model-invocation: false
user-invocable: true
---

# Lean TDD — Red First, Then Green

## Invocation tier

This is a **discipline skill (model-invoked)**: it applies automatically when the task fits — no explicit user request needed. It never launches orchestration skills (lean-design / lean-implement) on its own — when it finds a problem that needs a design decision (unclear requirements, forking approaches), it reports to the user and lets them decide whether to enter the design flow.

**Iron law: no production code without a failing test first.** Already wrote code? Delete it and start over — do not keep it "as reference", do not "adapt" it, do not look at it. Delete means delete.

## Stack detection (once, before starting)

Scan project root for stack markers: `pom.xml`/`build.gradle` → Java, read `references/java-spring-boot.md`; `pyproject.toml`/`requirements.txt`/`setup.py`/`pytest.ini` → Python, **read `references/python-general.md` first**, and if dependencies include quant packages (vectorbt/pypfopt/akshare/baostock, etc.) **also read `python-quant.md`**. Apply the loaded conventions. No marker matched → skip this step and use the generic rules only. **The project's AGENTS.md conventions take precedence over stack references.**

## The cycle

```
RED (failing test) → watch it fail → GREEN (minimal code) → watch it pass → REFACTOR (stay green) → next
```

### RED — write the failing test

One behavior at a time, a name that states intent, real code wherever possible (mocks only when external side effects are unavoidable). Write the assertion first.

### Watch it fail (mandatory, never skip)

Run the test and confirm:

- It **fails** (assertion failure), not errors (broken test)
- It fails because the feature is missing, not a typo
- **Passes immediately?** You're testing existing behavior — fix the test (exception: characterization tests added for a pure, behavior-preserving refactor follow the Characterization Test Loop below)

### GREEN — minimal code

Write the simplest code that makes the test pass. No extra features, no drive-by refactors, no "improvements" (YAGNI).

### Watch it pass (mandatory)

The test passes + every other test still passes + pristine output (no errors, no warnings). If another test breaks, fix it now.

### REFACTOR — only after green

Wear the **refactoring hat**: change structure only, add no behavior, keep everything green, then move to the next RED. Clean Code × Fowler rules apply:

- **Extract by intent and abstraction level, not by line count**: a helper must have an independent business-intent name and sit at the same abstraction level as its call site (Stepdown). If it ends up a 1–2 line forwarding wrapper that adds indirection, inline it back (no Lazy Elements).
- **Small steps for variables and conditionals**: only apply Replace Temp with Query when the local variable is assigned once and the initializer is side-effect free (never on DB/RPC queries or counter mutations — that turns 1 query into N). Hoist one guard clause at a time, run tests green before the next, and preserve `&&`/`||` short-circuit order.
- **Deduplicate by reason to change**: merge only shared knowledge ("if A's bug is fixed, B must get the exact same fix"); allow coincidental similarity. Hand off cross-file/multi-class clones to `dryer`; never extract across classes as a drive-by in REFACTOR or add `boolean` flag parameters just to merge code.
- **Freeze signatures by default**: prefer semantic rename/extract. Removing `boolean` flag parameters directly applies only to `private` methods; public signatures and DTO/JSON field names stay unchanged unless migrated via an old-signature overload (confirmed with the user). Never turn `@Transactional`/`@Async` logic into `this.` self-invocation (proxy bypass). For detailed micro-steps read the matching section of `~/.workbuddy/skills/_shared/code-craft/refactor-micro-steps.md` on demand.

## Good-test principles

| Principle | Good | Bad |
|-----------|------|-----|
| Minimal | One behavior | "and" in the name — split it |
| Clear | Name describes behavior | `test('test1')` |
| Real behavior | Assert the code's output | Assert how many times a mock was called |

## Exceptions

Throwaway prototypes, generated code, and pure config files may skip TDD — **but ask the user first**. "Just this once" is a rationalization, not an exception.

### Characterization Test Loop (pure structural refactors only — exempt from RED-first)

Applies **only when business behavior is not changed at all** and the user explicitly asked to refactor existing code. Replaces red-green with `characterize green → small structural step → stay green`:

1. **Pin current behavior**: write characterization tests asserting **current real outputs** (main paths plus edge/error cases) and run them green. Never derive expectations from the new code; assert public behavior outputs, not private method structure. Optionally run `mutator` on core money/permission/state logic to prove the safety net catches bugs.
2. **One micro-step at a time**: follow the micro-steps for the chosen refactoring in `~/.workbuddy/skills/_shared/code-craft/refactor-micro-steps.md`, one step at a time, running the relevant tests after each step. On red, revert only that step.
3. **Hat switch = stop**: if you discover a missing feature, a boundary bug (`>` vs `>=`), or new behavior is needed, stop and report — switch back to normal RED–GREEN. **Never mix behavior fixes into a pure refactor.**
4. **Safety floor**: if tests cannot run, the baseline is already red, or behavioral equivalence cannot be established, stop and ask the user — never refactor blindly.

## When stuck

| Problem | Solution |
|---------|----------|
| Don't know how to test | Write the API you wish existed, assertion first; still stuck, ask the user |
| Test too complicated | Design too complicated. Simplify the interface |
| Must mock everything | Too coupled. Use dependency injection |
| Huge setup | Extract helpers. Still complex? Simplify the design |

## Red Flags (each means: delete the code, start over)

| Thought | Reality |
|---------|---------|
| "Too simple to test" | Simple code breaks. The test takes 30 seconds |
| "I'll add tests after" | Tests written after pass immediately — proving nothing. You never watched them fail, so you never proved they can catch the bug |
| "Already manually tested" | Manual testing leaves no record, can't re-run, and drops edge cases under pressure |
| "Let me explore first" | Fine. Throw the exploration away, then TDD |
| "Deleting X hours is wasteful" | Sunk cost. The real choice: TDD rewrite (trusted) vs keeping it and bolting tests on (untrusted) |
| "Keep it as reference" | You'll adapt it — that's testing after. Delete means delete |
| "TDD is dogma, I'm pragmatic" | TDD IS the pragmatic path: catches bugs before commit, prevents regressions, makes refactors safe |

## Completion checklist

- [ ] Every new function/method has a test
- [ ] Each new-behavior test was watched failing (for the right reason; characterization tests in a pure structural refactor are exempt once pinned green on current outputs)
- [ ] Each implementation is the minimal code that passes
- [ ] All tests green, output pristine
- [ ] Edge cases and error paths covered

Can't check them all? You skipped TDD. Start over.
