---
name: lean-team
description: "Orchestration skill (user-invoked — start only on explicit user request). Execute an implementation plan with an agent team — the main session acts as controller (coordinate + adjudicate, never codes), dispatching implementer / reviewer subagents by S/M/L tier. Triggers: agent team, team execution, SDD, subagent development, run this plan with a team."
invocation: user
disable-model-invocation: true
---

# Lean Team — Execute Plans with a Team

## Invocation tier

Orchestration skill (user-invoked): start only when the user brings a plan and explicitly asks for team execution. The controller (main session) **never writes or fixes code** — fixes are always dispatched to an implementer; controller fixes bypass review. **One exception — mechanical edits**: the controller may apply a change only if it does not change behavior and a deterministic tool could reproduce it (formatter, import ordering, unused imports, typos in comments or docs). Every behavior change — and every reviewer finding, however small — is dispatched. When unsure, dispatch. A mechanical edit must land before the reviewer sees the current diff, and takes a ledger line: `Mechanical: <file> <why> <tool>`.

## Iron rules

1. **Inline handoff; git is the record, one ledger line is the recovery map** — requirements go verbatim into the dispatch prompt, the worker's final reply is the report, and the reviewer reads `git diff -U3 BASE HEAD`. The only durable handoff file is `.lean-team/<plan-name>/progress.md` (M/L only); S tier writes nothing. Paste exact values verbatim, never paraphrase
2. **Rulings, not stalls** — only four things stop for a human: irreversible operations, security-sensitive actions, side effects outside the worktree (merge/push), and a plan so broken every path forward is a guess. Everything else the controller rules on and ledgers
3. **No model parameter — workers inherit the parent's model** — dispatch carries the inline requirements and the path to the shared contract (`worker.md`), never a model setting. Every kickoff opens with `开工前先读 <lean-team skill dir>/worker.md，再开始任务。`; universal rules live there once, per-task text stays inline

## Step 0: Execution tier (announce first; user can override)

- **S (1-2 mechanical tasks) → no team**: controller executes inline (lean-tdd + lean-review self-check), zero dispatches, zero files — no `.lean-team/` directory, no brief/report/ledger; requirements and evidence stay in the conversation
- **M (3-8 tasks) → batch mode**: group by shape (tasks sharing files or shape; 2-4 tasks per batch), **one implementer + one batch reviewer per batch**, breaker 3 rounds, one-line ledger per task
- **L (8+ tasks or high-risk) → batched loop**: same batch loop, batches run in sequence, breaker 5 rounds, one-line ledger per task

When in doubt, take the lighter tier; upgrade mid-flight if scope explodes.

## Composite chains

- **Java governance chain** — on a Java/Maven branch that already holds changes, run deslop → mutator → dryer → crapper → review as one task chain: `references/java-governance-chain.md`. Gates are run by the controller in gate batches (one Bash call per code state); code changes go in implementer batches G1–G3; its step 8 final review is the Step 3 review.

## Step 1: Setup (M/L)

1. Isolate with lean-worktree (main/master requires user consent)
2. Workspace `.lean-team/<plan-name>/` (verify git-ignored): ledger `progress.md`, first line `# lean-team ledger — plan: <path>`. This is the **only handoff file** written for M/L — no `task-N-brief.md`, `report.md`, or diff package files
3. **The ledger is the recovery map**: tasks with a `Task N: complete` line are never re-dispatched (after compaction, trust the ledger + git log, not memory). One line per task, plus `Mechanical:` / `Gate-unavailable:` / `Ruling:` entries
4. Read the plan once, one todo per task; L-tier runs a preflight conflict scan (task-vs-task and plan-vs-constraints), ruling each finding into the ledger

## Step 2: Batch loop (M/L)

A **batch** is one or more tasks sharing a file domain or shape, sent to one implementer. One batch = one implementer dispatch → controller gates → one batch review. Never one review per task plus a whole-branch review of the same code.

1. Record `BASE=$(git rev-parse HEAD)` for the batch; keep each task's text to paste **verbatim** into the dispatch prompt (the dispatch prompt is the single source of requirements; no brief file)
2. Dispatch ONE implementer for the batch (template `references/implementer-prompt.md`): every task's requirements verbatim (numbered, one commit class per task) + upstream interfaces + global constraints + the `worker.md` path. Kickoff first line: `开工前先读 <lean-team skill dir>/worker.md，再开始任务。` **Never paste history**
3. Gate on the implementer's final reply: first line fixed format (`STATUS | commits | tests | findings`) decides the branch (DONE → gates; others per contract), and the concise body carries test evidence to pass to the reviewer. **The reply is the report — no report file**
4. **Deterministic gates are the per-batch gatekeeper**: controller runs build/test/typecheck/lint (Java branch: PIT / CRAP / dryer / smoke as applicable) chained into **one Bash call** and reads only the exit-code line. Red → back to the fix loop before any review is dispatched. Missing tool → `Gate-unavailable:` ledger line, never a pass
5. Dispatch ONE batch reviewer (template `references/task-reviewer-prompt.md`): the batch's verbatim requirements + `BASE` + global constraints + implementer reply + gate exit codes; reviewer runs `git diff -U3 BASE HEAD` itself (**exclude lockfiles and generated code**); **spec ✅ (every task) and quality ✅ both required**
6. Fix loop (≤5 rounds, M: ≤3): R1-3 resume the original implementer via SendMessage; R4-5 a fresh implementer; each round = one fix + controller re-run of the gates + one scoped re-review (`references/re-review-prompt.md`), re-reviewer runs `git diff -U3 <prev> HEAD` and reads the fixer's reply
7. Still open after the breaker → adjudicate per finding: contestable or no downstream dependency → `parked — Ruling:`; **load-bearing** (downstream builds on it, or reveals a plan defect) → rule on the smallest unblocking change. Silent discards forbidden
8. After acceptance, ledger one line per task `Task N: complete` — **no files to delete; git history is the record**

## Step 3: Final review (conditional — never redundant)

A batch review already covers its whole range; the same diff is never reviewed twice (Task 3's review and the whole-branch review landed 9 seconds apart in one run). Run one whole-branch review (`git diff -U3 $(git merge-base <base> HEAD) HEAD`) only when code landed after the last batch review and no governance final review covers it — a Java governance chain's step 8 final review is this step. Findings → **exactly one fix wave** (full list to one fixer) + one scoped re-review; residuals adjudicated per the breaker rules, load-bearing ones surfaced to the user.

## Step 4: Wrap up

Exhaustively list every ledger `Ruling:` entry (each with its cost-if-wrong) for the user — the only channel through which decisions made on their behalf reach them. Then lean-finish.

## Red Flags

| Thought | Reality |
|---------|---------|
| "Faster to fix it myself — dispatching is overhead" | Controller fixes skip review. Dispatch an implementer |
| "It's a mechanical edit — I'll just apply it" | Only behavior-preserving, tool-reproducible edits qualify; they land before the reviewer sees the diff and take a ledger line |
| "The requirements are long — let the subagent read the whole plan" | Exact values are pasted verbatim into the dispatch. Whole-plan reads are how a 42k-char dispatch happens |
| "One more round will converge" | Past the breaker, rounds don't converge — the failure is structural. Adjudicate |
| "This finding is obviously a false positive — drop it" | Adjudicate only at the breaker, and every ruling is a ledger entry |
| "Ledger bookkeeping is overhead" | One line per task is the only anti-compaction anchor; controllers without one have re-dispatched entire completed task sequences |
| "Inline handoff loses our evidence" | Worker's final reply is the report, `git log`/`git diff` is the record; only the one-line ledger needs to survive compaction |
| "The implementer spawned its own reviewer — free assurance" | A duplicate seat. The batch review is the only gate |
| "Review every task, then review the whole branch too" | One batch review covers its whole commit range; the same diff reviewed twice is pure waste. Gates gate first, review once per batch |
| "Run the review and the gates together" | Gates are the per-batch gatekeeper: red gates go back to the fixer without spending a review round |
| "One Bash call per command" | Chain a verification pass with `&&` into one call; `-q`, write long logs to a file, return `tail` + exit code |
| "Paste the shared rules into every kickoff" | Universal rules live once in `worker.md`; the kickoff starts by pointing at it |
