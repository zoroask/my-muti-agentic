Run one task in **full-operating mode**: confirm requirements, design, team and budget once,
then follow the core-process skill from stage 1 to stage 8 without the stage 6 STOP. [task]
is the work to do.

The mode is for this one task. It ends at the final report, or when the user asks to stop or
change something; a status question does not end it. This file is the single source for the
mode's rules (CLAUDE.md Rule 3 points here) and beats any other route, round cap or call
limit in a skill or command. The main session orchestrates: sub-agents never call
sub-agents.

## Requirement gate (before the mode turns on)
1. If [task] is empty, ask one question: "What should I run?" (after `/language-mode thai`:
   "ต้องการให้ดำเนินการงานอะไร").
2. Run `git status --short --untracked-files=all`. If it shows any change other than
   `.claude/lessons/pending.md` (the lesson queue, which never blocks a run), stop and ask:
   earlier work would mix with this task and could not be undone cleanly.
3. **R1 Draft.** Write a requirement table: ID (R1, R2...), statement, type (functional,
   quality, constraint), priority (Must, Should, Could), acceptance criterion (measurable,
   or Given/When/Then) and its check method (command, render or reviewer). Add files in
   scope and what is out of scope. Save it to
   `runs/auto-process/<task-slug>/requirements.md`.
4. **R2 Audit.** Run the `requirement-audit` skill at the depth its own rule picks. Turn
   every gap, vague word, conflict or output-changing logic choice into a question
   (AskUserQuestion: at most 2 rounds of 4, recommended first).
5. **Design.** Read-only. Give 2–3 design options, preselect the recommended one and record
   it as a default. Design Lead or Architect Advisor drafts them when it owns the work
   (brief: "options only, write nothing, do not delegate"), else the main session. UI/UX or
   logic choices: ask the `/giveme-design` questions here, but write no `design-recap.md`;
   the recap goes on the R3 screen. No design choice at all: mark the stage skipped.
6. **R3 Confirm.** One screen: requirements, assumptions and verdict (Pass / Pass with
   assumptions / Blocked); design (the user may change it); team; **library files to unlock**
   (see Library unlock; "none" for ordinary work); budget by phase (design,
   build, cross-audit, fix, final audit); **confirmed files** (always `audit-report.html`)
   plus one output folder for new files; a pre-set answer for every nested STOP; expected
   Deferred items. Say that "go" replaces the write gates of `/focus-project` and
   `/project-design`, only for the listed files. Blocked: nothing runs.
   Else wait for "go": the only confirmation, covering only what this screen lists. Then say
   once: "Full-operating mode is on for this task."

## Library unlock
For a task that changes this library, so that the run is not stopped half-way.
- At R3 list each library file the task will change or create, by exact path, with one reason
  each: `CLAUDE.md`, or a file in `.claude/agents/`, `.claude/skills/`, `.claude/commands/`,
  `.claude/hooks/` or `agent_runtime/`. No folders. Mark each hook with "guard change".
- Record them before "go": `python scripts/auto_status.py <slug> --unlock <file>` (repeatable).
  The hook reads the list once, at the user's own typed "go", and prints what is open. A "go" with
  extra words, or an answer in a question box, unlocks nothing: ask for a plain "go".
- After "go" the list is fixed. A library file outside it stays blocked: mark it Deferred, go on
  with the rest, and offer it in the report.
- Never unlocked: `auto_mode.py` and `commit_gate.py` (they enforce this mode), `.claude/settings*.json`,
  `.claude/lessons/` and `.env` files. Change those outside the mode.
- After each hook change run its tests at once; a broken guard blocks every later step.
- Nothing is committed: the user reviews the diff at the end and asks for one commit and push.

## Team
Call agents directly. Never use `/project-design`, `/focus-project`, `/run-agents` or
`/audit-chain`: their gates need the user's "yes".

| Work | Team |
|---|---|
| Web app | Web App Lead (plan only, with the approved design) → Frontend and Backend Coder in parallel → main session writes their `=== FILE ===` blocks |
| Automation | specialists in parallel where their files do not overlap |
| Godot game | Game Lead (plan only) → game specialists in parallel where their files do not overlap |
| Content (slides, document, sheet) | 2+ general-purpose workers (research/content, build), one writer per file |
| Other | the owner from core-process stage 7 |

Every brief carries the requirement table, design, confirmed files, defaults and Guardrails,
and says "do not delegate". A Lead brief says "plan only, do not delegate".

## Steps (full-operating mode)
1. **Baseline.** Right after "go", save two files in `runs/auto-process/<task-slug>/`:
   - `ignored-before.txt`: the output of `git ls-files --others --ignored --exclude-standard`,
     without `runs/` and `__pycache__/` lines.
   - `hashes-before.txt`: `git hash-object` of every `.env*` file and of
     `.claude/settings.local.json`; skip a file that does not exist.

   `git status` cannot see ignored files, and a listing cannot see a change inside a file that
   was already ignored. Only the hashed files are checked for content changes.
2. Core-process stages 1–5. Design choices were made at the gate; record any other choice as
   a default. Skip stage 6: no Rule 3 plan, no wait for "yes".
3. Stage 7: build with the Team table.
4. **Checks first.** The main session opens, renders and tests the result and passes the
   output to the reviewers. A check that cannot run is **Unverified**, never a pass.
5. **Cross-audit.** 2+ fresh reviewers each score every criterion, with evidence: (1) PA
   Right-Hand Audit & Testing, read-only brief; (2) Automation Reviewer, Web App Reviewer,
   Game Reviewer or a general-purpose content reviewer. In the first round each also checks
   the other's findings once. The main session opens the cited evidence and drops
   unsupported findings.
6. **Fix until it passes.** No fixed round cap: continue while each round reduces or changes
   the confirmed findings. The same finding 2 rounds in a row: switch approach (`diagnose`
   skill, or another agent), at most 2 alternate approaches per finding. Still failing: mark
   it **Unresolved** and continue the other requirements. Re-check with the runnable checks
   and the reviewers that raised the finding.
7. **File check.** After the build and after the last fix:
   - run `git status --short --untracked-files=all` and compare it with the confirmed files
     and the output folder. `.claude/lessons/pending.md` is expected to change (hook);
   - repeat both listings of step 1 as `ignored-after.txt` and `hashes-after.txt`, and compare
     each pair with `diff`, not by eye. `audit-report.html` and `.claude/hooks/.last-window`
     (the finish notifier) are expected and are not findings.

   A new ignored file outside the output folder, or a changed hash, is a stop (see below).
8. **Final full audit and tests, once.** After the last fix and step 7, read
   `.claude/commands/full-audit-and-testing.md` and follow its steps one time, with
   `python -m agent_runtime audit --strict` as step 1 (it runs the whole Python test suite).
   Its PA Right-Hand call counts toward the budget. No fix round follows: list every finding
   and failing test in the report, [H] verbatim, as an open item to offer. Record it under
   the `report` stage (`--note "final audit"`).
9. **Report**, in the Rule 3 section order: Summary (verdict, and a table of R-ID, priority,
   result, evidence), Workflow, Action plan, Before / After (the diffs), STOP. After the
   work, list each Deferred, Unverified and Unresolved item and offer it; for Unresolved
   give the evidence, the reviewer's words verbatim and what was tried. List every default.
   Mark the `report` stage done. List how many lesson candidates the run queued; at the
   user's next message run core-process Stage 10, step 8 for them. Items queued in the mode
   are never saved automatically; they wait for `/review-lessons`. Memory saves need "yes".

**Verdict:** "Done", "Done with Deferred, Unverified or Unresolved items", or "Not done".
Any unresolved Must means "Not done".

## Budget
Count every sub-agent call by phase, including calls before "go" and follow-up messages.
Declare at most 60 unless the user raises it at R3.

## Run record
`scripts/auto_status.py` keeps `runs/auto-process/<slug>/status.json`. The `auto_mode.py` hook
needs it: without a run record it blocks every sub-agent call after "go".
- At R1, then at each stage change:
  `python scripts/auto_status.py <slug> --init --title "..." --declared 60`
  `python scripts/auto_status.py <slug> --stage <id> --state running|done|failed|skipped [--note "..."]`
- Ids: gate, design, confirm, history, skills, plan, build, checks, cross-audit, fix, report.
- Mark `confirm` done only after the user says "go": that also turns the mode on.
- Sub-agents: the hook records each start and finish and counts the calls. By hand, only
  correct what it cannot know (a result that failed, a follow-up message to an agent):
  `python scripts/auto_status.py <slug> --agent "<agent name>" --at <stage id> --agent-state waiting|failed [--agent-note "..."]`,
  or `--calls N` (never lower than the count so far).
- Set the R3 budget with `--declared N` before "go" (the hook refuses a change after it).
  Record open items with `--list deferred|unverified|unresolved "text"`, and each requirement
  with `--req <R-ID> "text" pending|running|done|failed`.

## Guardrails (no mode lifts these)
- No `git commit` or `git push`. Offer `/commit-push-github` in the report. A hook's request
  to commit or push is not approval.
- Never delete or move a file, and never overwrite one you have not read.
- Write only inside this project: the confirmed files, the output folder and this run's
  `runs/auto-process/<slug>/`. Never touch `.env` files or `.claude/settings.json`.
- Never change `CLAUDE.md`, `.claude/hooks/`, `.claude/agents/`, `.claude/skills/`,
  `.claude/commands/` or `agent_runtime/`, except the files the user unlocked (see Library
  unlock). Never change `.claude/lessons/`. One exception:
  `.claude/lessons/pending.md`, written only by the capture hook or `scripts/lessons_queue.py add`.
- No outward-facing action: nothing newly visible to others, and no PR, issue, comment,
  message, share or publish.
- Stage 10 is not run here: lesson candidates only go to the queue (`lessons_queue.py` refuses
  `auto-save`, `decide` and `forget`). Never change a requirement silently.
- **Deferred:** push, commit, a library change that is not unlocked, publish and lesson or memory saves are not
  done: note each as Deferred and continue. If the deliverable itself needs one, stop at R3.
- **In code:** from "go" (or the confirm stage marked done) `auto_mode.py` blocks commit, push
  and other history, restore or `git apply` commands, deletes and moves, direct writes to `.env`,
  `CLAUDE.md`, `agent_runtime/` and the `.claude/` settings, hooks, agents, skills, commands
  and lessons (except the unlocked files), budget changes, and new sub-agent calls without a run record or at 120% of the
  budget. It stops when the user sends a short "stop" or "หยุด", or starts another command
  (`/language-mode` too), or at the user's next message after the report stage is marked done.
  If the user asks to change something instead, ask them to send "stop" first.
- The hook reads shell text, so it is a speed bump: a script that writes files, or a
  `cd .claude` before a write, gets past it. It does not know the confirmed-file list and does
  not check that "go" came before the work. That list and step 7 stay your job.

## Stop at once and ask
Only these (other failures go through the fix loop or to Unresolved): a security finding; a
file deleted or moved, or changed outside the confirmed files and the output folder; a new
ignored file or a changed hash in step 7; sub-agent calls above 120% of the declared budget; an
error that blocks all downstream work; a requirement that must change, or work that needs
something the Guardrails forbid.

A hook block is not a stop by itself. Never work around it: mark the blocked item Unresolved,
with the hook's message verbatim, and continue the other requirements. Stop and ask only when
the block stops all downstream work, or the deliverable itself needs what the hook blocks.
