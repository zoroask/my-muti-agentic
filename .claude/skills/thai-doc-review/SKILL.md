---
name: thai-doc-review
description: "Read, summarize, check and answer questions about a Thai document (.docx, .pdf, .xlsx, .md) or a public Thai web page (URL) with three independent Readers, a code quote check and one cross-check round, so every statement is quoted from the source. Use when the user says 'review this Thai document', 'summarize this document', 'check this document', or similar."
---

# Skill: Thai Doc Review

Read a Thai document or public web page the user provides and return a cited summary, a list of issues, a three-Reader table and, after that, answers to questions about it. Used by the **Thai-Doc Lead** (Reviewer-anything cluster), which calls **Thai-Doc Reader (Content)**, **Thai-Doc Reader (Language)** and **Thai-Doc Reader (Facts)**.

Goal: no hallucination. Every statement is a claim with a paragraph id and a word-for-word quote. Code checks the quote; two other Readers check the meaning. When the source does not say it, the answer is "ไม่พบในเอกสาร".

## Scope
- In: summary of the content; language and structure issues; numbers, dates, names and contradictions inside the document; questions answered from the document.
- Out: pages behind a login, cookies or paywall; web page design and accessibility (`design:accessibility-review`); official-letter format rules (ระเบียบงานสารบรรณ), any edit to the source file, outside facts or web search.

## Files (all under `runs/thaidoc/<document>/`, gitignored)
For a URL first `page.html` and `source-url.txt` from the fetch script; then `source.md`, `paragraphs.json`, `chunks.json`, `facts.json`, `spell-hints.json` (only with PyThaiNLP) from the extract script; then `claims-A.json`, `claims-B.json`, `claims-C.json`, `checked.json`, `crosscheck.json` and `report.md`.

## Claim format
```json
{"id": "C3", "reader": "C", "type": "number", "text": "<Thai sentence>", "para": "P12", "quote": "<words exactly as in P12>"}
```
`para` may be a list (a contradiction cites both sides). The text says no more than the quote and keeps its modality (a request is never turned into "ต้อง"). Arithmetic and era conversions go in an optional `calc` field, never in the text. Readers return only the JSON list and their lesson line.

**Cross-check rules:** agree only when the quote supports the whole text with nothing added. Check a `calc` for arithmetic only. Disagree when a claim generalises ("elsewhere the document…") without holding for every paragraph, or when a fix picks one side of something the document leaves open.

## Steps
1. **Extract** — run `python scripts/thaidoc_extract.py <file>`.
   - URL: first run `python scripts/thaidoc_fetch.py <url>`, then the `NEXT=` command it prints. Exit 2 (refused or not HTML) or 5 (fetch failed, often a host not on the network allowlist): STOP and tell the user; never review from memory or a search snippet. If the extract gives exit 4 or clearly misses the main text (a JavaScript page), render it with Playwright, save `page.content()` over `page.html`, and run the extract again.
   - A web page carries menus, links and repeated items: Readers summarize the main content and ignore navigation text.
   - Exit 3 (PDF): extract the text with the `pdf` skill (OCR if scanned) to a `.txt` with one `\f` between pages, then run the script on that file.
   - Exit 4 (unreadable or garbled Thai) or exit 2: STOP and tell the user what failed. Never review a guess.
   - The script keeps the text as written and masks Thai ID numbers, phone numbers and emails; names stay.
2. **Brief** — for each chunk in `chunks.json` (one chunk for 30 pages or fewer), give each Reader the path to `source.md`, the chunk's paragraph range and the user's goal. Give Reader (Facts) `facts.json` for the whole document, and Reader (Language) `spell-hints.json` when it exists. Copy each Reader's lessons into its brief.
3. **Read** — call the three Readers in parallel. Each reads the whole chunk, writes the key points of the whole text as claims, then adds claims for its focus. No Reader sees another's work in this round.
4. **Quote check** — save each Reader's JSON as `claims-<A|B|C>.json` and run `python scripts/thaidoc_quotes.py check <run> claims-A.json claims-B.json claims-C.json --out <run>/checked.json`. Every `DROPPED=` claim is removed and listed in the internal notes with its reason; it is never repaired by hand.
5. **Cross-check (one round)** — give each Reader the passing claims of the other two (ids, text, para, quote, calc) and the cross-check rules above, and call the three in parallel. Each returns `{id, verdict, reason}`. Save them as `crosscheck.json`.
6. **Verdict** per claim:

   | Quote check | Two checkers | Verdict |
   |---|---|---|
   | pass | agree + agree | ✅ ยืนยัน |
   | pass | agree + disagree | Lead opens the paragraph and decides ✅ or ❌, with the reason |
   | pass | disagree + disagree | ❌ ไม่ยืนยัน (removed; listed in notes) |
   | fail | — | dropped in step 4 |
   | pass | a checker gave no verdict | ⚠ ยังไม่ยืนยัน (kept apart from the summary) |

7. **Merge** — run `thaidoc_quotes.py group <run>/checked.json` to merge claims about the same paragraph into one line that names the Readers who found it. Run `thaidoc_quotes.py coverage <run> <run>/checked.json`; read every `UNCITED=` heading and say in the notes whether it holds a key point the Readers missed (as `⚠`, never as a new fact without a quote).
8. **Answer** — the output below, also saved as `report.md`.
9. **Q&A** — each later question: find the paragraph in `source.md`, write the answer as a claim, and run `thaidoc_quotes.py check` on it. No passing quote: answer "ไม่พบในเอกสาร". Never answer from memory or from an earlier summary alone.

## Output
1. **สรุปสาระสำคัญ** — ✅ claims only, grouped by topic, each line ending `(P12)`.
2. **จุดที่ควรแก้** — ✅ claims of type `spelling`, `register`, `structure`, `reference`, `number`, `date`, `name`, `contradiction`, `issue`: what, where (P-id), quote, suggested fix.
3. **ตาราง 3 Reader** — one row per merged point: point, P-id, A / B / C found it (✓), cross-check result.
4. **⚠ ยังไม่ยืนยัน** — kept apart; never mixed into 1 or 2.
5. **Internal notes (English)** — dropped claims and reasons, Lead decisions, uncited headings, chunk count, masked count, spell hints on or off.

## Limits
- One cross-check round; no second.
- At most 6 Reader calls per chunk (3 read + 3 cross-check). Above 3 chunks, tell the user the call count and ask before going on.
- Readers never use the web; the Lead never adds outside facts.
- Web pages: only public http(s) pages, fetched once per review; `source-url.txt` records the URL and fetch time, and the report names both, because the page can change later.
- The source file is never edited. Suggested fixes are suggestions in the report.

## Related skills
- `pdf` — PDF text and OCR (step 1). `docx` and `xlsx` — when a file has content the script cannot read (embedded objects, charts).
- `long-context-lost-in-the-middle` — put the goal at the start and end of a long Reader brief.
- `constrained-decoding` — the claim JSON is a schema; reject a Reader reply that is not valid JSON and ask once for a corrected list.
