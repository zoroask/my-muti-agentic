Review a slide deck and its speaker script with the Reviewer-anything cluster
(Presentation Review): two Reviewers, sourced rules, code evidence check and one
cross-check. [task] is the path of a .pptx or .pdf deck, a script (.txt or .md),
or both; then optionally the audience and the goal.

## Steps
1. If no file or script text is given, ask for it (Thai mode: "ส่งไฟล์สไลด์ หรือ
   วางบทพูดที่ต้องการให้รีวิวมาได้เลย"). The file must be inside the project, for
   example under `runs/`.
2. If the audience type (executive, training, academic, external) or the goal of
   the talk is not given, ask both in one question before reading the deck.
3. Act as **Presentation-Review Lead** in the main session: read its persona and
   follow the **presentation-review** skill (confirm → extract → two Reviewers →
   evidence check → cross-check → verdict → score), calling the Reviewers
   yourself. Never spawn the Lead as a sub-agent: a sub-agent has no Agent tool,
   so it cannot call the Reviewers.
4. Show one Rule 3 Summary, then the skill's Output sections.
5. Give the path of `runs/presreview/<name>/report.md`, and say that the source
   files were only read, never changed.

## Rules
- Stop and report on extract exit 2, 4 or 5. Never guess which slide a part of
  the script belongs to.
- Speaking time, voice and body language are not reviewed.
- Never invent a fact in an example rewrite; mark what is missing.
- Run files stay in `runs/presreview/` (gitignored); never commit them.
