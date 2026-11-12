---
name: logic-design-selection
description: "Round-by-round logic choices (trigger, input/output, rules, errors, retries, data) recorded as a logic spec; called by /giveme-design. Use when the user says 'choose the logic', 'logic options', or similar."
---

# Skill: Logic Design Selection

Let the user choose how a feature or script behaves before it is built. Selection only, no code.

## Steps
1. Read context: the change, DESIGN.md, the owner's standards skill. Rank options, recommended first.
2. Ask in rounds (project-design-steps Conventions: max 4 per batch, Ask less, "Decide the rest" ends early):
   - Round 1 — Flow: trigger (manual, schedule, event), input source and format, output format, result location
   - Round 2 — Rules: validation, edge cases (empty, duplicate, missing), new business rules
   - Round 3 — Failure: on error (stop, skip and log, retry), retry limit and wait, who is told and how
   - Round 4 — Data and state: kept between runs, overwrite or append, safe to re-run, log detail
3. Cross-check: every rule names its input; every error path has an end state; conflicts are named with the assumption used.
4. Recap: question | choice | source; list every default taken. Offer one pass of changes.
5. Return the table to the caller.

## Rules
- Never choose silently.
- Choices must fit the owner's standards skill (e.g. python-automation-standards retry and logging rules).
- Skip a round whose answers would not change the build; record its recommended options.
