# Java Governance Chain (deslop → mutator → dryer → crapper)

Playbook for a Java/Maven branch that **already holds changes** and is entering pre-commit governance (README-java-quality §3, Scenario C). It is a chain of tasks inside lean-team, not a new skill.

## Role split

| Kind of step | Who runs it | Why |
|---|---|---|
| Gate scans — `scan_dups.py`, `crap_report.py`, `pit_mutate.py`, `manual_mutate.py` | **controller** | They write no source (mutator works on /tmp copies or JVM memory); the task-reviewer does not re-run tests, so the gate has to live with the controller. Read only the exit code and the gate's own report path |
| Code changes — deslop cleanup, test top-ups, dedupe extraction, CC reduction | **implementer** (dispatched) | All of them change code or structure; the controller's mechanical-edit exception does not cover them |

## Scope setup (controller, before task 1)

1. Confirm `@{upstream}` exists: `git rev-parse --abbrev-ref @{upstream}` — if it does not, stop and ask (deslop stops there too)
2. `BASE=$(git merge-base HEAD @{upstream})`
3. Changed main Java files only: `git diff --name-only BASE HEAD -- '*/src/main/java/*.java'`
4. Map each file to its module root (dir containing `pom.xml`) and FQCN list; write `scope.md` under `.lean-team/<plan>/`, one line per module: `MODULE | FQCN,...`
5. Only those classes (their packages for dryer, their tests for mutator) enter the chain — never the whole repo

## Tasks (order is fixed)

| # | Task | Owner | Inline dispatch carries | Commit class | Gate (exit code) |
|---|---|---|---|---|---|
| 1 | deslop cleanup | implementer | deslop targets; **bugs deslop finds are listed only, never fixed in this task** (e.g. `catch` swallowing → throwing is a behavior change) | slop cleanup, tests untouched | module tests green |
| 2 | mutator baseline | controller | `pit_mutate.py --root <module> --classes '<FQCN,FQCN$*>' --tests '<FQCNTest*>'` (`--junit4` if JUnit 4); baseline tests must be green first | — | `0` all killed · `3` survived list · `2` abort → `manual_mutate.py` |
| 3 | top up tests | implementer | one plain-language causal sentence per survivor + concrete business assertions | **test only** | controller re-runs 2 → `0` |
| 4 | dryer scan | controller | `scan_dups.py --root . --pass 1 <package>` (`--pass 2` only if needed) | — | candidate list |
| 5 | dedupe | implementer | the three gates (same knowledge? rule of three? hard-skip list?) + only real duplicates related to this diff; record any new shared class | **pure structural refactor**, tests untouched | controller re-runs 2 with the new class added to `--classes` |
| 6 | crapper scan | controller | `crap_report.py --root . --no-run --jacoco-xml <path>`; split new/rewritten methods from old methods touched only a few lines | — | report; threshold from the inline dispatch |
| 7 | reduce CC | implementer | cause-based treatment (CC ≤ 9 & low cover → add tests, do not split; CC ≥ 11 → guard clauses, extract, lookup, …) + anti-cheat red lines; old methods reported only | **pure structural refactor** | controller re-runs 6 → no regression, then 2 |
| 8 | final review | Step 3 reviewer | whole-branch diff + every gate's exit code | — | PASS / findings |
| 9 | wrap up | controller | ledger rulings (equivalence calls, gate degradations) | — | → lean-finish |

## Hard constraints

- **Order is fixed**: deslop runs before dryer and before mutator. Premature extraction legalizes AI abstraction; a fake guard gets a SURVIVED verdict.
- **Three commit classes never mix**: test-only / pure refactor / behavior change. One task, one class.
- **Exit codes only** — never PIT's own exit status: `0` pass · `1` args · `2` abort (no fake data) · `3` gate failed · `4` env unavailable → documented fallback (e.g. Grep/Read for dryer) and a `Gate-unavailable:` ledger line — **not a pass**.
- **Equivalence is never self-declared**: the implementer being pushed to go green may not call a mutant equivalent. It is a controller `Ruling:` (with cost-if-wrong) or the user's call.
- **Thresholds live in the inline dispatch** (global constraints), not here: `--max-dup-pct`, `--threshold`, `--threads`, `--min-tokens`.
- **No pom edits**: the tools inject their own coordinates; a diff touching `pom.xml` is a finding.
- Controller may apply only the mechanical-edit exception here (formatter/import/typo); deslop, dedupe and CC reduction always dispatch.
