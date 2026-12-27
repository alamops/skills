# Plan template — used by Phase 3

Phase 3 of `implement` saves the plan to `docs/plans/<feature-slug>.md` with this template. It matches the one `write-plan` writes, so either skill can execute the plan.

```markdown
# Plan — <Feature Name>
| Field | Value |
| --- | --- |
| Date | <YYYY-MM-DD> |
| Source | <task / repo path of the spec or PRD / conversation> |
| Config | AGENTS_CONFIG.yml (<preset or custom>) |
| Flags | <active modifier flags, e.g. --auto --no-e2e, or "none"> |
| Gates | <"grilled via decision form (N rounds, complete) + approved by owner", "owner delegated N questions in their own words: N unratified decisions (§8)", or "self-resolved under --auto"> |
| Status | <planned / wave N of M landed / review / tests green — kept current as the run moves> |
| Branch | TBD — set in Phase 4 |
| Base SHA | TBD — set in Phase 4 |

## 1. Objective & success criteria  (each criterion names the production path that
   produces it — entry point → … → the new code — and the test that drives that path)
## 2. Context & constraints  (grounded findings from Phase 1, with file:line anchors;
   the spec by repo-relative path; the repo standards that apply — lessons, checklists,
   ADRs, sibling layout — each with its path; spike verdicts with what was measured
   and under which versions; live facts checked, with the command; each fact about how
   an outside program, API or screen behaves in its own row, numbered F1, F2…, or the
   line "Facts: none: <outside calls checked>")
## 3. Approach & key decisions  (alternatives considered; why this one — mark which
   decisions rest on spike evidence vs. on reasoning)
## 4. Work breakdown — implementation tasks
   For each task: an ID, a one-line goal, the **exact files it owns** (disjoint from
   its wave-siblings), dependencies (which task/wave must land first), acceptance as
   checkable scenarios (given/when/then — failure states and sequences included, each
   with how it's proven; a multi-input decision written out as rows; what yes, no and
   unknown each do for any check that rests on a lookup), **risk** tags (trust / data /
   external / concurrency / state / platform / cache / format / a11y / migration / infra / tests / none — they
   pick each agent's build rules and which waves get reviewed), and **wired by** — the
   production entry point that reaches this code, or the task ID that wires it in. A
   task whose code nothing in production reaches isn't a task, it's remainder. One table:
   | ID | Goal | Owned files | Depends on | Acceptance (scenarios) | Risk | Wired by |
   (the `brief` and `barrier` checks read it by these column names).
   End with the decision ledger: one row per numbered decision, invariant, assumption and
   criterion, quoting the rule with its numbers and conditions —
   | Decision | Task | Built at — starts as "not built" | Test |
## 5. Work breakdown — test tasks  (unit / integration / e2e; which impl task each covers)
   State explicitly whether e2e applies — and to which user flows — or why it doesn't
   (including "skipped via --no-e2e" when that flag is active).
   If it applies, record the run recipe from Phase 1: e2e command, how the app and its
   services start, seed data, environment prerequisites, and where each credential
   comes from (env var or secret names, never values) — with
   CI's worker count and every optional project.
   Include an assembled-flow test per §1 success criterion, a pass through every variant
   of any new union / kind / message type, and the negative paths at each trust boundary.
   Also a full-flow test for each screen that uses a shared hook or gate, a positive
   control before every absence check, e2e helpers that own the writes the app makes
   for them, and a simulated platform failure for each path no local run reaches.
   A test per cell of each lifecycle matrix and axis table (or the test that covers
   it); a test per run-time text channel for a rule about what text may say
   (forwarded errors, status lines, child output); HOME and config dirs pinned to a
   temp dir in any test that reaches the user's environment.
   For each fake of an outside program, the §2 facts it must obey and a test of the
   fake itself; for each case, a value the bug would get wrong; live cases as scripts
   an agent can run, not "needs a person".
   Case ledger: one row per planned e2e, integration and live case (table-driven unit
   cases share one), starting as "not done", filled in with the test name or live
   result as it lands.
   A task tagged state, concurrency, external, cache or format owns the unit tests for its own
   acceptance rows, in its own wave; the test tasks here add the other layers.
## 6. Execution waves  (which tasks run in parallel; owner checkpoints between waves,
   such as screenshots or a device check, and that under --auto each is recorded as
   skipped, never passed)
   | Wave | Tasks | Barrier command — only exact commands, each in backticks | Checkpoint |
   "All tests green" isn't a barrier: name the commands from the run recipe and CI.
   Phase 4 appends a barrier log, written by `quality_gates.py barrier`, and each fix
   round adds the review it answers to a review log: | Review | Head |.
   Delivery slices: when the change will be too big to review as one diff (roughly
   >1,500 changed lines, or several subsystems), the stack of PRs it ships as — each
   one wired, green, and deleting what it doesn't wire.
## 7. Invariants, runtime shape & risks  (every table has a Task column, empty for rows every
   task must respect, and its rows end in | Built at | Test |, both starting as "not built";
   `ledger` lists the empty ones)
   Invariants: the rules every path must obey (who may trigger each privileged action,
   one writer per state, idempotency keys, what an approval binds to) and the single
   place each one is enforced — new paths route through it, they don't re-implement it.
   Axis tables: one per new input that changes a default — every stored copy of the
   value it governs (record, profiles, templates, a form's remembered choice,
   duplicates, imports, moves between kinds), as rows with what each must hold.
   Lifecycle matrices: one per new child entity or many-exit action — the existing
   mechanisms that can hold, pause, retry, stop, archive, restore or restart one ×
   the child's states → the record each cell must leave.
   Their columns include the states code can only infer (unknown, unreadable, waiting,
   owned by an older build); their rows include the same action twice and system events.
   Interaction matrices: one per new client kind (card, widget, row) — slot sharers, tap
   guards, reload paths, view analytics, other copies on screen, its label → what shows;
   with an exit table per server action, built from the contract's types.
   Sequence tables: one per ordering or matching rule — events either side of each
   boundary, replay after a restart, the oldest client.
   Drive tables: one per outside UI, device or protocol the code drives — every state
   it can be in when the first input arrives (normal; each mode or focus §2 mentions,
   already on because a person or a crashed run left it; the previous step's screen;
   can't tell) × every input → what happens,
   and the screens where each reader must report "not here".
   Owner tables: one per shared input the change handles (a key or shortcut, a
   document- or window-level listener, focus, paste) — every existing handler from a grep,
   with the command and count in §2 × the new handler inside, above or beside it → who
   gets the input; the one rule that fills the cells; the scope of each new marker.
   Destination tables: one per result that lands after an await where the user can
   change things — every path that submits, clears, closes, hides, disables or reuses
   the destination, and the user typing on → where the result goes; none loses work.
   In-flight tables: one per async action behind a question or a busy state — the question
   (showing, busy, dismissed by a page change, asked again, asked again and unanswered) ×
   the answer (each success, each refusal, none) in full, then where the person is and what
   a refetch or another device did to the list, once per question state → focus, message,
   page and row. Rows only where the outcome differs; past about 20, simplify the design.
   Cache maps: one per kind of record the client keeps in lists, pages, counts or detail
   views — each write × each cache that holds it (from a grep) × a read in flight, paused
   or loading the next page → cancel, ignore or refetch; paging and sort position after.
   Editable fields: the one place each field's unsaved text lives, and what each way out
   does with it (blur, Escape, Return, a click elsewhere, page hidden, container closed, a
   newer copy, sign-out). Small fields too.
   Never/always rules: every site from a grep × every cause that reaches it (the user, the
   app's own follow-through, a refetch, another device, a timer, sign-out, a route change).
   Reference rows: when the repo names a reference app for what the spec leaves open, one
   per user-visible action — its file:line, pending, failure, second press, what we do.
   Run tables: one per sync, sweep, queue, shared budget or expiry clock — order and where
   the next run picks up, cap, cost at 10× volume against the budget, who waits and until
   when, access lost then partly returned, items removed at the source, a person changing
   something mid-run. A blank cell is a decision an agent will make alone.
   Leftovers: one row per action that deletes, removes, disconnects or downgrades, and per
   undo — rows and people left behind, what they can see now, what comes back.
   Runtime shape: instance count, rolling deploys, crash between steps, dependency
   outage, kill switch and which setting wins.
   Blast radius: callers, sibling paths, migrations, rollback, feature flags.
   Cross-repo dependencies and the merge/apply order.
## 8. Open questions / assumptions  (questions the owner left open, assumptions you
   are proceeding on; unratified one-way decisions first; under --auto, the
   self-answered grill as a Q&A table — question / answer / source / confidence —
   plus any one-way decision scoped out for a human. Not a bin for remainder — that
   lives in §9)
## 9. Completeness ledger  (every run: every candidate follow-up, each marked
   *in this run* with the task ID that owns it, *out of scope* with why it's a
   different ticket, or *owner-deferred* with who decided it and where — the third
   is unavailable under --no-follow-ups, and under --auto since nobody is there
   to defer. A bare "deferred" is not a row)
## 10. Self-check  (filled in after the plan is written, before it's presented: one row per
   fact (by its F id, each walked to a count or state), assumption, criterion, invariant and acceptance item — what it was walked through, what
   that found, what changed)
```
