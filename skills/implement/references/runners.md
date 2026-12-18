# Runners — host detection, runner types, setup, spawning and fallback

Read by `implement` before the first run in a repo, whenever the config changes, and before the first spawn of a run. The full `AGENTS_CONFIG.yml` schema and presets are in `references/agents-config.md`; the literal command for each CLI is in `references/harnesses.md`.

Two ideas carry the schema, and understanding them is most of the job:

1. **A logical model is a role, not a model ID.** The config names roles (`reviewer`, `builder`, `scout`) under `models:` and binds each one *per host*. Phases then say `use: reviewer`. This is what lets a single config mean "review with Opus when I'm driving from Claude Code, review with GPT-5.6 Sol when I'm driving from Codex" without writing out seven phases per harness.
2. **A runner `type` names which agent, not how to reach it.** You own the transport, so the user never hand-writes a command template for a CLI you already know.

## Detect the host first

`host` is which harness **you** are running in — not which model you're calling. It's the axis that decides whether `type: claude` can use the native Agent tool at all, so resolve it before anything else. With `host: auto`, take the first signal that answers:

1. An explicit non-`auto` `host:` in the config, or a `--host <name>` argument. Pinning always wins.
2. **Capability self-check — lead with this.** Do you have a native sub-agent spawn tool (the `Agent` tool) in your own tool list? If yes → `claude_code`. It's structural, so unlike an env var it can't lie, and you can read it straight off your context without running anything.
3. Environment probes as corroboration: `CLAUDECODE=1` → `claude_code`; `CODEX_HOME` or a `codex` process ancestor → `codex`; `CURSOR_API_KEY` / a `cursor-agent` ancestor → `cursor`; `GEMINI_SANDBOX` or a `gemini` ancestor → `gemini`; a `kimi` or `grok` process ancestor → those. Hints only — several of these vars are optional and frequently unset, so an absent var proves nothing. The process-ancestry check is the more reliable half.
4. Ask the user once, then offer to pin the answer into `host:`.

Host names are the same tokens as the runner types (`claude_code`, `codex`, `cursor`, `gemini`, `kimi`, `grok`), because any of these harnesses can both *host* `/implement` and *be called by* it. Don't confuse the two roles: `host: cursor` means Cursor is driving you, while a `cursor:` binding means Cursor is the harness you'd call for that role when running under that host.

State the detected host in the resolved-config table you show at the start of a run, and name the signal when you fell through to step 3 or 4. A config that quietly resolved to the wrong host otherwise surfaces as a mysteriously misbehaving phase much later.

## Runner types

| `type` | What it is | How you reach it |
| --- | --- | --- |
| `self` | You, inline in this session | No sub-agent. Only valid for `planning` and interactive parts. |
| `claude` | A Claude model (`opus\|sonnet\|haiku\|fable`) | Native Agent tool on `claude_code`; otherwise shell out to `claude -p` |
| `codex` | The Codex CLI | `codex exec` |
| `cursor` | The Cursor Agent CLI | `cursor-agent -p` (binary is `cursor-agent`, not `cursor`) |
| `gemini` | The Gemini CLI | `gemini -p` |
| `kimi` | The Kimi Code CLI | `kimi -p` |
| `grok` | The Grok Build CLI | `grok -p` |
| `shell` | Any CLI with no built-in recipe | The binding's `command:` template |

Every external type takes just a `model:` — you build the command. **Read `references/harnesses.md` before spawning one**: it carries the literal invocation per CLI plus a capability matrix, and these CLIs differ in ways that decide which phases each can safely own. Three of them (`gemini`, `kimi`, `grok`) have **no working-directory flag**, so you must set the process cwd yourself; inventing a `--cd` for them fails argument parsing. Prompt delivery differs too — `codex` and `claude` read stdin, the rest take the brief as a positional argument.

**`grok` has no headless read-only mode.** Its plan mode is a TUI affordance, not a flag, so a Grok runner on `investigate` or `code_review` is held only by its brief. Every other type has an enforced read-only mode. When a config routes Grok to a read-only phase, say plainly that the guarantee is weaker there and offer another harness if one is configured — a user who believes a reviewer *cannot* write will not audit it as if it can.

`type: claude` on a non-Claude host is **not** a failure and **not** a fallback — the user asked for that model and it still runs, just over `claude -p` instead of the Agent tool. Say which transport you used, not which model you substituted, because you didn't substitute one.

When a phase resolves to **more than one runner** — via `use: [a, b]`, or `cross_host: true` — the phase `strategy` decides what happens:
- **`distribute`** (default) — you split the phase into independent tasks and spread them across the runners in parallel. Each task runs once. Maximizes throughput.
- **`race`** — you run the *same* task on every runner, then judge the outputs yourself and keep the best (optionally grafting good ideas from the runners-up). Higher cost, higher quality. Reserve for genuinely hard or high-stakes work. **Two shapes of race:** for *generative* tasks (implementation, test authoring) the runners produce competing artifacts — pick the strongest whole. For *analytical* tasks (code review, verification) they produce competing *judgments* — don't pick one report and discard the other; take the **union of distinct findings** and judge each on its own merits (a finding only one reviewer raised can still be real; a severity only one assigned is a prompt to re-check, not to average).

You may override the configured strategy per task when the config's `defaults.allow_orchestrator_override` is `true`: distribute the routine tasks, race the one or two that are risky or ambiguous.

**Default to one harness per session.** A role resolves to the current host's binding only — that's the either/or behavior the schema is built around, and it keeps cost predictable. `cross_host: true` opts a phase into running *every* reachable binding at once. It earns its cost on read-only phases (`code_review`, `investigate`), where two harnesses reading the same tree have no side effects and the merged findings are strictly better. On a **writing** phase it puts two harnesses in one working tree simultaneously — see *Avoiding collisions* in SKILL.md's Phase 4 before enabling it there.

## First-time setup (no config present, or `--config`)

Keep this short and friendly — don't make the user hand-author YAML.

1. Show the three built-in presets and let the user pick one, tweak it, or hand-roll:
   - **balanced** (default) — planning done inline by the orchestrator (`self`), review on `opus`, investigate/implement/tests-creation/tests-fixes on `sonnet`, test-running on `haiku`.
   - **fast** — cheaper/faster: planning `self`, implement + tests + test-running on `haiku`, review on `sonnet`.
   - **quality** — planning `self`, `opus` on implement, review, and tests-fixes; `sonnet` on investigate + tests-creation; `haiku` on test-running.

   Generate the summary you show the user *from* the chosen preset object rather than hand-describing it, so the description can't drift from what you write to disk.
2. Ask which **harnesses** they drive `/implement` from — just Claude Code, or also Codex or another CLI. If they name a second one, add a binding for it under each role rather than a second copy of the phase list, and ask which models they want there (e.g. `reviewer` → `gpt-5.6-sol` on Codex). If they only ever use one harness, write each role as a single `any:` binding and don't mention hosts again — the extra structure shouldn't tax someone who'll never need it.

   **Put Claude bindings on `any:`, and name a host only to override it.** A `type: claude` binding works on every harness (native Agent tool here, `claude -p` elsewhere), so `any:` costs nothing and covers harnesses the user hasn't thought of yet. A config bound only to `claude_code:` and `codex:` looks complete but silently degrades every phase to a generic default the first time it runs anywhere else. Before you write the file, check what it resolves to on a host that isn't in it.
3. For any CLI you have **no built-in recipe** for, capture a `shell` binding with its `command:` template. Don't invent CLIs the user never mentioned, and don't guess flags for a CLI you can't verify — check `--help` first, or ask.
4. Write `AGENTS_CONFIG.yml` to the repo root, echo the resolved config back in a short table (host, phase, role, resolved runner), and tell them they can re-run `/implement --config` anytime.
5. If this was a `--config` run, stop here. If it was a real task, continue to Phase 1.

**If you find an older config**, it still loads — every version is forward-compatible, and a `version: 1` file reads as anonymous roles bound to `any`. Don't rewrite it mid-task; mention that `/implement --update` exists and carry on with the delivery.

## Updating (`--update`)

The current schema version is **3** (`references/agents-config.md` has the version table). `--update` moves a config forward **without changing a single model the user already chose** — that constraint is the whole value of the command. An update that silently re-routes a phase is indistinguishable from a bug, and there'd be no reason to trust it again.

1. **Read and report** the config's version and the current one. If they already match, say so and don't manufacture work — but still run the drift scan in step 3, since a current-version config can still contain stale commands.
2. **Explain what's new since *their* version**, framed as what it changes for them rather than as a changelog. A v2 user should hear "Cursor, Gemini, Kimi and Grok are first-class now, so that `shell` block you wrote for Gemini collapses to three lines" — not a recital of things they already have.
3. **Scan for drift** and report it whether or not the version moved: `shell` bindings that now have a first-class equivalent; flags that no longer exist (`--full-auto`); a bare file path passed where a CLI expects prompt text; roles bound only to named hosts with no `any:` binding, which silently degrade everywhere else; a `grok` binding on a read-only phase; `defaults.fallback` naming a model alias instead of a role.
4. **Ask only what you can't safely decide**, grouped into one pass: which harnesses they actually drive `/implement` from now, which model each role should use on any harness being added (never pick a tier for them), whether to convert each `shell` binding, and any fix with a real trade-off. Everything mechanical — bumping `version:`, preserving bindings, adding an `any:` binding that reproduces current behavior — needs no confirmation.
5. **Write it, keep a `.bak` if the rewrite is substantial**, and show the resolved table per harness so the user can see their existing routing is untouched and only the new rows are new.

## Spawning runners

**`type: claude` on a `claude_code` host:** use the Agent tool. Set `subagent_type` (`Explore` for read-only investigation, `general-purpose` for implementation/tests/review), `model` to the configured alias (`opus|sonnet|haiku|fable`), and `run_in_background: false` when you need the result inline before the next wave (Phases 4/6), or leave it in the background for Phase 7. Launch all agents of one wave in a single message so they run concurrently.

**`type: claude` on any other host:** shell out — `claude -p --model <alias> --add-dir {CWD} --permission-mode <plan|acceptEdits> --output-format text`, brief on stdin. Use `plan` for read-only phases and `acceptEdits` for writing ones.

**`type: codex | cursor | gemini | kimi | grok`:** write the brief to a file under the scratchpad, then run the CLI's recipe from **`references/harnesses.md`** — read it rather than reconstructing a command from memory, because the six differ on every axis that matters. Two traps it exists to prevent:

- **Naming a file in argv doesn't make a CLI read it.** Only `codex` and `claude` take the brief on stdin; the rest want the text as a positional argument. Passing a path to those sends the agent the literal string `/path/to/brief.md` — a failure that reads as the model ignoring its instructions rather than as a bug.
- **Only `codex` (`-C`) and `cursor` (`--workspace`) have a working-directory flag.** For `gemini`, `kimi`, and `grok`, set the process cwd yourself; there is no `--cd` to invent.

Permission level always follows the phase — the harness's read-only flag on `investigate`/`code_review`, its auto-approve flag on the writing phases. **`grok` is the exception with no read-only flag at all**; if it's routed to a read-only phase, put the constraint in the brief as forcefully as you can and tell the user the guarantee is weaker there.

**`type: shell`:** substitute the config's `command` template — `{PROMPT}` / `{TASK_FILE}` / `{CWD}` / `{OUTPUT_FILE}` — and pipe `stdin:`'s file in if the binding sets one.

For every external CLI runner, use `run_in_background: true` on long runs and collect the output when it completes. **Before the first such call in a phase, verify the binary exists** (`command -v <bin>` — note it's `cursor-agent`, not `cursor`). If it's missing, fall back per below and tell the user. If a command fails on *argument parsing*, the CLI has moved past the recipe — check its `--help`, adapt, and tell the user the built-in recipe is stale rather than silently retreating to another model.

### Writing a delegated brief

A sub-agent can't pause to ask you questions — its first (and only) instruction has to carry everything it needs. Brief quality is the single biggest lever on multi-agent results: vague briefs cause overlapping work and rework. Every brief you send — investigation, implementation, tests, fixes — nails four things:

- **Objective** — the one outcome this agent owns, in a sentence.
- **Output format** — exactly what to return, and keep it uniform across siblings so you can consume them together (e.g. "a findings brief with file:line anchors"; "a summary of files changed + any deviations"; "review findings as severity / file:line / mechanism / scenario / fix").
- **Tools & sources** — where to look and what to use (specific files/dirs, `git log`, web for library X), so the agent doesn't rediscover the map from scratch.
- **Boundaries** — the exact files this agent owns, plus a firm "touch nothing else — that's another agent's job." Explicit boundaries are what stop parallel agents from colliding or duplicating each other's work.

Example (implementation task): *"**Objective:** add a `TransactionHistory` class. **Output:** a summary of what you changed + any deviations. **Tools/sources:** create `wallet/history.py`; mirror the style of `wallet/account.py:1-40`; no new deps. **Boundaries:** you own `wallet/history.py` only — do not edit `account.py`, the tests, or config; a later task wires it in."*

Example (spike task): *"**Objective:** answer one question — can `pdf-lib@1.17` flatten AcroForm fields on Node 18, or do we need a native binding? **Output:** verdict (yes / no / inconclusive), the exact command and its output that proves it, the versions you tested, and the path to what you built. **Tools/sources:** build a minimal repro in `<scratchpad>/spikes/pdf-flatten/` with its own `package.json` and install there; read `fixtures/sample-form.pdf` from the repo. **Boundaries:** write nothing outside that directory — do not add deps to the repo's `package.json` and do not modify any tracked file. This is throwaway code: I want the finding, not an implementation, so stop as soon as the question is answered and report 'inconclusive' rather than grinding if it isn't."*

### Runner resolution & fallback

Resolve a phase in three steps: look up its `use:` role(s) in `models:`; take the binding for the **detected host**, else the role's `any:` binding; if neither exists, use `defaults.fallback` (itself a role name, resolved the same way). All fallbacks route through `defaults.fallback` — never a hardcoded alias — so a user who sets it gets that honored.

- An external CLI runner whose binary isn't installed → that binding's `unavailable_fallback`, else `defaults.fallback`.
- A `claude` runner with an unrecognized model alias → `defaults.fallback`, warn.
- A role named in `use:` that isn't defined in `models:` → `defaults.fallback`, warn.
- `type: self` on a phase other than `planning` → treat as a `defaults.fallback` runner and warn (only planning/interaction can be done inline).
- Missing phase entry entirely → use the `balanced` preset's value for that phase.
- `strategy: race` with one resolved runner → a normal single run; nothing to race.

**Announce every substitution.** A silent downgrade is the worst failure mode here: the run completes, looks fine, and is quietly worse than what the user configured.

**A model failing for any *other* reason is not a fallback trigger.** A bad model slug, expired auth, or exhausted quota should surface as the error it is — the fix belongs to the user, and quietly rerouting to a different model hides the one piece of information they need.
