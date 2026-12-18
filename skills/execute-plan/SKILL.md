---
name: execute-plan
description: (alamops) Executes only the coding work of an approved implementation plan, with parallel sub-agents that never collide. Cuts a branch and records the base SHA, checks no two tasks in a wave own the same file, gives each task's agent a self-contained brief with a no-TODO completeness clause, holds wave barriers, isolates unavoidable shared files in worktrees, routes reported remainder into the next wave, and commits a checkpoint per wave. Use when the user hands over a plan (`docs/plans/{slug}.md`, a `write-plan` output, or a task breakdown with file ownership) and limits the job to writing code — just the code and I'll review and test it myself, only run the coding waves, fan these tasks out with no tests — or asks for this skill by name. A plain "execute this plan" with no such limit belongs to `implement`, which carries the plan through review and tests to green. Phase 4 of `implement`, runnable alone. Not for writing the plan (write-plan) or a single pinpointed edit.
---

# Execute plan — collision-free parallel coding from a plan

Your job is to turn an approved plan's work breakdown into code, fanning tasks out to parallel agents wave by wave, so that the result is the plan — complete, on a branch, in resumable commits — and nobody's work got overwritten along the way.

You're the coordinator. Agents write the code; you own the decisions that keep the fleet safe: whether a wave is valid, what each brief says, when to move to the next wave, what to do with the remainder agents report, and how to recover when a task fails.

## Where this sits

This is Phase 4 of the `implement` delivery loop, packaged to run on its own. It executes a plan from `write-plan` (or `implement`'s Phase 3, or any breakdown with equivalent structure). It stops when the code is written: code review, tests, and the test/fix loop are separate steps (`code-review`, `write-tests`, `test-loop`) — or use `implement` to run all of it.

## 1. Load and check the plan

Find the plan — usually `docs/plans/<slug>.md`. Before anyone writes code, confirm it's executable:

- **Tasks own files.** Every task lists the exact files it creates or edits, and waves say what runs in parallel. If the breakdown lacks file ownership (it's a ticket list or a PRD), derive the partition yourself from the code, show the user the tasks-and-waves table, and get a quick yes before spawning — you just changed the plan, and they should see it.
- **Open questions.** If §8 holds an unresolved question a task depends on, raise it now. A premise that's wrong costs a sentence to fix today and a rewrite after the wave lands.
- **Wiring.** Every task should say what production entry point reaches its code, or which task wires it in. Every success criterion should have a task that produces its output. If the plan has gaps here, say so and add a wiring task before spawning. Show the user, since you changed the plan. Without it, the waves produce modules that are tested, reported done, and never called.
- **The contract is in the repo.** If the plan cites a spec by a path on someone's machine or a chat link, ask for it in the repo before building on it. If `docs/specs/` holds a copy that isn't committed yet, commit it first, unamended, as its own docs commit.
- **Acceptance an agent can check.** Each task's acceptance should be concrete enough to verify: scenarios with given, when and then. They include the failure states and the sequences, such as a command after another command, cancelling one of two items, or a cache past its expiry. Each names how it gets proven (a test, a command). "Works correctly" can't be checked, and neither can "the full matrix": write out its rows. Sharpen vague acceptance from the plan's intent before spawning, and show the user what you changed. If the plan adds a new kind of child entity (a task, job or record under another) or makes a default depend on a new input, check that §7 has its lifecycle matrix or axis table. A lifecycle matrix crosses every existing mechanism that can hold, retry, stop, archive, restore or restart that kind of thing with the child's states, and names the record each cell must leave. Its states include the ones code can only infer (unknown, unreadable, waiting on an end it can't verify, held by an older build), and its actions include the same action twice. A new kind on a client (a card, widget, row or message kind) gets an interaction matrix instead, as `write-plan` describes. These rules were written for backend entities, so a client kind is the one most likely to arrive without its table. An axis table lists every stored copy of the value the new input governs (profiles, templates, a form's remembered choice, imports, moves between kinds) with what each must hold. If they're missing, write them from the repo's lifecycle docs before the wave that builds it, and show the user. Acceptance written for single paths gets built for single paths.
- **Meeting points have their tables.** Check two cases. If the change handles an input other code already handles (a key, a shortcut, a document-level event, focus, paste), §7 needs an owner table built from a grep of the existing handlers. If a result lands after an await where the user can change things meanwhile, §7 needs a destination table. Write any that are missing before the wave that builds the code, and show the user. Every §7 table is rows ending in `Built at` and `Test`. If the plan's tables lack those columns, add them.
- **Barriers a script can run.** §6's waves table names each wave's barrier as exact commands in backticks. If a cell says "all tests green" or "the full e2e suite", write the commands now from the run recipe and the CI config, and show the user. `quality_gates.py barrier` compares what you run with this column, and a barrier nobody can run as written ends up as whatever subset was handy.
- **Risky code ships with its tests.** Each task tagged `state`, `concurrency` or `external` should own the unit tests for its acceptance rows in its own wave. If the plan leaves every test to a late wave, give each such task its test file and show the user. Otherwise three waves get reviewed and built on with nothing running them. When the user asked for code without tests, don't add them: list those tasks at the top of the report as untested risky code.
- **The plan agrees with itself.** Agents implement pinned code, pseudo-code and rule orders exactly, and tests written from the same plan agree with them, so a contradiction there ships with green tests. Trace each §8 assumption, each §2 fact about an outside program or API, and each acceptance or QA item through the pinned interfaces and rule orders. In a first-match list, check that each case reaches the rule meant for it. A contradiction is a plan problem: raise it with the owner before the wave that builds it. Under `--auto`, take the reading the assumption states, and record the change as unratified.
- **The sequences survive every start state.** This applies when the code sends input to something it doesn't own and reads back what shows: a terminal app, a browser page, a device, a stateful protocol. The plan needs a drive table in §7. If it has none, build one in the preflight. Its rows are the states the target can be in when the first input arrives:
  - the normal one;
  - every mode, focus or pending state that §2's facts mention, *already on* at the start, because a person or a crashed run left it that way;
  - the previous step's screen still showing;
  - can't tell.

  For each row, play every pinned sequence from its very first input, with §2's facts applied, and write what each input does. Here §2 says a label printer ignores SET_SIZE while a job is paused, and the plan pins "SET_SIZE, RESUME, PRINT":

  | Start state | Each input, and what it does | Recorded | Asked for |
  | --- | --- | --- | --- |
  | Ready | SET_SIZE 4x6 → set; RESUME → nothing; PRINT → prints | 4x6 | 4x6 |
  | A job is paused | SET_SIZE 4x6 → **ignored**; RESUME → old job prints; PRINT → prints | **2x1** | 4x6 |

  The second row looks handled, because RESUME deals with the paused job. The input that came before it is the one that was lost. So a cell that says "same" or "handled by the RESUME step" hasn't been played. Any row where the last two columns differ is a plan problem to raise before wave 1. Copying a fact into a brief isn't walking it either.
- **A row per planned case.** The plan's §5 should have a case ledger: one row for every planned e2e, integration and live case. Unit cases that one table-driven test covers share a row. When the spec names its test cases, copy each name byte for byte (quotes and apostrophes included) and match them to the repo by script before the report, since a name typed by hand stops matching its row. If the cases sit in a paragraph, split them into rows before wave 1, each marked *not done*. Fill in a row when its test or live run lands, with the test's name or the result. The ledger lives in the plan because later steps read the plan, and may only ever see a summary of your report.
- **A row per pinned decision.** §4 should end with a decision ledger, `| Decision | Task | Built at | Test |`: one row for every numbered decision, invariant, assumption and success criterion, with *Built at* starting as "not built". If it's missing, write it now. Quote the rule with its numbers and conditions ("a cart holds stock for 15 minutes, signed-in customers only"), since those are the parts that get dropped. You fill in a row when you verify the task that builds it.
- **A row per requirement outside the tasks.** Most of a contract sits outside the task list: numbered rules in §3, cells of §7's matrices, owner decisions, and the ticket's acceptance criteria. So do the spec sections the ticket cites, and the product docs those sections cite (object and template docs, copy sheets, date and number formats, accessibility notes). Read them all, and give each requirement a decision-ledger row with its text quoted. Task acceptance alone traced none of these, which is how a build gets reported complete with half its contract missing. A row the code can't meet goes to the owner as a question, never into an edit of the doc.
- **Slices.** If §6 lists delivery slices, build and close one at a time (see *Closing a slice*). If it lists none and the build will clearly pass 5,000 changed lines, group the waves into slices that are each wired and green, and show the user.
- **Risk tags.** Each task should say what it touches: `trust`, `data`, `external`, `concurrency`, `state`, `platform`, `migration`, `infra`, `tests`, or `none`. The tags pick the build-rules sections its brief carries and decide which tasks get a review before the next wave builds on them. Tag untagged tasks yourself from what they own. A task that calls OS or browser APIs, handles permissions, or runs in the background or a headless context is `platform`, even if the plan didn't say so.
- **Owner checkpoints.** If the plan asks the owner to approve something between waves (screenshots, a device check, a demo), it's a barrier like any other, so stop for it. When nobody can answer, as in an unattended run, record each skipped checkpoint in the plan's `Status` and list it at the top of the report. A skipped approval is never reported as passed.
- **Approval.** A plan the user handed you with "execute this" is approved. A plan marked self-approved under `--auto` is approved for an unattended run.
- **Your changes to the plan stay marked as yours.** You may fill an ordinary gap yourself: an unassigned shared helper, wave siblings that depend on each other, a route the plan didn't name. Record each change in the plan with a one-line reason, under a heading saying the owner hasn't approved it. Change the approval line too, for example "approved by owner; 6 later changes unratified". A one-way door is not yours to decide while the owner is away. That covers:
  - a new endpoint reachable without login;
  - a check made looser;
  - a destructive or non-additive data change;
  - a public contract;
  - money;
  - weakening a behavior the plan requires, such as a retry cap.

  Ask the owner. If no one can answer, build the narrowest safe default, mark it unratified, and list it first in the report.

**Write the preflight down before any code.** Add a *Preflight* section to the plan with one line per check above, what you walked and what you found, plus the drive table if one applies. No agent is spawned and no source file is written until it's there. Do it even when the plan has its own self-check. The planner checked the plan while still believing it, and you're the first one to read it cold, which makes this the cheapest review the build will get. A preflight that leaves no record is one that gets skipped: the plan looks finished, so the first task starts a minute later.

If the input is really a feature request with no plan behind it, say so and point to `write-plan` (or `implement`) instead of improvising a breakdown on the fly — the plan is where file ownership gets thought through, and skipping it is what makes parallel agents collide.

**No plan, and nobody to ask.** In an unattended run (a pipeline step, `--auto`) whose input is a ticket or spec, pointing to `write-plan` reaches no one, and coding straight from the ticket skips every check above. Write the plan first instead: `docs/plans/<slug>.md` with `write-plan`'s template, at least the requirement trace and decision ledger (§4), the case ledger with each spec test row (§5), the §7 tables the change needs, and the Preflight section. Mark it self-approved. The handoff can't say "done" without that file, and a run that skipped it says so first in the report.

## 2. Baseline before anything writes

- **Branch.** Never let a fan-out write to the default branch. If you're on `main`/`master` or no target branch was named, create one from the plan slug (`implement/<slug>`) and announce it.
- **Record the base.** Capture `git rev-parse HEAD` as the base SHA and note whether the tree was already dirty (`git status --porcelain`). Fill the plan's `Branch` and `Base SHA` rows — a metadata-only edit, not a scope change. Review and the final diff are measured against exactly this ref, so pre-existing edits aren't mistaken for this build's.
- **Stop only what you started.** For the whole run, you and your agents stop a process by the PID, port or session you recorded, never by name or pattern. `pkill -f "bun test"` also kills the user's run and every other agent's.

## 3. Run each wave

For every wave in the plan, in order:

1. **Validate it.** Cross-check the owned-files lists of the tasks you're about to launch together. If any path appears in two of them, the wave isn't valid — re-partition or split it before spawning. It's a thirty-second check and the cheapest place a collision will ever be caught.
2. **Brief each task** (see below). Save each brief to a file outside the repo (a scratch folder, so the barrier and the commit don't pick it up) and run `python3 scripts/quality_gates.py brief --plan <plan> --task <id> <file>` before you send it. It fails when the brief is missing the build-rules path or a section for one of the task's risk tags, an owned file, any line of §7, or the self-check. A brief that fails isn't sent. That includes wiring, test and docs waves: they're the briefs that get written in a hurry.
3. **Spawn one agent per task in a single message**, so they run concurrently — when the tasks are substantial enough for parallel wall-clock to matter. A wave of a few small, single-file tasks is often faster done by one agent carrying them all, or by you directly; each agent costs a full context, so match the fleet to the work rather than to the task count. On Claude Code, use `general-purpose` agents; leave the model unset so they inherit the session's model unless the user asked for another. If your harness has no sub-agent tool, or the user or a calling pipeline told you not to spawn agents, execute the tasks yourself one at a time in wave order — the partition still keeps each change clean. Every other step below still applies, steps 5 and 6 most of all. Solo, verifying a task means checking your own diff against its acceptance as if someone else wrote it, and fixing what fails before you move on.
4. **Hold the barrier.** Wait for every agent in the wave before starting the next; later waves depend on earlier ones. That includes a task that looks independent and has spare time to start early, such as docs written while the tests are still running. The next wave starts only after this wave's checkpoint (step 7) has passed its barrier and been committed. A wave review that's still running is a barrier that hasn't passed. If an agent says it's waiting on its own background command, message it to finish that in the foreground and report. Some harnesses treat an agent that has ended its turn as done, and if you end your turn when no agent is running, your own run can be cut short.
5. **Verify every task, and send back what isn't right.** A summary describes what the agent meant to do; the diff is what it did. You're the last line before the wave is committed and other work builds on it, so don't skim this step. See *Verifying a task* below.
6. **Review the risky tasks before anything builds on them.** A wave the plan marks for review, or that meets the rule below, isn't committed without one: `--reviewed-by "none: …"` is for the waves this rule doesn't reach. Spawn one read-only reviewer for this wave when it holds a task tagged `trust`, `data`, `concurrency` or `migration`, when it holds `state`, `external` or `platform` code that a later wave calls, or when the wave added more than about 500 lines. Any other wave goes to the review that follows, after your own task verification (step 5): a wave review pays for itself only when a mistake in it could spread to later waves or reach data and permissions. Lines of tests and docs count. A test wave's reviewer breaks the line each important test is named after and checks that the test goes red, and a docs wave's reviewer runs every command the docs give. `ledger` flags a committed wave of more than 500 lines with no reviewer recorded. On Claude Code, use a `general-purpose` agent briefed read-only, with the `code-review` skill if it's installed. Otherwise give it the matching sections of `references/build-rules.md` as the checklist. Scope it to this wave's diff (`git diff` since the last checkpoint, plus untracked files), and give it the tasks' acceptance and the plan's §7 invariants. Also give it §7's axis tables and lifecycle matrices, with the files of the existing mechanisms in their rows, and ask it to walk each cell this wave touches. A wave-scoped diff hides the old retry, hold and pause paths a new entity will meet, so the reviewer has to be pointed at them. If the wave drives or fakes an outside program, give it the §2 facts about that program too, and ask: which of these facts does the fake not obey, and what bug would that hide? A reviewer shown only the interfaces and acceptance has no reason to doubt the fake. Send must-fix findings back to the owning task's agent, then re-verify. A mistake caught here costs one task. Caught after three more waves have copied the pattern, it costs a rewrite. If the user said they'll review the code themselves, skip this step, and say in the report which waves went unreviewed. **The last wave goes straight to the review that follows.** A wave review exists so later waves don't copy a mistake. The build's last wave, or the last wave of a slice that closes with its own review, has nothing built on it yet, and the review that comes next reads it line by line anyway. When such a review is certain to run (Phase 5 of `implement`, a slice review, or a `code-review` step the calling pipeline runs next), skip this wave's review, record `--reviewed-by "deferred: <the review that follows>"`, and name the wave in that review's brief. Under a pipeline that ends after this skill, or when you can't tell, review it here.

   **Findings go through a ledger, not through your summary.** A fix brief written from memory of a review keeps the headline and drops the rest. So before you brief a fix, put every finding in `docs/plans/<slug>-findings.md`, notes included. Paste the reviewer's text in whole, then give each path a row:

   | ID | Severity | Mechanism | Path and scenario | Proof | Read by | State |
   | --- | --- | --- | --- | --- | --- | --- |
   | W3-2a | must-fix | gift card expiry check | website: an expired card still pays | `gift-cards.test.ts` "expired", red before | wave reviewer | fixed |
   | W3-2b | must-fix | gift card expiry check | phone orders: the same, mentioned in passing | | | open |
   | W3-9 | must-fix | order page | filed as a note: changing the number in the address shows another customer's order | | | open |

   - **One row per path.** A finding that names two surfaces, client types or code paths is two rows. So is a remark inside a larger finding.
   - **Name the mechanism narrowly**: the rule or code path that broke (*gift card expiry check*), not the feature (*gift cards*). `ledger` groups findings by it to spot one that keeps coming back, and a broad name groups unrelated ones.
   - **Grade by what happens, not by the heading it came under.** A "note" that lets someone reach what they shouldn't is a must-fix.
   - **The rows are the brief.** Give the fixing agent the file's path and its row IDs. Don't restate a finding, and don't hand over a narrower version of it. A part you decide to leave out is a row you close, with the reason.
   - **Closing a row** takes proof (a test that failed before the fix, or the scenario re-run) and a second reader: the reviewer looks at the fix and says fixed, partial or regressed, and what it introduced. Fixes are new code that nobody has read yet. *Partial* is open. So is a patch that's saved somewhere and not applied. Close the rest as *not a defect: why* or *accepted: who, why*. Only the owner accepts a must-fix.
   - **A fix that adds a state, a wait or a branch adds its row first.** Before the code, write the new state's row in §7's matrix: what each user action (the same action again, Stop, delete, archive, quit each way, send) and each system event (restart, a read error, the process dying) does during it, each with a test. Then check every sibling path (each kind and mode, the boot path and the live one) for the same flaw, and list the sites checked in the row. Fixes that skip this close their own case and open the next one.
   - **A question for the owner carries a safe default.** When no one can answer, build the default, mark it unratified and close the row with it. Never leave a finding waiting on an answer that isn't coming.

   **Without sub-agents, the review still happens.** When you can't spawn a reviewer, because there's no tool or the run forbids it, you review the wave yourself before committing it, as a separate pass after the code is written. Re-read the wave's diff from disk, not from memory. Run the `code-review` skill on it read-only if it's installed. Otherwise, for every risk tag in the wave, walk that build-rules section rule by rule against the diff and write one line of evidence per rule. A solo run is the one most likely to skip this, since nobody else will notice, and it's the run that needs it most, because nobody else read the code. A wave committed without any review goes at the top of the report, with its risk tags.
7. **Checkpoint.** Run a quick sanity pass if it's cheap: build, typecheck, lint on changed files, and `python3 scripts/quality_gates.py hygiene --worktree` and `wiring --worktree`. If the wave was reviewed, run `python3 scripts/quality_gates.py ledger docs/plans/<slug>-findings.md` too. It lists every finding that's still open, or marked fixed with no proof or no second reader, and the wave isn't committed until it passes. Check that each export this wave added either has a production caller already, or is named in a later task's *wired by*. Then run the barrier (below), and commit the wave as `wave N: <summary>`, writing the summary from `git diff --stat` rather than from the plan. The subject has to start with `wave N`, because that's how `ledger` finds the commit. A commit message has to describe what the commit actually contains, and unrelated concerns go in separate commits. Update the plan's `Status` row. Before the next wave starts, run `python3 scripts/quality_gates.py ledger --only barrier docs/plans/<slug>.md`, which checks every wave commit so far against its barrier log. Only the barrier rows have to be closed between waves: §7 rows and planned cases stay open until the code and tests that close them exist. These commits are resume points: if a later wave fails, you pick up from the last green one instead of starting over.

   **A checkpoint commit claims its barrier holds, so the script runs the barrier.** After the last edit of the wave, run each of the wave's barrier commands through it:

   ```sh
   python3 scripts/quality_gates.py barrier --plan docs/plans/<slug>.md --wave N \
     --reviewed-by "<reviewer, and the findings rows>" -- <command from the waves table>
   ```

   Pass a command that has quotes, pipes, `&&` or a redirect as one string, `-- sh -c '<the command exactly as the waves table writes it>'`, so your shell doesn't take it apart first. Run it from the folder the waves table means; the tree check covers the whole repo either way. The script runs the command, appends the command, exit code, last line and a hash of the working tree to the plan's barrier log, and exits 0 only when the last run of every command the waves table names for this wave passed on the current tree, and the command changed no files. A pass followed by a failure is a failure, and an edit after a pass makes that pass stale. A wave id the table doesn't have, or a wave with no command in backticks, stops it with exit 2: fix the plan's waves table, don't work around it. Commit the wave only on exit 0, or with the owner's yes as below. Later, `ledger` on the plan flags a wave commit that holds changes no passing barrier ran on, and a wave over 500 lines with no reviewer. Give `--reviewed-by "none: <why>"` only for a wave step 6 doesn't send to a reviewer, and say why in the reason. When the user said they'll review the code themselves, give `--reviewed-by "owner, after the build"` and list those waves at the top of the report.

   If the barrier fails, fix it inside the wave before committing. Don't commit it as "WIP" and start the next wave, and don't fold two waves into one commit. A red checkpoint makes "resume from the last green wave" meaningless. Machine load or a missing service can make the planned command unusable. Running a smaller command doesn't meet the barrier then, and the script says so. Get the owner's yes before committing, put `BARRIER NOT MET` and what ran instead in the commit body and at the top of the report, and leave the ledger row open. Under `--auto`, record it in §8 as unratified. When the barrier includes the e2e or full suite, run it the way CI does, with CI's worker count and every optional project, because tests that leak into each other only fail in parallel.

### The brief

An agent can't pause to ask what you meant, so its one instruction must carry everything. Vague briefs are the biggest single cause of overlapping work and rework. The clauses below go in every brief, in every wave. `quality_gates.py brief` checks the ones a script can see: the build rules, owned files, §7 and the self-check. Every brief nails:

- **Objective** — the task's goal, in a sentence.
- **Owned files** — exactly the plan's list, with a firm "touch nothing else — other files belong to other agents".
- **Context** — the relevant findings and file:line anchors from the plan, and the sibling code to mirror. For a task that drives or fakes an outside program, paste every §2 fact about that program.
- **Acceptance** — the plan's criteria for this task.
- **Conventions** — match the surrounding code: naming, error handling, logging, idiom.
- **Completeness clause** — finish the task's whole scope, with no `TODO`/`FIXME`/stub/`NotImplementedError` standing in for in-scope work. If you find remainder *outside* your owned files — a caller on the old path, a validator that needs the new enum value — don't reach across the boundary (that collides) and don't leave a marker (that's a silent deferral): report it back.
- **Wiring clause** — say where this task's code gets called from in production: the entry point named in the plan, or the task that wires it. If you own the wiring, do it. If you don't, list what you exported and still needs a caller. No production function returns a placeholder (`''`, `[]`, an always-throwing stub) to make a compile pass.
- **Invariants and runtime shape** — paste the plan's §7 text, not a summary. That covers the rules every path must obey and where each is enforced, how many instances run, and what a crash between steps must leave behind. An agent can't respect an invariant it was never shown.
- **Build rules** — the absolute path of `references/build-rules.md`, with the sections to read: *Always*, plus every section whose heading carries one of the task's risk tags (`brief` lists the ones missing). These are the review's checklists turned into rules for writing, so most of what a reviewer would flag never gets written.
- **The repo's own rules** — grep CLAUDE.md, AGENTS.md, CONTRIBUTING and the architecture docs for rules that name the owned files, the modules they call, or the operations they do (spawning a process, reading a task folder, signalling a pid, cleaning up test data). Paste each match word for word. An agent never sees a repo rule the plan didn't copy into §7, and build-rules.md can't know it. When you verify the task, grep its diff for each pasted rule's known violation.
- **Use what exists** — this clause exists because parallel agents can't see each other's work, so they drift toward building their own mechanisms.
  - Read values from the config module. Don't hard-code a value config already owns. Add new settings there, and read every key you add.
  - Write state through the existing transition table or state machine, never with a raw update.
  - Send guarded actions through the gate the plan names in §7.
  - Import shared types and helpers rather than redeclaring them.
  - Respect the plan's invariants. For example, no network call inside a database transaction, and every retry loop has a cap.
  - If the existing mechanism doesn't fit, report that back rather than quietly working around it.
- **Shared-tooling limits** — run formatters and linters on your owned files only, not the whole repo; don't install or upgrade dependencies unless you own the manifest and lockfile; don't regenerate shared code. File-disjoint tasks still collide through tools that rewrite files nobody assigned. Run long commands, such as test or mutation runs, in the foreground, and report only after they finish.
- **Self-check before reporting** — the closing section of build-rules.md, in six steps:
  1. Re-read the diff of your owned files.
  2. Walk every flow the task touches, end to end, including failure states and command sequences.
  3. Run `quality_gates.py hygiene` and `wiring` with `--worktree --paths <owned files>`, and fix the real hits.
  4. Run the narrowest typecheck, lint and existing tests that cover the files.
  5. Give evidence for each acceptance item.
  6. Name what you couldn't verify.
- **Output** — the same shape for every sibling, so you can merge them:
  - files changed;
  - evidence per acceptance item, as file:line, a test or a command result;
  - the self-check results;
  - deviations from the plan, and why;
  - remainder found outside the owned files;
  - exports still waiting for a caller;
  - what couldn't be verified.

Example: *"**Objective:** add a `TransactionHistory` class. **Owned files:** create `wallet/history.py` — do not edit `account.py`, the tests, or config. **Wiring:** T7 registers it in `wallet/service.py` and calls `append()` from `Account.post()`; don't do that here, but list every public method T7 will need to call. **Context:** mirror the style of `wallet/account.py:1-40`; read limits from `wallet/config.py`, don't hard-code them; no new deps. **Acceptance:** (1) `append()` of a debit then a credit, then `.since(t0)`, returns both in order; (2) `.since(ts)` with ts after the last entry returns `[]`; (3) two `append()`s with the same idempotency key store one entry. **Invariants (plan §7):** entries are append-only; at least two instances run, so uniqueness is enforced by the database, not in memory. **Build rules:** read `/abs/path/references/build-rules.md` — *Always*, *Database and transactions*, *State and lifecycles*. **Completeness:** no stubs or TODOs; report anything outside `history.py` that needs changing. **Self-check:** run the six steps at the end of build-rules.md, with `--paths wallet/history.py`. **Output:** files changed, evidence per acceptance item, self-check results, deviations, remainder, exports awaiting a caller, anything you couldn't verify."*

### Verifying a task

For each task in the wave:

1. **Read its diff, not its summary.** That's `git diff -- <owned files>`, plus any new untracked files. Check every file it touched is one it owns.
2. **Check each acceptance scenario against the code.** Find where each given/when/then is handled, and check the evidence the agent gave. "Done" with no evidence, or evidence that doesn't match the code, counts as not done. For every decision the plan pinned that this task touches (a numbered decision, a plan change, a verdict row, a rule written out in words), put the file:line that implements it and the test that pins it in its decision-ledger row, and compare the code with the rule word for word. "Similar" fails, and so does an empty cell. Pinned decisions drift in small ways that pass every test written from the code: the plan said an accepted message goes to the backlog and the code re-queued it; the plan said a hang kills the child process and only the direct child died, leaving its own children running.
3. **Check the brief's clauses.**
   - Is the new code wired, or named in a later task's *wired by*?
   - Does it read config instead of hard-coding it?
   - Does it go through the existing state machine and the plan's gates?
   - Does it keep the §7 invariants?
   - Does it follow the build-rules sections for its risk tags?
   - For each shared hook, store or gate it added or changed, do all of its consumers call its actions? Grep them. A handler that does part of an action itself, or a local flag that copies the hook's state, is a defect to send back.
   - Is every new module-level variable or cache that holds user data cleared on sign-out?
4. **Run the gates yourself**: `python3 scripts/quality_gates.py hygiene --worktree --paths <owned files>` and `wiring` with the same flags. An agent's own report of a clean self-check is a claim, not evidence.
5. **Prove every guard's test can fail.** A task tagged `state`, `concurrency` or `external` that came back without unit tests for its acceptance rows goes back first, unless the user asked for no tests. "Tests must be able to fail" can sit in every brief and still not hold, and one broken line per test file proves the file, not the guards in it. So list every guard the task's diff adds: a where-clause or filter (tenant, project, owner), an order rule, a size or encoding cut, a strip before a strict schema, a fallback, failed or silent path, a dedupe. Break each one in turn and name the test that goes red. Copy the source file aside first and restore it after, then check `git diff` is what it was before. The test has to go red *on its assertion*. A guard with no red test, or a test that stays green or fails only on an import, goes back to the agent. Tenant and scope filters are never sampled. Check the input too: it has to be one the bug gets wrong (non-ASCII text for a cut, a deleted row for a deleted-row filter, a store that applies the where-clause for a scope test). Put the list (guard, file:line, mutant, red test) in the wave's record; the report carries it. This shows the test notices changed code. It doesn't show that a fake behaves like the real program, so check each fake separately: every §2 fact about that program is a rule in the fake, with a test of the fake itself. While you're in the file, check its fixtures pin HOME and every config directory the code reads (`XDG_CONFIG_HOME`, a tool's own `*_HOME`) to a temp dir. A test that reads the developer's real config passes or fails depending on whose machine it runs on.
6. **Send back what isn't right.** Send a fix request to the same agent, continued with its context if your harness can (on Claude Code, `SendMessage` to the agent). Otherwise re-brief a fresh agent with the same owned files. The request lists each problem:
   - **What's wrong**, with file:line.
   - **What it should do instead**, the acceptance scenario or rule it misses.
   - **What evidence to return.**

   Never fix it silently yourself while the agent reports success, because the next task's agent will repeat the mistake.
7. **Re-verify the fix the same way.** Allow two fix rounds per task. After that, do it yourself if it's small, or stop and surface it as a plan problem if it isn't. A task that fails twice is usually a wrong premise or a vague acceptance, not a careless agent.

The wave is committed only when every task passes and the finding ledger (step 6) is closed. Record the outcome per task: passed first time, passed after N fix rounds, or escalated. The record shows whether the briefs, or the plan, need to get sharper.

### Closing a slice

One review of everything at the end has to skim, and it reads the first slice's mistakes after every later slice has copied them. So when the plan has slices, finish each one before you start the next:

1. **Close its ledger rows.** Run `python3 scripts/quality_gates.py ledger docs/plans/<slug>.md docs/plans/<slug>-findings.md`. Only rows whose task belongs to a later slice may still be open.
2. **Review the slice as a whole.** Wave reviews each saw one wave. Have agents that built none of it run the `code-review` skill, if it's installed, on the diff since the slice began, with as many passes as its line count calls for. Lines a wave review already read, with their rows closed and unchanged since, don't count toward the correctness passes; the contract trace and interaction passes still cover the whole slice. What they find goes in the ledger.
3. **Run the full suite, e2e included, the way CI does**, after the last fix.

For the last slice, steps 2 and 3 are the same work the next steps do when a review and a test run follow this skill (`implement` Phases 5 and 7, or `code-review` and `test-loop` in a pipeline). Skip them then, and say so in `Status`. When nothing follows, run them here.

Record the slice's base, head and results in `Status`. If the user said they'll review or test it themselves, skip that step and say so in the report.

## 4. When files can't be partitioned

If two tasks genuinely must edit one central file (a registry, a routes table), prefer, in order:

1. **Sequence them** into different waves.
2. **Carve out a wiring task** — one small task in a later wave owns the shared file and makes all the one-line registrations.
3. **Isolate them** — run the colliding agents in separate worktrees (on Claude Code, `isolation: "worktree"`), then **you** merge each worktree branch into the working branch one at a time and resolve conflicts yourself. Merging is the step most likely to strand or clobber work, so it's the last resort, not the default.

## 5. Handle the remainder

Agents following the completeness clause will report remainder they weren't allowed to touch — that's the clause working, not a failure. For each item:

- **It's part of finishing the feature** → schedule it as a task in the next wave (or a final sweep wave), with its own owned files.
- **It's genuinely a different ticket** → add it to the plan's completeness ledger (§9) as *out of scope*, with the reason.

What it never becomes is a `TODO` in the code or a "later" line in your report. Before you finish, grep the diff against the base for added `TODO|FIXME|XXX|HACK` and placeholder throws — it catches the obvious half in seconds.

**Sweep a rule found mid-build.** Sometimes a task finds a rule the code must follow everywhere, for example "call `ensureRealtimeAuth` before every channel join" or "every request carries the tenant header". Grep every site, including code ported from elsewhere and earlier waves. Fix the sites in this wave and schedule the rest. Add the rule to the plan's §7, so later briefs carry it. A rule fixed only where it was discovered stays broken at the sites nobody re-read.

**Then run the wiring audit**, the other half:

1. Run `python3 scripts/quality_gates.py wiring --base <base-sha>` and `hygiene --base <base-sha>` (`scripts/` sits next to this file; Python 3.9+, standard library only.). `wiring` lists new exports that nothing in production reaches, and config keys parsed but never read. `hygiene` lists deferral markers, placeholder throws, focused or skipped tests, env reads outside config, hard-coded copies of config defaults, and the other patterns that keep turning up in reviews.
2. Confirm each hit. For what the script can't see (routes, handlers, job and message types, metrics), find a caller outside its own file, barrel re-exports and tests, and follow it up to a real entry point.
3. For each of the plan's success criteria, find the production line that produces the output.
4. List config keys that are parsed and never read, and production functions that return placeholders.
5. For each export, flag, route, config key or file the build removed or renamed, grep `docs/` and every CLAUDE.md or AGENTS.md as well as the source and tests. A doc that still describes the old mechanism misleads the next agent that reads it, and source-only greps never see it.
6. **Sweep for what the change made true, too.** A doc can be wrong because the change shipped what it said was missing. For every new kind, enum value, field, event, route or capability, and for the ticket's id, grep the source comments, `docs/` (QA plans and run templates included), every CLAUDE.md or AGENTS.md, and the spec the plan cites, in other repos too, for the ticket id and its short names ("ticket 8"), deferral phrases ("until", "not yet", "waits on", "once … ships", "only", "drops", "cites nothing"), and prose lists of the old value set ("file, note or task"). Rewrite each hit, or say in one line why it stays. Put the grep and its hits in the report.
7. **Read every paragraph you edited, whole.** When you change a sentence in a doc, re-read its paragraph and the next one at head, and fix every sentence the change or earlier work made false. A first sentence rewritten in the past tense above a paragraph still describing the removed path is a finding in the next review.

**Then walk the §7 tables through the assembled code.** Wave diffs can't show a row whose two halves sit in different waves, or in old code the change never touched. Give each §7 table to a read-only agent that built none of it, or walk it yourself from disk when running solo. Each row gets its *Built at* cell filled from the final code, or a defect if the code does something else, and its *Test* cell filled where a test already covers it. Then run `python3 scripts/quality_gates.py ledger docs/plans/<slug>.md`. It lists every row still empty, every wave whose barrier doesn't match its commit, and every large wave with no review. Empty *Test* cells are expected when the tests come later. Name them in the report for whoever writes the tests; an empty *Built at* is a gap to close now.

Anything this turns up goes into a final sweep wave, or to the owner as a plan change. Code that's tested but unreachable isn't "available for later". It's the most expensive remainder there is, because every report says it's done. Unit tests pass on it, and a reviewer sees a well-tested module.

## 6. When a wave fails

- **Never discard completed work** because something downstream failed. Fix forward from the last green checkpoint.
- **An agent's task failed on its own terms** (compile error, missed acceptance) → re-brief that task with the failure output, same owned files.
- **The plan's premise was wrong** (the API doesn't exist, the "two callers" are twelve) → stop and surface it. That's a plan change the owner should see, not something an agent improvises around mid-wave.
- **No off-plan waves.** Work the plan doesn't contain is a plan change, however obviously needed. That includes a "hardening pass", a "trust pass", a cleanup or a refactor the agents keep asking for. Write it into the plan first, with tasks, owned files, acceptance and risk tags, and get the owner's yes. Under `--auto`, record it in §8. Then run it as a wave like any other. An unplanned 10,000-line commit late in a build is how a reviewable change becomes one nobody can review, and how earlier waves get silently rewritten.

## 7. Report

Write the report from evidence at the final commit: `git log <base>..HEAD`, the wiring audit and the sanity checks. Earlier agents' summaries describe what they meant to do, so don't build the report from them. If you also update a PR body, the plan's ledger or `Status`, or any summary doc, derive each claim from the same evidence.

**The status is *blocked*, not *done*, until the report carries the evidence**: the Preflight section, the `hygiene`, `wiring` and `ledger` output, the guard list with a red test per guard, a review of every wave the rules above call for, and a run of every test script the repo defines (every `test*` script in the package manifest, not only typecheck and the unit runner). "I haven't re-read the sub-agent's work" or "I didn't check my tests can fail" is a gate not met, not a caveat. A red test is called a flake only with proof: it passes alone three times, or its nondeterminism is named. One that also fails at the base SHA is pre-existing, which is a different claim, and it needs that run.

- **What the safety net didn't cover, first.** Waves committed without a review, and why. Every row the ledger command still lists (barriers and §7 tables included), and every mechanism or family it names as recurring. Every `BARRIER NOT MET`. Slices that weren't reviewed as a whole, or that closed without the full suite. Owner checkpoints that were skipped. Barriers where something smaller ran than the plan asked for. Every case-ledger row still *not done*, with its reason. Whether the run was solo. Code no local run reaches (behind a build flag, or device-only), each with the test that simulates its platform failure and what a device check must confirm. A reader acts on these first, so don't leave them in the middle of the report.
- **Branch and base SHA**, and the wave commits.
- **Plan changes you made**, unratified one-way decisions first, each with its reason.
- **What each task changed**, which agent did it, and any deviations from the plan.
- **Verification**: per task, the acceptance evidence and the verification outcome (passed first time / after N fix rounds / escalated, with what was sent back). Per wave, whether it was reviewed, what the review found, and what was fixed before the next wave.
- **Case ledger**: counts of done and not done, read from the plan's rows, not from memory. "Needs a person" is a reason only when the input can't be scripted. If you hand off to another step, its summary names every *not done* row.
- **Wiring**: each success criterion and the production path that now produces it, plus the audit's result for new exports. Anything still unwired is listed as a defect. It is never listed as "available".
- **Session state**: each new module-level variable or cache, and where sign-out clears it.
- **Remainder**: what got swept into later waves, and what went to the ledger as out of scope (and why).
- **Sanity checks** run and their results.
- **Not done by this skill**: review and tests. Suggest the next steps — `code-review` on the diff since the base SHA, `write-tests` for the plan's §5 test tasks, then `test-loop` to run the suite to green — or `implement` next time to run the whole loop.
