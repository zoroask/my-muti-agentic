---
name: presentation-review
description: "Review a slide deck (.pptx or .pdf), its speaker script (speaker notes, .txt, .md or pasted text), or both, with two independent Reviewers, a code evidence check and one cross-check round, so every finding points to a slide, a quote and a sourced rule. Use when the user says 'review my presentation', 'check my slides', 'review my speaker script', or similar."
---

# Skill: Presentation Review

Review one presentation and return two scores, P0–P3 findings with evidence, a rule id and a fix, and example rewrites. Used by the **Presentation-Review Lead** (Reviewer-anything cluster), which calls **Presentation Reviewer (Slides)** and **Presentation Reviewer (Speech)**.

Goal: no invented findings and no rule without a stated origin. Code extracts and measures; every finding cites evidence ids that exist and one rule from `reference.md`; the other Reviewer checks the meaning; scores are computed, not judged.

## Scope
- In: one deck (.pptx, or .pdf with text), its script, or both; story line, titles, density, evidence, charts, readability, spoken language, slide–script match, likely questions.
- Out: making or editing slides; speaking time; voice, gestures and stage presence; whether a fact is true in the world (`verification-rigoureuse`); a document (`thai-doc-review`) or web page (`web-review`).

## Files (all under `runs/presreview/<name>/`, gitignored)
`deck.json`, `paragraphs.json`, `source.md`, `shots/slide-<n>.png` from the extract; `script.txt` for pasted text; then `findings-<L|K>.json`, `checked.json`, `xcheck-for-<L|K>.json`, `crosscheck.json`, `decisions.json`, `final.json` and `report.md`.

## Evidence ids
- `P<n>` — a paragraph with its `slide` and `part` (`title`, `body`, `table`, `chart`, `script`); a finding that cites one carries a `quote` found in it.
- `E<n>` — a measured item: `slide` (characters, lines, pictures, charts, smallest text, hidden), `no_title`, `duplicate_title`, `small_text` (under 20 pt), `low_contrast` (only when text and its own box have plain colours), `img_no_alt`, `number_only_in_script`, `no_script`, `pii_masked`, `notes_replaced`, `unread_object`, `capture_limit`.
- `S-<n>` — the picture of slide n.

## Finding format
```json
{"id": "L2", "reviewer": "L", "rule": "R1", "priority": "P2", "slide": 3, "title": "<short>",
 "detail": "<what the audience meets and why it matters>", "evidence": ["P9", "S-3"],
 "quote": "<only with a P-id>", "fix": "<smallest change>", "example": "<rewrite, when wording is the problem>"}
```
Reviewers: L = Slides (R1–R7), K = Script (R8–R14). `slide` is a number; for a problem across slides, use the first slide it shows on and cite the others. Priority: **P0** misleads the audience or leaks sensitive data; **P1** the main message or the request is lost; **P2** noticeable; **P3** polish. Reviewers return only the JSON list and their lesson line.

**Cross-check rules:** agree only when the evidence shows the whole finding, the rule fits and the priority matches its definition. Disagree when the detail goes beyond the evidence, the rule is applied as a hard limit without harm to this audience, the priority is inflated, or the example adds a fact that is not in the deck or script.

## Steps
1. **Confirm** — the audience type (`executive`, `training`, `academic`, `external`; more than one is allowed) and the goal: what the audience should know, decide or do. Ask when not given. The deck must be inside the project (for example under `runs/`).
2. **Extract** — save pasted script text as `runs/presreview/<name>/script.txt`, then run `python scripts/presreview_extract.py <deck> [--script <file>] --out runs/presreview/<name>`. Leave the deck out for a script-only review.
   - Exit 2 (bad file), 4 (no readable text) or 5 (script not paired): STOP and tell the user. For 5, ask which part belongs to which slide; the markers are lines such as `สไลด์ 3`.
   - Tell the user which slides have `pii_masked` before the review. Masking covers emails, phone numbers and Thai ID numbers in the text only: names are not detected and the pictures are not masked. When the pictures must not be read, run again with `--no-images`.
3. **Brief** — give each Reviewer the run folder, the audience type, the goal, its rules and its lessons.
4. **Review** — call the Reviewers in parallel, one per lens that has input (`REVIEW_SLIDES=`, `REVIEW_SCRIPT=`). Neither sees the other's work in this round.
5. **Evidence check** — save each list as `findings-<L|K>.json` and run `python scripts/presreview_evidence.py check <run> <run>/findings-L.json <run>/findings-K.json`. Every `DROPPED=` finding is removed and listed in the internal notes with its reason; it is never repaired by hand.
6. **Cross-check (one round)** — `python scripts/presreview_evidence.py assign <run> <run>/checked.json` writes `xcheck-for-<L|K>.json` (each finding goes to the other Reviewer). Call in parallel, as fresh calls, each Reviewer whose file is not empty, also one whose own lens had no input. Save the answers as `crosscheck.json`: `{"L": [...], "K": [...]}`.
7. **Verdict** — `python scripts/presreview_evidence.py verdict <run>/checked.json <run>/crosscheck.json`.

   | Evidence check | The other Reviewer | Status |
   |---|---|---|
   | pass | agree | `confirmed` |
   | pass | disagree | `lead`: the Lead opens the evidence, writes `decisions.json` `{id: confirmed or rejected}` with a reason in the notes, and runs verdict again with `--decisions` |
   | pass | no verdict | `unverified` (kept apart) |
   | fail | — | dropped in step 5 |

8. **Score** — `python scripts/presreview_evidence.py score <run> <run>/final.json`: per lens, 100 − 25×P0 − 10×P1 − 4×P2 − 1×P3 over `confirmed` findings, floor 0. The score ranks the work left to do; it has no outside benchmark.
9. **Answer** — the output below, also saved as `report.md`. When a slides and a script finding share one cause, list them together under both ids; the scores stay as computed.

## Output
1. **Scores** — the slides and script scores (or "not reviewed"), the files, the audience and the goal.
2. **Fix first** — the 3 findings that matter most for the goal, one line each.
3. **Findings** — `confirmed` findings, P0 first: priority, slide, rule id, title, detail, quote, fix, example.
4. **Likely questions** — the R13 findings as question and slide.
5. **Sensitive data** — slides with masked data; the user checks them, the pictures and the names by eye.
6. **Sources** — each rule id used, its source and its evidence strength from `reference.md`.
7. **⚠ Unverified** — `unverified` findings, kept apart; never scored.
8. **Internal notes (English)** — dropped and rejected findings with reasons, Lead decisions, `capture_limit` and `unread_object` items.

## Limits
- One presentation and one cross-check round per review. At most 4 Reviewer calls (2 review + 2 cross-check).
- The source files are never changed; example rewrites stay in the report.
- Measured contrast covers plain colours only; theme colours, pictures and gradients are judged from the slide picture. The picture comes from LibreOffice, so fonts can differ from PowerPoint: never report a font or line-wrap defect from the picture alone.
- Run files stay in `runs/presreview/` (gitignored); never commit them.

## Related skills
- `anthropic-skills:pptx` — change the deck after the review, when the user asks.
- `constrained-decoding` — the finding JSON is a schema; reject a reply that is not valid JSON and ask once for a corrected list.
