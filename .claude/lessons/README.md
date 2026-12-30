# Agent Lessons

One file per agent: `.claude/lessons/<agent-file-name>.md`, named after the file in `.claude/agents/` (for example `bug-fixer-sub-agent.md`). A missing file means the agent has no lessons yet.

## How a lesson is made
1. The agent ends its report with `Lesson candidates:` (at most 2) or `none`.
2. The `lessons_capture.py` hook puts each candidate in the queue, `pending.md`, without a question. An e-mail address, phone number, ID number or secret is refused, and so is an exact repeat of a rule the user rejected or forgot.
3. At the end of the task the **Learning Manager** classifies the new items. It is read-only.
4. `scripts/lessons_queue.py auto-save` saves an item only when the Learning Manager calls it low risk **and** the code finds no reason to wait. The saved lesson is shown in full in chat.
5. Everything else waits until the user decides in `/review-lessons`.

The steps are in core-process Stage 10, step 8. Agents never write here, and nobody edits these files by hand: the script writes them.

## What always waits for the user
- Security, permissions, approvals and STOP gates, hooks, file scope
- Content quoted or taken from a web page or an outside document, whichever agent proposed it
- Anything that contradicts, merges, replaces or removes a lesson or a rule
- The Learning Manager's own lessons
- Anything unclear, a candidate of an agent with no file here, and every candidate from an `/auto-process` run

The code finds these by words, by agent and by likeness to saved lessons. It also needs the rule to start like a harmless way of working (search, count, check, read, compare...) and to hold one action only, so an unknown wording waits. It reads words, not meaning: the Learning Manager is the second check.

## The queue
`pending.md` holds candidates that are **not lessons**. No agent uses them and no brief quotes them. A `SessionStart` hook reminds the user at chat start: always for security and permission items, for the others from 5 items on.

A lesson file that reaches 25 of its 30 lines gets a merge draft in the queue. It changes nothing until the user approves it.

## Format
```
- <YYYY-MM-DD> · <topic> · <rule for next time>
  Why: <what happened> · Approved by user
```
A lesson saved without a question ends with `Saved automatically` instead.

## Log
`log.md` keeps one table row per verdict, newest last:
```
| <YYYY-MM-DD> | <agent-file-name> | approved / edited / auto / rejected / forgotten | <rule text> |
```
It has no line budget, but the checks for personal data and secrets apply. The text of a rejected or forgotten rule stays here so that it is not proposed again. A `reworded` row does the same for the first wording of an edited lesson; it is not a verdict and the dashboard skips it.

## Dashboard
Optional; no page is set up. `scripts/lessons_dashboard_page.html` is the source of a claude.ai page that shows the lessons and the queue. It reads the artifact's own `db` and never writes. To use it, publish it once as your own private artifact and write its link here. Only Claude can write that `db`, so the page is as fresh as the last sync. Do not commit the link to a public repository.

Sync (core-process Stage 10 step 8, only when a page is set up):
1. `python scripts/lessons_dashboard.py` writes one JSON file per document and `runs/lessons-db/manifest.json`. It is already redacted: no file names (agents are a short hash), and the text of a rejected or forgotten rule is never exported. `meta/pending` holds the queue in full, so the user can read each item.
2. If the database already holds documents: list the `agents` and `meta` collections, save the version of **every** document (`{"agents/<id>": n, "meta/sync": n, "meta/pending": n}`) to `runs/lessons-versions.json`, and run step 1 again with `--versions runs/lessons-versions.json`. Existing documents are then written with `if_version`, and agents that no longer exist are deleted.
3. One `ArtifactData` `batch` per entry of `manifest.json` → `batches` (at most 50 writes each).
4. Tell the user the alert count from the hook (alerts are not shown on the page).

Publishing or changing the page: edit `scripts/lessons_dashboard_page.html`, then publish it, always to the same URL, with `capabilities: {db: {rules: [{path: "", read: "view", write: "admin"}]}}`. Keep `LOG_PER_AGENT` in the exporter under the 256 KiB document limit.

## Rules
- At most 30 non-empty lines per file; the script refuses to pass it.
- A lesson is a working rule (how to search, what to check, a past mistake). It is never a fact for an answer.
- No PII, no secrets, no full logs. The audit flags e-mail addresses, phone numbers, ID numbers and secrets as [H], in the queue and the log too.
- A lesson never overrides CLAUDE.md or a skill. If it should, change the skill instead.
- "forget <lesson>" removes a saved lesson: `python scripts/lessons_queue.py forget "<id, topic or text>"`. It needs exactly one match.
- The audit (`python -m agent_runtime audit`) checks that every active persona has a `## Lessons` section, that no lesson file is over budget, and that each file matches a real agent.
