# Build rules: write it right the first time

The review side checks for these defects after the fact. This file is the same knowledge pointed the other way: rules for the agent writing the code, so most of these defects never get written.

**How to use it.** The coordinator gives each task the **Always** section, plus the sections for what the task touches. The plan's task table tags each task with what it touches (*Risk* column). Read the sections you're given before you write code, then check your diff against them before you report. With no coordinator (a solo build, or a fix round you do yourself), nobody hands you the sections: pick them from what the change touches and read them before the first edit. A rule that doesn't fit the codebase gets reported back. Don't quietly break it.

When a rule conflicts with the repo's own written conventions (CLAUDE.md, lessons-learned, ADRs), the repo wins. Say so in your report.

## Contents
- Always
- Untrusted input and authorization (`trust`)
- Approvals, versions and replay (`trust`)
- Database and transactions (`data`)
- External calls, retries and idempotency (`external`)
- Background work, timers and multiple instances (`concurrency`)
- Work that runs again and again (`external`, `concurrency`, `state`)
- State and lifecycles (`state`)
- Caches, time and ordering (`data`, `concurrency`)
- Lists and caches on a client (`cache`)
- Formats and serializers (`format`)
- Client apps, platforms and lifecycles (`platform`)
- Accessibility (`a11y`)
- Files, paths and sizes (`trust`)
- Secrets, logs and errors (`trust`)
- Migrations and schema (`migration`)
- Infra, CI and runbooks (`infra`)
- Tests you write (`tests`)
- The self-check before you report

## Always

- **Wire what you write.** Every export you add has a production caller reachable from an entry point, or the plan names the task that wires it. If neither is true, say so in your report. "Exported and tested" is not done.
- **Config lives in the config module.** Read the value from there. Add new keys there and read every key you add. Never re-type a value config or the theme owns: no `'30s'`, `500` or `#1a73e8` at the use site. Never read env outside the config module. Production signatures take config as a required parameter, not `config ?? defaults()`.
- **Use the mechanism that exists.** That means the transition table for state, the named gate for guarded actions, and the shared helpers and contract types. Don't build a second one alongside the first. If the existing one doesn't fit, report that. This holds in UI code too: a screen that uses a shared hook, store or gate calls its actions (`gate.turnOn()`, not just "close the dialog") and reads its state. A local flag that copies the hook's state is a second writer, and it stays set when the hook's state changes underneath it.
- **A failed lookup is "unknown", not "no".** A check that depends on a lookup (a fetch, a store read, a permission query, a screen you parse) has three outcomes: yes, no, and unknown, because it failed, timed out, or ran where the data isn't loaded. Unknown never takes the branch that stops, deletes, revokes or signs out. Retry, keep the last confirmed answer, or fail visibly, and say which in your report.
- **A new check must not refuse what worked before it.** This covers any refusal or abort you add, and most of all one that rests on an existing parser, matcher or lookup. That helper's mistakes were harmless while nothing depended on them. Now each one blocks a real user.
  - Read the helper first, and every step that cuts, trims or captures its input. List the inputs each one gets wrong. For every marker or pattern they search for (a heading, a separator, a symbol), ask what happens when ordinary content contains it, such as a customer's note with the separator in it.
  - Check while the answer can still be read, before your own next step hides it. If you check again later, ask who caused a "can't tell". When your own step did (the text you typed pushed the row off the screen), it's no evidence of anything: the first check stands, and only a positive "wrong" aborts, however much is at stake. When something outside did (a failed read, an expired session, a lookup that timed out), it's a real unknown, and a check that guards access, money or data refuses.
  - Run inputs that worked before the check through the old and the new code: content that contains a marker the parser looks for, the smallest and largest sizes, a state the helper can't read. Each one now refused is either the case the check exists for, or a regression.
- **A handler of a shared input knows who else handles it.** Before you add a listener for a key or shortcut, a document- or window-level event, focus or paste, grep the existing handlers of that input, and use the plan's owner table if it has one. For each handler, decide whether yours runs inside it, above it or beside it, and who should get the input. A marker or flag you add to claim the input says which scope it speaks for: the whole document, one layer, or one field. A shortcut that can be held auto-repeats, and the modifier often comes up before the key: swallow its repeats until the key itself is released, not only while the modifier is down, or the next repeat types a plain letter into the field. Report the grep and its count.
- **A late result lands where the user can find it.** A result that arrives after an await and is written where the user can change things (a field, a form, a draft) re-reads its destination when it lands. If, meanwhile, the destination was submitted, cleared, closed, hidden or reused for another record, the result goes somewhere the user will find it, never nowhere, and never over what they typed. Use the plan's destination table, and search the code you touch for comments about the same hazard first.
- **No placeholders in production.** No `TODO`/`FIXME`, no `''`/`[]`/`null` returned to satisfy a type, no always-throwing stub, no exported no-op on a real path. A comment that hands in-scope work to someone else ("the billing feature adds this", "wired by a later slice") is a TODO in prose: build it, or report it as remainder.
- **Every reachable state has handling.** Cover errors, empty, permission-denied, and boundaries (0, 1, max, max+1). A `catch` that swallows the error is not handling.
- **Keep the structure.** Domain logic doesn't go in the composition root. Respect the repo's file and function size limits. Moving a big function into its own file doesn't break it up. Don't create import cycles.
- **Leave nothing untrue.** A doc comment, file header, README line or example your change made false gets updated in your owned files, and reported when it sits outside them. That includes a line that said your feature was missing ("until ticket 8 ships", "cites nothing", "file, note or task"): grep for the ticket id, deferral phrases and lists of the old values. When you edit a sentence, re-read its whole paragraph at head.
- **Code that steps aside knows who acts next.** When your code returns early, rethrows, or passes an error or event on, find the handler that gets it next (in the dependency's source at its pinned version) and what that handler does. Test the outcome through that real handler. A test that stops at "the error is passed on" stays green when the next handler does the same work a second time. A fake event carries every field the real one does.
- **An absolute claim carries its source.** A sentence in code, docs or the plan that says only, always, never, every or all about a system outside this repo (hosting rules, a library's behavior, CI) cites the file:line it rests on and quotes the line. If a search showed you the name of a setting but not its value, open the file before you write the claim.
- **A library call does more than its name says.** Before you call something you don't own that navigates, stores, compares, restores or dismisses (a payment SDK's charge, a cache's refresh, a test tool's comparison), read at the pinned version what it does by itself, its defaults, and the option that stops it. Report what you found with file:line. A fake that only resolves the promise hides all of it.
- **"Never" and "always" have causes as well as sites.** A rule like "a draft is never lost" is broken by whatever can trigger it, not only where the user does. For each site, go through the causes: the user's action, the app's own follow-through, a refetch, another device or tab, a timer, sign-out, a route change. Test one case per cause that can reach it.
- **The written spec beats the nearest sibling.** When existing code does something differently from the spec or the product docs it cites (a date format, where a row navigates), build what the spec says, and report the sibling. Never edit the spec or contract to match your code. A change to it is the owner's, proposed on its own and marked unapproved. When your code has to depart from the spec, report the departure: a line in a README or a comment ("for now", "pending design") isn't somewhere the owner looks.
- **A wire contract lives in the type.** A field that must not reach a strict response schema or another service is left out of the exported type (`Omit<…>`), not only stripped at runtime, and a test through the real route or API wrapper shows it absent. A destructure the compiler doesn't check fails as a 500 in production.
- **A rule you discover applies everywhere.** When you find a rule the code must follow (a call that has to come before every channel join, a header every request needs), check every site in your files, ported code included, and report the rule so the coordinator can sweep the rest. A rule fixed at the one site you were looking at is still broken everywhere else.
- **Every loop over input has a bound.** A scan, a regex with nested repeats, a retry, and any "repeat until it stops changing" loop get a written limit, and a test that times the worst input at the largest size the feature accepts. A timing test on a small input proves nothing.
- **A known limit is recorded once.** A case you deliberately leave unhandled goes in one place, best a table a test reads, and every doc links there. The same fact copied into a README, a plan and a comment turns into findings about which copy is stale.
- **Stop only what you started**, by the PID, port or session you recorded. Never by name or pattern: `pkill -f "bun test"` also kills the user's run and every other agent's.
- **Stay on the plan.** Work outside your task's scope, even something that obviously needs doing, is reported back, not built. Unplanned "passes" are how a reviewable change turns into an unreviewable one.

## Untrusted input and authorization (`trust`)

Untrusted parties are anything the system didn't write or doesn't control: clients, webhook senders, outside contributors, workers or agents running untrusted code, other tenants.

- **Scope every lookup to the exact subject.** Filter on the full key of the thing being acted on. Never use `where parent = $1 limit 1` to answer "who owns this child". When exactly one row is expected, fail on zero or several.
- **Check each item in a batch on its own.** Privilege granted for one item must not be stamped onto a set. A batch action evaluates each item's own permission or trust.
- **Compute the facts you validate.** Never validate with numbers or flags the untrusted party declared, such as "photos uploaded: 3", "nothing removed", or its own checksum. Derive them from data the server holds.
- **Untrusted input can't end or elevate state.** An untrusted report maps to a retryable or pending state. Only the component that owns the entity moves it to a terminal or privileged state.
- **Identity comes from the actor, not the content.** A marker in a title, body or trailer that anyone can type is not proof the system did something. Check the event's authenticated actor.
- **Recognize your own outputs as inputs** in every credential mode, so the system doesn't react to itself.
- **Build trusted objects from allowlisted fields.** Never spread an incoming object and override a few keys.
- **New privileged action → add it to the role allowlist** in the same change. Tenant scope comes from the authenticated session at the boundary.
- **Expose only what a client calls directly.** Grant each function, RPC, scope or IAM action to the roles that call it, and nothing more. In Postgres a new function is executable by `PUBLIC` until you revoke it, and Supabase also grants `anon` and `authenticated` by default, so revoke and grant explicitly. A helper called only from inside a `SECURITY DEFINER` function runs as that function's owner, so clients don't need EXECUTE on it. Granting it lets any signed-in user call it with arguments of their choosing.
- **Fail closed.** A missing secret, origin check or identity provider refuses the request in production, and refuses to boot. Treat placeholder values (`CHANGE_ME`, `changeme`, empty, too short) as unset. Dev bypasses need an explicit switch that production refuses. Don't key them on loopback or `NODE_ENV` alone.
- **A guard that reads a request value denies when the value is missing.** `if (action && ADMIN.includes(action) && !isAdmin)` lets through a request whose route matched with no `action`, such as `/items/42/` with an empty last segment. Attach the check to the route itself, or deny anything that isn't a known value. Then send the empty, trailing-slash and unknown-value requests at it and check each is refused.
- **The kill switch is a ceiling.** The environment value caps whatever the runtime stores. Going live is its own audited, privileged action. Sandbox and dry-run modes touch nothing live, for every verb (create, update, delete).

## Approvals, versions and replay (`trust`)

- **An approval binds to the exact version the approver saw.** That means a SHA, revision or etag, carried in the approval itself. Re-check it at execution. A later change needs a new approval.
- **Commands fire on creation only.** An edited or deleted command must not run again. Deduplicate by the original event id.
- **Stamp "seen at" after the read**, not before it. On replay, use the replay time.
- **Signed requests carry a nonce** remembered for the timestamp window, so they can't be replayed. Compare signatures with `timingSafeEqual` or `hmac.compare_digest`.
- **Pre-auth endpoints set limits before doing work**: max payload, handshake deadline and connection cap. Reject cheaply before any database lookup. Authenticated sessions don't count against the pre-auth cap.

## Database and transactions (`data`)

- **No network calls inside a transaction.** No HTTP, object storage or third-party API. Fetch and upload before it opens, and record results in a short one after.
- **Commit one external effect at a time.** Claim → commit → call → record. Don't wrap a batch of external writes in a single transaction.
- **Enqueue follow-up work in the same transaction** as the state change it follows, using a transactional outbox or a queue that joins the caller's transaction. Check the send's return value, because a rejected or deduplicated send returns nothing.
- **Don't catch errors inside an aborted transaction.** Use `ON CONFLICT DO NOTHING RETURNING`, or a savepoint.
- **Keep the try shape clean.** `begin()` goes inside the try. Never roll back after a successful commit, so put post-commit work in its own try.
- **Lock in one order on every path**, for example child before parent. Lock several rows in one sorted statement.
- **Back invariants with constraints.** Use a unique or partial unique index for "one active X per Y". `max(seq)+1` needs a lock or a unique constraint.
- **Never hold a pooled connection while waiting for another from the same pool.** Run inner queries on the connection that holds the lock, or use transaction-scoped locks.
- **Every pool gets timeouts**: `statement_timeout`, `lock_timeout`, `idle_in_transaction_session_timeout`, and a connection timeout.
- **Push aggregation to the database.** Don't load rows to count or sum them in memory.
- **Every column you name exists in a migration.** Every column you add has a reader.

## External calls, retries and idempotency (`external`)

- **Every external call has an explicit timeout.**
- **Retry only what's safe**: connection-level failures for non-idempotent writes, never server errors.
- **Every retry loop needs four things.**
  - A cap.
  - Backoff with jitter.
  - A terminal failed or dead state that alerts.
  - Attempts spent only on real failures, not on infrastructure hiccups such as a reconnect during delivery. A failure you don't count still needs a bound of its own, such as a maximum age or a separate cap, that ends in the failed state and alerts. With bad credentials or a dead dependency, an uncounted retry otherwise loops forever. If the plan's cap says every failure counts, an exemption is a plan change for the owner to approve.
- **Re-creating after a timeout looks up first.** Find the object by a marker, an external id or a deterministic key, because the first attempt may have succeeded.
- **Stop an ordered sequence at its first failure.** A later step that depends on an earlier one (create, then edit) must not run after the earlier one failed.
- **Poison messages go somewhere replayable**, such as a dead-letter queue or a stored row. Never delete one with only a log line.
- **Derive dedupe keys from content or required fields.** A key built from an optional header collapses every message without the header into one.
- **Make limits agree across components.** The app's retry cap should match the queue's redrive count, and body retention should be at least the dead-letter retention.
- **Something you drive can be in any state when you start.** That means a terminal app, a browser page, a device or a stateful protocol you send input to. A person was using it, the last run died halfway, or the previous step's screen is still showing. Read its state, bring it to a known one, then send input. Each reader of its screen reports "not here" on every other screen, or ordinary output that looks like a field gets typed into. Use the plan's drive table if it has one.

## Background work, timers and multiple instances (`concurrency`)

Assume at least two instances, and a rolling deploy where old and new code run side by side.

- **Act on a broadcast only if this instance owns the resource** (socket, lease, lock). Non-owners do nothing. Only the owner or a reaper may release or expire.
- **In-memory registries describe this process only.** Never treat a socket map or local cache as global truth.
- **Supervise every long-running loop.** No floating `void loop()`. Catch, log, back off and restart. Register an `unhandledRejection` handler, or the platform's equivalent.
- **Single-flight every interval.** No `setInterval(async …)` without an in-flight guard. Schedule the next run when the current one finishes.
- **Leader election**: hold the lock on a dedicated connection with keepalive and query timeouts. Run probes single-flight, and close superseded clients.
- **Jitter every reconnect and retry.** A fixed delay after a deploy is a thundering herd.
- **Rows owned by a dead instance get swept**, whether sessions or claims. A crash must not strand them.
- **Keep CPU-heavy synchronous work off a latency-sensitive event loop.** Use a worker thread, or measure it and write the number down.
- **Guard listeners.** `JSON.parse` and friends inside an event listener need a try, or one bad payload kills the process.
- **Health checks report this instance's health**, not "am I the leader". Know what consumes each endpoint.

## Work that runs again and again (`external`, `concurrency`, `state`)

This covers a sync, a sweep, a queue, a poller, a shared budget or quota, an expiry clock, and a mark that one run leaves for the next. Such code is right or wrong over weeks, and a test that runs it once can't tell. Before you write or change one, do both steps and put the results in your report.

**1. Answer these five, with numbers from the code.**

- **Order.** Which items does a run take first, and where does the next run pick up?
- **Cost.** What does a run cost at ten times today's volume, against its cap, budget and time limit?
- **Turns.** When the budget runs out, who waits, and when is it their turn? Whoever you put first, someone else now waits longer. Name them.
- **Clocks.** What starts each clock, what restarts it, and does it run while nothing is being learned?
- **Marks.** List every way a run can end, and whether it clears each mark, hold or flag. For each way that leaves one on, say what happens to everything that reads it if every run from now on ends that way. One item that always fails is enough to cause that.

**2. Run it forward.** Drive the real job from its real entry point, and fake only the outside service, the database and the clock. Run it enough times to pass every cap and every deadline twice, 100 runs or more. Simulate each event below two ways: it happens **once**, and it happens **on every run from then on**. The second is the one people leave out.

- One item fails, at each step in turn: listing, checking, fetching, writing. Then a dozen items do.
- Everything fails: an outage, an expired login.
- The run is cut short, by a rate limit or the time budget.
- Access is lost, and later only part of it comes back.
- A person changes the selection, pauses or restores something while a run is in progress.
- One container is huge and another tiny, and a second tenant shares the budget.

After each one, check that nothing valid was deleted or hidden, that what's really gone is removed by the time you promised, that every item and tenant gets its turn, and that every mark clears. Keep the runs that found something as tests.

A reminder job that emails overdue customers, 50 a run, oldest invoice first, passes every single-run test. Run forward with 50 addresses that always bounce, it never emails anyone else.

## State and lifecycles (`state`)

- **One writer per state column**: the transition table. New entities get one too.
- **Every path that ends a resource does the same cleanup**: complete, fail, cancel, supersede, expire, crash, revoke. That means releasing holders, deleting temp data, enqueueing remote cleanup, and telling the process that holds it. Write the cleanup once and call it from every path.
- **Sign-out is one of those paths.** Every module-level variable, cache, singleton or persisted key you add that holds a user's data registers with the sign-out and account-switch reset. Otherwise the next user on the device sees the last one's data. Name each one in your report.
- **Every non-terminal state has an exit**: a timeout, a sweeper, or an alert that repeats. Nothing waits forever.
- **A new child entity meets every mechanism that already exists for its kind.** When you add a task, job or record that lives under another, check what happens to it under each existing mechanism that can hold, pause, retry, stop, archive, restore, restart or reconcile one at boot. Use the plan's lifecycle matrix if it has one. Each must leave the child in a recorded state. Report any mechanism the matrix doesn't list.
- **Every exit of an action records the same outcome.** Stop, cancel and settle usually have many exits: running, paused, held by a background process, waiting on an armed retry, mid-retry, a spawn that failed, a boot-time swap. List them, and make each one record what the action promises. A Stop that's recorded and then dropped on one exit leaves the thing it stopped still armed.
- **Every gate that closes has a path that reopens it** after a re-run, a retry or a new version.
- **Scope cancel, close and supersede to the item they name.** Closing one item never cancels a sibling's work.
- **Every command works after every other command on the same version.** For example, skip then run, or run then re-run. Write the sequence down and handle it.
- **Options and arguments are honored or rejected**, never accepted and ignored.
- **Allocators respect expiry columns**, so leaked holds come back.
- **A value someone is typing has one owner.** Text that's typed and not saved lives in one place, and every other component draws from it. A field with its own draft beside a form that keeps another loses one of them.
- **Every field has every exit.** For each field that can be edited, list the ways out: blur, Escape, Return, a click elsewhere, the page being hidden or closed, the container closing, a newer copy arriving, sign-out. Say what each does with unsaved input, and test it. The main field usually gets this and the small one beside it doesn't.

## Caches, time and ordering (`data`, `concurrency`)

- **Every cache has a TTL and a size bound.** Never cache an error or a transient failure as an answer.
- **A cache or throttle lives as long as what it protects.** State held per instance (a hook's `useRef`, a component field, a class property) resets on every remount or new instance. A reuse window or rate limit that must survive navigation lives at module or store scope, keyed by the resource.
- **A cached credential expires with the credential**, not on a fixed timer longer than its life.
- **Pick one clock.** Compare database timestamps with the database clock.
- **Every `order by` on a non-unique column gets a unique tiebreaker.**
- **Prune what grows**: caches, temp directories, mirrors, logs.
- **No request per row on a list with no cap.** Read the list caches the sibling rows already use, paging while a row is missing. One fetch per visible row, refetched on a timer, grows with every row the user adds.

## Lists and caches on a client (`cache`)

- **Know every cache that holds the object.** Before you write a create, edit, delete or reorder, grep the query keys and stores that can hold the record (each filter, sort, page, detail view, count and search). Use the plan's cache map if it has one. A write that updates the list on screen and misses another shows the old record there.
- **A write meets reads already in flight.** A read that started before the write can land after it and put the old rows back. That includes loading the next page: many libraries write back the pages they started from. For each write, say whether it cancels those reads, ignores their result or refetches, and test it with a read held open.
- **Deleting or inserting shifts the pages.** With offset paging, a removed row makes the next page skip one, and an added row repeats one. Page by cursor, or correct the offset and dedupe by id.
- **A write can move a row.** When it changes the field the list sorts or filters by, the row belongs somewhere else, or nowhere.

## Formats and serializers (`format`)

This covers code that writes stored text or data that something reads back: this app, another client, an older version, another program. A hand-written serializer passes every sample its author thought of, and then breaks on the next combination.

- **Use the implementation that exists.** If another client or a library already reads and writes this format, call it or port it as it is. A second implementation has to be corrected one difference at a time, for as long as both exist. If you can't reuse it, report that before you write your own: it's the owner's choice.
- **Build the grid from the grammar, not from samples.** List every construct the format's spec defines, and cross them with where they can sit: the start and end of a line, inside another construct, next to one, after a break, nested, empty. Generate that grid as a test.
- **Saving is a fixed point.** `save(load(x)) == x` for everything this code wrote, and saving twice gives the same bytes. Opening and closing a record nobody edited changes nothing.
- **Every reader agrees.** Run the output through each other reader of the format and compare what it understood, not only the text.
- **Use a hostile alphabet.** Put in every character the format gives meaning to, its escape and entity forms, characters outside the basic plane (emoji), combining marks, no-break and other Unicode spaces, and empty and very long input.
- **Take character classes from the grammar.** `\s`, `\w` and `trim()` match more than most formats mean by a space.
- **Decide escapes on the text you write**, not node by node. Whether a character needs escaping depends on what ends up beside it on the line.
- **Compare each change with the last reviewed version.** Run the old and the new code over the whole grid, plus a set of real stored records if the repo has one. List every output that changed. Each is what the fix was for, or a regression, even if the reported case now passes.

## Client apps, platforms and lifecycles (`platform`)

The operating system, browser or runtime has rules the code can't see, and they mostly bite on lifecycle changes. A test on a laptop passes until the code runs on a device, in the background, or on a cold start.

- **Cite the platform's rule for every call made on a lifecycle change.** Starting a service, a location or sync task, a socket, a timer or a notification when the app goes to the background, boots, wakes from a push, or runs a headless task is where restrictions apply. Android 12+ refuses to start a foreground service from the background. iOS suspends JavaScript shortly after backgrounding. Browsers throttle background tabs. Check the restriction for the pinned version in the library's native source or the platform docs, not in its config plugin, and handle the refusal.
- **Know what each execution context has.** A headless task, background fetch, notification handler, service worker or a cold start from a deep link runs without the UI's in-memory stores, often before persisted state is rehydrated. Read what you need explicitly. If it isn't there, that's "unknown" (see *Always*), not "no".
- **Permissions have more than two states.** Handle undetermined with and without `canAskAgain`, "allow once", "while using" vs "always", and a permission revoked in Settings while the app was in the background. Re-read the permission when the app returns to the foreground. Don't trust the value from before.
- **Write down every transition of a dialog or gate, and handle each.** That means opening it, each button, closing by itself because the state behind it changed, coming back from Settings or another app, and a remount while it's open. A dialog handled for the button the author tested gets stuck on the others.
- **Navigation parameters are honored in every state.** A deep link or route param that names a tab, item or mode this state doesn't have lands on a stated fallback, on a warm start and a cold one.
- **An accessibility label says what the row shows.** A void, deleted, done or disabled state goes in the label, not only in the styling. A screen reader hears the label, so a voided record read out by its bare name sounds active.
- **Code no local run reaches is unverified.** That covers a path behind a build flag no test turns on, and one that only runs on a device. Give it a unit test that makes the mocked platform call fail the way the platform does, for example throw when the app state is `background`. Then name it in your report as needing a device check.
- **A heavy module loads where it's used.** Importing a chart library, a PDF viewer or a barrel that re-exports one from the root layout puts it in everyone's first download. When you add a dependency or import from a barrel near the entry point, build before and after, and report both sizes of the entry chunk.

## Accessibility (`a11y`)

For any task that draws interface. Check it in the real browser or on the device, in each state, not only on the page at rest.

- **The keyboard reaches and operates everything a pointer does.** Focus is visible on each control. A region that scrolls can be scrolled from the keyboard.
- **Focus has a destination.** Opening a layer moves focus into it, and closing it returns focus to what opened it. When the focused element is deleted, hidden or disabled, name where focus goes. It never falls back to the page body.
- **Names match what's shown.** A control's accessible name contains its visible text, icon-only controls have a name, and state (selected, expanded, invalid, busy) is exposed rather than only styled.
- **Contrast holds in every state**: rest, hover, focus, selected, disabled text people still need to read, placeholder and error, in each theme.
- **What appears away from focus is announced**: a toast, a save error, a result count.
- **Scans run once per open layer.** Dialog, sheet, menu, popover, picker and toolbar each get their own automated scan and screenshot case. A scan of "every screen" never opens them.

## Files, paths and sizes (`trust`)

- **Confine paths by allowlist.** Normalize, then require the result to sit under the permitted root. Apply the same rule wherever the path is used again, not just where it's first checked.
- **Keys and ids from untrusted input sit under the caller's own scope**, checked at every read, not only when a URL is signed.
- **Store checked data where the checked party can't write**, then pin its hash and verify on load.
- **Cap sizes before reading.** Cap declared lengths, check the size before a GET, and stream large bodies.

## Secrets, logs and errors (`trust`)

- **Keep secrets out of argv, URLs, stored payloads, committed files and logs.** Child processes get an explicit env allowlist, not `process.env`.
- **Redact nested keys in logs**: tokens, secrets, cookies, signatures.
- **Error responses carry no stack traces, internal messages or internal URLs.**
- **Revoking an identity rotates the credentials it held.**

## Migrations and schema (`migration`)

- **Fold migrations that haven't shipped yet into one.** Never edit a migration that has been applied anywhere. Write a real `down()`.
- **Add indexes** for predicates on hot paths and nightly jobs, and foreign keys where the code assumes consistency.
- **Backfill existing rows** whenever the change implies new data for them.

## Infra, CI and runbooks (`infra`)

- **Read the repo's lessons-learned and the closest sibling's layout first**, and follow both.
- **Apply nothing before its artifact exists.** For managed services that roll back silently on failure, check the deployment status after every apply.
- **Grant the permissions the consumer's behavior needs.** A missing list permission turns 404 into 403.
- **Every alarm gets a positive control**: a proof that its metric or filter actually matches.
- **Every runbook step references something that exists**, and has a verification command with its expected output.
- **Pin CI actions to SHAs.** Give workflows an explicit `permissions:` block.

## Tests you write (`tests`)

- **A test must be able to fail** for the bug it names. Prove it by breaking the behavior in a scratch copy.
- **Every guard you add has a test that goes red without it.** That means each filter or scope clause (tenant, project, owner), order rule, size or encoding cut, strip before a strict schema, and fallback, failed or silent path. Break each one in turn and name the test that fails. One broken line per test file shows the file can fail, not that each guard is pinned.
- **A test that claims to catch something is a guard too.** Its name, comment or doc says what it locks: a screenshot comparison, an accessibility scan, an "every page" pass, a CI check. Plant the smallest change it claims to catch and watch it go red. For a pixel comparison that's the smallest visible element removed, a slight colour change and a one-pixel shift, with the changed-pixel count of each. A tolerance is set below the smallest of those counts, never guessed. A plant that stays green is a defect in the test.
- **App-wide behavior is tested through the app's own root.** Dialogs, focus, navigation and sign-out go through the production router, layout and guards, with only the network and auth faked at the edge. A hand-built shell leaves out the one listener that breaks the rule, so its test passes for a reason production doesn't have.
- **Reset what the runner shares.** Browser runners often keep one page across a worker's files, so the pointer, focus, scroll, clipboard and storage stay where the last test left them. Before asserting a resting look, park the pointer and check the element isn't hovered, in one shared helper.
- **Test the real request.** At least one test per new or changed call goes through the real API wrapper or route and asserts every field the contract requires, on every branch (confirm and cancel). A test that stops at a mock above the request body stays green when a field is dropped.
- **Tests never reach the real programs.** When the code starts external programs (an agent CLI, a package manager, a browser), tests pin each one to a fake or to nothing, and the spawn point refuses under the test flag. Prove the pins hold on this machine before the first suite run. A test that reaches an installed, signed-in CLI acts with the developer's account.
- **Don't write vacuous tests.**
  - Don't assert what a constraint already guarantees.
  - Check a transition's legality, not its membership in a list of states.
  - Assert the count before a loop, so an empty loop can't pass.
  - Assert on the record the bug would produce.
- **Skip loudly, never return silently**, when a service or env var is missing. CI fails in that case.
- **Reproduce the real mechanism**: two OS processes, a real kill, an injected dependency failure. For a bug about order or timing, use the real scheduler and the real component (the framework's own render and commit, the real event loop). A synchronous fake can't show that something lands late.
- **A fake obeys what's known about the real thing.** Turn each measured fact about the program, API or screen your fake stands in for into a rule in the fake, and test the fake itself. Where real captures exist, replay them through it. Breaking product code proves a test is sensitive. It can't prove the fake is right. A fake label printer that accepts a size change while a job is paused keeps every test green, while the real one ignores the command and prints on the wrong stock.
- **Use a value the bug gets wrong.** Name the wrong result the bug would give, and check your input would show it. A test that asks for the default size can't show that setting the size works.
- **Wait for conditions, never sleep.** The suite passes run twice in a row.
- **A test that can race runs until a race would show.** A new or changed test that starts a process or server, writes or deletes files, or depends on timers or async startup runs 25 times on its own before it's committed: one file, usually under a minute. 25 runs catch a test that fails 1 time in 9 with 95% odds, and a few green runs catch it less often than not. One failure is a defect to fix at its cause, never a retry. Report "0 of 25 failed".
- **An absence check needs a positive control.** Before asserting that something didn't appear or wasn't written, wait for a signal that it would have happened by now: the response it depends on, or a sibling element rendered in the same pass. Sleep-then-assert-nothing passes on a slow machine whether or not the bug is there. If the thing removes itself (a toast, a spinner), look for it while it would still be showing: a check that retries for longer than its lifetime passes after it has come and gone.
- **Selection, pointer and layout run in a real browser.** A simulated DOM has no layout, and its selection and pointer events aren't the browser's.
- **A warning is a failure.** A duplicate key, an update outside the test's act, an unhandled rejection: fix the cause when your change prints one. If the repo's test setup can fail on them, turn that on for the files you own.
- **Own your rows, and the ones the app writes for you.** Touch only rows the test created. That includes what the app writes because of the test: a helper that grants a permission, signs in a shared user or turns a feature on also owns the uploads, syncs and background writes that follow. Block them, point them at data the test owns, or clean them up. Otherwise they leak into another test running in parallel.
- **Test a decision table row by row.** When the outcome depends on several inputs (consent × permission × can-ask-again), list the rows and test each one with the other inputs set so that a wrongly ordered rule would fire. A fixture where an earlier rule can't match proves nothing about the order.
- **Pin the environment the code reads.** A test sets HOME and every config directory the code reads (`XDG_CONFIG_HOME`, a tool's own `*_HOME`) to a temp directory it owns. Otherwise it reads, or writes, the developer's own config, and its result depends on whose machine runs it.
- **Never delete a test without naming its replacement.** A test you delete or rewrite pinned a rule. Name that rule and the test that pins it now. If nothing does, ask before deleting: the rule is about to go unguarded.
- **Test where the behavior lives.** A screen that uses a shared hook gets a test that drives the screen. A hook test passes whether or not the screen calls the hook's actions.

## The self-check before you report

Run this after the code is written and before you report back. Report each step's result.

1. **Re-read your diff** (`git diff -- <owned files>`) as a reviewer would, top to bottom. Most "how did I miss that" defects are visible on a second read.
2. **Walk every flow your task touches**, from start to finish. Check the happy path, each failure state, each command after each other command, cancel and close scope, cache expiry, and gates reopening. For a lookup, check what "unknown" does. For a check you added, list what it now refuses that used to work. For work that runs again and again, give the five answers and what running it forward showed. For a handler of a shared input, give the grep, and for each other handler, who gets the input. For a late result, say where it goes in each row of the destination table. For UI, check each dialog transition, a remount, coming back from Settings, and sign-out then sign-in as someone else. Write one line per flow saying what happens.
3. **Run the gates on your files**:
   `python3 <skill>/scripts/quality_gates.py hygiene --worktree --paths <owned files>` and `wiring --worktree --paths <owned files>`.
   Fix every hit that's real. For each hit you leave, say why it isn't a defect.
4. **Run the narrowest checks that cover your files**: typecheck, lint, and the existing tests for the module. Include the command and its result. If something can't run here (no database, no credentials), say so.
5. **Check acceptance item by item.** For each criterion, give the evidence: a file:line, a test name, or a command output. "Implemented" is not evidence.
   **Prove each guard you added can fail its test, one smallest piece at a time.** List the guards from the diff first, and report the count ("12 guards, 12 broken, 12 red"). Break each condition, each half of an `&&` or `||`, each option key and each argument on its own, plus the line that connects the code (a plugin list, route table or entry file). Replacing a whole validator with a plain type proves the validator, not its options. If a fix depends on order or on failing at once, make the step async or move it later. A guard is a where-clause or filter (tenant, project, owner), an order rule, a size or encoding cut, a strip before a strict schema, a fallback, a failed or silent path, a dedupe, or a test that claims what it catches (its break is the planted change). For each one, copy the file aside, break the guard, run the narrowest test that should catch it, then restore the copy and check `git diff` is what it was. The test has to go red *on its assertion*, with an input the bug gets wrong (non-ASCII text for a cut, a deleted row for a deleted-row filter). Report a table: guard, file:line, the change you made, the test, and the line of red output. The coordinator re-runs some of these rows, so a row you didn't run sends the task back.
6. **Name what you couldn't verify, and what you're unsure about.** A risk you name gets looked at, and a hidden one gets shipped.
