Review an existing <project-root>/ subproject: timeline, status and risks.
Read-only. [task] names the subproject and what to review.

## Steps
1. If [task] is empty, ask in plain text: "Which subproject, and what
   should I review (timeline, status, risks, or all)?" If a path or
   folder name is given, treat it as the subproject.
2. Read the `<project-root>/` listing. Check the folder exists; if not,
   list the existing folders and ask.
3. Read the subproject's DESIGN.md, README.md and history-log.md.
   Read other files only when a finding needs them.
4. Apply the project-schedule skill: check dates, buffer, critical
   path, dependencies, risks, and done vs planned.
5. Present per plugin-rules § Approval gate: findings as [H]/[M]/[L], a proposed
   timeline fix, and open questions. STOP.

## Rules
- Read-only. Never write, build or start a design run from here.
  To change DESIGN.md, use /project-design after approval.
- Never translate Thai source text. Mask PII.
- No secrets in the output (plugin-rules § Secrets).
