#!/usr/bin/env python3
"""Regression test for skills/*/scripts/quality_gates.py.

Rebuilds the planted-defect fixture repo from fixture/*.patch in a temp dir, runs the
subcommands, and checks that each planted lead is reported and that the known
false positives stay quiet. Run it after editing any pattern in quality_gates.py:

  python3 evals/quality-gates/test_quality_gates.py

Python 3.9+, standard library only; needs git.
"""
import os
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
SCRIPT = os.path.join(ROOT, "skills", "code-review", "scripts", "quality_gates.py")

WIRING_MUST = [
    "UNWIRED src/notifications/digest.ts:6  buildDailyDigest — used only by tests",  # tested, never called
    "UNWIRED src/drivers/socket.ts:8  registerSocket",                              # nothing registers sockets
    "UNREAD  src/config.ts:18  driverTimeoutSeconds",                               # parsed, never read
    "UNREAD  src/config.ts:19  maxSendAttempts",
]
WIRING_MUST_NOT = [
    "assignDriver",     # used inside its own (live) file by reassign()
    "onDriverMessage",  # used inside its own file by the wired subscriber
    "handleDriverReport",
]
HYGIENE_MUST = [
    ("[async-interval]", "src/main.ts:18"),
    ("[floating-promise]", "src/main.ts:17"),
    ("[fail-open-secret]", "src/webhooks/verify.ts:5"),
    ("[non-constant-time-compare]", "src/webhooks/verify.ts:7"),
    ("[local-path]", "docs/plans/delivery-proof.md:3"),
    ("[silent-test-guard]", "test/helpers/db.ts:5"),
    ("[unordered-limit-1]", "src/drivers/authorize.ts:8"),
    ("[env-outside-config]", "src/webhooks/connect.ts:4"),
    ("[literal-duplicates-config-default]", "src/drivers/assign.ts:6"),
]
HYGIENE_MUST_NOT = [
    "[swallowed-error]",        # dispatch.ts's catch has a body on the next line
    "[focused-or-skipped-test]",
]
LEDGER_MUST = [
    "W2-1b: state: partial",
    "W2-3: fixed, but nobody else read it",
    "W2-4: fixed, but no proof",
    "W2-5: a must-fix can only be accepted by the owner",
    "R1-M2: state: empty",
    "D2 receipt in the buyer's language: no code; no test",
    "D3 stock is never negative: gone.ts doesn't exist",
    "D4 three gift cards at most: cap.ts:99 is past the end of the file",
    "sign in, then out: not done",
    "invoice retry: must-fixes in more than one review (W2-1, R1-M1)",
    "text spacing: R1-S4, R2-S5",   # should-fixes in two reviews: a family, not a redesign
]
LEDGER_MUST_NOT = [
    "W2-1a:",         # fixed, with proof and a reader
    "W2-2:",          # a note the coordinator accepted, with the reason
    "R1-M3:",         # not a defect
    "D1 ",            # built at a line that exists, with a test
    "sign in:",       # done
    "login: must",    # three findings, all from the same review
    "in this run",    # the completeness ledger is a different table
    "EXAMPLE",        # a table inside a code fence
]


def run(args, cwd=None, env=None):
    return subprocess.run(args, cwd=cwd, env=env, capture_output=True, text=True)


def section(output, header):
    """Lines under one [check] header in hygiene output."""
    lines, on = [], False
    for line in output.splitlines():
        if line.startswith("["):
            on = line.startswith(header)
            continue
        if on:
            lines.append(line)
    return "\n".join(lines)


FACTS_PLAN = """# Plan: card payments

## 2. Context & constraints

- F1: the payment SDK retries a timed-out charge once by itself (`sdk/charge.js:41`)
- **F2**: the SDK's error event always carries the original error object
- `src/pay.ts:10` is where charges start (an anchor, not a fact)

## 10. Self-check

| Item | Walked through | Found -> changed |
| --- | --- | --- |
| F2 | the error handler, offline | the handler reads `event.error`: ok |
| F1 | | |
| Acceptance 1 | charge flow | ok |

```
| F1 | inside a code fence, so it doesn't count | ok |
```
"""


def facts_and_deferral(failures):
    """ledger --only fact wants a walked section 10 row for every numbered section 2 fact; a wave whose
    review was deferred can't have a later wave built on it."""
    with tempfile.TemporaryDirectory() as tmp:
        plan = os.path.join(tmp, "plan.md")
        with open(plan, "w") as fh:
            fh.write(FACTS_PLAN)
        g = run([sys.executable, SCRIPT, "ledger", "--only", "fact", plan])
        if g.returncode != 1 or "F1: no section 10 row" not in g.stdout or "F2:" in g.stdout:
            failures.append("ledger --only fact should flag F1 only:\n" + g.stdout)
        with open(plan, "w") as fh:
            fh.write(FACTS_PLAN.replace("| F1 | | |", "| F1 | the retry path | 2 charges, the plan says 1: fixed in T2 |"))
        g = run([sys.executable, SCRIPT, "ledger", "--only", "fact", plan])
        if g.returncode != 0 or "2 fact" not in g.stdout:
            failures.append("ledger --only fact with every fact walked exit %d:\n%s" % (g.returncode, g.stdout))
        with open(plan, "w") as fh:
            fh.write("# Plan\n\n## 2. Context\n\n- the SDK retries once\n\n## 10. Self-check\n")
        if run([sys.executable, SCRIPT, "ledger", "--only", "fact", plan]).returncode != 1:
            failures.append("ledger --only fact passed a plan that numbers no facts")
        with open(plan, "w") as fh:
            fh.write("# Plan\n\n## 2. Context\n\nFacts: none\n\n## 10. Self-check\n")
        if run([sys.executable, SCRIPT, "ledger", "--only", "fact", plan]).returncode != 0:
            failures.append("ledger --only fact refused a plan that says 'Facts: none'")

        repo = os.path.join(tmp, "shop")
        os.makedirs(os.path.join(repo, "docs", "plans"))
        env = dict(os.environ, GIT_AUTHOR_NAME="fixture", GIT_AUTHOR_EMAIL="f@example.com",
                   GIT_COMMITTER_NAME="fixture", GIT_COMMITTER_EMAIL="f@example.com")
        run(["git", "init", "-q", "-b", "main"], cwd=repo)
        with open(os.path.join(repo, "a.ts"), "w") as fh:
            fh.write("export {}\n")
        run(["git", "add", "-A"], cwd=repo, env=env)
        run(["git", "commit", "-q", "-m", "base"], cwd=repo, env=env)
        base = run(["git", "rev-parse", "HEAD"], cwd=repo).stdout.strip()
        plan = os.path.join(repo, "docs", "plans", "p.md")
        with open(plan, "w") as fh:
            fh.write("# Plan\n\n| Field | Value |\n| --- | --- |\n| Base SHA | `%s` |\n\n## 6. Waves\n\n"
                     "| Wave | Tasks | Barrier command | Checkpoint |\n| --- | --- | --- | --- |\n"
                     "| 1 | T1 | `true` | - |\n| 2 | T2 | `true` | - |\n" % base)
        for wave in ("1", "2"):
            with open(os.path.join(repo, "w%s.ts" % wave), "w") as fh:
                fh.write("export const w = %s\n" % wave)
            run([sys.executable, SCRIPT, "barrier", "--plan", plan, "--wave", wave,
                 "--reviewed-by", "deferred: the code review that follows", "--", "true"], cwd=repo)
            run(["git", "add", "-A"], cwd=repo, env=env)
            run(["git", "commit", "-q", "-m", "wave %s: part %s" % (wave, wave)], cwd=repo, env=env)
        g = run([sys.executable, SCRIPT, "ledger", "--only", "barrier", plan], cwd=repo)
        if "wave 1: its review was deferred, but wave 2 was built on it" not in g.stdout or "wave 2:" in g.stdout:
            failures.append("ledger should flag wave 1's deferred review, and not the last wave's:\n" + g.stdout)


TRACE_PLAN = """# Plan

## 4. Tasks

| ID | Goal | Owned files | Risk |
| --- | --- | --- | --- |
| T1 | checkout | `src/app/Checkout/index.ts`, `src/app/Checkout/checkout.test.ts` | state |
| T2 | boot | `src/main.ts` | none |

| Decision | Task | Built at | Test |
| --- | --- | --- | --- |
| Totals add up (`shop-spec.md:7`) | T1 | not built | not built |
| "Tax shows on its **own line**" | T1 | not built | not built |
| Everything in shop-spec.md:8-12 | T1 | not built | not built |

Prose that cites shop-spec.md:8 isn't a row.
"""
TRACE_SPEC = """# Shop spec

See the map.

| Behaviour | Where |
| --- | --- |
| Totals add up | `src/app/Checkout/` |
| Refunds round down to the cent | `src/app/Checkout/Options/` |
| Tax shows on its own line | src/app/Checkout/index.ts |
| Invoices print | `src/app/Invoices/index.ts` |
| Everything lives in the app folder | `src/app/` |
- The badge in `src/app/Checkout/Badge.ts` counts open carts

```
- src/app/Checkout/tree.ts
```
"""


def trace_notes_and_reviews(failures):
    """trace lists owned-folder spec entries with no plan row; hygiene reads hand-offs and departures in comments
    only; a logged review of its head covers a wave that deferred."""
    with tempfile.TemporaryDirectory() as tmp:
        plan, spec = os.path.join(tmp, "plan.md"), os.path.join(tmp, "shop-spec.md")
        for path, text in ((plan, TRACE_PLAN), (spec, TRACE_SPEC)):
            with open(path, "w") as fh:
                fh.write(text)
        t = run([sys.executable, SCRIPT, "trace", "--plan", plan, spec])
        got = [l.split("shop-spec.md:")[1].split()[0] for l in t.stdout.splitlines() if "UNTRACED" in l]
        if t.returncode != 1 or got != ["8", "12"]:
            failures.append("trace should list lines 8 and 12 only, got %s:\n%s" % (got, t.stdout + t.stderr))
        with open(plan, "a") as fh:
            fh.write("\n| Item | Disposition |\n| --- | --- |\n| shop-spec.md:8, 12 | out of scope: the options ticket |\n")
        t = run([sys.executable, SCRIPT, "trace", "--plan", plan, spec])
        if t.returncode != 0:
            failures.append("trace with every entry cited exit %d:\n%s" % (t.returncode, t.stdout))
        if run([sys.executable, SCRIPT, "trace", "--plan", spec, spec]).returncode != 2:
            failures.append("trace with no task table should exit 2")
        if run([sys.executable, SCRIPT, "trace", "--plan", plan, "nowhere.md"]).returncode != 2:
            failures.append("trace with a missing spec should exit 2")

        repo = os.path.join(tmp, "shop")
        os.makedirs(os.path.join(repo, "docs", "plans"))
        os.makedirs(os.path.join(repo, "src"))
        env = dict(os.environ, GIT_AUTHOR_NAME="fixture", GIT_AUTHOR_EMAIL="f@example.com",
                   GIT_COMMITTER_NAME="fixture", GIT_COMMITTER_EMAIL="f@example.com")

        def commit(msg):
            run(["git", "add", "-A"], cwd=repo, env=env)
            run(["git", "commit", "-q", "-m", msg], cwd=repo, env=env)
            return run(["git", "rev-parse", "HEAD"], cwd=repo).stdout.strip()

        def write(rel, text):
            with open(os.path.join(repo, rel), "w") as fh:
                fh.write(text)

        run(["git", "init", "-q", "-b", "main"], cwd=repo)
        write("src/a.ts", "export {}\n")
        base = commit("base")
        note = "The total departs from the spec until design answers\n"
        write("src/cart.ts", "// The billing feature adds refunds here\nconst label = 'the billing feature adds tax'\n"
                             "run() // keep the old look for now\nconst x = 'closed for now' // shown at night\n")
        write("README.md", note)
        write("docs/plans/other.md", note)
        h = run([sys.executable, SCRIPT, "hygiene", "--repo", repo, "--base", base, "--worktree"])
        hand, dep = section(h.stdout, "[handoff-comment]"), section(h.stdout, "[departure-note]")
        if "src/cart.ts:1 " not in hand or "src/cart.ts:2 " in hand:
            failures.append("hygiene handoff-comment wrong:\n" + h.stdout)
        if "src/cart.ts:3 " not in dep or "README.md:1 " not in dep or "src/cart.ts:4 " in dep or "docs/plans" in dep:
            failures.append("hygiene departure-note wrong:\n" + h.stdout)

        plan = os.path.join(repo, "docs", "plans", "p.md")
        text = ("# Plan\n\n| Field | Value |\n| --- | --- |\n| Base SHA | `%s` |\n\n## 6. Waves\n\n"
                "| Wave | Tasks | Barrier command | Checkpoint |\n| --- | --- | --- | --- |\n" % base)
        write("docs/plans/p.md", text + "".join("| %d | T%d | `true` | - |\n" % (w, w) for w in (1, 2, 3)))
        heads = {}
        for wave in ("1", "2", "3"):
            write("src/w%s.ts" % wave, "export const w = %s\n" % wave)
            run([sys.executable, SCRIPT, "barrier", "--plan", plan, "--wave", wave,
                 "--reviewed-by", "deferred: the code review that follows", "--", "true"], cwd=repo)
            heads[wave] = commit("wave %s: part" % wave)

        def flagged(review_head):
            with open(plan) as fh:
                before = fh.read()
            with open(plan, "a") as fh:
                fh.write("\n| Review | Head |\n| --- | --- |\n| R1 | `%s` |\n" % review_head[:10])
            out = run([sys.executable, SCRIPT, "ledger", "--only", "barrier", plan], cwd=repo).stdout
            with open(plan, "w") as fh:
                fh.write(before)
            return [w for w in ("1", "2", "3") if "wave %s: its review was deferred" % w in out]

        for head, want in ((heads["1"], ["2"]), (heads["2"], ["1"]), (heads["3"], ["1", "2"]), ("0" * 40, ["1", "2"])):
            if flagged(head) != want:
                failures.append("review log at %s: flagged waves %s, expected %s" % (head[:8], flagged(head), want))
    return 10


def barrier_and_brief(failures):
    """barrier records runs and meets a wave only on the tree it ran on; ledger checks wave commits
    against the log; brief checks a brief against the plan's task row and section 7."""
    with tempfile.TemporaryDirectory() as tmp:
        repo = os.path.join(tmp, "shop")
        os.makedirs(os.path.join(repo, "src"))
        os.makedirs(os.path.join(repo, "docs", "plans"))
        env = dict(os.environ, GIT_AUTHOR_NAME="fixture", GIT_AUTHOR_EMAIL="f@example.com",
                   GIT_COMMITTER_NAME="fixture", GIT_COMMITTER_EMAIL="f@example.com")
        plan = os.path.join(repo, "docs", "plans", "gift-cards.md")

        def write(rel, text):
            with open(os.path.join(repo, rel), "w") as fh:
                fh.write(text)

        def commit(msg):
            run(["git", "add", "-A"], cwd=repo, env=env)
            run(["git", "commit", "-q", "-m", msg], cwd=repo, env=env)

        def gate(*args):
            return run([sys.executable, SCRIPT] + list(args), cwd=repo)

        run(["git", "init", "-q", "-b", "main"], cwd=repo)
        write("src/main.ts", "export {}\n")
        commit("base")
        base = run(["git", "rev-parse", "HEAD"], cwd=repo).stdout.strip()
        with open(os.path.join(HERE, "plans", "gift-cards.md")) as fh:
            write("docs/plans/gift-cards.md", fh.read().replace("{BASE}", base))

        # Wave 1: 600 lines, the barrier passes, committed without a review.
        write("src/cards.ts", "".join("export const c%d = %d\n" % (i, i) for i in range(600)))
        b = gate("barrier", "--plan", plan, "--wave", "1", "--", "echo", "unit", "3", "pass")
        if b.returncode != 0 or "barrier met for wave 1" not in b.stdout:
            failures.append("barrier (wave 1, planned command) exit %d:\n%s" % (b.returncode, b.stdout + b.stderr))
        commit("wave 1: card balances")
        g = gate("ledger", plan)
        if "wave 1: " not in g.stdout or "no review recorded" not in g.stdout or "never ran" in g.stdout:
            failures.append("ledger should flag only wave 1's missing review:\n" + g.stdout)
        b = gate("barrier", "--plan", plan, "--wave", "1", "--reviewed-by", "wave reviewer, rows W1-* in the findings",
                 "--", "sh", "-c", "echo unit 3 pass")
        if b.returncode != 0:
            failures.append("barrier (wave 1 rerun via sh -c) exit %d:\n%s" % (b.returncode, b.stdout))
        g = gate("ledger", plan)
        if "wave 1" in g.stdout:
            failures.append("ledger still flags wave 1 after a reviewed barrier on the committed tree:\n" + g.stdout)

        # Wave 2: a smaller run doesn't meet the barrier; an edit after it is caught at commit.
        write("src/main.ts", "import './routes'\n")
        b = gate("barrier", "--plan", plan, "--wave", "2", "--", "echo", "unit", "3", "pass")
        if b.returncode != 1 or "`test -f src/main.ts` hasn't run" not in b.stdout:
            failures.append("barrier (wave 2, one of two commands) should not be met:\n" + b.stdout)
        b = gate("barrier", "--plan", plan, "--wave", "2", "--", "echo", "unit")
        if "isn't one of wave 2's planned barrier commands" not in b.stdout or b.returncode != 1:
            failures.append("barrier (wave 2, a smaller run) not called out:\n" + b.stdout)
        b = gate("barrier", "--plan", plan, "--wave", "2", "--", "test", "-f", "src/main.ts")
        if b.returncode != 0:
            failures.append("barrier (wave 2, both commands passed) exit %d:\n%s" % (b.returncode, b.stdout))
        write("src/routes.ts", "export const routes = []\n")
        b = gate("barrier", "--plan", plan, "--wave", "2", "--", "false")
        if b.returncode != 1 or "passed, but on a tree that has changed since" not in b.stdout:
            failures.append("barrier after an edit should say the earlier passes don't count:\n" + b.stdout)
        commit("wave 2: register the card routes")
        g = gate("ledger", plan)
        if "committed with changes `echo unit 3 pass` didn't run on: src/routes.ts" not in g.stdout:
            failures.append("ledger missed a wave committed with changes its barrier didn't run on:\n" + g.stdout)
        if "docs/plans" in g.stdout.split("didn't run on:", 1)[-1]:
            failures.append("ledger counted the plan's own barrier rows as unchecked changes:\n" + g.stdout)
        if g.returncode != 1:
            failures.append("ledger (barriers open) exit %d, expected 1" % g.returncode)
        with open(plan) as fh:
            log = fh.read()
        if log.count("| 2 | `") != 4 or "| 2 | `false` | 1 |" not in log:
            failures.append("barrier log rows not written as expected:\n" + log[log.find("## Barrier log"):])

        # Briefs: a complete one passes; one with no build rules and no section 7 doesn't.
        rules = os.path.join(ROOT, "skills", "execute-plan", "references", "build-rules.md")
        with open(plan) as fh:
            s7 = fh.read().split("## 7.", 1)[1].split("## Barrier log")[0]
        good = ("Objective: card balance. Owned files: `src/cards.ts`. Build rules: read %s, sections Always, "
                "Background work, timers and multiple instances; Work that runs again and again; State and "
                "lifecycles; Caches, time and ordering.\nInvariants (plan section 7, pasted):\n## 7.%s\n"
                "Self-check: run quality_gates.py hygiene and wiring with --paths src/cards.ts.\n" % (rules, s7))
        write("good-brief.md", good)
        r = gate("brief", "--plan", plan, "--task", "T1", "good-brief.md")
        if r.returncode != 0:
            failures.append("brief (complete) exit %d:\n%s" % (r.returncode, r.stdout + r.stderr))
        write("bad-brief.md", "Objective: card balance. Owned files: src/cards.ts. Keep balances non-negative.\n")
        r = gate("brief", "--plan", plan, "--task", "T1", "bad-brief.md")
        for want in ("no absolute path to references/build-rules.md", "lines of the plan's section 7",
                     "no self-check"):
            if want not in r.stdout:
                failures.append("brief (missing parts) didn't report %r:\n%s" % (want, r.stdout))
        write("no-state.md", good.replace("State and lifecycles", "state"))
        r = gate("brief", "--plan", plan, "--task", "T1", "no-state.md")
        if "not named: State and lifecycles" not in r.stdout:
            failures.append("brief missed a risk tag's section:\n" + r.stdout)
        if gate("brief", "--plan", plan, "--task", "T9", "good-brief.md").returncode != 2:
            failures.append("brief for a task the plan doesn't have should exit 2")
        if "matches no" in gate("brief", "--plan", plan, "--task", "T1", "good-brief.md").stdout:
            failures.append("brief misread backticked risk tags")
        test_brief = good.replace("Owned files: `src/cards.ts`", "Owned files: `src/cards.test.ts`")
        write("test-brief.md", test_brief)
        r = gate("brief", "--plan", plan, "--task", "T3", "test-brief.md")
        if r.returncode != 1 or "not named: Tests you write" not in r.stdout:
            failures.append("brief for a test task (no Risk column) should ask for the tests section:\n" + r.stdout + r.stderr)
        write("test-brief.md", test_brief.replace("Caches, time and ordering", "Caches, time and ordering; Tests you write"))
        if gate("brief", "--plan", plan, "--task", "T3", "test-brief.md").returncode != 0:
            failures.append("brief for a test task naming its sections should pass")
        t3_row = "| Each refund case has its own named test | T3 | `src/cards.test.ts` | `cards.test.ts` \"refund\" |"
        t1_row = "| A refund after a partial debit restores the balance | T1 | `src/cards.ts` refund() | `cards.test.ts` \"partial refund\" |"
        write("t1-only.md", good.replace(t3_row + "\n", ""))
        if t3_row in open(os.path.join(repo, "t1-only.md")).read():
            failures.append("fixture: the T3 row of section 7 wasn't found to drop")
        r = gate("brief", "--plan", plan, "--task", "T1", "t1-only.md")
        if r.returncode != 0:
            failures.append("brief without another task's section 7 row should pass:\n" + r.stdout + r.stderr)
        write("no-own-row.md", good.replace(t1_row + "\n", ""))
        r = gate("brief", "--plan", plan, "--task", "T1", "no-own-row.md")
        if r.returncode != 1 or "A refund after a partial debit" not in r.stdout:
            failures.append("brief missing its own task's section 7 row should fail:\n" + r.stdout)
        write("no-shared-row.md", good.replace("| A debit twice with one key charges once | | `src/cards.ts` debit() | `cards.test.ts` \"same key\" |\n", ""))
        if gate("brief", "--plan", plan, "--task", "T1", "no-shared-row.md").returncode != 1:
            failures.append("brief missing a section 7 row with an empty Task cell should fail")
        if gate("brief", "--plan", "nowhere.md", "--task", "T1", "good-brief.md").returncode != 2:
            failures.append("brief with a missing plan should exit 2, not crash")
    return 26


EDGE_PLAN = """# Plan — edges

| Field | Value |
| --- | --- |
| Base SHA | `{BASE}` |

## 6. Execution waves

| Wave | Tasks | Exit criteria | **Barrier command** | Checkpoint |
| --- | --- | --- | --- | --- |
| Wave 1 | T1 | flag present | `test -f ../flag` | – |
| 2 (wiring) | T2 | – | `grep -q "export" src/a.ts`, `CI=1 printenv CI` | – |
| 3 | T3 | – | `touch gen.txt` | – |
| 4 | T4 | – | `true` | – |
"""


def barrier_edges(failures):
    """The ways a barrier could read as met when it isn't: a later failure, wave ids spelled another way,
    a run from a package folder, a command that writes files, no usable Base SHA."""
    with tempfile.TemporaryDirectory() as tmp:
        repo = os.path.join(tmp, "app")
        os.makedirs(os.path.join(repo, "src"))
        os.makedirs(os.path.join(repo, "packages", "web"))
        os.makedirs(os.path.join(repo, "packages", "api"))
        os.makedirs(os.path.join(repo, "docs", "plans"))
        env = dict(os.environ, GIT_AUTHOR_NAME="fixture", GIT_AUTHOR_EMAIL="f@example.com",
                   GIT_COMMITTER_NAME="fixture", GIT_COMMITTER_EMAIL="f@example.com")
        plan = os.path.join(repo, "docs", "plans", "edges.md")

        def write(rel, text):
            with open(os.path.join(repo, rel), "w") as fh:
                fh.write(text)

        def commit(msg):
            run(["git", "add", "-A"], cwd=repo, env=env)
            run(["git", "commit", "-q", "-m", msg], cwd=repo, env=env)

        def gate(*args, cwd=repo):
            return run([sys.executable, SCRIPT] + list(args), cwd=cwd)

        run(["git", "init", "-q", "-b", "main"], cwd=repo)
        write("src/a.ts", "export {}\n")
        write("packages/web/x.ts", "1\n")
        write("packages/api/y.ts", "1\n")
        commit("base")
        base = run(["git", "rev-parse", "HEAD"], cwd=repo).stdout.strip()
        write("docs/plans/edges.md", EDGE_PLAN.replace("{BASE}", base))
        flag = os.path.join(tmp, "flag")

        # A pass, then a failure of the same command on the same tree: not met.
        open(flag, "w").close()
        if gate("barrier", "--plan", plan, "--wave", "1", "--", "test", "-f", "../flag").returncode != 0:
            failures.append("barrier: 'Wave 1' in the table, --wave 1, flag present: should be met")
        os.remove(flag)
        b = gate("barrier", "--plan", plan, "--wave", "1", "--", "test", "-f", "../flag")
        if b.returncode != 1 or "failed on its last run" not in b.stdout:
            failures.append("barrier met after its last run failed:\n" + b.stdout)
        g = gate("ledger", "--only", "barrier", plan)
        if "failed on its last run" not in g.stdout:
            failures.append("ledger missed a barrier whose last run failed:\n" + g.stdout)

        # Wave ids: '2 (wiring)' is wave 2; a wave not in the table is a usage error.
        if gate("barrier", "--plan", plan, "--wave", "9", "--", "true").returncode != 2:
            failures.append("barrier for a wave the table doesn't have should exit 2")
        b = gate("barrier", "--plan", plan, "--wave", "2", "--", "grep", "-q", "export", "src/a.ts")
        if "isn't one of" in b.stdout:
            failures.append("barrier didn't match a planned command whose quotes the shell removed:\n" + b.stdout)
        b = gate("barrier", "--plan", plan, "--wave", "2", "--", "CI=1", "printenv", "CI")
        if b.returncode != 0:
            failures.append("barrier with an env prefix (wave '2 (wiring)') should be met:\n" + b.stdout + b.stderr)

        # Run from a package folder: an edit elsewhere in the repo still counts.
        write("packages/api/y.ts", "2\n")
        b = gate("barrier", "--plan", plan, "--wave", "2", "--repo", os.path.join(repo, "packages", "web"),
                 "--", "true", cwd=os.path.join(repo, "packages", "web"))
        if b.returncode != 1 or "changed since" not in b.stdout:
            failures.append("barrier run from packages/web missed an edit in packages/api:\n" + b.stdout)

        # A command that writes files isn't met on that run.
        b = gate("barrier", "--plan", plan, "--wave", "3", "--", "touch", "gen.txt")
        if b.returncode != 1 or "changed files (gen.txt)" not in b.stdout:
            failures.append("barrier met although the command wrote gen.txt:\n" + b.stdout)

        # Commits: lines summed over every commit of a wave, files the barrier saw but the commit left out.
        os.remove(os.path.join(repo, "gen.txt"))
        write("src/big.ts", "".join("export const b%d = %d\n" % (i, i) for i in range(600)))
        write("notes.md", "scratch\n")
        if gate("barrier", "--plan", plan, "--wave", "4", "--", "true").returncode != 0:
            failures.append("barrier (wave 4) should be met")
        run(["git", "add", "src/big.ts"], cwd=repo, env=env)
        run(["git", "commit", "-q", "-m", "wave 4: big"], cwd=repo, env=env)
        write("src/a.ts", "export {}\n// lint\n")
        run(["git", "add", "src/a.ts"], cwd=repo, env=env)
        run(["git", "commit", "-q", "-m", "wave 4: fix lint"], cwd=repo, env=env)
        g = gate("ledger", "--only", "barrier", plan)
        if "601 lines added and no review recorded" not in g.stdout:
            failures.append("ledger didn't sum a wave's commits for the review threshold:\n" + g.stdout)
        if "ran with files the commit leaves out: notes.md" not in g.stdout:
            failures.append("ledger misreported a file the barrier saw and the commit left out:\n" + g.stdout)

        # No usable Base SHA: say so instead of skipping every commit check.
        with open(plan) as fh:
            text = fh.read()
        write("docs/plans/edges.md", text.replace(base, "TBD"))
        g = gate("ledger", "--only", "barrier", plan)
        if "Base SHA is missing" not in g.stdout:
            failures.append("ledger skipped the commit checks silently with no Base SHA:\n" + g.stdout)
        g = gate("ledger", "--only", "barrier", "--repo", tmp, plan)
        if "isn't inside a git repository" not in g.stdout:
            failures.append("ledger with --repo outside any repository should say so:\n" + g.stdout)
    return 12


LEDGER_EDGES = """# Fix rounds

| ID | Severity | Mechanism | Path and scenario | Proof | Read by | State |
| --- | --- | --- | --- | --- | --- | --- |
| R1-N1 | nit | naming | `a` reads oddly | renamed | second reader | fixed |
| R2-N2 | nit | naming | `b` reads oddly | renamed | second reader | fixed |
| R1-S1 | should-fix | retry copy | wording | | | accepted by owner |
| R2-S2 | should-fix | retry copy | wording | | | accepted by owner |

## 7. Lifecycle matrix, as rows

| Mechanism | State | Record it must leave | Built at | Test |
| --- | --- | --- | --- | --- |
| Stop | running | stopped row | not built | not built |
"""


def ledger_edges(failures):
    """Nits and accepted rows don't make a family; a lifecycle matrix written as rows isn't a finding ledger."""
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "rounds.md")
        with open(path, "w") as fh:
            fh.write(LEDGER_EDGES)
        g = run([sys.executable, SCRIPT, "ledger", "--repo", tmp, path])
        if "[repeat family]" in g.stdout:
            failures.append("ledger made a family of nits or accepted rows:\n" + g.stdout)
        if "state: running" in g.stdout or "no code" not in g.stdout:
            failures.append("ledger read a lifecycle matrix as a finding ledger:\n" + g.stdout)
    return 2


DESIGN_LEDGER = """# Findings

| ID | Severity | Origin | Mechanism | Path and scenario | Proof | Read by | State |
| --- | --- | --- | --- | --- | --- | --- | --- |
| R1-M1 | must-fix | build | price format | `1,000` reads as 1 | red before | R2 | fixed |
| R2-M1a | must-fix | fix round 1 | price format | `1.000` reads as 1 | red before | R3 | fixed |
| R2-S1 | should-fix | build | receipts | two totals | red before | R3 | fixed |
| R2-N1 | note | build | price format | a space is dropped | | | accepted: coordinator, rare |
| R2-N2 | note | build | receipts | wording | | | accepted: coordinator, rare |
"""
CITED_SPEC = """# Shop spec

| Id | Rule |
| --- | --- |
| S4 | A refused card keeps the cart. The message names the card. |
| S40 | Another rule nobody cited here. |

- **S9**: Totals update while typing.
  The old total stays until the
  new one lands.

## 7.2 Keyboard

Return places the order. Escape closes the sheet; focus goes back to the button.

## 7.3 Print

Receipts print in black and white.
"""


def designs_cites_and_logs(failures):
    """A repeated must-fix needs a design row; trace --cites wants every sentence quoted; suite --log reads warnings;
    brief wants the platform tag on a task that calls page-lifecycle APIs."""
    with tempfile.TemporaryDirectory() as tmp:
        def write(name, text):
            path = os.path.join(tmp, name)
            with open(path, "w") as fh:
                fh.write(text)
            return path

        def expect(label, got, code, must=(), must_not=()):
            bad = [m for m in must if m not in got.stdout] + ["not " + m for m in must_not if m in got.stdout]
            if got.returncode != code or bad:
                failures.append("%s: exit %d, wanted %d, %s:\n%s" % (label, got.returncode, code, bad, got.stdout + got.stderr))

        def ledger(text):
            return run([sys.executable, SCRIPT, "ledger", "--repo", tmp, write("f.md", text)])

        expect("repeat with no design", ledger(DESIGN_LEDGER), 1,
               ["price format: no design row answers R1-M1, R2-M1", "R2-N1: accepted as a note", "R1: 0 of 1", "R2: 1 of 2"],
               ["R2-N2:"])
        settled = DESIGN_LEDGER.replace("| note | build | price", "| note | build | labels")
        table = "\n| Mechanism | Answers | Design | Chosen by |\n| --- | --- | --- | --- |\n| price format | %s | %s | owner |\n"
        expect("design for one of two", ledger(settled + table % ("R1-M1", "one parser")), 1, ["no design row answers R2-M1"])
        expect("design row left empty", ledger(settled + table % ("R1-M1, R2-M1a", "")), 1, ["no design row"])
        expect("design for both", ledger(settled + table % ("R1-M1, R2-M1a", "one parser")), 0, ["ok:"], ["no design row"])

        spec = write("shop-spec.md", CITED_SPEC)
        plan = ("| ID | Goal | Owned files | Risk |\n| --- | --- | --- | --- |\n| T1 | x | `src/shop/cart.ts` | state |\n\n"
                "| Decision | Task |\n| --- | --- |\n| \"A refused card keeps the cart\" | T1 |\n"
                "| \"The old total stays until the new one lands.\" | T1 |\n| shop-spec.md:5 | T1 |\n")
        cites = ["trace", "--cites", "S4,S9", "--cites", "7.2", "--plan", write("plan.md", plan), spec]
        expect("trace --cites", run([sys.executable, SCRIPT] + cites), 1,
               ["shop-spec.md:5  The message names", "shop-spec.md:8  Totals update", "Return places", "Escape closes", "focus goes"],
               ["A refused card keeps", "The old total", "Another rule", "black and white", "NOT FOUND"])
        write("plan.md", plan + "".join("| %s | T1 |\n" % q for q in (
            "The message names the card", "Totals update while typing", "Return places the order", "Escape closes the sheet",
            "focus goes back to the button")))
        expect("trace --cites, all quoted", run([sys.executable, SCRIPT] + cites), 0)
        expect("trace --cites, unknown id", run([sys.executable, SCRIPT, "trace", "--cites", "S77"] + cites[-3:]), 1, ["NOT FOUND S77"])

        warn = "stderr | cart.test.tsx\n\x1b[31mEncountered two children with the same key, `%d`\x1b[0m\n"
        clean = os.path.join(HERE, "reports", "clean-run.json")
        log, old = write("run.log", warn % 7 + warn % 9 + "all good\n"), write("base.log", warn % 3)
        expect("suite --log", run([sys.executable, SCRIPT, "suite", clean, "--log", log]), 1, ["[warnings]", "2x Encountered"], ["all good"])
        expect("suite --baseline-log", run([sys.executable, SCRIPT, "suite", clean, "--log", log, "--baseline-log", old]), 0, ["ok:"])

        os.makedirs(os.path.join(tmp, "src", "shop"))
        write("src/shop/cart.ts", "addEventListener('pagehide', save)\n")
        brief = [sys.executable, SCRIPT, "brief", "--repo", tmp, "--task", "T1", write("brief.md", "src/shop/cart.ts\n"), "--plan"]
        expect("brief, untagged platform", run(brief + [write("plan.md", plan)]), 1, ["the task uses pagehide"])
        expect("brief, tagged platform", run(brief + [write("plan.md", plan.replace("| state |", "| state, platform |"))]), 1,
               [], ["the task uses"])
    return 11


def same_second_edit(failures):
    """git compares whole seconds, so an edit that keeps a file's size, made in the second it was staged, is only
    seen while the index keeps its own timestamp. barrier hashes a copy of the index, which has to keep it too."""
    with tempfile.TemporaryDirectory() as tmp:
        repo, plan = os.path.join(tmp, "shop"), os.path.join(tmp, "plan.md")
        os.makedirs(repo)
        with open(plan, "w") as fh:
            fh.write("| Wave | Barrier command |\n| --- | --- |\n| 1 | `true` |\n")
        run(["git", "init", "-q", "-b", "main"], cwd=repo)
        time.sleep(1 - time.time() % 1)  # stage and edit inside one second
        for text in ("1\n", "2\n"):
            with open(os.path.join(repo, "a.ts"), "w") as fh:
                fh.write(text)
            if text == "1\n":
                run(["git", "add", "-A"], cwd=repo)
        time.sleep(1.1)
        b = run([sys.executable, SCRIPT, "barrier", "--plan", plan, "--wave", "1", "--", "true"], cwd=repo)
        run(["git", "add", "-A"], cwd=repo)
        tree = run(["git", "write-tree"], cwd=repo).stdout.strip()
        if not tree or "on tree %s" % tree[:12] not in b.stdout:
            failures.append("barrier hashed a stale tree after a same-second edit, expected %s:\n%s" % (tree[:12], b.stdout))
    return 1


def main():
    failures = []
    gate_checks = barrier_and_brief(failures) + barrier_edges(failures) + ledger_edges(failures) + trace_notes_and_reviews(failures) \
        + same_second_edit(failures) + designs_cites_and_logs(failures)
    with tempfile.TemporaryDirectory() as tmp:
        repo = os.path.join(tmp, "fixture")
        os.mkdir(repo)
        git_env = dict(os.environ, GIT_AUTHOR_NAME="fixture", GIT_AUTHOR_EMAIL="f@example.com",
                       GIT_COMMITTER_NAME="fixture", GIT_COMMITTER_EMAIL="f@example.com")
        run(["git", "init", "-q", "-b", "main"], cwd=repo)
        patches = sorted(os.path.join(HERE, "fixture", p) for p in os.listdir(os.path.join(HERE, "fixture")))
        r = run(["git", "am", "-q"] + patches[:1], cwd=repo, env=git_env)
        if r.returncode:
            print("git am (base) failed:", r.stderr)
            return 2
        run(["git", "checkout", "-q", "-b", "feature"], cwd=repo)
        r = run(["git", "am", "-q"] + patches[1:], cwd=repo, env=git_env)
        if r.returncode:
            print("git am (feature) failed:", r.stderr)
            return 2

        w = run([sys.executable, SCRIPT, "wiring", "--repo", repo, "--base", "main"])
        for s in WIRING_MUST:
            if s not in w.stdout:
                failures.append("wiring missed: " + s)
        for s in WIRING_MUST_NOT:
            if ("  %s —" % s) in w.stdout:
                failures.append("wiring false positive: " + s)
        if w.returncode != 1:
            failures.append("wiring exit %d, expected 1" % w.returncode)

        h = run([sys.executable, SCRIPT, "hygiene", "--repo", repo, "--base", "main"])
        for header, anchor in HYGIENE_MUST:
            if anchor not in section(h.stdout, header):
                failures.append("hygiene missed %s at %s" % (header, anchor))
        for header in HYGIENE_MUST_NOT:
            if header in h.stdout:
                failures.append("hygiene false positive: " + header)

        # Mid-wave self-check: an agent's new files are untracked, and --paths limits the
        # report to the files it owns.
        run(["git", "checkout", "-q", "main"], cwd=repo)
        run(["git", "checkout", "-q", "feature", "--", "src/drivers", "src/webhooks"], cwd=repo)
        run(["git", "reset", "-q"], cwd=repo)
        own = run([sys.executable, SCRIPT, "hygiene", "--repo", repo, "--base", "main",
                   "--worktree", "--paths", "src/drivers"])
        if "src/drivers/authorize.ts:8" not in section(own.stdout, "[unordered-limit-1]"):
            failures.append("worktree --paths missed the untracked owned file's lead")
        if "src/webhooks/" in own.stdout:
            failures.append("worktree --paths reported a file outside the owned paths")
        ownw = run([sys.executable, SCRIPT, "wiring", "--repo", repo, "--base", "main",
                    "--worktree", "--paths", "src/drivers"])
        if "src/drivers/socket.ts:8  registerSocket" not in ownw.stdout or "src/webhooks/" in ownw.stdout:
            failures.append("worktree --paths wiring wrong:\n" + ownw.stdout)

    reports = os.path.join(HERE, "reports")
    env = dict(os.environ)
    env.pop("QG_TEST_REQUIRED_VAR", None)
    s = run([sys.executable, SCRIPT, "suite", os.path.join(reports, "red-run.xml"),
             "--baseline", os.path.join(reports, "baseline.json"),
             "--require-env", "QG_TEST_REQUIRED_VAR"], env=env)
    for header in ("[failed]", "[skipped]", "[near-zero-time suites]", "[count-drop]", "[missing-env]"):
        if header not in s.stdout:
            failures.append("suite missed " + header)
    if "test/leader.test.ts (2 tests)" not in s.stdout:
        failures.append("suite missed the 0 ms leader suite")
    if "test/math.test.ts" in section(s.stdout, "[near-zero-time"):
        failures.append("suite flagged a single fast unit test (below --min-suite)")
    if s.returncode != 1:
        failures.append("suite (red) exit %d, expected 1" % s.returncode)
    ok = run([sys.executable, SCRIPT, "suite", os.path.join(reports, "clean-run.json")])
    if ok.returncode != 0:
        failures.append("suite (clean) exit %d, expected 0:\n%s" % (ok.returncode, ok.stdout))

    # A report that can't be read, or that declares XML entities (a "billion laughs" file),
    # fails the gate even next to a clean one. HTML quoted in a failure message is fine.
    case = '<testsuite><testcase name="%s" time="1"><failure><![CDATA[<!DOCTYPE html>]]></failure></testcase>'
    for label, xml, want in (
            ("entity", '<!DOCTYPE x [<!ENTITY a "ha">]>' + case % "&a;" + "</testsuite>", "declares the XML entity 'a'"),
            ("cut-off", case % "t", "can't read"),
            ("quoted HTML", case % "t" + "</testsuite>", "1 failed")):
        with tempfile.TemporaryDirectory() as tmp:
            report = os.path.join(tmp, "report.xml")
            with open(report, "w") as fh:
                fh.write(xml)
            r = run([sys.executable, SCRIPT, "suite", report, os.path.join(reports, "clean-run.json")])
        if r.returncode != 1 or want not in r.stdout:
            failures.append("suite (%s report) exit %d, expected 1 and %r:\n%s" % (label, r.returncode, want, r.stdout + r.stderr))

    facts_and_deferral(failures)

    ledgers = os.path.join(HERE, "ledgers")
    g = run([sys.executable, SCRIPT, "ledger", os.path.join(ledgers, "open.md"), "--repo", ledgers])
    for line in LEDGER_MUST:
        if line not in g.stdout:
            failures.append("ledger missed: " + line)
    for word in LEDGER_MUST_NOT:
        if word in g.stdout:
            failures.append("ledger false positive: " + word)
    if g.returncode != 1:
        failures.append("ledger (open) exit %d, expected 1" % g.returncode)
    done = run([sys.executable, SCRIPT, "ledger", os.path.join(ledgers, "closed.md"), "--repo", ledgers])
    if done.returncode != 0 or "2 decision, 2 finding" not in done.stdout:
        failures.append("ledger (closed) exit %d, expected 0:\n%s" % (done.returncode, done.stdout))
    if run([sys.executable, SCRIPT, "ledger", os.path.join(HERE, "..", "README.md")]).returncode != 1:
        failures.append("ledger passed a file that holds no ledger")

    if failures:
        print("FAIL")
        for f in failures:
            print("  - " + f)
        return 1
    print("ok: %d wiring, %d hygiene, 3 worktree/--paths, 10 suite, %d ledger, %d barrier and brief expectations hold"
          % (len(WIRING_MUST) + len(WIRING_MUST_NOT), len(HYGIENE_MUST) + len(HYGIENE_MUST_NOT),
             len(LEDGER_MUST) + len(LEDGER_MUST_NOT) + 8, gate_checks))
    return 0


if __name__ == "__main__":
    sys.exit(main())
