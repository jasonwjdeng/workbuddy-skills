# Java Governance Chain (deslop → mutator → dryer → crapper)

Playbook for a Java/Maven branch that **already holds changes** and is entering pre-commit governance (README-java-quality §3, Scenario C). It is a chain of tasks inside lean-team, not a new skill.

Every dispatch in this chain opens with `开工前先读 <lean-team skill dir>/worker.md，再开始任务。`

## Role split

| Kind of step | Who runs it | Why |
|---|---|---|
| Gate scans — `scan_dups.py`, `crap_report.py`, `pit_mutate.py`, `manual_mutate.py` | **controller**, in gate batches | They write no source (mutator works on /tmp copies or JVM memory); the batch-reviewer does not re-run tests, so the gate has to live with the controller. Read only the exit-code summary line and the gate's own report path |
| Code changes — deslop cleanup, test top-ups, dedupe extraction, CC reduction | **implementer** (dispatched in batches G1–G3) | All of them change code or structure; the controller's mechanical-edit exception does not cover them |

## Scope setup (controller, before batch G1)

1. Confirm `@{upstream}` exists: `git rev-parse --abbrev-ref @{upstream}` — if it does not, stop and ask (deslop stops there too)
2. `BASE=$(git merge-base HEAD @{upstream})`
3. Changed main Java files only: `git diff --name-only BASE HEAD -- '*/src/main/java/*.java'`
4. Map each file to its module root (dir containing `pom.xml`) and FQCN list; write `scope.md` under `.lean-team/<plan>/`, one line per module: `MODULE | FQCN,...`
5. Only those classes (their packages for dryer, their tests for mutator) enter the chain — never the whole repo

## Gate batches (controller, one Bash call per code state)

Scans that share a code state run in **one Bash call** and expose a single exit-code line; read only that line and the report paths, never the raw gate output:

```bash
python3 "$SK/mutator/scripts/pit_mutate.py" --root <module> --classes '<FQCN,FQCN$*>' --tests '<FQCNTest*>' > /tmp/pit.log 2>&1; p=$?
python3 "$SK/dryer/scripts/scan_dups.py" --root . src/main/java/<pkg> > /tmp/dryer.log 2>&1; d=$?
echo "pit=$p dryer=$d"
```

**Gates run at checkpoints only — three, plus at most one confirmation rerun:**

| Gate batch | After | Runs (in one Bash call) | Feeds |
|---|---|---|---|
| A | G1 deslop | step 2 mutator baseline + step 4 dryer scan | survivor list → G2 tests; candidate list → G2 dedupe |
| B | G2 tests + dedupe | step 2 mutator rerun (incremental `--classes`) + step 6 crapper scan | gates → G3 reduce CC |
| C | G3 reduce CC **and every commit it triggers** | step 6 crapper rerun + step 2 mutator rerun (incremental `--classes`) | gate summary → step 8 final review |

Between checkpoints nothing triggers a gate. A test top-up for one new survivor, a Minor fix, a dedupe extraction, a CC reduction: all accumulate and get checked at the next checkpoint. Gate C is the last checkpoint — it covers the G3 commit and any test fix G3's own gate produced. If C finds a new survivor and a test top-up lands, re-run C **once** with the incremental scope; that is the only extra PIT run the chain allows. (One real session paid 6 full PIT runs, 29 min, of which 4 were single-fix reruns; this rule caps it at 3–4.)

- **PIT `--classes` holds pure-logic classes only.** Classes whose covering tests boot the Spring context (`@SpringBootTest`, `@WebMvcTest`; typically `*Application`, controllers, agent orchestration) are mutation-tested **at most once, at gate C** — append them to `--classes` for that run only — or skipped with a ledger `Ruling:` carrying cost-if-wrong. Measured on one branch: 60 Spring-covered mutants cost ~150 s per run and found nothing across six runs; the 270 pure-logic mutants took 170 s.
- **Reruns use the incremental scope.** From the previous `mutations.xml`, take every `mutatedClass` whose status is not `KILLED`, union it with the FQCNs of classes touched by `git diff --name-only <last-gate-sha>..HEAD`, and pass only those to `--classes`:

```bash
python3 -c "import sys, xml.etree.ElementTree as ET; print(','.join(sorted({m.findtext('mutatedClass') for m in ET.parse(sys.argv[1]).getroot() if m.get('status') != 'KILLED'})))" target/pit-reports/mutations.xml
```

- **Ruled equivalents live in one file.** `.lean-team/<plan>/ruled-mutants.txt`, one line per ruled mutant in the shape PIT prints (`class#method:line [Mutator]`). From the second gate on, a survivor already on that list is not re-adjudicated and gets no ledger line; only survivors **not** on the list need a `Ruling:` or a test.
- `crap_report.py --threshold N` runs tests + JaCoCo itself; when a fresh JaCoCo XML already exists (this checkpoint's `mvn test` under JaCoCo, or a previous run on the same code state), use `--no-run --jacoco-xml <path>`. A checkpoint whose diff touched tests only and no main class clears crapper without a scan: CRAP cannot rise when no main method changed. A tool that exits 4 (env unavailable) is recorded `Gate-unavailable:` and never counts as a pass.

## Batches (implementer dispatches)

| Batch | Steps | Tasks in one dispatch | Commits |
|---|---|---|---|
| G1 | 1 | deslop cleanup | slop cleanup |
| G2 | 3 then 5 | top up tests → dedupe (two tasks, one dispatch, in that order) | test-only, then pure refactor — separate commits |
| G3 | 7 | reduce CC | pure structural refactor |
| G4 | 8 + 9 | final review (one dispatch), then wrap up | — |

G2 carries both tasks because only the controller's re-run of step 2 sits between them: it runs once after both commits (new shared class added to `--classes`), one gate pass instead of two.

## Parallelism in this chain

- **Inside one module the order is fixed** — steps of one module never overlap. Gates that write the same build dir (PIT, crapper running tests, smoke) stay chained in one Bash call.
- **Across modules** — modules touched by the branch are independent lanes (Step 2L in `SKILL.md`): one worktree per module, lanes dispatched concurrently, each module's gate batches chained per module and run concurrently across modules. A read-only scan (`scan_dups.py`) may overlap another module's tests.
- deslop → mutator → dryer stays ordered per module; there is no parallel shortcut inside it.

## Tasks (order is fixed)

| # | Batch | Task | Owner | Inline dispatch carries | Commit class | Gate (exit code) |
|---|---|---|---|---|---|---|
| 1 | G1 | deslop cleanup | implementer | deslop targets; **bugs deslop finds are listed only, never fixed in this task** (e.g. `catch` swallowing → throwing is a behavior change); **never delete code a review or ruling required** (e.g. an explicit `return;` after `System.exit`) | slop cleanup, tests untouched | gate batch A: module tests green |
| 2 | Gate A | mutator baseline | controller | `pit_mutate.py --root <module> --classes '<FQCN,FQCN$*>' --tests '<FQCNTest*>'` (`--junit4` if JUnit 4); baseline tests must be green first; pure-logic classes only, Spring-covered classes wait for gate C | — | `0` all killed · `3` survivor list (minus `ruled-mutants.txt`) · `2` abort → `manual_mutate.py` |
| 3 | G2 | top up tests | implementer | one plain-language causal sentence per survivor + concrete business assertions | **test only** | gate batch B re-runs 2 → `0` |
| 4 | Gate A | dryer scan | controller | `scan_dups.py --root . --pass 1 <package>` (`--pass 2` only if needed) | — | candidate list |
| 5 | G2 | dedupe | implementer | the three gates (same knowledge? rule of three? hard-skip list?) + only real duplicates related to this diff; record any new shared class | **pure structural refactor**, tests untouched | gate batch B re-runs 2 with the new class added to `--classes` |
| 6 | Gate B | crapper scan | controller | `crap_report.py --root . --no-run --jacoco-xml <path>`; split new/rewritten methods from old methods touched only a few lines | — | report; threshold from the inline dispatch |
| 7 | G3 | reduce CC | implementer | cause-based treatment (CC ≤ 9 & low cover → add tests, do not split; CC ≥ 11 → guard clauses, extract, lookup, …) + anti-cheat red lines; old methods reported only | **pure structural refactor** | gate batch C, one run covering G3 and every commit it triggers |
| 8 | G4 | final review | batch-reviewer (Step 3) | whole-branch diff + every gate's exit code | — | Critical/Important → one fix wave + one confirmation rerun of gate C (incremental); **Minor → parked `Ruling:` by default, no fix, no gate** |
| 9 | G4 | wrap up | controller | ledger rulings (equivalence calls, gate degradations) | — | → lean-finish |

## Hard constraints

- **Order is fixed**: deslop runs before dryer and before mutator. Premature extraction legalizes AI abstraction; a fake guard gets a SURVIVED verdict.
- **Three commit classes never mix**: test-only / pure refactor / behavior change. One task, one class.
- **deslop never deletes reviewed or ruled code**: an explicit `return;` after `System.exit` that a review or ruling required is not slop; list it and leave it. Bugs found during cleanup are listed only.
- **Exit codes only** — never PIT's own exit status: `0` pass · `1` args · `2` abort (no fake data) · `3` gate failed · `4` env unavailable → documented fallback (e.g. Grep/Read for dryer) and a `Gate-unavailable:` ledger line — **not a pass**.
- **Equivalence is never self-declared**: the implementer being pushed to go green may not call a mutant equivalent. It is a controller `Ruling:` (with cost-if-wrong) or the user's call.
- **Thresholds live in the inline dispatch** (global constraints), not here: `--max-dup-pct`, `--threshold`, `--threads`, `--min-tokens`.
- **No pom edits**: the tools inject their own coordinates; a diff touching `pom.xml` is a finding.
- **A Minor never buys a gate rerun** — Minor findings park (`parked — Ruling:`, with cost-if-wrong); only Critical/Important open a fix wave, and a fix landing after checkpoint C reruns C once with the incremental scope. (One Minor in a real session turned into two full PIT runs, a consolidation commit and a re-review: 16.8 min.)
- **A checkpoint never narrows to one class mid-flight** — incremental scope runs only at a checkpoint; between checkpoints the controller only runs `mvn test` (the implementer's own verification is enough to prove green).
- Controller may apply only the mechanical-edit exception here (formatter/import/typo); deslop, dedupe and CC reduction always dispatch.
