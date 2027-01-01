# Pending lessons

Candidates that wait for the user. They are **not lessons**: no agent uses them and no brief quotes them.
Written only by `scripts/lessons_queue.py`; the user decides in `/review-lessons`.

## P-5ee168b8
- agent: design-lead-sub-agent
- date: 2026-12-31
- topic: general
- rule: for money projects, ask capital and check the minimum deposit before offering limits.
- why: Percentage loss limits were offered before capital and contract margin were known, and 5,000 baht proved unworkable
- kind: add
- waits: unsure

## P-79750d77
- agent: design-lead-sub-agent
- date: 2026-12-31
- topic: general
- rule: for money projects, ask capital and check the minimum trade size before offering limits.
- why: Percentage loss limits were offered before capital and minimum trade size were known
- kind: add
- waits: unsure

## P-4b090ab2
- agent: design-lead-sub-agent
- date: 2026-12-31
- topic: general
- rule: compute every line of a size rule before quoting a minimum.
- why: The minimum real capital was first computed from the loss-limit line only, and the gap line was larger
- kind: add
- waits: unsure

## P-b42fd5cd
- agent: design-lead-sub-agent
- date: 2026-12-31
- topic: general
- rule: check that offered pass conditions can be met under the planned rule.
- why: The 20-closed-trades condition was offered before the trading rule's possible trade frequency was checked, and 3 months turned out too short
- kind: add
