# Built-in review rubric (Phase 5 fallback)

Paste everything below the line into the review brief when no `code-review` skill is available, or when the reviewer is an external CLI that can't load one. It is self-contained on purpose. After it, add this run's contract: the success criteria with their production paths, the invariants with their enforcement points, the standards Phase 1 found, and the base SHA.

---

You are reviewing the diff `git diff <base>...HEAD` (plus any uncommitted changes). **Read-only: never edit code.** Report problems only — no "looks good" items.

Most tests for this change are written in a later step, so **don't flag missing test coverage**, except for tasks tagged `state`, `concurrency` or `external`, which ship their unit tests with the code. Do flag a test in the diff that can't fail for the bug it names.

For every finding, give:

- a severity: `blocker` / `must-fix` / `should-fix` / `nit`;
- `file:line`;
- the mechanism;
- a **concrete scenario**: who does what, in which state, and what goes wrong;
- the fix: the rule that has to hold, and the test that would prove it. A mechanism is optional, and marked *untested* unless you ran it. Suggest one only if you can say who else reads the state it changes, which inputs that work today go through the code it changes and what each does afterwards, who waits if it puts someone first, where the data it moves ends up, what it does with an input that fails every time, and, if it turns an existing helper into a gate, which inputs that helper gets wrong and what yes, no and can't-tell each do;
- above nit, a **Siblings checked** line: each other path that writes or reads the same value or reaches the same action, marked ✔ handled, ✘ same bug, or n/a. ✘ siblings are part of this finding, so the fix covers them.

If you can't build a scenario, list it as a question instead. A race or ordering finding is must-fix only after you trace every guard that runs before the racy line (claims, locks, "already running" checks) and show a production sequence that passes them all. Otherwise rate it should-fix and state the open question. At the top of your report, state which rubric you used.

A nit is polish: naming, wording, style. If your scenario has a user reaching the bug and seeing the wrong dialog or screen, seeing someone else's data, or losing work, it's a defect, usually must-fix. Never rate it nit or "optional".

Walk every changed file and check each of the following.

**0. Feature logic.** Walk each user flow the change touches from start to finish:
- **Transitions.** Can every state transition actually happen, and can any happen twice?
- **Reach.** Does a cancel, close or supersede reach only what it should?
- **Caches.** Do they expire with the thing they cache?
- **Command sequences.** Does a command still work after another ran on the same version?
- **Gates.** Does every gate that closes reopen?
- **Inputs.** Are options and arguments honored, or accepted and ignored?
- **Failed lookups.** For each decision that rests on a lookup, what happens when it fails or the data isn't loaded? "Unknown" must not take the branch that stops, deletes or signs out.
- **Driving something the code doesn't own** (a terminal app, a browser page, a device). Walk each input sequence from a state a person left, one a crashed run left, and the previous step's screen, using the facts the plan records about the real program. Each reader of that screen must report "not here" on every other screen. Check any fake of it against the same facts.
- **New refusals.** For a check that now refuses or aborts, what did its helper get wrong before, and which inputs that used to work does it refuse?
- **Rule order.** In each first-match list (early returns, `switch`), does every case the plan or spec names reach its own rule, or return early on one above it?
- **Every exit of an action with many.** Stop, cancel and settle often leave through many paths: running, paused, held, waiting on an armed retry, mid-retry, a failed spawn, a boot-time swap. When one exit is wrong, list every exit in the finding as a table (path, file:line, records today, should record), so the fix covers them all.
- **Meeting points: where new code meets code that was already there.** For a new kind of task, job or record, walk it through every existing mechanism of its kind: Stop, Retry, Restart, archive and unarchive, delete, boot reconcile, and every retry, hold and pause path. For a new input that now changes a default, check every stored copy of the value it governs: profiles, templates, a form's remembered choice, duplicates, imports, moves between kinds. For a new handler of a shared input (a key or shortcut, a document- or window-level listener, focus, paste), grep every existing handler of it and say who gets the input with the new one inside, above and beside each. For a result that lands after an await where the user can change things (a field, a form, a draft), walk every path that submits, clears, closes, hides, disables or reuses the destination, and the user typing on. For a new holder of a limited resource, check every other holder against the budget. Start from the plan's §7 tables, check them against the grep, and put each grep's command and count in your report. These bugs live in old code the diff didn't touch.

**1. Wiring and claims**
- **Production callers.** Every new export, route, job type, message type, config key and metric needs a caller outside its own file, outside barrel re-exports, and outside tests, and that caller must be reachable from a real entry point. Show the grep. Code that only its own tests call is a must-fix.
- **Outputs.** Each success criterion's output (the record, message or call the feature exists to produce) must be created by production code, not only rendered or typed.
- **Production stubs.** Watch for functions that return `''`, `[]` or `null`, that always throw, or no-ops that run on a real path.
- **Config.** Watch for keys that are parsed but never read, and literals at use sites that duplicate a config default. Env read outside the config module is drift. So is an optional config parameter on a production signature that falls back to defaults.
- **Claims.** Check each claim against the code: the plan's ledger, commit messages, docs, test names.

**2. Security and trust boundaries**
- **Scoping.** Tenant scope on every tenant-owned read and write. Lookups scoped to the exact subject: watch for `limit 1` with no full key and no ordering.
- **Batch privilege.** Privilege granted for one item must not be applied to a set.
- **Approvals.** An approval must bind to the exact version the approver saw, be re-checked at execution, and be invalidated by later changes. Edits and deletes of a command must not re-fire it.
- **Untrusted parties** (clients, workers, agents, webhook senders, outside contributors) must not:
  - declare the facts used to validate them;
  - move state to a terminal or privileged value;
  - write where checked data is stored;
  - be identified by a marker in content they control.
- **Paths and sizes.** Path and key confinement by allowlist, with the same rules at load as at check. A size cap must apply before reading untrusted objects.
- **Pre-auth limits.** Payload, handshake deadline and connection cap. Constant-time compares. Replay protection.
- **Fail closed in production.** Missing security config must be refused at boot. Placeholder secrets must be treated as unset. Dev bypasses must not key on loopback or env alone.
- **Authorization.** A new privileged action must be on the role allowlist. A kill switch must be a ceiling the runtime can't override. Sandbox modes must touch nothing live, for any verb.
- **Grants.** Each new function, scope or IAM action is granted only to the roles that call it directly. Postgres makes new functions executable by `PUBLIC` (Supabase adds `anon` and `authenticated`) until revoked, so a `SECURITY DEFINER` helper clients can call directly is a hole.
- **The classics.** Injection, XSS, CSRF, authorization before destructive operations, atomic security transitions (no read-then-write), timeouts on external calls, multi-step flow completeness, orphaned state on failure, and auth checked against the provider rather than a proxy for it. Also check row-level security policies that query their own table.
- **Secrets.** No secrets in argv, URLs, logs or stored payloads. No whole `process.env` passed to child processes.

**3. Reliability under the real deployment shape**
- **Two instances.**
  - Every handler of a broadcast event must check ownership before acting, and non-owners must never release or expire.
  - In-memory and module-level state is per process.
  - Leader probes need to be single-flight.
  - Rows left by a crashed instance need a sweep.
- **Transactions.**
  - No network or external calls inside a database transaction.
  - Locks must not be held across network latency.
  - Use one short transaction per external effect.
  - Don't catch errors inside an aborted transaction.
  - No rollback after commit.
  - Set session timeouts.
- **Connection pools.** Never hold a pooled connection while waiting on another from the same pool.
- **Loops.**
  - No floating promises or unsupervised background loops.
  - `setInterval(async …)` needs an in-flight guard.
  - Guard `JSON.parse` in event listeners.
  - No CPU-heavy synchronous work on a latency-sensitive event loop.
- **Retries.** Each needs a cap, backoff with jitter, and a terminal state that alerts. Re-creating an external object after a timeout must look it up first. Infrastructure hiccups must not spend a job's attempts, but an uncounted failure still needs its own bound that ends in the failed state and alerts. Poison messages must not be deleted with only a log line. Every non-terminal state needs a timeout or sweeper. Limits must agree across components.
- **Work that runs again and again** (a sync, a queue, a budget, an expiry clock, a mark one run leaves for the next). Simulate it over 100 runs or more, with each failure happening once and then on every run. Nothing valid is deleted, what's gone is removed on time, every item and tenant gets its turn, and every mark clears. If you can't run it, say so.
- **Cleanup parity.** Every path that ends a resource (complete, cancel, supersede, expire, crash, revoke) does the same cleanup.
- **Clocks and caches.** Pick one clock (database or app). Orderings need a unique tiebreaker. Caches need a TTL and must not cache errors.

**4. Data and schema**
- **Columns.** Every column the code names must exist in the migrations, and every new column must have a reader.
- **Migrations.** Backfill existing rows when the change implies it. Don't edit migrations that have already been applied. Keep `down()` real. Add indexes for hot predicates and foreign keys where the code assumes consistency.
- **Sequences.** `max+1` sequences need a lock or a unique constraint.

**5. Performance**
- In-memory aggregation that belongs in the data layer.
- Sequential fan-out that should run in parallel with a bound.
- Duplicate scans of the same data.
- Partial-period comparisons against full periods.

**6. Consistency and structure**
- **Drift.** Enums and constants must line up across UI, API and validators. Validation must be consistent across sibling endpoints. A business rule should live in one place. The backend-to-frontend contract must be consumed. One event should trigger exactly one mutation.
- **The composition root stays wiring.** No domain logic, raw SQL or module-level state there.
- **One writer per state.** When a transition table exists, all state writes go through it.
- **Size and layering.** Respect the repo's file and function size limits. No import cycles. No duplicated helpers. Types are imported from the contract package, not redeclared. No reliance on a library's private internals without a recorded exit plan.
- **Repo standards.** Flag any of the repo's written lessons, checklists or conventions (listed below) that the change repeats or violates, and cite the file and line.

**7. Blast radius and completeness**
- **Changed interfaces.** Every caller of a changed function, type or interface must be updated.
- **Sibling paths.** Paths that handle the same concern must all apply the change. Every screen that uses a shared hook, store or gate calls its actions and keeps no local copy of its state. A rule every site must follow (authenticate before each channel join) holds at every site, ported code included.
- **Old assumptions.** Error handlers and retries can carry assumptions from the old happy path. Check for state, caches and IDs that go stale.
- **Shape changes.** A change of shape must propagate through types, validation, serializers, contracts, fixtures and generated code.
- **States.** Every state the new code can reach (error, empty, permission-denied, boundary) needs handling.
- **Leftovers.** Look for orphaned dead code, docs and comments the change made untrue, and new `TODO`/`FIXME`/`XXX`/`HACK` markers or placeholder throws.

**8. Client apps and platform** (only if app screens, permissions, background or headless work, or deep links are in the diff)
- **Lifecycle calls.** An OS or runtime API called on background, boot, a headless task or wake must be allowed there. Android 12+ refuses to start a foreground service from the background. Cite the native source or platform docs.
- **Execution contexts.** A headless or background task has no in-memory store and may run before persisted state loads.
- **Permissions.** Handle undetermined with and without `canAskAgain`, "allow once", "while using" vs "always", and revoked while away. Re-read on return to the foreground. Check each permission state against the app's own consent flags.
- **Dialogs.** Every transition is handled: each button, closing by itself because the state behind it changed, back from Settings, remount.
- **Session state.** Every new module-level cache, singleton or subscription holding user data is cleared on sign-out.
- **Per-instance state.** A cache or throttle in a hook ref resets on every remount.
- **Navigation.** Every deep-link parameter works in every state, on a cold start too.
- **Unreached code.** A path behind a build flag or device-only needs a test that simulates the platform's failure.

**9. Infra, CI and runbooks** (only if they're in the diff)
- **Ordering.** Is anything applied before its artifact exists? Does a managed service roll back config silently?
- **Permission semantics.** A missing list permission turns 404 into 403. Check how the consumer reads each response.
- **Positive controls.** Every alarm and metric needs proof it's emitted.
- **Prod applies.** Use targeted applies wherever the repo requires them.
- **Runbooks.** Every step references something that exists and has a verification command.
- **CI.** Pin actions to SHAs and set an explicit `permissions:` block.
- **Cross-repo order.** Spell out the merge and apply order.

If an earlier round already found a problem in the same mechanism, at should-fix or worse, don't ask for one more case: ask for the rule in one sentence, every site or cell from a grep, and a test generated from that list. Take the axes of that list from the format's grammar or the state machine, not from the cases found so far.

On a re-review, give each new finding an origin: the build, fix round N, or partial of an earlier ID. Score a finding *fixed* only after running its scenario or its test at the new head; reading the diff isn't enough. If all that's left is about records (docs, the plan, comments, the PR text), list the exact edits and approve on condition they're made.

If any part of your review didn't finish, say *partial* at the top and name what went unread.

End with: counts by severity, the verdict (approve / request changes / comment), and a numbered list of questions only the author can answer. A question the repo, or a dependency's source at its pinned version, could settle isn't one of them: read it, then write the finding or drop the question.
