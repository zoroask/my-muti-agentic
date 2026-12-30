Focus creation/implementation work inside my-project/ by driving the
Web App Lead → Coder → Reviewer pipeline, scoped to a chosen
subproject.

## Steps
1. Use AskUserQuestion (skip only for fields already given as explicit
   arguments) with two questions:
   - **Subproject** — single-select. Read `my-project/` fresh each
     time and list every existing folder as an option, plus a final
     "Create new subproject" option. If "Create new subproject" is
     picked, follow up asking for a kebab-case name.
   - **Task** — what to create or implement. Offer a few common
     shortcuts as options ("New feature", "Fix/change existing
     behavior", "New subproject scaffold") but expect the real answer
     via free text ("Other"), since tasks are open-ended.
2. **Design choices** — if `my-project/<subproject>/design-recap.md` covers this task, use it.
   Otherwise run `/giveme-design` for the subproject and task (it copies choices already in
   `DESIGN.md`), and wait for its approval.
   Skip only when no UI or logic choice exists (typo, rename, wording).
3. Act as **Web App Lead** in the main session: read
   `.claude/agents/pipeline-planner-main-agent.md`, write its plan JSON
   from the task and the approved recap, then call the Coders and the
   Reviewer yourself. Never spawn the Lead as a sub-agent for this: a
   sub-agent has no Agent tool, so it cannot call them. Rules for the run:
   - Every path in `frontend_files` / `backend_files` of its plan JSON
     must be prefixed with `my-project/<subproject>/`.
   - Omit `frontend_files` (and skip Frontend Coder) if the task has
     no UI component; omit `backend_files` (and skip Backend Coder)
     if it has no server/API component. Don't invoke a coder for a
     side that doesn't apply.
   - Follow the persona's Orchestration section exactly (up to 3 review
     passes). The Reviewer is always its own sub-agent call: never review
     generated code yourself in its place.
   - Copy the recap into `design_choices` of the plan JSON; the
     Reviewer checks the code against it. A choice is missing: run
     `/giveme-design` for it first and write nothing.
4. Take the Reviewer's last result:
   - **FAIL after 3 passes:** report the remaining
     `frontend_feedback` / `backend_feedback` verbatim to the user.
     Write nothing to disk.
   - **PASS:** do NOT write any files yet — proceed to step 5.
5. Before writing anything, check whether each target file already
   exists under `my-project/<subproject>/`. Then present to the user
   per CLAUDE.md Rule 3:
   - **Summary** — what feature was planned and why these files.
   - **Action plan** — the list of files to be created/overwritten.
   - **Before/After** — for each file: existing content (or
     "(new file)") vs. the generated content from the coder's
     `=== FILE ===` block.
   - **STOP** — wait for explicit "yes".
6. On "yes": write each file from the coders' `=== FILE ===` blocks to
   `my-project/<subproject>/`, preserving the relative paths from the
   plan JSON.
7. When the work ends, whatever the result, run core-process Stage 10, step 8 if an
   agent returned `Lesson candidates:`. Add the Web App Lead's own items yourself.

## Rules
- Never write a generated file to disk before explicit user approval
  of the Before/After diff — this is not waived by the pipeline having
  already reached PASS internally.
- Keep every generated path inside `my-project/<subproject>/`. If
  the plan holds a path escaping that directory, correct the
  prefix before showing the diff — never write outside it.
- If a target file already exists, its current content is the
  "Before" — this command can overwrite existing app files (e.g. in
  `job-auto-apply/`), not just create new ones.
