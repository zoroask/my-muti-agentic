# Token Usage Monitor — Improvements and Hand-off

**Date:** 2026-12-31
**Status:** Working prototype. Reads real transcripts; splits usage by agent, skill, command and main session.
**Owner for changes:** Web App Lead, via `/focus-project` → `token-usage-monitor`.

---

## Current state

| Area | State |
|---|---|
| Backend | FastAPI + stdlib sqlite3, `127.0.0.1:8000` only |
| Frontend | React 18 + Vite + Tailwind, built to `backend/dist/`, offline |
| Data | `data/tokens.db`, filled by **Refresh**, auto-refresh (60 s, optional) or `scan.bat` |
| Start | `start.bat` (creates venv, installs, builds, starts, opens browser) |
| Verified | 79 sessions scanned, 0 errors; agent/skill/command tabs populated (2026-10-30). The 2026-12-31 changes: synthetic data only |

### Verified transcript fields (OQ1 closed 2026-10-30)
- Counted lines: `type == "assistant"` with `message.usage`.
- `attributionAgent` → agent name (e.g. `Design Lead`).
- `attributionSkill` → skill or command name; counted as **command** if typed as `<command-name>/x</command-name>` earlier in the same file.
- Lines repeat one `message.id` with identical usage: count each id once (5,018 lines → 2,175 messages).
- Known limit: a transcript copied under another name (`x - Copy.jsonl`) is counted twice. Copies with the same file name are not.
- Subagent transcripts live in `<session>/subagents/*.jsonl`; each file is its own session row.
- `attributionMcpServer` and `message.model` feed the By MCP and By Model tabs. The place of `totalCostUSD` in `cost-state` lines is not checked yet.

---

## Done on 2026-12-31 (all 17 items)

| Items | What changed |
|---|---|
| 1 | A picked day is the user's local day (sent as UTC instants) |
| 2 | `scan.bat` / `python backend/scanner.py` scan without the server; rows stay after a transcript is deleted |
| 3 | Overview shows `name (category)` |
| 4, 5 | By MCP and By Model tabs |
| 6 | Estimated cost card on Overview (**not checked on real transcripts**) |
| 7 | "Include agents" checkbox on By Command (**not checked on real transcripts**; approximate) |
| 8 | Auto-refresh checkbox: every 60 s, off by default |
| 9-13 | Plain `def` routes, `lifespan`, stale responses ignored, unique toast ids, `CLAUDE_TRANSCRIPT_DIR`, pytest suite |
| 14-17 | `.gitignore`, npm audit at 0 (vite 6.4.6, postcss 8.5.35), busy-port message, `DESIGN.md` updated |

## Upgrade an existing copy (once)

1. Stop the app.
2. Delete `backend/dist/`, because `start.bat` does not rebuild an existing one.
3. In `frontend/`, run `npm install`.
4. Run `start.bat`, then click **Refresh**.

**Do not delete `data/tokens.db`.** It is upgraded in place, and it may hold history that no longer exists anywhere else.

## Daily scan (Windows, run once)

Claude Code deletes old transcripts after a while (`cleanupPeriodDays`, default about 30 days; confirm). A daily scan keeps their counts. In a Command Prompt, with your real folder:

```
schtasks /Create /SC DAILY /ST 12:00 /TN TokenUsageScan /TR "\"C:\path\to\token-usage-monitor\scan.bat\""
```

`scan.bat` needs the virtual environment that `start.bat` creates. It exits with 1 on any error; Task Scheduler shows this as "Last Run Result". Remove the task with `schtasks /Delete /TN TokenUsageScan`.

## Tests

```
backend\.venv\Scripts\python.exe -m pip install -r backend\tests\requirements.txt
backend\.venv\Scripts\python.exe -m pytest backend\tests
```

---

## Hand-off checklist (Windows)

- [ ] Do the upgrade steps above; the dashboard opens at `http://127.0.0.1:8000`.
- [ ] Click **Refresh**; the toast shows sessions scanned, 0 errors. With an early start date, the totals are not lower than before the upgrade.
- [ ] Every tab shows rows. By MCP may be empty if no turn used an MCP server.
- [ ] Compare the estimated cost of one session with Claude Code's own figure.
- [ ] Tick "Include agents" on By Command and check one command whose agents you remember.
- [ ] Run `start.bat` a second time while the app runs; it says the port is busy.
- [ ] Run `scan.bat`; it prints `sessions_scanned=N errors=0`.
- [ ] Never store or commit prompt/response text or real transcripts (R7).

## Key files
| File | Role |
|---|---|
| `backend/scanner.py` | Reads `.jsonl`, de-duplicates, attributes, writes turns; also a command-line scan |
| `backend/db.py` | SQLite schema, in-place upgrade and date-filtered queries |
| `backend/routes/*.py` | `/api/summary`, `/api/by-{agent,skill,command,mcp,model}`, `/api/refresh` |
| `frontend/src/App.tsx` | Tabs, date filter, Refresh, data loading |
| `start.bat` / `scan.bat` | One-click setup and start / scan once |
| `demo/diagrams.html` | Data-flow diagrams (phone-friendly) |
