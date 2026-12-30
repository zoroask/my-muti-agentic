Review one web page with the Reviewer-anything cluster (Web Review): UX/UI and
accessibility, content, technical/SEO, and trust/conversion. [task] is an
http(s) URL, then optional viewports (default `desktop,tablet,mobile`).

## Steps
1. If no URL is given, ask for one (Thai mode: "ส่ง URL ของหน้าเว็บที่ต้องการให้
   รีวิวมาได้เลย"). A loopback URL is only for a `my-project/` app the user has
   already started.
2. Act as **Web-Review Lead** in the main session: read its persona and follow
   the **web-review** skill (capture → text → four Reviewers → evidence check
   → cross-check → verdict → score), calling the four Reviewers yourself.
   Never spawn the Lead as a sub-agent: a sub-agent has no Agent tool, so it
   cannot call the Reviewers.
3. Show one Rule 3 Summary, then the skill's Output sections.
4. Give the path of `runs/webreview/<page>/report.md` and the screenshot
   folder, and say that the site was only read (GET), never changed.

## Rules
- Stop and report on capture exit 2, 5 or 6. Never review from memory.
- Pages behind a login are out of scope; never ask for or send credentials.
- A host outside the network allowlist fails with exit 5: tell the user to add
  it in the environment's network settings.
- Run files stay in `runs/webreview/` (gitignored); never commit them.
