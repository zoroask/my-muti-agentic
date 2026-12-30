---
name: web-review
description: "Review one web page or app screen (public URL, or a my-project/ app on localhost) for UX/UI and accessibility, content, technical/SEO and trust/conversion with four independent Reviewers, a code evidence check and one cross-check round, so every finding points to captured evidence. Use when the user says 'review this website', 'review the UX/UI', 'audit this page', or similar."
---

# Skill: Web Review

Review one web page the user names and return four scores, P0–P3 findings with evidence and fixes, and a four-Reviewer table. Used by the **Web-Review Lead** (Reviewer-anything cluster), which calls **Web Reviewer (UX & Accessibility)**, **Web Reviewer (Content)**, **Web Reviewer (Technical & SEO)** and **Web Reviewer (Trust & Conversion)**.

Goal: no invented findings. Code captures the page and measures what it can; every finding cites evidence ids that exist; two other Reviewers check the meaning; scores are computed, not judged.

## Scope
- In: one URL per review, the whole page at desktop (1366), tablet (768) and mobile (390); UX/UI and WCAG 2.2 AA; page content (Thai or English); metadata, headings, links, errors, size and load time; calls to action, contact routes and trust signals.
- Out: pages behind a login or paywall; submitting forms or testing flows; security testing (Security Lead); editing the app (Web App or Bug Fixer); a cited document summary (thai-doc-review).

## Files (all under `runs/webreview/<page>/`, gitignored)
`scan.json`, `shots/<viewport>-<n>.png`, `page.html`, `source-url.txt` from the capture script; `source.md`, `paragraphs.json` from the extract; then `findings-<U|C|T|R>.json`, `checked.json`, `xcheck-for-<R>.json`, `crosscheck.json`, `decisions.json`, `final.json` and `report.md`.

## Evidence ids
- `E<n>` — a `scan.json` evidence item: `page` (title, lang, description, canonical, Open Graph, H1, landmarks, forms, contact links), `timing`, `layout`, `horizontal_overflow`, `heading_skip`, `img_no_alt`, `input_no_label`, `control_no_name`, `low_contrast` (ratio and the WCAG need), `small_target` (under 24×24 px), `ctas`, `links`, `broken_link`, `console_error`, `failed_request`, `blocked_by_environment`, `capture_limit`. Items carry `viewport`, and `selector` and `box` when they point at an element.
- `S-<viewport>-<n>` — a screenshot slice of at most 2000 px; `y_from` and `y_to` place it on the page.
- `P<n>` — a paragraph of page text from `paragraphs.json`; a finding that cites one also carries a `quote` found in it.

## Finding format
```json
{"id": "U3", "reviewer": "U", "priority": "P1", "title": "<short>", "detail": "<what the user meets and why it matters>",
 "evidence": ["E12", "S-mobile-1"], "quote": "<only with a P-id>", "fix": "<smallest change>"}
```
Reviewers: U = UX & Accessibility, C = Content, T = Technical & SEO, R = Trust & Conversion. Priority: **P0** blocks the page's main task or excludes a user group; **P1** seriously hurts it; **P2** noticeable; **P3** polish. The detail says no more than the evidence shows. When the page leaves it open which side is right, the fix names both options. Reviewers return only the JSON list and their lesson line.

**Cross-check rules:** agree only when the cited evidence shows the whole finding and the priority fits the definition. Disagree when the evidence does not show it, the finding generalises beyond its viewport or element, the priority is inflated, or the fix picks one side of something the page leaves open.

## Steps
1. **Capture** — `node scripts/webreview_scan.mjs <url>` (optional `--viewports desktop,tablet,mobile`).
   - Exit 2 (refused URL), 5 (cannot load, often a host not on the network allowlist) or 6 (Playwright missing): STOP and tell the user. Never review from memory, a search snippet or an older capture.
   - Loopback URLs are for a `my-project/` app the user has started; the script never starts or changes an app.
2. **Text** — run the `NEXT=` command it prints (`thaidoc_extract.py page.html --out <run>`). Exit 4 (no readable text): the Content Reviewer works from screenshots only, and its findings cite `S-` ids.
3. **Brief** — give each Reviewer the run folder, its focus, the URL and the user's goal. Copy each Reviewer's lessons into its brief. State that `blocked_by_environment` hosts, and console errors that follow from them (a script from a blocked host "is not defined"), are sandbox effects, not site defects.
4. **Review** — call the four Reviewers in parallel. Each looks at every screenshot slice and the scan items for its lens. No Reviewer sees another's work in this round.
5. **Evidence check** — save each list as `findings-<U|C|T|R>.json` and run `python scripts/webreview_evidence.py check <run> <run>/findings-U.json <run>/findings-C.json <run>/findings-T.json <run>/findings-R.json`. Every `DROPPED=` finding is removed and listed in the internal notes with its reason; it is never repaired by hand.
6. **Cross-check (one round)** — `python scripts/webreview_evidence.py assign <run> <run>/checked.json` writes `xcheck-for-<R>.json` (each finding goes to the next two Reviewers in the order U, C, T, R). Call the four in parallel with their file and the cross-check rules. Each returns `{id, verdict, reason}`. Save them together as `crosscheck.json`: `{"U": [...], "C": [...], "T": [...], "R": [...]}`.
7. **Verdict** — `python scripts/webreview_evidence.py verdict <run>/checked.json <run>/crosscheck.json`.

   | Evidence check | Two checkers | Status |
   |---|---|---|
   | pass | agree + agree | `confirmed` |
   | pass | agree + disagree | `lead`: the Lead opens the evidence, writes `decisions.json` `{id: confirmed|rejected}` with a reason in the notes, and runs verdict again with `--decisions` |
   | pass | disagree + disagree | `rejected` (listed in notes) |
   | fail | — | dropped in step 5 |
   | pass | a checker gave no verdict | `unverified` (kept apart) |

8. **Score** — `python scripts/webreview_evidence.py score <run>/final.json`: per lens, 100 − 25×P0 − 10×P1 − 4×P2 − 1×P3 over `confirmed` findings, floor 0.
9. **Answer** — the output below, also saved as `report.md`.

## Output
1. **Scores** — the four lens scores and the URL, final URL and capture time from `source-url.txt` (the page can change later).
2. **Findings** — `confirmed` findings, P0 first: priority, title, viewport, detail, evidence ids (with the quote for a P-id), fix.
3. **Reviewer table** — one row per confirmed finding: id, lens, priority, the two checkers' votes.
4. **⚠ Unverified** — `unverified` findings, kept apart; never scored.
5. **Internal notes (English)** — dropped and rejected findings with reasons, Lead decisions, blocked hosts, `capture_limit` if any, viewports captured.

## Limits
- One URL and one cross-check round per review. At most 8 Reviewer calls (4 review + 4 cross-check).
- GET only: the capture aborts every other request, keeps no cookies, never logs in, and checks at most 30 same-origin links. The full page is captured up to 20000 px per viewport.
- URL guard: private, link-local and `.internal` hosts are refused as written and as resolved in DNS, for the page and for everything it loads or opens (the script's own guard proxy). Behind a company proxy set `HTTPS_PROXY`. A `refused_hosts` item means the page tried to reach an internal host. Review only hosts the user names.
- Reviewers never use the web; the Lead never adds outside facts or findings.
- Run files stay in `runs/webreview/` (gitignored); never commit them.

## Sources
Patterns adapted, not copied, from three openly licensed projects:
- `zubair-trabzada/ai-marketing-claude` (MIT, Copyright (c) 2026 Zubair Trabzada) — a Lead that captures the page once and runs parallel lens subagents with a 0–100 score per lens; technical and trust checklists.
- `Eremitia/ui-audit-skill` (MIT, Copyright (c) 2026 Eremitia) — a finding needs evidence and a user consequence; the non-mutating contract (GET only, no form submit, no login); WCAG 2.2 AA as the accessibility bar.
- `peterhadorn/webdesign-agency-skills` (Apache-2.0) — desktop and mobile screenshots, console errors and a business-language report. Changes: scripted capture instead of a browser MCP, three viewports, evidence ids and cross-check added.

## Related skills
- `thai-doc-review` — a cited summary or Q&A about the page text.
- `design:accessibility-review` and `design:design-critique` — deeper single-lens reviews of a design.
- `constrained-decoding` — the finding JSON is a schema; reject a reply that is not valid JSON and ask once for a corrected list.
