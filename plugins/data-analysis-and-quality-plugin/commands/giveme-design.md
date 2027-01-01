Let the owner choose UI/UX and logic options in detail before anything is
built, and record them as one approved Design recap. $ARGUMENTS names the
change, and the <project-root>/ subproject when there is one.

## Steps
1. If $ARGUMENTS is empty, ask in plain text: "What will be built or
   changed, and in which <project-root>/ subproject, if any?" Wait for the answer.
2. Read only the context the choices depend on: the affected files, and the
   subproject's DESIGN.md and design-recap.md if they exist. Never
   re-ask a recorded choice unless the change touches it. Choices already in
   DESIGN.md "UI design" go into the recap with source "design".
3. Scope: UI (screens, layout, style), logic (flow, rules, errors, data) or
   both. Typo, rename or wording only: say no choice exists and stop.
4. UI in scope: follow ui-design-selection steps 1–4. With no R-numbers, treat the change
   description as the requirement.
5. Logic in scope: follow logic-design-selection.
6. Cross-check: map each requirement to the screens or rules it needs. If two
   answers conflict, or one leaves out something a requirement needs, name it
   and state the assumption used.
7. Present the Design recap under plugin-rules § Approval gate, then STOP.
8. On "yes", write only `<project-root>/<subproject>/design-recap.md`. With no
   subproject write nothing: the recap goes into the plan of the task.

## Design recap format
- Header: subproject, change, date, scope (UI / logic / both)
- UI choices and Logic choices: question | choice | source (user / recommended / default)
- Assumptions: A-ID → statement
- Locked: builders follow these choices; a conflict is reported, never re-chosen.

## Rules
- Choices only; never build, route or offer a build from this command.
- Choosing options is not approval to build. The build needs its own "yes".
- Use generic styles only. Never copy a specific product's or brand's look,
  logo or assets. Fonts and icons must be openly licensed.
- Every default is shown in the recap; never choose silently.
- Not inside /project-design: Design Lead already runs ui-design-selection.
- No real data, credentials or secrets in the recap (plugin-rules § Secrets).
