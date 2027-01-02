- 2026-12-12 · Start -> Goal sizing · Check the 3-day item limit while writing the Start -> Goal list, not at schedule time.
  Why: S8 was over 3 days and had to be split into S13 and S14 in Phase C2 · Approved by user
- 2026-12-12 · Merged rounds · When a cap forces merged UI rounds, list every skipped item as a default in the spec, never drop it silently.
  Why: navigation, motion, accessibility, components and icons were defaulted without asking the user, and the user only saw them at the recap · Approved by user
- 2027-01-02 · capital before limits · For money projects, ask the capital and check the minimum deposit or margin and the minimum trade size before offering limits.
  Why: Percentage loss limits were offered before capital and minimum trade size were known · Approved by user
- 2027-01-02 · minimum size calculation · Before quoting a minimum, compute the minimum that each condition of the sizing rule requires, and quote the largest.
  Why: The minimum real capital was first computed from the loss-limit line only, and the gap line was larger · Approved by user
- 2027-01-02 · achievable pass conditions · Before offering pass conditions (such as a trade count or a test period), check that the planned rule can meet them in that time.
  Why: The 20-closed-trades condition was offered before the trading rule's possible trade frequency was checked, and 3 months turned out too short · Approved by user
