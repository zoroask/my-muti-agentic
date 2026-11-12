Let the owner choose UI/UX and logic options in detail before anything is
built, and record them as one approved Design recap. $ARGUMENTS names the
<project-root>/ subproject and the change.

## Steps
1. If $ARGUMENTS is empty, ask in plain text: "Which <project-root>/ subproject,
   and what will be built or changed?" Wait for the answer.
2. Read the subproject's DESIGN.md and design-recap.md if they exist. Never
   re-ask a recorded choice unless the change touches it. Choices already in
   DESIGN.md "UI design" go into the recap with source "design".
3. Scope: UI (screens, layout, style), logic (flow, rules, errors, data) or
   both. Typo, rename or wording only: say no choice exists and stop.
4. UI in scope: follow ui-design-selection steps 1–4. With no R-numbers, treat the change
   description as the requirement.
5. Logic in scope: follow logic-design-selection.
6. Present the Design recap under plugin-rules § Approval gate, then STOP.
7. On "yes", write only `<project-root>/<subproject>/design-recap.md`.

## Design recap format
- Header: subproject, change, date, scope (UI / logic / both)
- UI choices and Logic choices: question | choice | source (user / recommended / default)
- Assumptions: A-ID → statement
- Locked: builders follow these choices; a conflict is reported, never re-chosen.

## Rules
- Choices only; never build, route or offer a build from this command.
- Every default is shown in the recap; never choose silently.
- Not inside /project-design: Design Lead already runs ui-design-selection.
- No real data, credentials or secrets in the recap (plugin-rules § Secrets).
