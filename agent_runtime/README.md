# agent_runtime

A stdlib-only state machine that sequences Claude Code subagent invocations.

## What it is for

The project already had multi-agent chains described in `.claude/commands/`.
The problem with describing a chain in prose is that prose is a request: an
agent can ignore "do NOT apply anything yet", and once did — the pipeline
coders wrote to disk and scope-crept despite explicit instructions not to.

This package moves the parts that must not be negotiable out of the prompt and
into code:

| Enforced here, not in a prompt | Where |
|---|---|
| Which agent may run next | `state.Run.record` refuses any other agent |
| The 3-pass cap | `state.Run._settle_verdict` |
| Stopping a loop that repeats itself | same, via `previous_findings` |
| Pausing for user approval | `chains.Step.gate` / `Chain.final_gate` |
| A record of what actually ran | `transcript.py` → `runs/<id>/transcript.jsonl` |

## What it deliberately does not do

**It never calls an LLM API.** There is no `anthropic` import and no API key,
so it adds no cost beyond the Claude Code session you are already in. All
model work happens as Claude Code subagents, using the personas in
`.claude/agents/` — the same files this package reads to validate a chain.

That split is the whole design: **Python decides the order, Claude Code does
the thinking.**

## Requirements

Python 3.10+. No dependencies — standard library only, so there is no
`requirements.txt` to install.

## Use it from Claude Code

    /run-agents audit "harden env_guard.py"
    /full-audit-and-testing

See `.claude/commands/` for what those commands do on your behalf.

## Use it directly

    python -m agent_runtime list
    python -m agent_runtime validate
    python -m agent_runtime start audit "harden env_guard.py"
    python -m agent_runtime record --agent "Architect Advisor" --output-file plan.md
    python -m agent_runtime approve
    python -m agent_runtime abort --reason "why"
    python -m agent_runtime resume
    python -m agent_runtime status
    python -m agent_runtime audit

Every command prints `KEY=value` lines, with long text wrapped in `<<<` /
`>>>`, so the calling session can act on the result without guessing.

## The chains

`audit` — mirrors `/audit-chain`:

    Architect Advisor -> Bug Fixer -> [gate] -> Bug Fixer -> PA Right-Hand Audit
                              ^                                       |
                              +---------------- FAIL, max 3 passes ----+

`pipeline` — mirrors the Web App Lead orchestration behind `/focus-project`:

    Web App Lead -> Frontend Coder + Backend Coder -> Web App Reviewer
                                  ^         (parallel)             |
                                  +------- FAIL, max 3 passes -----+
                                                                   |
                                             [gate: write to disk] -+

`design` — mirrors `/project-design`; the Design Lead runs one phase per reply:

    Design Lead A -> B -> C1 -> C2 -> [final gate: approve DESIGN.md]

A step with `repeat_until` stays on the same phase (a question round) until a
whole line of the reply is its marker (`PHASE DONE`, or `PACKAGE` for C2). A
marker that is only mentioned in prose does not count. `Chain.max_rounds` caps
the rounds (`ROUND=n/max` in the status block); at the cap the run is
`EXHAUSTED`.

## Statuses

`RUNNING`, `AWAITING_APPROVAL`, then one of: `DONE`, `STALLED`, `EXHAUSTED`,
`REJECTED`, `ABORTED` (closed with `abort`), or `BLOCKED`. A reply with a line
that is `BLOCKED` or `BLOCKED - reason` stops any step; `BLOCKED` is not final: after the user answers,
`resume` continues at the same step, or `abort` closes the run.

## Verdicts

A chain's last step decides PASS or FAIL. Two modes, both in `state.classify`:

- `audit` — findings are the lines marked `[x]`; a clean report has none.
- `json` — the first JSON object in the output must carry `"status": "PASS"`.

On FAIL the chain restarts from step 1, carrying the findings into the next
prompt — unless the findings are identical to the previous pass (`STALLED`) or
the pass cap is reached (`EXHAUSTED`).

## Whole-project audit

    python -m agent_runtime audit

Runs ten deterministic checks over every file, runs the test suite, and writes
a self-contained `audit-report.html`:

| Check | Catches |
|---|---|
| Agent personas | missing frontmatter, duplicate names, empty bodies |
| Skill index | `.claude/skills/README.md` drifting from the files on disk |
| Command index | a command that exists but is undocumented, or vice versa |
| Hook wiring | a hook script nothing references, or a settings file naming a script that is not there (reads `settings.local.json` too; a script launched from outside, such as by an OS protocol handler, opts out with a `hook-wiring: external` comment) |
| Chain wiring | a chain naming a missing or retired agent |
| Agent lessons | an active persona with no `## Lessons` section, a lesson file over 30 lines, with PII, or with no matching agent |
| Python syntax | anything that will not parse |
| Doc links | relative markdown links pointing at deleted files |
| Git hygiene | `.env`, databases, logs or PDFs tracked in git |
| Memory budget | Claude Code memory drifting from the CLAUDE.md § Memory budget: index over 40 lines, entries over 12 lines or missing `Summary`/`Why`/`Ref`, `details/` files over 60 lines, untagged profile lines, index/file mismatches, secret-shaped values (read-only; reported by file name only) |

Severity follows `.claude/skills/repo-security-audit/SKILL.md`: `[H]` breaks
operation, leaks data or silently misbehaves; `[M]` noticeable gap; `[L]`
cosmetic. Secret files are reported **by name only** — their contents are never
read.

Flags: `--html PATH`, `--findings PATH` (merge a subagent's report),
`--include-references` (audit the vendored `references/` tree too),
`--no-tests`, `--memory-dir PATH` (memory folder to check; default
`~/.claude/projects/<project-slug>/memory`), `--strict` (exit 1 on any `[H]`).

`/full-audit-and-testing` wraps this: Python does the checks above, then
`PA Right-Hand Audit & Testing` adds the judgement half, and both land in one
report.

## Layout

    registry.py    parse .claude/agents/*.md into Agent objects
    chains.py      the three chains (audit, pipeline, design), declared as plain data
    state.py       the state machine: gates, pass cap, stagnation stop
    transcript.py  append-only JSONL ledger
    audit.py       the deterministic whole-project checks
    report.py      render an audit as self-contained HTML
    cli.py         the KEY=value command surface

## Tests

    python -m unittest discover -s tests -t .

The suite needs no network, no API key, nothing to pay for. `test_chains.py` checks
every agent named by a chain still exists in `.claude/agents/`, which is what
catches a renamed persona before a run does.
