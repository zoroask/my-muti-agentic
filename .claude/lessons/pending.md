# Pending lessons

Candidates that wait for the user. They are **not lessons**: no agent uses them and no brief quotes them.
Written only by `scripts/lessons_queue.py`; the user decides in `/review-lessons`.

## P-5ee168b8
- agent: design-lead-sub-agent
- date: 2026-12-31
- topic: duplicate money limits
- rule: for money projects, ask capital and check the minimum deposit before offering limits.
- why: Percentage loss limits were offered before capital and contract margin were known, and 5,000 baht proved unworkable
- kind: add
- waits: unsure
- class: low
- advice: reject — It duplicates P-79750d77, and its one extra condition (minimum deposit) is kept in the wording suggested there.

## P-79750d77
- agent: design-lead-sub-agent
- date: 2026-12-31
- topic: capital before limits
- rule: for money projects, ask capital and check the minimum trade size before offering limits.
- why: Percentage loss limits were offered before capital and minimum trade size were known
- kind: add
- waits: unsure
- class: low
- advice: edit — It is a new and useful questioning order, not covered by the saved lessons or the three skills, and one wording can also cover P-5ee168b8.
- suggested: For money projects, ask the capital and check the minimum deposit or margin and the minimum trade size before offering limits.

## P-4b090ab2
- agent: design-lead-sub-agent
- date: 2026-12-31
- topic: minimum size calculation
- rule: compute every line of a size rule before quoting a minimum.
- why: The minimum real capital was first computed from the loss-limit line only, and the gap line was larger
- kind: add
- waits: unsure
- class: wait
- advice: edit — The method is useful and not covered elsewhere, but 'every line of a size rule' is unclear without the original case.
- suggested: Before quoting a minimum, compute the minimum that each condition of the sizing rule requires, and quote the largest.

## P-b42fd5cd
- agent: design-lead-sub-agent
- date: 2026-12-31
- topic: achievable pass conditions
- rule: check that offered pass conditions can be met under the planned rule.
- why: The 20-closed-trades condition was offered before the trading rule's possible trade frequency was checked, and 3 months turned out too short
- kind: add
- class: low
- advice: edit — The requirement audit checks that requirements are feasible, but nothing says to check pass conditions before offering them as options.
- suggested: Before offering pass conditions (such as a trade count or a test period), check that the planned rule can meet them in that time.
