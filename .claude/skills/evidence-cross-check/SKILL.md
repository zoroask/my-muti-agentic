---
name: evidence-cross-check
description: "Review pattern for multi-reviewer work: every finding cites evidence ids, code drops findings whose evidence does not exist, two other reviewers check the meaning, and scores are computed. Use when the user says 'cross-check findings', 'evidence check', 'verify the review', or similar."
---

# Skill: Evidence Cross-Check

A procedure for any review run by several independent reviewers (for example PA Right-Hand Audit or Game Reviewer findings). Goal: no invented findings. Adapted from the Reviewer-anything pattern in the owner's `bot-muti-agentic` repo; no Thai-document or web-capture parts.

## Finding format
Each finding is one JSON object, and reviewers return only the JSON list plus their lesson line:
```json
{"id": "U3", "reviewer": "U", "priority": "M", "title": "<short>", "detail": "<what happens and why it matters>",
 "evidence": ["<file:line>", "<command output id>"], "quote": "<exact words from a cited file>", "fix": "<smallest change>"}
```
Priority follows the repo-security-audit scale: **[H]** breaks operation, leaks data or silently misbehaves; **[M]** noticeable gap; **[L]** cosmetic. The detail says no more than the evidence shows.

## Steps
1. **Brief** — give each reviewer its lens, the files or run folder, and its lessons (`.claude/lessons/<agent>.md`). No reviewer sees another's work in this round.
2. **Review** — call the reviewers in parallel; each returns its finding list.
3. **Evidence check (open the source, no impression)** — for every finding, open each cited location and confirm it exists and the `quote` appears in it word for word. Drop any finding that fails and list it, with the reason, in the internal notes. Never repair a dropped finding by hand.
4. **Cross-check (one round)** — give each reviewer the passing findings of two other reviewers (id, detail, evidence, quote) and these rules: agree only when the evidence shows the whole finding and the priority fits the definition; disagree when the evidence does not show it, the finding generalises beyond what was seen, the priority is inflated, or the fix picks a side the source leaves open. Each returns `{id, verdict, reason}`.
5. **Verdict** per finding:

   | Evidence check | Two checkers | Status |
   |---|---|---|
   | pass | agree + agree | `confirmed` |
   | pass | agree + disagree | `lead`: the lead opens the evidence, decides, and writes the reason |
   | pass | disagree + disagree | `rejected` (listed in notes) |
   | fail | — | dropped in step 3 |
   | pass | a checker gave no verdict | `unverified` (kept apart, never scored) |

6. **Score** — per lens, 100 − 25×[H] − 10×[M] − 3×[L] over `confirmed` findings only, floor 0. Count them (or use a script); never score by impression.
7. **Report** — scores, confirmed findings ([H] first) with evidence and fix, a table of each finding's checkers' votes, `unverified` findings apart, and English internal notes (dropped, rejected, lead decisions). A defect reported under several lenses is listed once and noted.

## Limits
- One cross-check round; no second.
- At most 2 × reviewer-count calls per review (review + cross-check).
- Reviewers never add outside facts; the lead never adds findings of its own.
- Run files go under `runs/` (gitignored); never commit them.
