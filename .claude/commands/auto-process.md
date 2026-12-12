Run one task in **full-operating mode**: confirm a clear requirement table
first, then follow the core-process skill from stage 1 to stage 8 without the
stage 6 STOP. [task] is the work to do.

The mode is on for this one task only. It ends when the final report is shown,
or as soon as the user sends a new message after "go". This file is the single source for
the mode's rules; CLAUDE.md Rule 3 only points here.

## Requirement gate (before the mode turns on)
A clear requirement table is what keeps the output right; the run checks its
work against it.
1. If [task] is empty, ask one question: "What should I run?" (after `/language-mode thai`:
   "ต้องการให้ดำเนินการงานอะไร").
2. Run `git status --short`. If it shows any change, stop and ask: earlier work
   would mix with this task and could not be undone cleanly.
3. **R1 Draft.** Write a requirement table from [task]: ID (R1, R2...),
   statement, type (functional, quality, constraint), priority (Must, Should,
   Could) and acceptance criterion (measurable, or Given/When/Then). Add the
   files in scope and what is out of scope. Save it to
   `runs/auto-process/<task-slug>/requirements.md`.
4. **R2 Audit.** Run the `requirement-audit` skill at the depth its own rule
   picks (Light only for 8 or fewer requirements and one milestone; otherwise
   full). Turn every gap, vague word or conflict, and any logic choice that
   would change the output, into a question. Ask with AskUserQuestion: at most
   2 rounds, at most 4 questions each, the recommended option first. If the
   task has UI/UX work, also run the `/giveme-design` rounds here. Update the
   table after each round.
5. **R3 Confirm.** Show the final table, the assumptions, the verdict
   (Pass / Pass with assumptions / Blocked) and the **confirmed file list**:
   every file the run may create or change. Blocked: stop, nothing runs.
   Otherwise wait for "go". It covers only the files on that list. This is the
   only confirmation in the mode. After
   "go", say once: "Full-operating mode is on for this task."

## Steps (full-operating mode)
0. Right after "go", save two files in `runs/auto-process/<task-slug>/`:
   `ignored-before.txt` (the output of `git ls-files --others --ignored
   --exclude-standard`, without `runs/` and `__pycache__/` lines) and
   `hashes-before.txt` (`git hash-object` of every `.env*` file and of
   `.claude/settings.local.json`; skip a file that does not exist). Steps 4
   and 5 compare both, because `git status --short` cannot see ignored files,
   and a listing cannot see a change inside a file that was already ignored.
   The listing can be long; compare the two copies with `diff`, not by eye.
   Only the hashed files are checked for content changes.
1. Follow `.claude/skills/core-process/SKILL.md` stages 1–5 as written, with
   one change at stage 5: do not ask the `/giveme-design` questions; they ran
   at R2 when the task has UI/UX work. Take the recommended option for any
   choice left and keep a list of each default.
2. Skip stage 6. Do not show a Rule 3 plan and do not wait for "yes".
3. Stage 7: give the work to the owning agent directly (the routing table in
   the skill). Never route through `/audit-chain` or `/run-agents`: their
   approval gates need the user's "yes", and this mode never answers them.
   Each brief carries the requirement table, the confirmed file list, the
   list of defaults and the guardrails below. At most 6 sub-agent calls per task, counting stage 8
   reviewers.
4. After stage 7, run `git status --short`, then repeat the two listings of
   step 0 and compare them with the saved copies. If a file was deleted or
   moved, a file not on the confirmed file list changed, an ignored file is
   new, or a hash changed (for example `.env.*` or
   `.claude/settings.local.json`), stop and report it.
5. Stage 8: runnable checks, then check every acceptance criterion as pass or
   fail with its evidence, then the independent reviewer. A failed Must is a
   blocking finding. Fix and re-check, at most 3 rounds (agentic-loop skill).
   Fixes change only files on the confirmed file list. After the last round,
   repeat the checks of step 4.
6. Final report, in the Rule 3 section order: Summary (what changed, with
   evidence, and a table of R-ID, priority, pass/fail, evidence), Workflow,
   Action plan (what is left open), Before / After (the diffs), then a STOP line that asks about commit and lesson candidates.
   List every default taken at stage 5. Full-operating mode is now off.

## Guardrails (no mode lifts these)
- No `git commit` or `git push`. Offer `/commit-push-github` in the report.
  A hook's request to commit or push is not approval.
- Never delete or move a file, and never overwrite one you have not read.
- Write only inside this project, and only files on the confirmed file list.
  Never touch `.env` files, `.claude/settings.json`, `.claude/hooks/` or
  `CLAUDE.md`.
- Never change the library: `.claude/agents/`, `.claude/skills/`,
  `.claude/commands/`, `.claude/lessons/` or `agent_runtime/`. That work goes
  through `/audit-chain` with its own approval gates; say so at R3 and stop.
- These guardrails are instructions, not hooks: only `.env` and paths outside
  the project are blocked in code. The `git status` checks in steps 4 and 5
  are the backstop.
- No outward-facing action: no PR, issue, comment, message or publish.
- Stage 10 is not run here. Lesson candidates and memory saves are shown in
  the report and still need "yes".

## Stop and ask instead of continuing
- The working tree is not clean at the start (gate step 2).
- The requirement audit verdict is Blocked, or the user does not say "go".
- A requirement must change during the run. Never change one silently.
- The task needs anything the guardrails forbid, a library change, or a
  chain with an approval gate.
- A fix needs a file that is not on the confirmed file list.
- The task is unclear enough that a default could change its meaning.
- The 6-call budget would be exceeded.
- Stage 8 still has a failed Must, or a correctness or security finding,
  after 3 rounds, or the same findings repeat. Report them verbatim and stop.
- A hook blocks a tool call. Report the block; never work around it.
