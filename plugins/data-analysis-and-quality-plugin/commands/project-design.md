Design a new <project-root>/ sub-project before anything is built: requirement
audit, system type, UI spec, system design with diagrams, schedule and an
offline demo, via the Design Lead. $ARGUMENTS is the idea or requirement.

## Steps
1. If $ARGUMENTS is empty, ask in plain text (no options): "What is the
   project name, and what should the system do, who uses it, and what 'done'
   looks like? Also: which OS, online or offline, deadline, and hours per day
   and days per week you can give it?" Wait for the answer. If a requirement was given without a
   name, ask only for the name. Never offer system types here; that is
   project-design-steps step 5.
2. Check that the Design Lead subagent is available by name (do not read
   its file; the subagent loads it and its own skills), and read the `<project-root>/`
   folder listing. Turn the name into the folder name
   (lowercase kebab-case, e.g. "Expense Tracker" → `expense-tracker`); if that
   folder already exists, ask whether to pick another name or design inside it.
   If `DESIGN.md` already exists there, ask whether to overwrite it or pick
   another name.
3. Invoke the Design Lead subagent with the request. The phase order is
   A → B → C1 → C2, then D if a demo was chosen; one phase per pass. The
   Design Lead is read-only and writes nothing. Loop on its reply:
   - QUESTIONS — ask them with AskUserQuestion (keep its order and the
     "(Recommended)" labels), then continue the same subagent (SendMessage)
     with the answers and its state block.
   - BLOCKED — stop and show the reason and the options it names. After the
     user answers, continue the same subagent with the answer, or end the run
     if the user says so.
   - PHASE DONE — continue the same subagent at once (SendMessage) with its
     STATE block and "Continue to Phase <next>". Never leave it idle after
     PHASE DONE.
   - PACKAGE — check that its STATE Answers include steps 5 and 6 from the
     user. If not, send those questions to the same subagent (SendMessage);
     leave the loop only when they are answered. If a demo was chosen and not
     returned yet, continue the same subagent to Phase D first.
   Stop after 12 passes and show where it got to. Send input changes (new refs
   or files) only between passes. If one must go mid-pass, send one message:
   "apply and continue to Phase <X>"; never queue a second. Relay answers only;
   never ask the subagent to shorten, merge or skip question batches.
4. Present the package per plugin-rules § Approval gate (audit verdict, design,
   diagrams, schedule, demo summary), then STOP.
5. On "yes", write only `<project-root>/<subproject>/DESIGN.md`, with
   `Status: Approved` as its first line, and, if a demo was produced,
   `<project-root>/<subproject>/demo/demo.html`, from the package's
   `=== FILE ===` blocks. For a demo, run the checks in `project-design-steps/demo.md`
   (grep for `http://`, `https://`, `fetch`, `XMLHttpRequest`; size under 1 MB).
   On anything else, write nothing and tell the user that no file was saved.
   After writing, show the brief for the owning Lead (its approved recap is the
   UI design and decisions in DESIGN.md).

## Rules
- Design only: the output is DESIGN.md and the demo, for presenting to
  another team. Never start, offer or route a build from this command.
- No real data, credentials or secrets in DESIGN.md or the demo (plugin-rules § Secrets).
- GUI and TUI apps have no build cluster: record the gap, never assign one.
