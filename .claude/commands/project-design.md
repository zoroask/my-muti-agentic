Design a new my-project/ sub-project before anything is built: requirement
audit, system type, UI spec, system design with diagrams, schedule and an
offline demo, via the Design Lead. $ARGUMENTS is the idea or requirement.

## Steps
1. If $ARGUMENTS is empty, ask in plain text (no options): "What is the
   project name, and what should the system do, who uses it, and what 'done'
   looks like? Also: which OS, online or offline, deadline, and hours per day
   and days per week you can give it?" Wait for the answer. If a requirement was given without a
   name, ask only for the name. Never offer system types here; that is
   project-design-steps step 5.
2. Check that `.claude/agents/design-lead-sub-agent.md` exists (do not read
   it; the subagent loads it and its own skills), and read the `my-project/`
   folder listing. Turn the name into the folder name
   (lowercase kebab-case, e.g. "Expense Tracker" → `expense-tracker`); if that
   folder already exists, ask whether to pick another name or design inside it.
   If `DESIGN.md` already exists there, ask whether to overwrite it with a new
   Draft or pick another name; grant write access only after the answer.
3. Start the run: `python -m agent_runtime start design "<idea>"`. The runtime
   owns the phase order (A → B → C1 → C2), the 12-round cap and the final gate;
   follow its `STATUS` as `/run-agents` step 6 describes. Invoke the Design
   Lead with the `PROMPT` block plus the line "Write access granted:
   my-project/<subproject>/DESIGN.md only, as Status: Draft". After every
   reply, save it to a file and run `python -m agent_runtime record --agent
   "Design Lead" --output-file <path>`, then act on its reply:
   - QUESTIONS — ask them with AskUserQuestion (keep its order and the
     "(Recommended)" labels), then continue the same subagent (SendMessage)
     with the answers and its state block.
   - BLOCKED — the run stops; show the reason and the options it names. After
     the user answers, run `python -m agent_runtime resume` and continue the
     same subagent; or run `python -m agent_runtime abort`.
   - PHASE DONE — continue the same subagent at once (SendMessage) with its
     STATE block and the new `PROMPT` ("Continue to Phase <next>"). Never
     leave it idle after PHASE DONE.
   - PACKAGE — before recording it, check that its STATE Answers include
     steps 5 and 6 from the user. If not, do NOT record it: send those
     questions to the same subagent (SendMessage) and record only the reply
     that carries PACKAGE with the answers.
   Send input changes (new refs or files) only between passes. If one must go
   mid-pass, send one message: "apply and continue to Phase <X>"; never queue
   a second. Relay answers only; never ask the subagent to shorten, merge or
   skip question batches.
4. At the final gate, present the package per CLAUDE.md Rule 3 (audit
   verdict, the DESIGN.md draft summary, diagrams, schedule, demo plan), then
   STOP.
5. On "yes", run `python -m agent_runtime approve`, set DESIGN.md to
   `Status: Approved`, and, if a demo was chosen, build
   `my-project/<subproject>/demo/demo.html` yourself from STATE #3 and run the
   checks in `project-design-steps/demo.md` (grep for `http://`, `https://`,
   `fetch`, `XMLHttpRequest`; size under 1 MB). On anything else, run
   `python -m agent_runtime reject` and leave DESIGN.md as Draft; tell the user the
   Draft stays on disk. Then show
   the brief for the owning Lead (its approved recap is the UI design and
   decisions in DESIGN.md).

## Rules
- Design only: the output is DESIGN.md and the demo, for presenting to
  another team. Never start, offer or route a build from this command.
- No real data, credentials or secrets in DESIGN.md or the demo (Rule 4).
- GUI and TUI apps have no build cluster: record the gap, never assign one.
