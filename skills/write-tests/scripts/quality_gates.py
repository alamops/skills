#!/usr/bin/env python3
"""Mechanical quality gates for a change: wiring, diff hygiene, test-run sanity, open ledgers.

Shared by the alamops code-review, implement, execute-plan, test-loop and write-tests
skills. Every copy under skills/*/scripts/ must stay byte-identical; edit the one in
skills/code-review/scripts/ and run tools/sync_shared_scripts.py.

Subcommands
  wiring   New exports, routes and config keys in BASE...HEAD that nothing in production
           reaches (only their own file, re-export barrels, or tests use them).
  hygiene  Patterns in the added lines that reviews keep finding: deferral markers, local
           paths cited as specs, focused/skipped tests, silent test guards, fail-open secret
           checks, non-constant-time signature compares, floating promises, overlapping
           async intervals, unordered LIMIT 1, swallowed errors, env reads outside config,
           comments that hand work to someone else or note a departure from the spec,
           literals duplicating config defaults, and commit-message/diff-size mismatches.
  suite    Reads JUnit XML and/or Jest/Vitest JSON reports and flags a green run that
           didn't really run: failures, skips, suites whose tests all took ~0 ms, a test
           count that dropped against a baseline report, and missing required env vars.
           --log reads the run's saved output for warnings a green run hides (duplicate
           keys, updates outside act, unhandled rejections); --baseline-log drops old ones.
  ledger   Reads the markdown ledgers a plan or fix round keeps and lists every row that
           isn't closed: findings still open, partial, or "fixed" with no proof or no second
           reader; pinned decisions or table rows with no code or test behind them; planned
           cases not done; waves whose planned barrier failed or never ran on its last run,
           whose commit holds changes the barrier didn't run on, or whose commits added
           over 500 lines with no review; a Base SHA it can't use. A mechanism with
           must-fixes in more than one review stays open until a design table
           (| Mechanism | Answers | Design | Chosen by |) names all of them, and a note
           accepted beside a must-fix in its mechanism is open too. Also names each
           mechanism with should-fix or worse findings in more than one review, and, from
           an Origin column, how many each review's fixes made. --only barrier checks one kind.
  barrier  Runs one barrier command for a wave, records the command, exit code, last line
           and working-tree hash in the plan's barrier log, and exits 0 only when the last
           run of every command the plan's waves table names for that wave passed on this
           tree, and the command changed no files. A wave not in the table, or a wave with
           no command in backticks, is a usage error (exit 2).
  brief    Checks an agent's brief before it is sent: it names the build-rules file and
           the sections for the task's risk tags, lists the task's owned files, carries
           the plan's section 7 (its prose and every table row, except rows whose Task
           column names only other tasks), and names the self-check. Flags a task that
           calls page-lifecycle, history or clipboard APIs without the platform tag.
  trace    Lists the spec's table rows and list items that name a path the plan's tasks own
           (the file, its folder, or something beside it) and that no table row in the plan
           cites as <spec file>:<line> or quotes. Entries inside code fences aren't read.
           --cites S4,S9 also lists each sentence of those spec rows, items or sections
           that no plan table row quotes.

Output is plain text grouped by check, with path:line anchors. These are LEADS, not
verdicts: every hit needs a human or model to confirm it against the code. Heuristics are
tuned for TypeScript/JavaScript, Python and Go.

Exit status: 0 = nothing flagged, 1 = something flagged, 2 = usage or git error.
Python 3.9+, standard library only.
"""

import argparse
import fnmatch
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from collections import defaultdict
from xml.parsers import expat

CODE_EXT = {".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".py", ".go"}
TEST_PATH = re.compile(
    r"(^|/)(test|tests|__tests__|spec|specs|e2e|fixtures?|__mocks__)(/|$)"
    r"|\.(test|spec)\.[a-z]+$|_test\.(py|go)$|(^|/)test_[^/]*\.py$|(^|/)conftest\.py$"
)
BARREL = re.compile(r"(^|/)(index\.(ts|tsx|js|mjs|cjs)|__init__\.py)$")
ENTRY_NAME = re.compile(
    r"(^|/)(main|index|server|app|cli|composition|bootstrap|worker|handler|lambda|wsgi|asgi|manage|__main__)\.[a-z]+$"
    r"|(^|/)cmd/[^/]+/main\.go$"
)
CONFIG_PATH = re.compile(r"(^|/)(config|configuration|settings|env)(\.[a-z]+|/)", re.I)


def is_test(path):
    return bool(TEST_PATH.search(path))


def ext(path):
    return os.path.splitext(path)[1].lower()


# ---------------------------------------------------------------- git helpers

def git(repo, *args, check=True):
    proc = subprocess.run(["git", "-C", repo] + list(args), capture_output=True, text=True)
    if check and proc.returncode != 0:
        sys.stderr.write("git %s failed: %s\n" % (" ".join(args), proc.stderr.strip()))
        sys.exit(2)
    return proc.stdout


def resolve_base(repo, base):
    if base:
        return git(repo, "merge-base", base, "HEAD").strip() or base
    for cand in ("origin/main", "origin/master", "main", "master"):
        out = subprocess.run(["git", "-C", repo, "merge-base", cand, "HEAD"], capture_output=True, text=True)
        if out.returncode == 0 and out.stdout.strip():
            return out.stdout.strip()
    sys.stderr.write("could not find a base; pass --base\n")
    sys.exit(2)


def added_lines(repo, base, head):
    """Yield (path, lineno, text) for every added line in base...head (plus worktree if head is None)."""
    args = ["diff", "--unified=0", "--no-color", "--no-ext-diff"]
    args += [base + "..." + head] if head else [base]
    out = git(repo, *args)
    path, lineno = None, 0
    for raw in out.splitlines():
        if raw.startswith("+++ "):
            p = raw[4:]
            path = None if p == "/dev/null" else (p[2:] if p.startswith("b/") else p)
        elif raw.startswith("@@"):
            m = re.search(r"\+(\d+)(?:,(\d+))?", raw)
            lineno = int(m.group(1)) if m else 0
        elif raw.startswith("+") and not raw.startswith("+++") and path:
            yield path, lineno, raw[1:]
            lineno += 1
    if head is None:  # worktree mode: new files stay untracked until committed
        for path in untracked(repo):
            try:
                with open(os.path.join(repo, path), errors="replace") as fh:
                    for i, line in enumerate(fh, 1):
                        yield path, i, line.rstrip("\n")
            except OSError:
                pass


def untracked(repo):
    return [f for f in git(repo, "ls-files", "--others", "--exclude-standard").splitlines() if f]


def in_scope(path, paths):
    """True when no --paths filter was given, or path matches one (file, directory prefix, or glob)."""
    if not paths:
        return True
    for p in paths:
        p = p.rstrip("/")
        if path == p or path.startswith(p + "/") or fnmatch.fnmatch(path, p):
            return True
    return False


def files_at(repo, ref):
    return set(git(repo, "ls-tree", "-r", "--name-only", ref).splitlines())


def changed_files(repo, base, head):
    args = ["diff", "--name-only", base + "..." + head] if head else ["diff", "--name-only", base]
    files = [f for f in git(repo, *args).splitlines() if f]
    return files + (untracked(repo) if head is None else [])


# ---------------------------------------------------------------- wiring

EXPORT_PATTERNS = {
    "js": [
        re.compile(r"^\s*export\s+(?:default\s+)?(?:async\s+)?function\s*\*?\s*([A-Za-z_$][\w$]*)"),
        re.compile(r"^\s*export\s+(?:default\s+)?(?:abstract\s+)?class\s+([A-Za-z_$][\w$]*)"),
        re.compile(r"^\s*export\s+(?:const|let|var)\s+([A-Za-z_$][\w$]*)"),
    ],
    "py": [re.compile(r"^(?:async\s+)?def\s+([A-Za-z]\w*)\s*\("), re.compile(r"^class\s+([A-Za-z]\w*)")],
    "go": [re.compile(r"^func\s+(?:\([^)]*\)\s*)?([A-Z]\w*)\s*\("), re.compile(r"^type\s+([A-Z]\w*)\s")],
}
JS_EXPORT_LIST = re.compile(r"^\s*export\s*\{([^}]*)\}\s*(?:;|$)")
REEXPORT = re.compile(r"^\s*export\s+(?:\*|\{[^}]*\})\s+from\s")
# a symbol mentioned only inside type positions is still "used", so we don't special-case types


def lang_of(path):
    e = ext(path)
    if e in (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs"):
        return "js"
    if e == ".py":
        return "py"
    if e == ".go":
        return "go"
    return None


def new_exports(repo, base, head, paths=None):
    found = []  # (symbol, path, line)
    for path, ln, text in added_lines(repo, base, head):
        lang = lang_of(path)
        if not lang or is_test(path) or not in_scope(path, paths):
            continue
        for pat in EXPORT_PATTERNS[lang]:
            m = pat.match(text)
            if m and not m.group(1).startswith("_"):
                found.append((m.group(1), path, ln))
                break
        else:
            if lang == "js":
                m = JS_EXPORT_LIST.match(text)
                if m and not REEXPORT.match(text):
                    for part in m.group(1).split(","):
                        name = part.strip().split(" as ")[-1].strip()
                        if name and name != "default" and re.match(r"^[A-Za-z_$][\w$]*$", name):
                            found.append((name, path, ln))
    return found


_BARREL_CACHE = {}


def reexports(repo, head, path, sym):
    """True if the barrel file only re-exports sym (export {...} from / from .x import ...)."""
    key = (head, path)
    if key not in _BARREL_CACHE:
        if head:
            text = git(repo, "show", "%s:%s" % (head, path), check=False)
        else:
            try:
                with open(os.path.join(repo, path), errors="replace") as fh:
                    text = fh.read()
            except OSError:
                text = ""
        names = set()
        for m in re.finditer(r"export\s*(?:type\s*)?\{([^}]*)\}\s*from\s", text, re.S):
            for part in m.group(1).split(","):
                part = part.strip()
                if part:
                    names.update(x.strip() for x in part.replace(" as ", " ").split())
        for m in re.finditer(r"^\s*from\s+\.[\w.]*\s+import\s+\(?([^)\n]*(?:\n[^)]*)?)\)?", text, re.M):
            names.update(x.strip() for x in re.split(r"[,\s]+", m.group(1).replace(" as ", " ")) if x.strip())
        _BARREL_CACHE[key] = names
    return sym in _BARREL_CACHE[key]


def references(repo, symbol, worktree=False):
    extra = ["--untracked"] if worktree else []
    out = git(repo, "grep", "-n", "-w", "--no-color", "-I", *extra, "-e", symbol, "--", ".", check=False)
    refs = []
    for line in out.splitlines():
        parts = line.split(":", 2)
        if len(parts) == 3 and ext(parts[0]) in CODE_EXT:
            refs.append((parts[0], int(parts[1]), parts[2]))
    return refs


def cmd_wiring(a):
    repo = a.repo
    base = resolve_base(repo, a.base)
    head = None if a.worktree else a.head
    base_files = files_at(repo, base)
    exports = new_exports(repo, base, head, a.paths)
    if a.max_symbols and len(exports) > a.max_symbols:
        sys.stderr.write("note: %d new exports; checking the first %d (raise --max-symbols)\n"
                         % (len(exports), a.max_symbols))
        exports = exports[: a.max_symbols]

    by_symbol = {}
    internal = set()
    for sym, path, ln in exports:
        prod, tests, barrels = set(), set(), set()
        for rpath, rln, rtext in references(repo, sym, head is None):
            if rpath == path:
                if rln != ln:
                    internal.add((sym, path, ln))
                continue
            if is_test(rpath):
                tests.add(rpath)
            elif BARREL.search(rpath) and reexports(repo, head, rpath, sym):
                barrels.add(rpath)
            else:
                prod.add(rpath)
        by_symbol[(sym, path, ln)] = (prod, tests, barrels)

    # File-level liveness fixed point: a file is live if it existed at BASE (assumed reachable),
    # looks like an entry point, or is referenced from a live file through a symbol it exports.
    live = set(f for f in base_files)
    changed = changed_files(repo, base, head)
    for f in changed:
        if ENTRY_NAME.search(f) and not is_test(f):
            live.add(f)
    wired = set()
    progress = True
    while progress:
        progress = False
        for key, (prod, _t, _b) in by_symbol.items():
            if key in wired:
                continue
            if any(p in live for p in prod) or (key in internal and key[1] in live):
                wired.add(key)
                if key[1] not in live:
                    live.add(key[1])
                progress = True

    flagged = [(k, v) for k, v in by_symbol.items() if k not in wired]
    cfg = [c for c in config_keys_unread(repo, base, head) if in_scope(c[0], a.paths)]

    print("wiring: %d new exports in %s...%s, %d not reached from production"
          % (len(by_symbol), base[:10], (head or "WORKTREE")[:10], len(flagged)))
    print("(liveness assumes every file that existed at the base is reachable; entry points matched by name)")
    for (sym, path, ln), (prod, tests, barrels) in sorted(flagged, key=lambda x: (x[0][1], x[0][2])):
        if not prod and not tests and key_internal(sym, path, ln, internal):
            why = "used only inside its own file, and nothing in production reaches that file"
        elif not prod and not tests:
            why = "no references anywhere"
        elif not prod:
            why = "used only by tests (%s)" % ", ".join(sorted(tests)[:3])
        else:
            why = "used only by files that are themselves unreached: %s" % ", ".join(sorted(prod)[:3])
        if barrels:
            why += "; re-exported by %s" % ", ".join(sorted(barrels)[:2])
        print("  UNWIRED %s:%d  %s — %s" % (path, ln, sym, why))
    if cfg:
        print("config keys added and never read outside the config module (heuristic):")
        for path, ln, key in cfg:
            print("  UNREAD  %s:%d  %s" % (path, ln, key))
    return 1 if (flagged or cfg) else 0


def key_internal(sym, path, ln, internal):
    return (sym, path, ln) in internal


CFG_FIELD = re.compile(r"^\s*([a-z_][A-Za-z0-9_]*)\s*[:=]\s*(?!.*=>).*?(\b(env|environ|getenv)\b.*|\.\s*[A-Z][A-Z0-9_]{2,}\b.*|['\"][A-Z][A-Z0-9_]{2,}['\"].*)$")


def config_keys_unread(repo, base, head):
    out = []
    for path, ln, text in added_lines(repo, base, head):
        if is_test(path) or not CONFIG_PATH.search(path) or not lang_of(path):
            continue
        m = CFG_FIELD.match(text)
        if not m:
            continue
        key = m.group(1)
        if key in ("env", "environ", "return", "const", "let", "var"):
            continue
        used = False
        for rpath, _rln, rtext in references(repo, key):
            if rpath == path or is_test(rpath):
                continue
            if re.search(r"[.\[]\s*['\"]?" + re.escape(key) + r"\b", rtext) or re.search(r"\{[^}]*\b" + re.escape(key) + r"\b[^}]*\}\s*=", rtext):
                used = True
                break
        if not used:
            out.append((path, ln, key))
    return out


# ---------------------------------------------------------------- hygiene

def H(name, pattern, where="any", flags=0, why=""):
    return {"name": name, "re": re.compile(pattern, flags), "where": where, "why": why}


HYGIENE = [
    H("deferral-marker", r"\b(TODO|FIXME|XXX|HACK)\b", "any",
      why="unfinished work left in the diff; finish it or disposition it in the plan's ledger"),
    H("placeholder", r"not\s+implemented|NotImplementedError|unimplemented!\(|todo!\(|throw\s+new\s+Error\(\s*['\"]stub", "code",
      re.I, "a stub standing in for real behavior"),
    H("local-path", r"(/Users/[A-Za-z0-9._-]+/|/home/[A-Za-z0-9._-]+/|[A-Z]:\\\\Users\\\\)", "any",
      why="a path on someone's machine; nobody else can open it — commit the document and cite a repo path"),
    H("chat-link", r"(claude\.ai/(chat|share|artifact|public)|chatgpt\.com/(share|c/)|chat\.openai\.com)", "any",
      re.I, "a chat or artifact link cited as a source; commit the content to the repo"),
    H("focused-or-skipped-test", r"(\.(only|skip)\s*\(|\bx(it|describe|test)\s*\(|\bf(it|describe)\s*\(|@pytest\.mark\.skip|\bt\.Skip\()", "test",
      why="a focused or skipped test changes what the suite runs"),
    H("silent-test-guard", r"if\s*\(?\s*(!|not\s+)\s*((process\.env|os\.environ|os\.getenv)[^)\n]*|\w*(url|dsn|conn\w*|database\w*|db\w*|redis\w*|endpoint)\b)\s*\)?\s*:?\s*\{?\s*return\b", "test",
      re.I, 
"returns early when a service/env is missing, so the test passes without running; skip loudly and fail under CI"),
    H("sleep-in-test", r"(\bsleep\s*\(|time\.sleep\s*\(|setTimeout\s*\([^,]*,\s*\d{3,}|waitForTimeout\s*\(\s*\d{3,})", "test",
      why="sleep-then-assert flakes and can pass without proving anything; wait for a condition"),
    H("fail-open-secret", r"if\s*\(?\s*(!|not\s+)\s*[\w.]*(secret|key|token|password)\w*\s*\)?\s*:?\s*\{?\s*return\s+(true|True)\b", "code",
      re.I, "a missing secret disables the check instead of refusing"),
    H("non-constant-time-compare", r"\b[\w.\]\['\"-]*(sig|signature|hmac|digest|secret|token)[\w\]'\"]*\s*(===|!==|==|!=)\s*[\w.]+|[\w.\]\['\"-]+\s*(===|!==|==|!=)\s*[\w.]*(sig|signature|hmac|digest|secret)\w*\b",
      "code", re.I, "compare secrets with timingSafeEqual / hmac.compare_digest"),
    H("floating-promise", r"^\s*void\s+(\(\s*async\b|[A-Za-z_$][\w$.]*\s*\()", "code",
      why="a promise nobody awaits or catches; an error ends the loop and, in Node, the process"),
    H("async-interval", r"setInterval\s*\(\s*(async\b|\(\)\s*=>\s*\{?\s*$|\(\)\s*=>\s*\{?\s*void\b)", "code",
      why="overlapping runs when one is slow, and an unhandled rejection if it throws; guard in-flight and catch"),
    H("unordered-limit-1", r"\blimit\s+1\b", "code", re.I,
      "LIMIT 1 without ORDER BY (and a full key) returns an arbitrary row"),
    H("swallowed-error", r"(catch\s*(\([^)]*\))?\s*\{\s*\}|except[^:\n]*:\s*pass\b)", "code",
      why="an error is swallowed; the failure becomes invisible"),
    H("env-outside-config", r"(process\.env\b|os\.environ\b|os\.getenv\s*\(|Deno\.env\.get)", "code-nonconfig",
      why="configuration read outside the config module: unvalidated and invisible to config tests"),
    H("handoff-comment", r"\bthe\s+[\w-]+(\s+[\w-]+)?\s+(feature|slice|ticket|team|epic|milestone)\s+(adds|wires|owns|builds|handles|provides|will)\b"
      r"|\b(wired|added|built|handled|supplied)\s+(up\s+)?(by|in)\s+(the|a|an|another)\s+([\w-]+\s+){0,2}(feature|slice|ticket|wave|pr|task)\b"
      r"|\b(in|by)\s+a\s+(later|future|follow-?up)\s+(slice|ticket|wave|pr|task|change)\b|\bnot\s+(wired|built)\s+(up\s+)?yet\b", "comment",
      re.I, "a comment hands work to someone else, which is a TODO in prose; build it, or give it a row in the plan's section 9"),
    H("departure-note", r"\bfor now\b|\bpending\s+(design|product|owner|confirmation|approval|sign-?off)\b|\buntil\s+(design|product|the\s+owner)\b"
      r"|\bdepart(s|ure)?\s+from\s+the\b|\b(instead\s+of|differs?\s+from|unlike)\s+the\s+(\w+\s+)?(spec|design|mock-?ups?)\b", "comment-or-doc",
      re.I, "a departure from the spec noted where the owner won't see it; give it a row in the plan's section 8"),
]
# Plans, specs and reviews are where hand-offs and departures belong.
RECORD_PATH = re.compile(r"(^|/)(plans?|specs?|reviews?|adrs?)/", re.I)
COMMENT = re.compile(r"(?://|/\*|<!--|(?:^|\s)#\s|^\s*\*\s)(.*)")


def config_defaults(repo, head):
    """Literal defaults declared in config modules at HEAD (numbers >= 10, strings >= 3 chars)."""
    vals = set()
    ref = head or "HEAD"
    for f in git(repo, "ls-tree", "-r", "--name-only", ref).splitlines():
        if is_test(f) or not CONFIG_PATH.search(f) or not lang_of(f):
            continue
        text = git(repo, "show", "%s:%s" % (ref, f), check=False)
        for m in re.finditer(r"(\?\?|\|\||default\s*=|\.default\(|getenv\([^,]+,|get\([^,]+,)\s*(['\"]?)([\w .:/\[\]-]+)\2", text):
            v = m.group(3).strip()
            if (v.isdigit() and int(v) >= 10) or (not v.isdigit() and len(v) >= 3 and v.lower() not in ("true", "false", "none", "null", "undefined")):
                vals.add(v)
    return vals


def cmd_hygiene(a):
    repo = a.repo
    base = resolve_base(repo, a.base)
    head = None if a.worktree else a.head
    hits = defaultdict(list)
    lines = [l for l in added_lines(repo, base, head) if in_scope(l[0], a.paths)]
    by_file = defaultdict(list)
    for path, ln, text in lines:
        by_file[path].append((ln, text))
    defaults = config_defaults(repo, head) if not a.no_config_literals else set()

    for path, ln, text in lines:
        test = is_test(path)
        code = lang_of(path) is not None
        for chk in HYGIENE:
            w = chk["where"]
            if w == "test" and not test:
                continue
            if w in ("code", "code-nonconfig") and (not code or test):
                continue
            if w == "code-nonconfig" and CONFIG_PATH.search(path):
                continue
            if w in ("comment", "comment-or-doc"):
                doc = w == "comment-or-doc" and ext(path) in (".md", ".mdx")
                note = COMMENT.search(text) if code and not test else None
                if RECORD_PATH.search(path) or not (doc or note) or not chk["re"].search(text if doc else note.group(1)):
                    continue
            if chk["re"].search(text):
                if chk["name"] == "unordered-limit-1":
                    window = " ".join(t for l, t in by_file[path] if ln - 4 <= l <= ln)
                    if re.search(r"order\s+by", window, re.I) or re.search(r"select\s+(1|exists|count)\b", window, re.I):
                        continue
                if chk["name"] == "non-constant-time-compare" and re.search(r"timingSafeEqual|compare_digest|ConstantTimeCompare", text):
                    continue
                hits[chk["name"]].append((path, ln, text.strip()))
        if defaults and code and not test and not CONFIG_PATH.search(path):
            for v in defaults:
                if literal_matches(v, text):
                    hits["literal-duplicates-config-default"].append((path, ln, "%s  [config default %r]" % (text.strip(), v)))
                    break

    whys = {c["name"]: c["why"] for c in HYGIENE}
    whys["literal-duplicates-config-default"] = "a value the config module owns is hard-coded here; config changes won't reach it"
    total = sum(len(v) for v in hits.values())
    print("hygiene: %d lead(s) in added lines of %s...%s" % (total, base[:10], (head or "WORKTREE")[:10]))
    for name in sorted(hits):
        print("[%s] %s" % (name, whys.get(name, "")))
        for path, ln, text in hits[name][: a.max_per_check]:
            print("  %s:%d  %s" % (path, ln, text[:160]))
        if len(hits[name]) > a.max_per_check:
            print("  … %d more" % (len(hits[name]) - a.max_per_check))

    shape = [] if a.paths else commit_shape(repo, base, head)
    if shape:
        print("[commit-shape] commits whose size doesn't fit a narrow subject — check the message describes the content")
        for line in shape:
            print("  " + line)
    return 1 if (total or shape) else 0


TIME_UNIT = r"(ms|s|sec|secs|seconds?|mins?|minutes?|hours?)"
NUMERIC_CONTEXT = r"(timeout|ttl|interval|seconds|secs?|ms|attempts|retries|max\w*|limit|expiry|expires|heartbeat\w*|budget\w*|delay|backoff)"


def literal_matches(v, text):
    """A config default re-typed at a use site. Strings must be distinctive (contain -:[]/_.@);
    numbers only count next to a time unit or a timing/limit name, to keep noise down."""
    if v.isdigit():
        n = re.escape(v)
        return bool(
            re.search(r"(?<![\w.])" + n + r"\s*" + TIME_UNIT + r"\b", text, re.I)
            or re.search(NUMERIC_CONTEXT + r"\w*['\"]?\s*[:=]\s*" + n + r"(?![\w.])", text, re.I)
        )
    if len(v) < 4 or not re.search(r"[-:\[\]/_.@]", v) or v.startswith(("http", "/", ".")):
        return False
    return bool(re.search(r"['\"`]" + re.escape(v) + r"['\"`]", text))


NARROW_SUBJECT = re.compile(r"\b(fix|typo|small|minor|tiny|tweak|nit|bump|cleanup|chore)\b", re.I)


def commit_shape(repo, base, head):
    if not head:
        return []
    out = []
    log = git(repo, "log", "--format=%H%x09%s", "--no-merges", base + ".." + head)
    for row in log.splitlines():
        sha, _, subject = row.partition("\t")
        stat = git(repo, "show", "--shortstat", "--format=", sha)
        m_files = re.search(r"(\d+) files? changed", stat)
        m_ins = re.search(r"(\d+) insertions?", stat)
        files = int(m_files.group(1)) if m_files else 0
        ins = int(m_ins.group(1)) if m_ins else 0
        if (NARROW_SUBJECT.search(subject) and (ins > 800 or files > 25)) or ins > 5000:
            out.append("%s  +%d lines, %d files  %s" % (sha[:8], ins, files, subject[:90]))
    return out


# ---------------------------------------------------------------- suite

def refuse_entity(name, *_):
    raise ValueError("it declares the XML entity %r, which no test report needs" % name)


def parse_junit(path):
    """Test cases from a JUnit XML report.

    Reports can come from someone else's CI run, and older Pythons expand nested entities
    without limit, so a tiny file could exhaust memory. Refusing entity declarations stops
    that before anything expands. A report that can't be read exits 1: skipping it would
    hide its failures behind the other reports.
    """
    cases, stack = [], []

    def start(tag, attrs):
        if tag == "testcase":
            try:
                t = float(attrs.get("time") or 0)
            except ValueError:
                t = 0.0
            cases.append({"suite": attrs.get("file") or attrs.get("classname") or "?",
                          "name": attrs.get("name") or "?", "status": "passed", "time": t})
        elif stack and stack[-1] == "testcase":
            if tag in ("failure", "error"):
                cases[-1]["status"] = "failed"
            elif tag == "skipped" and cases[-1]["status"] == "passed":
                cases[-1]["status"] = "skipped"
        stack.append(tag)

    parser = expat.ParserCreate()
    parser.EntityDeclHandler = refuse_entity
    parser.StartElementHandler = start
    parser.EndElementHandler = lambda tag: stack.pop()
    try:
        with open(path, "rb") as fh:
            parser.ParseFile(fh)
    except (expat.ExpatError, ValueError) as e:
        print("suite: can't read %s: %s" % (path, e))
        sys.exit(1)
    return cases


def parse_json_report(path):
    with open(path) as fh:
        data = json.load(fh)
    cases = []
    for suite in data.get("testResults", []):  # jest / vitest json reporter
        fname = suite.get("name") or suite.get("testFilePath") or "?"
        for t in suite.get("assertionResults", []):
            st = t.get("status", "")
            status = "passed" if st == "passed" else "failed" if st == "failed" else "skipped"
            dur = t.get("duration")
            cases.append({"suite": fname, "name": t.get("fullName") or t.get("title") or "?",
                          "status": status, "time": (dur or 0) / 1000.0})
    return cases


def load_reports(paths):
    cases = []
    for p in paths:
        if p.endswith(".json"):
            cases += parse_json_report(p)
        else:
            cases += parse_junit(p)
    return cases


def cmd_suite(a):
    cases = load_reports(a.reports)
    if not cases:
        print("suite: no test cases found in %s — the run produced no results" % ", ".join(a.reports))
        return 1
    problems = 0
    total = len(cases)
    failed = [c for c in cases if c["status"] == "failed"]
    skipped = [c for c in cases if c["status"] == "skipped"]
    print("suite: %d tests — %d passed, %d failed, %d skipped"
          % (total, total - len(failed) - len(skipped), len(failed), len(skipped)))
    if failed:
        problems += 1
        print("[failed]")
        for c in failed[:30]:
            print("  %s :: %s" % (c["suite"], c["name"]))
    if skipped:
        problems += 1
        print("[skipped] every skip needs a stated reason")
        for c in skipped[:30]:
            print("  %s :: %s" % (c["suite"], c["name"]))
    by_suite = defaultdict(list)
    for c in cases:
        by_suite[c["suite"]].append(c)
    fast = []
    for s, cs in sorted(by_suite.items()):
        ran = [c for c in cs if c["status"] == "passed"]
        if len(ran) >= a.min_suite and all(c["time"] <= a.zero_ms / 1000.0 for c in ran):
            fast.append((s, len(ran)))
    if fast:
        problems += 1
        print("[near-zero-time suites] every passing test took <= %g ms — check they actually ran "
              "(pure unit tests can be this fast; DB/HTTP/integration tests can't)" % a.zero_ms)
        for s, n in fast:
            print("  %s (%d tests)" % (s, n))
    if a.baseline:
        base_cases = load_reports(a.baseline)
        if base_cases and total < len(base_cases):
            problems += 1
            base_suites = set(c["suite"] for c in base_cases)
            gone = sorted(base_suites - set(by_suite))
            print("[count-drop] %d tests now vs %d in the baseline — files may have stopped loading"
                  % (total, len(base_cases)))
            for s in gone[:30]:
                print("  missing suite: %s" % s)
    missing_env = [v for v in (a.require_env or []) if not os.environ.get(v)]
    if missing_env:
        problems += 1
        print("[missing-env] required for this run but unset: %s — layers that need them did not really run"
              % ", ".join(missing_env))
    if a.log:
        try:
            old = run_warnings(a.baseline_log or [])
            new = {k: v for k, v in run_warnings(a.log).items() if k not in old}
        except OSError as e:
            sys.stderr.write("suite: can't read %s: %s\n" % (e.filename, e.strerror))
            return 2
        if new:
            problems += 1
            print("[warnings] printed by a run that may still be green; each is a defect until it's explained")
            for text, n in list(new.values())[:30]:
                print("  %dx %s" % (n, text))
    if a.scan_tests:
        guards = scan_silent_guards(a.scan_tests)
        if guards:
            problems += 1
            print("[silent-test-guard] helpers that return early when a service/env is missing:")
            for g in guards[:30]:
                print("  " + g)
    if not problems:
        print("ok: no failures, skips, near-zero suites, count drop, %smissing env" % ("new warnings, or " if a.log else "or "))
    return 1 if problems else 0


RUN_WARNING = re.compile(
    r"two children with the same key|unique [\"'`]key[\"'`] prop|not wrapped in act\(|^\s*Warning: |\[Vue warn\]"
    r"|unhandled\s*(promise\s*)?rejection|MaxListenersExceededWarning|was never awaited"
    r"|did not exit one second after|worker process has failed to exit", re.I)
ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")


def run_warnings(paths):
    """{warning with its numbers blanked: [first text, count]} for the known warnings in saved run output."""
    out = {}
    for path in paths:
        with open(path, errors="replace") as fh:
            for line in fh:
                text = ANSI.sub("", line).strip()
                if RUN_WARNING.search(text):
                    out.setdefault(re.sub(r"\d+", "#", text)[:160], [text[:160], 0])[1] += 1
    return out


SILENT_GUARD = HYGIENE[5]["re"]


def scan_silent_guards(root):
    out = []
    for dirpath, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in ("node_modules", ".git", "dist", "build", ".venv", "venv")]
        for f in files:
            if ext(f) not in CODE_EXT:
                continue
            p = os.path.join(dirpath, f)
            try:
                with open(p, errors="replace") as fh:
                    for i, line in enumerate(fh, 1):
                        if SILENT_GUARD.search(line):
                            out.append("%s:%d  %s" % (p, i, line.strip()[:140]))
            except OSError:
                pass
    return out


# ---------------------------------------------------------------- ledgers

BLANK = {"", "-", "\u2013", "\u2014", "?", "n/a", "none", "tbd", "todo", "pending", "no", "nobody"}
NOT_CLOSED = re.compile(r"^(not (built|done|started|run|fixed)|open|partial|partly|tbd|todo|pending|waiting|in progress)\b", re.I)
CITED_LINE = re.compile(r"([\w@./\[\]()+-]+\.[A-Za-z]\w*):(\d+)")
SERIOUS = re.compile(r"blocker|must|security|critical|high", re.I)


def md_tables(path, raw=False):
    """Yield (header cells in lower case, [(line number, cells), ...]) for each table in a markdown file.

    Cells lose surrounding spaces, and unless raw, the * and ` around them too."""
    with open(path, errors="replace") as fh:
        lines = fh.read().splitlines()

    def cells(line):
        row = re.sub(r"\\\|", "\0", line.strip()).strip("|").split("|")
        return [c.replace("\0", "|").strip(" " if raw else " *`") for c in row]

    i, fenced = 0, False
    while i < len(lines):
        if lines[i].lstrip().startswith(("```", "~~~")):
            fenced = not fenced
        rule = lines[i + 1].strip() if i + 1 < len(lines) else ""
        if not fenced and lines[i].lstrip().startswith("|") and re.match(r"^\|?\s*:?-{2,}", rule):
            head, rows = [c.lower() for c in cells(lines[i])], []
            i += 2
            while i < len(lines) and lines[i].lstrip().startswith("|"):
                rows.append((i + 1, cells(lines[i])))
                i += 1
            yield head, rows
        else:
            i += 1


def column(head, *names):
    for n in names:
        for i, h in enumerate(head):
            if h.startswith(n):
                return i
    return None


def missing_citations(repo, text):
    """Cited path:line anchors that don't exist (file gone, or shorter than the line)."""
    out = []
    for path, line in CITED_LINE.findall(text):
        full = os.path.join(repo, path)
        try:
            with open(full, errors="replace") as fh:
                if sum(1 for _ in fh) < int(line):
                    out.append("%s:%s is past the end of the file" % (path, line))
        except OSError:
            out.append("%s doesn't exist" % path)
    return out


FACT_ID = re.compile(r"^[-*|]\s*[*_`\[]*(F\d+)\b")


def fact_checks(path):
    """(number of facts, [open rows]): each F-numbered fact in section 2 needs a section 10 row that names it
    and says what walking it found. Plans that number no facts aren't checked."""
    facts, walked, sec, fence = [], set(), "", False
    with open(path, errors="replace") as fh:
        for ln, line in enumerate(fh, 1):
            if line.lstrip().startswith("```"):
                fence = not fence
                continue
            if fence:
                continue
            if line.startswith("## "):
                m = re.match(r"^##\s+(\d+)[.\s]", line)
                sec = m.group(1) if m else ""
                continue
            if sec == "2":
                m = FACT_ID.match(line.strip())
                if m and m.group(1) not in (f for _, f in facts):
                    facts.append((ln, m.group(1)))
            elif sec == "10" and line.lstrip().startswith("|"):
                cells = [c.strip() for c in line.strip().strip("|").split("|")]
                if len(cells) > 1 and cells[-1].lower() not in BLANK and not set(cells[-1]) <= set("-: "):
                    walked |= set(re.findall(r"\bF\d+\b", " ".join(cells[:-1])))
    return len(facts), ["%s:%d  %s: no section 10 row walks it to a result" % (path, ln, fid)
                        for ln, fid in facts if fid not in walked]


def none_facts(path):
    """True when section 2 says it holds no facts about outside code ("Facts: none")."""
    sec = ""
    with open(path, errors="replace") as fh:
        for line in fh:
            if line.startswith("## "):
                m = re.match(r"^##\s+(\d+)[.\s]", line)
                sec = m.group(1) if m else ""
            elif sec == "2" and re.match(r"^[-*\s]*\**facts\**:\s*none\b", line.strip(), re.I):
                return True
    return False


def finding_id(word):
    """R2-M1 for R2-M1a: R2-M1a and R2-M1b are two paths of one finding, and R2 is the review it came from."""
    return re.sub(r"(?<=\d)[a-z]$", "", word.strip("*`.:,()"))


def cmd_ledger(a):
    open_rows, seen, counts = [], defaultdict(list), defaultdict(int)
    family, answered, notes, origins = defaultdict(list), defaultdict(set), [], defaultdict(lambda: [0, 0])
    for path in a.files:
        try:
            tables = list(md_tables(path))
        except OSError as e:
            sys.stderr.write("can't read %s: %s\n" % (path, e.strerror))
            return 2
        checked = barrier_checks(a.repo, path) if a.only in (None, "barrier") else None
        if checked is not None:
            counts["barrier"] += checked[0]
            open_rows += [("barrier", "%s  %s" % (path, t)) for t in checked[1]]
        n, unwalked = fact_checks(path) if a.only in (None, "fact") else (0, [])
        counts["fact"] += n
        open_rows += [("fact", t) for t in unwalked]
        for head, rows in tables:
            mech, state, built = column(head, "mechanism"), column(head, "state"), column(head, "built at")
            case, result = column(head, "case"), column(head, "test name", "result")
            design, answers, origin = column(head, "design"), column(head, "answers"), column(head, "origin")
            if None not in (mech, design, answers):
                for _, row in rows:
                    if len(row) > max(mech, design, answers) and row[design].lower() not in BLANK:
                        answered[row[mech].lower()] |= {finding_id(w) for w in re.split(r"[\s,;]+", row[answers]) if w}
                continue
            findingish = None not in (mech, state) and (column(head, "severity", "proof", "read by") is not None)
            kind = ("finding" if findingish else
                    "decision" if built is not None else
                    "case" if case == 0 and result is not None else None)
            if not kind or a.only not in (None, kind):
                continue
            for ln, row in rows:
                row = row + [""] * (len(head) - len(row))
                counts[kind] += 1
                why = []
                if kind == "finding":
                    sev, st = column(head, "severity"), row[state]
                    serious = bool(sev is not None and SERIOUS.search(row[sev]))
                    counts_toward_family = (sev is None or serious or "should" in row[sev].lower()) and \
                        not st.lower().startswith("accepted")
                    if row[mech].lower() not in BLANK and not st.lower().startswith("not a defect"):
                        rid = finding_id((row[0].split() or ["?"])[0])
                        for ids in (([seen[row[mech].lower()]] if serious else []) +
                                    ([family[row[mech].lower()]] if counts_toward_family else [])):
                            if rid not in ids:
                                ids.append(rid)
                    if origin is not None and counts_toward_family and row[origin].lower() not in BLANK:
                        made = not row[origin].lower().startswith(("build", "before"))
                        origins[finding_id((row[0].split() or ["?"])[0]).rpartition("-")[0]][made] += 1
                    if sev is not None and re.match(r"nit|note", row[sev], re.I) and st.lower().startswith("accepted") \
                            and "owner" not in st.lower():
                        notes.append((path, ln, row[0], row[mech].lower()))
                    if st.lower().startswith("fixed"):
                        proof, reader = column(head, "proof", "test"), column(head, "read by")
                        if proof is None or row[proof].lower() in BLANK:
                            why.append("fixed, but no proof")
                        if reader is None or row[reader].lower() in BLANK:
                            why.append("fixed, but nobody else read it")
                    elif st.lower().startswith("accepted"):
                        if serious and "owner" not in st.lower():
                            why.append("a must-fix can only be accepted by the owner")
                    elif not st.lower().startswith("not a defect"):
                        why.append("state: %s" % (st or "empty"))
                elif kind == "decision":
                    test = column(head, "test", "proof")
                    for i, name in ((built, "code"), (test, "test")):
                        if i is not None and (row[i].lower() in BLANK or NOT_CLOSED.match(row[i])):
                            why.append("no %s" % name)
                    why += missing_citations(a.repo, row[built])
                elif row[result].lower() in BLANK or NOT_CLOSED.match(row[result]):
                    why.append(row[result] or "empty")
                if why:
                    open_rows.append((kind, "%s:%d  %s: %s" % (path, ln, row[0][:90] or "(no id)", "; ".join(why))))
    for path, ln, rid, m in notes:
        if seen.get(m):
            open_rows.append(("finding", "%s:%d  %s: accepted as a note, but %s has a must-fix (%s): grade it by what "
                              "happens" % (path, ln, rid[:90], m, seen[m][0])))
    repeats = {m: ids for m, ids in seen.items() if len({i.rpartition("-")[0] for i in ids}) > 1}
    for m, ids in sorted(repeats.items()):
        left = [i for i in ids if i not in answered[m]]
        counts["design"] += 1
        if left:
            open_rows.append(("design", "%s: no design row answers %s" % (m, ", ".join(left))))
    counts = {k: n for k, n in counts.items() if n}
    for kind in ("fact", "barrier", "finding", "design", "decision", "case"):
        hits = [t for k, t in open_rows if k == kind]
        if hits:
            print("[open %s rows] %d of %d" % (kind, len(hits), counts[kind]))
            for t in hits:
                print("  " + t)
    if repeats:
        print("[repeat mechanism] don't patch these again: simplify the design, or take it to the owner. With no "
              "owner to answer, build the option with the fewest states and record it as unratified. Either way, "
              "add a row to | Mechanism | Answers (finding IDs) | Design | Chosen by | before the next edit")
        for m, ids in sorted(repeats.items()):
            print("  %s: must-fixes in more than one review (%s)" % (m, ", ".join(ids)))
    families = {m: ids for m, ids in family.items()
                if m not in repeats and len({i.rpartition("-")[0] for i in ids}) > 1}
    if families:
        print("[repeat family] should-fix or worse findings here in more than one review: fix the rule, not one "
              "more case. State the rule, list every site or cell from a grep or a grid, and test each one")
        for m, ids in sorted(families.items()):
            print("  %s: %s" % (m, ", ".join(ids)))
    if origins:
        print("[origin] should-fix or worse rows, by review: how many a fix round made or left behind")
        for review, (built, made) in origins.items():
            print("  %s: %d of %d" % (review or "?", made, built + made))
    if a.only == "fact" and not counts:
        print("section 2 numbers no facts: give each fact about code or a program you don't own an id (F1, F2) "
              "and walk it in section 10, or write the line \"Facts: none\" in section 2 when there are none")
        return 0 if any(none_facts(p) for p in a.files) else 1
    if not counts:
        print("no ledger table found: a finding ledger has Mechanism and State columns, a decision ledger "
              "has Built at, a case ledger starts with Case, a barrier log has Wave, Command, Exit and Tree")
        return 1
    if not open_rows:
        print("ok: every row is closed (%s)" % ", ".join("%d %s" % (n, k) for k, n in sorted(counts.items())))
    return 1 if open_rows else 0


# ---------------------------------------------------------------- barriers

SHELLS = {"sh", "bash", "zsh", "dash"}
BACKTICKED = re.compile(r"`([^`]+)`")
LOG_HEAD = re.compile(r"^\|\s*wave\s*\|\s*command\s*\|\s*exit\s*\|", re.I)
WAVE_SUBJECT = re.compile(r"wave\s+([0-9A-Za-z][\w-]*(?:\.\d+)*)", re.I)
ENV_ASSIGN = re.compile(r"^[A-Za-z_]\w*=")
REVIEW_LINES = 500


def git_try(repo, *args):
    """git's stdout, or None when it fails (not a repo, unknown object)."""
    try:
        proc = subprocess.run(["git", "-C", repo] + list(args), capture_output=True, text=True)
    except OSError:
        return None
    return None if proc.returncode else proc.stdout


def repo_top(repo):
    """The repository's top folder, or None when repo isn't inside one. Every tree and diff is taken from here,
    so running from a package folder doesn't hide edits elsewhere."""
    top = git_try(repo, "rev-parse", "--show-toplevel") if os.path.isdir(repo) else None
    return os.path.realpath(top.strip()) if top else None


def norm_cmd(text):
    return " ".join(text.strip().strip("`").split())


def cmd_key(text):
    """What two spellings of one command share: `grep -q "x" f` and grep -q x f are the same run."""
    t = norm_cmd(text)
    try:
        return " ".join(shlex.split(t))
    except ValueError:
        return t


def norm_wave(text):
    """'Wave 2 (wiring)', '**2**', 'W2' and '2' are all wave '2'."""
    t = re.sub(r"\([^)]*\)", " ", text.replace("*", "").replace("`", "")).strip().lower()
    t = re.sub(r"^(wave\s*|w(?=\d))", "", t).strip()
    return t.split()[0].rstrip(".:,;") if t else ""


def md_cell(text):
    return " ".join(text.replace("|", "\\|").replace("`", "'").split())


def short(files, n=5):
    return ", ".join(files[:n]) + (" and %d more" % (len(files) - n) if len(files) > n else "")


def plan_waves(path):
    """{wave: [barrier commands in backticks]} from the plan's waves table, or None when it has none.

    The waves table's first column is Wave and one column is Barrier; the barrier log, which has a Tree
    column, is not it."""
    waves = None
    for head, rows in md_tables(path, raw=True):
        head = [h.strip(" *`") for h in head]
        b = column(head, "barrier")
        if column(head, "wave") != 0 or b is None or column(head, "tree") is not None:
            continue
        waves = waves or {}
        for _, row in rows:
            row = row + [""] * (len(head) - len(row))
            waves[norm_wave(row[0])] = [norm_cmd(c) for c in BACKTICKED.findall(row[b])]
    return waves


def log_rows(path):
    """Rows of the barrier log that `barrier` writes, oldest first."""
    out = []
    for head, rows in md_tables(path):
        c, e, t, r = column(head, "command"), column(head, "exit"), column(head, "tree"), column(head, "reviewed")
        if column(head, "wave") != 0 or None in (c, e, t):
            continue
        for _, row in rows:
            row = row + [""] * (len(head) - len(row))
            out.append({"wave": norm_wave(row[0]), "command": norm_cmd(row[c]), "exit": row[e].strip(),
                        "tree": row[t].strip(), "reviewed": row[r].strip() if r is not None else ""})
    return out


def plan_exclude(top, path):
    """A pathspec that leaves out the plan's own folder: barrier rows and Status edits land there."""
    full = os.path.realpath(path)
    rel = os.path.relpath(os.path.dirname(full), top)
    if rel.startswith(".."):
        return None
    return ":(top,exclude)%s" % (os.path.relpath(full, top) if rel == "." else rel)


def worktree_tree(top):
    """Tree hash of the working tree as `git add -A` would stage it, leaving the real index alone."""
    idx = git_try(top, "rev-parse", "--git-path", "index")
    if idx is None:
        return ""
    idx = idx.strip() if os.path.isabs(idx.strip()) else os.path.join(top, idx.strip())
    with tempfile.TemporaryDirectory() as tmp:
        tmp_idx = os.path.join(tmp, "index")
        if os.path.exists(idx):
            shutil.copy2(idx, tmp_idx)  # keep its mtime: git needs it to spot an edit made in the same second
        env = dict(os.environ, GIT_INDEX_FILE=tmp_idx)
        out = ""
        for args in (["add", "-A"], ["write-tree"]):
            proc = subprocess.run(["git", "-C", top] + args, env=env, capture_output=True, text=True)
            if proc.returncode:
                return ""
            out = proc.stdout.strip()
        return out


def tree_diff(top, old, new, exclude):
    """[(status, file)] between two trees, the whole repo but the plan's folder; None if a tree is unknown.
    Status D means the file was in `old` and isn't in `new`."""
    if not old or not new or old == "?":
        return None
    out = git_try(top, "diff", "--name-status", "--no-renames", old, new, "--", ":(top)",
                  *([exclude] if exclude else []))
    if out is None:
        return None
    return [(l.split("\t", 1)[0][:1], l.split("\t", 1)[-1]) for l in out.splitlines() if l]


def plan_base(path):
    for head, rows in md_tables(path):
        if head[:2] == ["field", "value"]:
            for _, row in rows:
                if len(row) > 1 and row[0].lower() == "base sha":
                    m = re.search(r"\b[0-9a-f]{7,40}\b", row[1])
                    return m.group(0) if m else ""
    return ""


def wave_commits(top, base):
    """{wave: [(commit, tree), ...] newest first}: commits after base whose subject starts 'wave <id>'."""
    out = defaultdict(list)
    for line in (git_try(top, "log", "--format=%H %T %s", base + "..HEAD") or "").splitlines():
        sha, tree, subject = (line.split(" ", 2) + ["", ""])[:3]
        m = WAVE_SUBJECT.match(subject)
        if m:
            out[norm_wave(m.group(1))].append((sha, tree))
    return out


def review_heads(path):
    """Commits the plan's review log (a table with Review and Head columns) says a review read."""
    out = []
    for head, rows in md_tables(path):
        h = column(head, "head")
        if head[:1] != ["review"] or h is None:
            continue
        for _, row in rows:
            m = re.search(r"\b[0-9a-f]{7,40}\b", row[h]) if len(row) > h else None
            if m:
                out.append(m.group(0))
    return out


def read_between(top, heads, mine, after):
    """True when a logged review's head holds this wave's last commit and none of the next wave's."""
    def holds(head, sha):
        return git_try(top, "merge-base", "--is-ancestor", sha, head) is not None
    return bool(mine) and any(holds(h, mine[0][0]) and not any(holds(h, sha) for sha, _ in after) for h in heads)


def added_in(top, commit, exclude):
    out = git_try(top, "show", "--numstat", "--format=", commit, "--", ":(top)", *([exclude] if exclude else [])) or ""
    return sum(int(n.split("\t")[0]) for n in out.splitlines() if n.split("\t")[0].isdigit())


def latest_runs(rows, wave, cmd):
    return [r for r in rows if r["wave"] == wave and cmd_key(r["command"]) == cmd_key(cmd)]


def barrier_checks(repo, path):
    """(number of waves checked, [open rows]) for a plan with a waves table or a barrier log; None if neither."""
    waves, logs = plan_waves(path), log_rows(path)
    if waves is None and not logs:
        return None
    top = repo_top(repo)
    if top is None:
        return 1, ["%s isn't inside a git repository, so no barrier or wave commit can be checked (pass --repo)" % repo]
    problems, base = [], plan_base(path)
    usable = bool(base) and git_try(top, "rev-parse", "--verify", "--quiet", base + "^{commit}") is not None
    commits = wave_commits(top, base) if usable else {}
    if logs and not usable:
        problems.append("the plan's Base SHA is %s, so no wave commit can be checked: set it to the commit "
                        "the branch started from" % ("'%s', which this repo doesn't have" % base if base else "missing"))
    if waves is None:  # no waves table: hold each logged wave to the commands it logged
        waves = {}
        for r in logs:
            cmds = waves.setdefault(r["wave"], [])
            if cmd_key(r["command"]) not in map(cmd_key, cmds):
                cmds.append(r["command"])
    else:
        stray = sorted({r["wave"] for r in logs} | set(commits), key=str)
        stray = [w for w in stray if w not in waves]
        if stray:
            problems.append("wave %s is logged or committed but isn't in the waves table (its waves: %s)"
                            % (", ".join(stray), ", ".join(waves) or "none"))
    exclude, checked, heads = plan_exclude(top, path), 0, review_heads(path)
    for wave, planned in waves.items():
        rows, mine = [r for r in logs if r["wave"] == wave], commits.get(wave, [])
        if not rows and not mine:
            continue  # not started
        checked += 1
        why = []
        if not planned:
            why.append("the waves table names no barrier command in backticks, so nothing can check it")
        for cmd in planned:
            runs = latest_runs(rows, wave, cmd)
            if not runs:
                why.append("`%s` never ran" % cmd)
            elif runs[-1]["exit"] != "0":
                why.append("`%s` failed on its last run (exit %s)" % (cmd, runs[-1]["exit"]))
            elif mine:
                diff = tree_diff(top, runs[-1]["tree"], mine[0][1], exclude)
                if diff is None:
                    why.append("can't compare the tree `%s` ran on with the commit" % cmd)
                else:
                    changed, left = [f for st, f in diff if st != "D"], [f for st, f in diff if st == "D"]
                    if changed:
                        why.append("committed with changes `%s` didn't run on: %s" % (cmd, short(changed)))
                    if left:
                        why.append("`%s` ran with files the commit leaves out: %s" % (cmd, short(left)))
        added = sum(added_in(top, sha, exclude) for sha, _ in mine)
        if added > REVIEW_LINES and not any(r["reviewed"].lower() not in BLANK and not r["reviewed"].lower().startswith("none")
                                            for r in rows):
            why.append("%d lines added and no review recorded" % added)
        said = [r["reviewed"] for r in rows if r["reviewed"].lower() not in BLANK]
        later = [w for w in list(waves)[list(waves).index(wave) + 1:]
                 if commits.get(w) or any(r["wave"] == w for r in logs)]
        if later and said and all(v.lower().startswith("deferred") for v in said) \
                and not any("slice" in v.lower() for v in said) \
                and not read_between(top, heads, mine, commits.get(later[0], [])):
            why.append("its review was deferred, but wave %s was built on it: only the last wave of a build, slice or "
                       "fix round defers its review. If a review did read it before wave %s, add that review and "
                       "the head it read to the plan's review log" % (later[0], later[0]))
        if why:
            problems.append("wave %s: %s" % (wave, "; ".join(why)))
    return checked, problems


def append_log_row(path, row):
    with open(path, errors="replace") as fh:
        lines = fh.read().splitlines()
    at, fenced = None, False
    for i, line in enumerate(lines):
        if line.lstrip().startswith(("```", "~~~")):
            fenced = not fenced
        if not fenced and LOG_HEAD.match(line.strip()):
            j = i + 2
            while j < len(lines) and lines[j].lstrip().startswith("|"):
                j += 1
            at = j
    if at is None:
        lines += ["", "## Barrier log", "",
                  "Written by `quality_gates.py barrier`, one row per run. Don't edit the rows by hand.", "",
                  "| Wave | Command | Exit | Result | Tree | Reviewed by | At |",
                  "| --- | --- | --- | --- | --- | --- | --- |"]
        at = len(lines)
    lines.insert(at, row)
    with open(path, "w") as fh:
        fh.write("\n".join(lines) + "\n")


def cmd_barrier(a):
    argv = a.command[1:] if a.command[:1] == ["--"] else a.command
    if not argv:
        sys.stderr.write("barrier: give the command after --, e.g. barrier --plan P --wave 3 -- bun run check\n")
        return 2
    if not os.path.isfile(a.plan):
        sys.stderr.write("barrier: no plan at %s\n" % a.plan)
        return 2
    top = repo_top(a.repo)
    if top is None:
        sys.stderr.write("barrier: %s isn't inside a git repository\n" % a.repo)
        return 2
    waves, wave = plan_waves(a.plan), norm_wave(a.wave)
    if waves is None:
        sys.stderr.write("barrier: %s has no waves table (first column Wave, a Barrier command column), "
                         "so there's nothing to check a run against\n" % a.plan)
        return 2
    if wave not in waves:
        sys.stderr.write("barrier: wave %s isn't in the plan's waves table; its waves are %s\n"
                         % (a.wave, ", ".join(waves) or "none"))
        return 2
    planned = waves[wave]
    if not planned:
        sys.stderr.write("barrier: the waves table names no barrier command in backticks for wave %s. "
                         "Write the exact commands there first\n" % wave)
        return 2
    shell = len(argv) == 3 and os.path.basename(argv[0]) in SHELLS and argv[1] in ("-c", "-lc")
    shown = norm_cmd(argv[2] if shell else shlex.join(argv))
    run, env = list(argv), dict(os.environ)
    while not shell and len(run) > 1 and ENV_ASSIGN.match(run[0]):
        k, _, v = run.pop(0).partition("=")
        env[k] = v
    exclude = plan_exclude(top, a.plan)
    tree = worktree_tree(top)
    print("barrier: wave %s, running %s on tree %s" % (wave, shown, tree[:12] or "?"))
    sys.stdout.flush()
    last = ""
    try:
        proc = subprocess.Popen(run, cwd=a.repo, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                text=True, errors="replace")
    except OSError as e:
        print("barrier: can't start %s: %s" % (run[0], e.strerror))
        code = 127
    else:
        for line in proc.stdout:
            sys.stdout.write(line)
            if line.strip():
                last = line.strip()
        code = proc.wait()
    after = worktree_tree(top)
    append_log_row(a.plan, "| %s | `%s` | %d | %s | %s | %s | %s |" % (
        wave, md_cell(shown), code, md_cell(last)[:120] or "–", tree[:12] or "?",
        md_cell(a.reviewed_by), time.strftime("%Y-%m-%d %H:%M")))
    if cmd_key(shown) not in map(cmd_key, planned):
        print("barrier: `%s` isn't one of wave %s's planned barrier commands (%s). A smaller run doesn't meet it. "
              "For a command with quotes, pipes or &&, pass it whole: -- sh -c '<the command>'"
              % (shown, wave, ", ".join("`%s`" % c for c in planned)))
    missing, moved = [], tree_diff(top, tree, after, exclude)
    if moved:
        missing.append("the command changed files (%s): commit or revert them, then run it again"
                       % short([f for _, f in moved]))
    rows = log_rows(a.plan)
    for cmd in planned:
        runs = latest_runs(rows, wave, cmd)
        if not runs:
            missing.append("`%s` hasn't run" % cmd)
        elif runs[-1]["exit"] != "0":
            missing.append("`%s` failed on its last run" % cmd)
        elif tree_diff(top, runs[-1]["tree"], after, exclude) != []:
            missing.append("`%s` passed, but on a tree that has changed since" % cmd)
    if missing:
        print("BARRIER NOT MET for wave %s: %s" % (wave, "; ".join(missing)))
        return 1
    print("barrier met for wave %s: every planned command passed on this tree" % wave)
    return 0


# ---------------------------------------------------------------- briefs

def rule_sections(path):
    """{tag: [section titles]} from build-rules headings like '## Caches, time and ordering (`data`, `concurrency`)'."""
    out = defaultdict(list)
    with open(path, errors="replace") as fh:
        for line in fh:
            m = re.match(r"^##\s+(.+?)\s+\(((?:`[\w-]+`(?:,\s*)?)+)\)\s*$", line.strip())
            if m:
                for tag in re.findall(r"`([\w-]+)`", m.group(2)):
                    out[tag].append(m.group(1))
    return out


def task_row(path, task):
    """(owned files cell, risk cell) for a task in one of the plan's task tables, or None. A table with no Risk
    column (the test tasks) gives None for risk, which counts as the `tests` tag."""
    for head, rows in md_tables(path, raw=True):
        head = [h.strip(" *`") for h in head]
        risk, owned = column(head, "risk"), column(head, "owned")
        if not head or head[0] != "id" or owned is None:
            continue
        for _, row in rows:
            row = row + [""] * (len(head) - len(row))
            if row[0].strip(" *`").lower() == task.strip().lower():
                return row[owned], (row[risk] if risk is not None else None)
    return None


def section7_for(path, task):
    """The lines of the plan's section 7 that a brief for `task` must carry.

    Prose (invariants, runtime shape) and table headers go to every task. A table with a
    Task column sends each row only to the tasks it names; a row with that cell empty, or
    saying "all", goes to every task. A table with no Task column goes to every task."""
    out, on, fenced, task_col = [], False, False, None
    want = task.strip().lower()
    with open(path, errors="replace") as fh:
        for line in fh:
            s = line.strip()
            if s.startswith(("```", "~~~")):
                fenced = not fenced
            if s.startswith("## ") and not fenced:
                on = re.match(r"^##\s+7[.\s]", s) is not None
                task_col = None
                continue
            if not on or not s or s.startswith("#"):
                if not s.startswith("|"):
                    task_col = None
                continue
            if re.match(r"^\|?[\s:|-]+\|?$", s):
                continue
            if not s.startswith("|"):
                task_col = None
                out.append(s)
                continue
            cells = [c.strip() for c in s.strip("|").split("|")]
            if task_col is None:  # the first row of a table is its header
                heads = [c.strip("*` ").lower() for c in cells]
                task_col = next((i for i, h in enumerate(heads) if h in ("task", "tasks", "task id")), -1)
                out.append(s)
                continue
            if task_col >= 0 and task_col < len(cells):
                named = [w.lower() for w in re.findall(r"[A-Za-z0-9][\w.-]*", cells[task_col])]
                if named and "all" not in named and want not in named:
                    continue
            out.append(s)
    return out


PLATFORM_CALL = re.compile(r"\b(visibilitychange|pagehide|beforeunload|popstate|sendBeacon|navigator\.clipboard"
                           r"|navigator\.serviceWorker|history\.(?:push|replace)State|keepalive:\s*true)")


def platform_calls(repo, plan, task, owned):
    """Page-lifecycle, history and clipboard APIs named in the task's row or called in the files it owns."""
    text = []
    for head, rows in md_tables(plan):
        if head[:1] == ["id"] and column(head, "owned") is not None:
            text += [" ".join(row) for _, row in rows if row[0].lower() == task.strip().lower()]
    for p in owned:
        full = os.path.join(repo, p)
        if not is_test(p) and os.path.isfile(full):
            with open(full, errors="replace") as fh:
                text.append(fh.read())
    return sorted(set(PLATFORM_CALL.findall("\n".join(text))))


def squash(text):
    return " ".join(text.replace("|", " ").split())


def cmd_brief(a):
    try:
        with open(a.brief, errors="replace") as fh:
            text = fh.read()
    except OSError as e:
        sys.stderr.write("brief: can't read %s: %s\n" % (a.brief, e.strerror))
        return 2
    if not os.path.isfile(a.plan):
        sys.stderr.write("brief: no plan at %s\n" % a.plan)
        return 2
    found = task_row(a.plan, a.task)
    if found is None:
        sys.stderr.write("brief: %s isn't in %s's task tables (a table whose first column is ID, "
                         "with an Owned files column)\n" % (a.task, a.plan))
        return 2
    owned_cell, risk_cell = found
    problems = []
    paths = re.findall(r"(~?/[^\s`'\"()]*?references/build-rules\.md)", text)
    rules = next((p for p in paths if not p.startswith("~") and os.path.isfile(p)), None)
    if not paths:
        problems.append("no absolute path to references/build-rules.md: the agent can't read rules it can't find")
    elif not rules:
        problems.append("the build-rules path %s: %s" % ("starts with ~; write it out in full" if paths[0].startswith("~")
                                                        else "doesn't exist", paths[0]))
    words = re.findall(r"[a-z][a-z-]*", risk_cell.lower()) if risk_cell is not None else ["tests"]
    sections, tags = ["Always"], []
    if rules:
        by_tag = rule_sections(rules)
        tags = [w for w in words if w in by_tag]
        if words and not tags and "none" not in words:
            problems.append("the Risk cell '%s' names no build-rules tag (%s)" % (risk_cell, ", ".join(sorted(by_tag))))
        for t in tags:
            sections += [s for s in by_tag[t] if s not in sections]
    missing = [s for s in sections if s.lower() not in text.lower()]
    if missing:
        problems.append("build-rules sections for its risk tags (%s) not named: %s"
                        % (", ".join(tags) or "none", "; ".join(missing)))
    owned = BACKTICKED.findall(owned_cell) or [p.strip() for p in owned_cell.split(",") if p.strip()]
    calls = platform_calls(a.repo, a.plan, a.task, owned) if risk_cell is not None and "platform" not in words else []
    if calls:
        problems.append("the task uses %s, so its Risk cell needs `platform` and its brief that section" % ", ".join(calls))
    gone = [p for p in owned if p not in text]
    if gone:
        problems.append("owned files not listed: %s" % ", ".join(gone))
    s7, flat = section7_for(a.plan, a.task), squash(text)
    absent = [l for l in s7 if squash(l) not in flat]
    if absent:
        problems.append("%d of the %d lines of the plan's section 7 this task needs aren't in the brief "
                        "(prose, table headers, and rows whose Task cell names %s or is empty); the first: %s"
                        % (len(absent), len(s7), a.task, absent[0][:100]))
    if "quality_gates.py" not in text:
        problems.append("no self-check: the brief never names quality_gates.py")
    if problems:
        print("[brief %s] %s" % (a.task, a.brief))
        for p in problems:
            print("  " + p)
        return 1
    print("ok: the brief for %s names %s, its %d owned files, the %d lines of section 7 it needs and the self-check"
          % (a.task, ", ".join(sections), len(owned), len(s7)))
    return 0


# ---------------------------------------------------------------- spec trace

SPEC_PATH = re.compile(r"[\w@.-]+(?:/[\w@.\[\]()$-]+)+/?")
LIST_ITEM = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+(.*)")
# A file at the top of one of these says nothing about which feature it belongs to.
BROAD = {"src", "app", "apps", "lib", "libs", "pkg", "packages", "internal", "cmd", "server", "client", "components"}


def narrow(folder):
    return "/" in folder and folder.rsplit("/", 1)[-1].lower() not in BROAD


def owned_paths(plan):
    out = set()
    for head, rows in md_tables(plan, raw=True):
        head = [h.strip(" *`") for h in head]
        o = column(head, "owned")
        if head[:1] != ["id"] or o is None:
            continue
        for _, row in rows:
            cell = row[o] if len(row) > o else ""
            for p in BACKTICKED.findall(cell) or cell.split(","):
                m = SPEC_PATH.search(p)
                if m and not is_test(m.group(0)):
                    out.add(m.group(0))
    return out


def touches(named, owned):
    """Does a path the spec names fall on, around or beside a file the plan owns?"""
    n, o = named.rstrip("/"), owned.rstrip("/")
    if n == o or (narrow(n) and o.startswith(n + "/")):
        return True
    folder = o if owned.endswith("/") or not ext(o) else os.path.dirname(o)
    return narrow(folder) and (n == folder or n.startswith(folder + "/"))


def spec_entries(path):
    """[(line, words, paths)] for each table row and list item outside code fences that names a path."""
    with open(path, errors="replace") as fh:
        lines = fh.read().splitlines()
    out, fenced = [], False
    for i, line in enumerate(lines):
        if line.lstrip().startswith(("```", "~~~")):
            fenced = not fenced
        if fenced:
            continue
        item, words = LIST_ITEM.match(line), None
        if line.lstrip().startswith("|"):
            below = lines[i + 1].strip() if i + 1 < len(lines) else ""
            if not re.match(r"^\|?\s*:?-{2,}", below):  # not a header
                cells = [c.strip() for c in line.strip().strip("|").split("|")]
                words = max(cells, key=lambda c: len(SPEC_PATH.sub("", c)))
        elif item:
            words = item.group(1)
        paths = SPEC_PATH.findall(line) if words else []
        if paths:
            out.append((i + 1, words, paths))
    return out


def plain(text):
    return " ".join(re.sub(r"[*_`|\"\u201c\u201d\\]", " ", text).split()).lower()


def cited_entries(path, ident):
    """[(line, sentence, alone)] for the table rows, list items (with what's nested in them) and sections of a spec
    that `ident` names. `alone` is True when the sentence is the only one on its entry."""
    with open(path, errors="replace") as fh:
        lines = fh.read().splitlines()
    name = re.escape(ident) + r"(?![\w-]|\.\d)"
    opens = re.compile(r"^\s*(?:[-*+]\s+)?[*_`(\[]*" + name)
    spans, fenced, skip = [], False, set()
    for i, line in enumerate(lines):
        if line.lstrip().startswith(("```", "~~~")):
            fenced = not fenced
            skip.add(i)
        elif fenced:
            skip.add(i)
    for i, line in enumerate(lines):
        if i in skip:
            continue
        depth = len(line) - len(line.lstrip("#"))
        if 0 < depth < 7 and re.search(r"(?<![\w.-])" + name, line, re.I):
            end = next((j for j in range(i + 1, len(lines)) if j not in skip and re.match(r"#{1,%d}\s" % depth, lines[j])),
                       len(lines))
            spans.append(range(i + 1, end))
        elif line.lstrip().startswith("|"):
            if line.strip().strip("|").split("|")[0].strip(" *_`") == ident:
                spans.append(range(i, i + 1))
        elif opens.match(line):
            indent, end = len(line) - len(line.lstrip()), i + 1
            while end < len(lines) and (not lines[end].strip() or len(lines[end]) - len(lines[end].lstrip()) > indent):
                end += 1
            spans.append(range(i, end))
    # A sentence can wrap over lines, so join each paragraph or item before splitting it.
    blocks, last = [], None
    for i in sorted({i for span in spans for i in span} - skip):
        line = lines[i]
        row = line.lstrip().startswith("|")
        if not line.strip() or line.startswith("#") or re.match(r"^\s*\|?\s*:?-{2,}", line) or (
                row and i + 1 < len(lines) and re.match(r"^\s*\|?\s*:?-{2,}[\s:|-]*$", lines[i + 1])):
            last = None
            continue
        item = LIST_ITEM.match(line)
        text = item.group(1) if item else line.strip()
        if row:
            cells = [c.strip() for c in re.sub(r"\\\|", "\0", line.strip()).strip("|").split("|")]
            text = " \n".join(c.replace("\0", "|") for c in (cells[1:] if cells[0].strip(" *_`") == ident else cells))
        else:
            text = re.sub(r"^[*_`(\[]*" + name + r"[*_`)\]]*[.:)]*\s*", "", text)
        if last is None or row or item:
            blocks.append([i + 1, text])
        else:
            blocks[-1][1] += " " + text
        last = None if row else i
    out = []
    for ln, text in blocks:
        parts = [p.strip() for p in re.split(r"\n|<br\s*/?>|(?<=[.!?;])[*_`\"\u201d)]*\s+", text)]
        parts = [p for p in parts if len(re.findall(r"\w+", p)) >= 3]
        out += [(ln, p, len(parts) == 1) for p in parts]
    return out


def cmd_trace(a):
    try:
        with open(a.plan, errors="replace") as fh:
            plan_lines = fh.read().splitlines()
        specs = [(s, spec_entries(s)) for s in a.specs]
    except OSError as e:
        sys.stderr.write("trace: can't read %s: %s\n" % (e.filename, e.strerror))
        return 2
    owned = owned_paths(a.plan)
    if not owned:
        sys.stderr.write("trace: %s has no task table (first column ID, with an Owned files column) that names a path\n"
                         % a.plan)
        return 2
    rows, fenced = [], False
    for line in plan_lines:
        if line.lstrip().startswith(("```", "~~~")):
            fenced = not fenced
        elif not fenced and line.lstrip().startswith("|"):
            rows.append(line)
    table, quoted = "\n".join(rows), "\n".join(plain(r) for r in rows)
    status, found = 0, set()
    wanted = [i.strip() for group in a.cites or [] for i in group.split(",") if i.strip()]
    for spec, entries in specs:
        mine = [(ln, words) for ln, words, paths in entries if any(touches(p, o) for p in paths for o in owned)]
        cited = set()
        # spec.md:440 or spec.md:440, 452. A range (440-454) isn't a row per entry, so it doesn't count.
        for m in re.finditer(re.escape(os.path.basename(spec)) + r":(\d+(?:\s*,\s*\d+)*)(?!\d|\s*[-\u2013]\s*\d)", table):
            cited |= {int(n) for n in re.findall(r"\d+", m.group(1))}
        left = [(ln, words) for ln, words in mine if ln not in cited and plain(words)[:80] not in quoted]
        print("trace: %s: %d entries name a path this plan owns or sits beside, %d with no row in the plan"
              % (spec, len(mine), len(left)))
        if not entries:
            print("  no table row or list item in it names a path, so trace its requirements by reading it")
        for ln, words in left:
            status = 1
            print("  UNTRACED %s:%d  %s" % (spec, ln, words[:140]))
        for ident in wanted:
            sentences = cited_entries(spec, ident)
            if sentences:
                found.add(ident)
            left = [(ln, s) for ln, s, alone in sentences
                    if plain(s).rstrip(".;:!?")[:80] not in quoted and not (alone and ln in cited)]
            if sentences:
                print("trace: %s: %s has %d sentences, %d quoted by no plan row" % (spec, ident, len(sentences), len(left)))
            for ln, s in left:
                status = 1
                print("  UNQUOTED %s:%d  %s" % (spec, ln, s[:140]))
    for ident in wanted:
        if ident not in found:
            status = 1
            print("  NOT FOUND %s: no row, list item or heading in the spec files starts with or names it" % ident)
    return status


# ---------------------------------------------------------------- cli

def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)

    def diff_args(sp):
        sp.add_argument("--repo", default=".", help="repository path (default: .)")
        sp.add_argument("--base", help="base ref; default: merge-base with origin/main, origin/master, main or master")
        sp.add_argument("--head", default="HEAD", help="head ref (default: HEAD)")
        sp.add_argument("--worktree", action="store_true", help="diff the working tree against the base instead of HEAD")
        sp.add_argument("--paths", nargs="*", help="only report on these files, directories or globs (e.g. a task's owned files)")

    w = sub.add_parser("wiring", help="new exports and config keys nothing in production reaches")
    diff_args(w)
    w.add_argument("--max-symbols", type=int, default=400)
    w.set_defaults(func=cmd_wiring)

    h = sub.add_parser("hygiene", help="pattern leads in the added lines")
    diff_args(h)
    h.add_argument("--max-per-check", type=int, default=25)
    h.add_argument("--no-config-literals", action="store_true", help="skip the config-default literal check")
    h.set_defaults(func=cmd_hygiene)

    s = sub.add_parser("suite", help="did the green run really run?")
    s.add_argument("reports", nargs="+", help="JUnit XML or Jest/Vitest JSON report files")
    s.add_argument("--baseline", nargs="*", help="report(s) from the base branch or last CI run")
    s.add_argument("--require-env", nargs="*", help="env vars the run needs (e.g. DATABASE_URL)")
    s.add_argument("--log", nargs="*", help="the run's saved output, searched for warnings a green run hides")
    s.add_argument("--baseline-log", nargs="*", help="saved output from the base branch; its warnings aren't reported")
    s.add_argument("--scan-tests", help="directory to scan for silent early-return guards in test helpers")
    s.add_argument("--zero-ms", type=float, default=1.0, help="per-test time treated as 'didn't run' (ms)")
    s.add_argument("--min-suite", type=int, default=2, help="minimum passing tests for a suite to be flagged")
    s.set_defaults(func=cmd_suite)

    g = sub.add_parser("ledger", help="ledger rows that aren't closed, and mechanisms fixed more than once")
    g.add_argument("files", nargs="+", help="markdown files holding finding, decision or case ledgers")
    g.add_argument("--repo", default=".", help="repository path the cited file:line anchors and wave commits are "
                                               "checked in (default: .)")
    g.add_argument("--only", choices=["fact", "barrier", "finding", "decision", "case"],
                   help="check one kind of row, e.g. --only barrier between waves, while later waves' rows are "
                        "still open")
    g.set_defaults(func=cmd_ledger)

    b = sub.add_parser("barrier", help="run a wave's barrier command and record it in the plan's barrier log")
    b.add_argument("--plan", required=True, help="the plan file; its waves table names each wave's barrier commands")
    b.add_argument("--wave", required=True, help="the wave id, as the waves table writes it")
    b.add_argument("--reviewed-by", default="", help="who reviewed this wave and where the findings are, "
                                                     "or 'none: <why>'")
    b.add_argument("--repo", default=".", help="folder to run the command in, inside the repository (default: .)")
    b.add_argument("command", nargs=argparse.REMAINDER,
                   help="-- then the command, e.g. -- bun run check; one with quotes, pipes or && as "
                        "-- sh -c '<the command as the plan writes it>'")
    b.set_defaults(func=cmd_barrier)

    r = sub.add_parser("brief", help="check an agent's brief carries the build rules, owned files, section 7 "
                                     "and the self-check")
    r.add_argument("--plan", required=True, help="the plan file")
    r.add_argument("--task", required=True, help="the task id, as the plan's task table writes it")
    r.add_argument("--repo", default=".", help="folder the plan's owned files are relative to (default: .)")
    r.add_argument("brief", help="the brief, saved as a file before it is sent")
    r.set_defaults(func=cmd_brief)

    t = sub.add_parser("trace", help="spec rows about files the plan owns that no plan row cites or quotes")
    t.add_argument("--plan", required=True, help="the plan file")
    t.add_argument("specs", nargs="+", help="the spec files the plan is built on, in this repo or another")
    t.add_argument("--cites", action="append", metavar="ID[,ID]", help="spec rows, items or sections the ticket cites: "
                   "every sentence of each must be quoted by a plan table row (repeatable)")
    t.set_defaults(func=cmd_trace)

    a = p.parse_args(argv)
    return a.func(a)


if __name__ == "__main__":
    sys.exit(main())
