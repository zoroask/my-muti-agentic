Review a Thai document or public web page with the Reviewer-anything cluster
(Thai Doc Review).
[task] is a file path or an http(s) URL, then an optional mode: `summary` (default), `fix` (issues first) or
`qa "<question>"`.

## Steps
1. If no file is given, ask for one (Thai mode: "ส่งไฟล์เอกสาร (.docx, .pdf,
   .xlsx, .md) ที่ต้องการให้รีวิวมาได้เลย"). Check that the file exists and is
   inside this project; never read a file outside it without permission
   (CLAUDE.md Rule 2). A URL needs no such check; the fetch script refuses
   internal hosts, and a host the network does not allow stops the review.
2. Act as **Thai-Doc Lead** in the main session: read its persona and follow
   the **thai-doc-review** skill (extract → three Readers → quote check →
   cross-check → merge), calling the three Readers yourself. Never spawn the
   Lead as a sub-agent: a sub-agent has no Agent tool, so it cannot call the
   Readers.
3. Show one Rule 3 Summary, then the skill's Output sections. In `fix` mode
   put "จุดที่ควรแก้" first. In `qa` mode answer the question as a quoted claim,
   or "ไม่พบในเอกสาร".
4. Give the path of `runs/thaidoc/<document>/report.md` and say that the
   source file was not changed. Later questions about the same document go to
   Thai-Doc Lead as Q&A (skill step 9).

## Rules
- Pages behind a login are out of scope; never ask for or send credentials.
- Read-only on the source. Run files stay in `runs/thaidoc/` (gitignored);
  never commit them.
- Stop and report on extract exit 2, 3 without PDF text, or 4. Never review a
  guess.
- More than 3 chunks: state the Reader call count and wait for "yes".
- Official-letter format is out of scope.
