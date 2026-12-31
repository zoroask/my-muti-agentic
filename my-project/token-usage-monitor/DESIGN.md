# Token Usage Monitor — Design

**Subproject:** `my-project/token-usage-monitor/`
**Owner:** Web App Lead (FastAPI + React)
**Date:** 2026-10-29
**Depth:** Full (13 requirements, 1 milestone)

---

## Requirements

| ID | Statement | Type | Priority | Acceptance Criterion |
|---|---|---|---|---|
| R1 | Show token usage (input, output, cache read, cache write) for D:\my-muti-agentic sessions | Functional | Must | Dashboard loads; all 4 token fields visible per category |
| R2 | Token usage split by agent | Functional | Must | Each agent name appears as its own row/chart segment |
| R3 | Token usage split by skill | Functional | Must | Each skill name appears as its own row/chart segment |
| R4 | Token usage split by command | Functional | Must | Each command name appears as its own row/chart segment |
| R5 | Unattributed turns shown as "main session" category | Functional | Should | Any turn not matching R2–R4 is counted under "main session" |
| R6 | Data source: .jsonl transcripts in `~/.claude/projects/<project>/` (read-only) | Constraint | Must | App reads only from that path; source files never modified |
| R7 | Store only token counts, names, session IDs, timestamps; no prompt/response text | Constraint | Must | Stored data inspection shows no prompt or response text |
| R8 | No LLM calls; no additional API cost | Constraint | Must | Network inspector shows zero calls to any LLM API |
| R9 | Dashboard includes a date-range filter | Functional | Must | User selects start/end date; only sessions in that range shown |
| R10 | Parsed token data stored in local SQLite database | Functional | Must | A tokens.db file exists after first scan |
| R11 | Manual "Refresh" button re-scans .jsonl files and updates SQLite | Functional | Must | Clicking Refresh triggers re-scan; new sessions, and new turns in changed session files, appear |
| R12 | App handles malformed or unreadable .jsonl files gracefully | Quality | Should | Malformed file shows warning banner; app continues; no crash |
| R13 | All frontend assets served locally; app works fully offline after install | Constraint | Must | App loads with no network; devtools show no external requests |

---

## Requirement Audit

**Verdict:** Pass with assumptions

**Resolved conflicts:** None found.

**Assumptions:**

| ID | Statement | Source |
|---|---|---|
| A1 | Single user — one person operates this tool | implied |
| A2 | Windows 11 only | user stated |
| A3 | Attribution is approximate | user stated |
| A4 | FastAPI + React is the preferred stack | user stated, confirmed Q5 |
| A5 | SQLite stored at `data/tokens.db` | default |
| A6 | Date filter: calendar date-range picker, daily granularity | default |
| A7 | Density: Compact | default |
| A8 | Typography: System sans | default |
| A9 | Navigation: Top tabs (Overview, By Agent, By Skill, By Command, By MCP, By Model) | default; last two chosen by the user 2026-12-31 |
| A10 | Responsiveness: Desktop only | default |
| A11 | Motion: Subtle — hover/fades ≤200 ms, honours reduced-motion | default |
| A12 | Accessibility: WCAG 2.2 AA | default |
| A13 | Language: English | default |
| A14 | Icons: Lucide (MIT) | default |
| A15 | Base components: data tables, summary cards, date-range filter, toast messages | default |

**Open questions (carried to build):**

| ID | Risk |
|---|---|
| OQ1 | Closed 2026-10-30: field names checked on real files. Still open: the cost field and the agent-to-command link (see Transcript fields) |
| OQ2 | Volume/performance unknown — Refresh may be slow on large histories; mitigate with batch read + progress indicator |
| OQ3 | Empty transcript folder — show empty-state message |

**Coverage gaps closed:** G1 (storage → R10), G2 (refresh → R11), G3 (done → R1+R9), G4 (capacity → schedule), G6 (errors → R12), G7 (offline → R13).

**Audit limit:** This report covers what the text, goal and checklist reveal; it cannot prove nothing is missing.

---

## System Type

**Type:** Web app — FastAPI backend + React frontend, served and viewed locally.
**Owner:** Web App Lead
**Deviations from standards:** Tailwind CSS chosen (Q10) instead of plain CSS default; named in this plan so the builder picks it up.

---

## UI Design

**Choices:**

| Question | Choice | Source |
|---|---|---|
| Visual style | Minimal clean | Q6, user |
| Colour theme | Dark + blue accent | Q7, user |
| Layout | Dashboard card grid (filter bar top, token cards, detail table) | Q8, user |
| Charts | Chart.js via react-chartjs-2 | Q9, user |
| Styling | Tailwind CSS (PostCSS build; offline per R13) | Q10, user |
| Demo | Yes — guided tour | Q11, user |
| Density | Compact | A7, default |
| Typography | System sans | A8, default |
| Navigation | Top tabs | A9, default |
| Responsiveness | Desktop only | A10, default |
| Motion | Subtle ≤200 ms | A11, default |
| Accessibility | WCAG 2.2 AA | A12, default |
| Language | English | A13, default |
| Icons | Lucide (MIT) | A14, default |

**Design tokens:**

| Token | Value |
|---|---|
| bg | `#0f172a` (slate-900) |
| surface | `#1e293b` (slate-800) |
| surface-raised | `#334155` (slate-700) |
| text | `#f8fafc` (slate-50) |
| muted | `#94a3b8` (slate-400) |
| accent | `#3b82f6` (blue-500) |
| accent-hover | `#2563eb` (blue-600) |
| success | `#22c55e` (green-500) |
| warning | `#f59e0b` (amber-500) |
| danger | `#ef4444` (red-500) |
| border | `#334155` (slate-700) |
| radius-card | `6px` |
| radius-btn | `8px` |
| font | `Inter, system-ui, sans-serif` |
| spacing | 4px base (Tailwind default) |

Contrast: `#f8fafc` on `#0f172a` = 17.5:1 (exceeds AA). `#94a3b8` on `#0f172a` = 5.4:1 (passes AA). Accent used only as non-text; labels always accompany colour signals.

**Screens:**

| Screen | Purpose | R-numbers |
|---|---|---|
| Overview | Aggregate totals across all categories; date filter | R1, R9, R11 |
| By Agent | Per-agent token breakdown; date filter | R2, R5, R9, R11 |
| By Skill | Per-skill token breakdown; date filter | R3, R5, R9, R11 |
| By Command | Per-command token breakdown; date filter; optional: include started agents | R4, R5, R9, R11 |
| By MCP | Turns attributed to an MCP server; date filter | R9, R11 |
| By Model | Per-model token breakdown; date filter | R9, R11 |

**Component inventory:**

| Component | States |
|---|---|
| FilterBar | default, disabled (during refresh) |
| TokenCard | default, loading, empty |
| DistributionChart | default, loading, empty |
| TokenTable | default, loading, empty, error |
| ToastMessage | success, warning, error (role="alert") |
| EmptyState | no-data, scan-error |
| Checkbox | on, off (auto-refresh, include agents) |

**ASCII wireframe — Overview screen:**

```
┌─────────────────────────────────────────────────────────────┐
│ Token Usage Monitor                          [Refresh]       │
├──────────────┬───────────────┬──────────────┬───────────────┤
│  Overview    │   By Agent    │   By Skill   │  By Command   │
├─────────────────────────────────────────────────────────────┤
│  Date Range: [2026-11-01 ▾] → [2026-11-29 ▾]               │
├──────────────┬──────────────┬─────────────┬────────────────┤
│ Input Tokens │ Output Tokens│ Cache Read  │ Cache Write    │
│  1,234,567   │   456,789    │   890,123   │    12,345      │
├─────────────────────────────────────────────────────────────┤
│ Distribution (bar chart — react-chartjs-2)                  │
│ web-app-lead   ████████████████  450k                      │
│ main session   ████████████████████ 484k                   │
├──────────────┬──────────────┬───────────┬──────┬──────────┤
│ Name         │ Input        │ Output    │ C.R. │ C.W.     │
│ web-app-lead │ 450,000      │ 120,000   │ 300k │  5,000   │
│ design-lead  │ 300,000      │  80,000   │ 200k │  4,000   │
│ main session │ 484,567      │ 256,789   │ 390k │  3,345   │
└─────────────────────────────────────────────────────────────┘
```

The other tabs: same layout, data scoped to that category. The wireframe predates the By MCP and By Model tabs, the auto-refresh checkbox and the estimated-cost card (Overview).

**Navigation map:** Overview ↔ By Agent ↔ By Skill ↔ By Command ↔ By MCP ↔ By Model (top tabs). Any screen → [Refresh] → same screen + ToastMessage. Any screen → [change date range] → same screen filtered.

**Accessibility:** All interactive elements have visible focus rings. Charts include `aria-label`. ToastMessage uses `role="alert"`. Colour is never the only signal — labels accompany all chart bars.

---

## Text Design

### Components and responsibilities

| Component | Responsibility |
|---|---|
| TranscriptScanner | Lists .jsonl files in transcript-folder; skips files whose size and modified time are unchanged; re-reads changed files; calls AttributionEngine; writes to TokenStore |
| AttributionEngine | Classifies each turn: subagent → agent; slash-command → command; skill tool call → skill; else → main_session (approximate, A3) |
| TokenStore | SQLite wrapper: schema creation, replace a session's turns, date-filtered SELECT aggregates |
| FastAPI App | Entry point; mounts API routes; serves React `dist/` as static files |
| API Routes | `summary`, `by_category` (five routes) and `refresh`, with shared `models` |
| React Frontend | SPA in `dist/`; six tabs rendered by `App.tsx`; shared components; calls local API only |

### Transcript fields (OQ1, checked on real files 2026-10-30)

- Counted lines: `type == "assistant"` with `message.usage` (`input_tokens`, `output_tokens`, `cache_read_input_tokens`, `cache_creation_input_tokens`). Lines that repeat a `message.id` are counted once.
- `attributionAgent` → agent. `attributionSkill` → skill, or command if the user typed it as `/name` earlier in the same file.
- `message.model` → model. `attributionMcpServer` → MCP server.
- **Not yet checked on real files:** the place of `totalCostUSD` (`cost-state` lines), and the link from `<session>/subagents/*.jsonl` to `<session>.jsonl`.

### API contracts

`GET /api/summary`, `/api/by-agent`, `/api/by-skill`, `/api/by-command`, `/api/by-mcp`, `/api/by-model`, all with optional `start` and `end`:

- `start` is inclusive. `end` is exclusive when it is an instant (`2026-11-02T17:00:00.000Z`), and includes the whole UTC day when it is a plain date (`2026-11-02`). A bad value returns 422.
- The browser sends local midnight as UTC instants, so a picked day is the user's local day.
- `by-command` takes `include_agents=true` to add the agents each command started (approximate: the last command typed before the agent began).

```json
{
  "date_range": {"start": "string|null", "end": "string|null"},
  "total": {"input": 0, "output": 0, "cache_read": 0, "cache_write": 0},
  "rows": [{"category": "string", "name": "string", "input": 0, "output": 0, "cache_read": 0, "cache_write": 0}],
  "cost_usd": null
}
```

`cost_usd` is filled only by `/api/summary`: the sum of whole-session costs, each counted on the day of that session's last turn. `null` means no session in range has a cost.

`POST /api/refresh` returns `{"status": "ok|partial|busy", "sessions_scanned": 0, "errors": [{"file": "string", "error": "string"}]}`. `busy` means another scan is running.

### Database

`data/tokens.db` is created when the server starts or `scanner.py` runs. `PRAGMA user_version` holds the schema version. An older database is upgraded in place: no row is lost, existing files are read once more to fill the new columns, and rows whose transcript is gone keep the model `unknown`.

### Tech stack

| Layer | Technology |
|---|---|
| Backend | Python 3.11+ / FastAPI / Uvicorn |
| Database | SQLite via `sqlite3` stdlib |
| Frontend | React 18 + TypeScript / Tailwind CSS / Vite |
| Charts | react-chartjs-2 + Chart.js |
| Icons | lucide-react (MIT) |

### File layout

```
my-project/token-usage-monitor/
├── DESIGN.md
├── demo/
│   └── demo.html
├── backend/
│   ├── main.py              — FastAPI app; serves dist/
│   ├── scanner.py           — TranscriptScanner + AttributionEngine  R2–R6 R12
│   ├── db.py                — TokenStore  R7 R10
│   ├── routes/
│   │   ├── summary.py       — GET /api/summary  R1 R9
│   │   ├── by_category.py   — GET /api/by-{agent,skill,command,mcp,model}  R2–R4 R9
│   │   ├── models.py        — response models, date-bound parsing  R9
│   │   └── refresh.py       — POST /api/refresh  R11
│   ├── tests/               — pytest, synthetic data only
│   └── requirements.txt
├── frontend/
│   ├── package.json
│   ├── tailwind.config.ts
│   ├── postcss.config.js
│   ├── vite.config.ts       — builds to ../backend/dist/
│   └── src/
│       ├── App.tsx           — all tabs, filters, refresh  A9
│       ├── components/
│       │   ├── FilterBar.tsx        R9
│       │   ├── TokenCard.tsx        R1
│       │   ├── DistributionChart.tsx  R1–R4
│       │   ├── TokenTable.tsx       R1–R4
│       │   ├── ToastMessage.tsx     R11 R12
│       │   ├── Checkbox.tsx         R4 R11
│       │   └── EmptyState.tsx       OQ3
├── start.bat                 — set up, build and start
├── scan.bat                  — scan once, for Task Scheduler
└── data/
    └── tokens.db             — created on server start or first scan  A5
```

### Non-functional

**Secrets:** None (CLAUDE.md Rule 4). No API keys or credentials.

**Logging:** Uvicorn logs to stdout. `scanner.py` logs file errors to stdout and includes them in the POST /api/refresh response body (R12).

**Error handling:** Malformed .jsonl lines skipped with warning (R12). SQLite errors return HTTP 500 with a message, no stack trace.

**Security:** Server binds to `127.0.0.1` only. Requests with a Host other than `127.0.0.1` or `localhost` get 400 (stops DNS rebinding). CORS allows only the local dev servers on ports 3000 and 5173. No filesystem access outside transcript-folder and `data/tokens.db` (R6).

**Out of scope:** Multi-project support, user accounts, real-time streaming, editing transcript files, any LLM call (R8).

---

## Roadmap

```mermaid
gantt
    title Token Usage Monitor — Milestone 1 (all items serial; all on critical path)
    dateFormat YYYY-MM-DD
    excludes weekends
    section Setup
        S1 Scaffold project             :s1, 2026-11-03, 1d
        S2 .jsonl parser + attribution  :s2, 2026-11-04, 2d
        S3 SQLite schema + data layer   :s3, 2026-11-06, 1d
    section Backend
        S4 FastAPI GET endpoints        :s4, 2026-11-07, 1d
        S5 FastAPI POST /refresh        :s5, 2026-11-10, 1d
    section Frontend
        S6 React shared components      :s6, 2026-11-11, 2d
        S7 DistributionChart + TokenTable :s7, 2026-11-13, 2d
        S8 Overview screen              :s8, 2026-11-17, 1d
        S9 ByCategory screens x3 + Refresh wired :s9, 2026-11-18, 1d
        S10 Offline Vite bundle         :s10, 2026-11-19, 1d
    section Test
        S11 End-to-end smoke test       :s11, 2026-11-20, 1d
        Buffer 20%                      :crit, 2026-11-24, 2d
```

Done check for Milestone 1: Browser opens to dark dashboard at localhost:8000; shows token totals by agent/skill/command with date filter; Refresh re-scans transcripts; app loads with no network. Delivers R1–R13.

---

## Start → Goal List

**Start:** No tool exists; .jsonl transcripts accumulate in `~/.claude/projects/<project>/` with no way to view token counts by category.

**Goal:** Browser opens to a dark Minimal-clean dashboard at localhost:8000, shows token totals (input, output, cache read, cache write) by agent, skill, command and main session with a date-range filter; Refresh re-scans transcripts; all assets load offline.

| ID | Item | Serves | Owner | Depends on | Output | Done check | Est (d) | Start | End | Critical | Status |
|---|---|---|---|---|---|---|---|---|---|---|---|
| S1 | Scaffold: FastAPI + React/Tailwind/Vite + SQLite connection | R6 R10 R13 | Web App Lead | — | main.py, package.json, tokens.db | `uvicorn main:app` starts; browser shows React placeholder; tokens.db created | 1 | 2026-11-03 | 2026-11-03 | yes | [ ] |
| S2 | .jsonl parser + AttributionEngine (verify OQ1 field names first) | R2 R3 R4 R5 R6 R12 | Web App Lead | S1 | scanner.py | Parser reads a real .jsonl file; classifies turns; logs warnings for bad lines | 2 | 2026-11-04 | 2026-11-05 | yes | [ ] |
| S3 | SQLite schema + TokenStore (sessions, turns tables) | R7 R10 | Web App Lead | S1 | db.py | Schema created; INSERT and date-filtered SELECT work on test data | 1 | 2026-11-06 | 2026-11-06 | yes | [ ] |
| S4 | FastAPI GET /api/summary, /api/by-{agent,skill,command} | R1 R2 R3 R4 R9 | Web App Lead | S3 | routes/summary.py, routes/by_category.py | curl returns correct JSON shape; date params filter correctly | 1 | 2026-11-07 | 2026-11-07 | yes | [ ] |
| S5 | FastAPI POST /api/refresh | R11 | Web App Lead | S2 S3 S4 | routes/refresh.py | POST triggers scan; new sessions and new turns in changed files appear in GET responses; errors in JSON | 1 | 2026-11-10 | 2026-11-10 | yes | [ ] |
| S6 | React shared components: FilterBar, TokenCard, ToastMessage, EmptyState | R1 R9 R11 R12 | Web App Lead | S1 | components/*.tsx | Each component renders with mock props; no console errors | 2 | 2026-11-11 | 2026-11-12 | yes | [ ] |
| S7 | DistributionChart (react-chartjs-2) + TokenTable | R1 R2 R3 R4 | Web App Lead | S6 | DistributionChart.tsx, TokenTable.tsx | Bar chart renders with mock data; table renders sortable rows | 2 | 2026-11-13 | 2026-11-14 | yes | [ ] |
| S8 | Overview screen: wires FilterBar + TokenCards + DistributionChart + TokenTable to GET /api/summary | R1 R9 | Web App Lead | S4 S6 S7 | App.tsx | Browser shows Overview with real DB data; date filter updates display | 1 | 2026-11-17 | 2026-11-17 | yes | [ ] |
| S9 | ByCategory screen ×3 (By Agent/Skill/Command); Refresh wired to POST /api/refresh + ToastMessage | R2 R3 R4 R5 R11 | Web App Lead | S5 S6 S7 S8 | App.tsx | All four tabs navigate; Refresh shows toast; EmptyState shown when no rows | 1 | 2026-11-18 | 2026-11-18 | yes | [ ] |
| S10 | Vite production build; FastAPI serves dist/; verify no CDN requests | R13 | Web App Lead | S9 | dist/ folder, updated main.py | App loads with Wi-Fi off; devtools show no external network requests | 1 | 2026-11-19 | 2026-11-19 | yes | [ ] |
| S11 | End-to-end smoke test with real .jsonl files; document resolved OQ1 | R1–R13 | Web App Lead | S10 | test notes | All 13 Rs pass; .jsonl field names documented | 1 | 2026-11-20 | 2026-11-20 | yes | [ ] |
| — | Buffer (20%) | — | — | S11 | — | — | 2 | 2026-11-24 | 2026-11-25 | — | [ ] |

All items serial (one work stream); every item is on the critical path.

---

## Schedule

**Mode:** A — estimate for me (no deadline).
**Capacity (hypothesis):** 7.5 h/week; ~1 work session per calendar weekday. Label: hypothesis, not a commitment.
**Start date assumption:** 2026-11-03 (Monday after design approval).
**Blocked dates:** none stated.
**Builder:** Web App Lead (Claude Code session) + user review.

**Three-point estimates:**

| ID | O (d) | M (d) | P (d) | Expected (d) | Confidence | Basis |
|---|---|---|---|---|---|---|
| S1 | 0.5 | 1.0 | 2.0 | 1.1 | Medium | Standard scaffold; Vite+Tailwind config adds time |
| S2 | 0.5 | 1.5 | 3.0 | 1.6 | Low | OQ1: field names unverified; heuristic may need rework |
| S3 | 0.5 | 1.0 | 2.0 | 1.1 | Medium | Two-table schema; well-understood |
| S4 | 0.5 | 1.0 | 2.0 | 1.1 | Medium | Four similar endpoints; date filter is main concern |
| S5 | 0.25 | 0.5 | 1.0 | 0.5 | High | Thin endpoint; calls scanner |
| S6 | 0.5 | 1.5 | 2.5 | 1.5 | Medium | Multiple stateless components |
| S7 | 0.5 | 1.5 | 3.0 | 1.6 | Medium | Chart.js integration + table sorting |
| S8 | 0.25 | 0.5 | 1.0 | 0.5 | High | Wiring only; components done |
| S9 | 0.25 | 0.5 | 1.0 | 0.5 | High | ByCategory is reusable; three instances |
| S10 | 0.25 | 0.5 | 1.5 | 0.6 | Medium | Vite build standard; offline check adds time |
| S11 | 0.25 | 1.0 | 2.0 | 1.0 | Medium | Depends on OQ1 surprises |
| **Total** | | | | **11.1** | | |
| **Buffer (20%)** | | | | **2.2** | | |
| **With buffer** | | | | **13.3** | | |

**Expected finish:** 2026-11-20. **With buffer:** 2026-11-25.
**Pessimistic finish (all P summed = 21.0 d):** 2026-12-17. Label: upper bound, not forecast.
Gantt bars round up to whole days; exact values are in the table above.

**Top 3 risks:**
1. **S2 (OQ1 — field names)** — if attribution fields differ from assumptions, S2 expands to 3 d+; inspect a real .jsonl file before writing any parser code.
2. **S7 (Chart.js)** — react-chartjs-2 v5/v6 API differences; pin to a known version in package.json.
3. **S10 (offline bundle)** — Tailwind or dynamic import may pull in a CDN URL; verify with devtools network tab with Wi-Fi off.

---

## Structure

```
my-project/token-usage-monitor/          root
├── DESIGN.md
├── demo/
│   └── demo.html                        guided-tour demo  [Design Lead]
├── backend/                             Backend layer
│   ├── main.py                          FastAPI entry; serves API + dist/  R6 R8 R13  [Backend Coder]
│   ├── scanner.py                       TranscriptScanner + AttributionEngine  R2–R6 R12  [Backend Coder]
│   ├── db.py                            TokenStore (SQLite)  R7 R10  [Backend Coder]
│   ├── routes/
│   │   ├── summary.py                   GET /api/summary  R1 R9  [Backend Coder]
│   │   ├── by_category.py               GET /api/by-{agent,skill,command,mcp,model}  R2–R4 R9  [Backend Coder]
│   │   ├── models.py                    response models, date-bound parsing  R9  [Backend Coder]
│   │   └── refresh.py                   POST /api/refresh  R11  [Backend Coder]
│   ├── tests/                           pytest, synthetic data only  [Backend Coder]
│   └── requirements.txt
├── frontend/                            Frontend layer
│   ├── vite.config.ts                   builds to backend/dist/  R13  [Frontend Coder]
│   ├── tailwind.config.ts
│   ├── postcss.config.js
│   └── src/
│       ├── App.tsx                      all tabs, filters, refresh  A9  [Frontend Coder]
│       ├── components/
│       │   ├── FilterBar.tsx            R9  [Frontend Coder]
│       │   ├── TokenCard.tsx            R1  [Frontend Coder]
│       │   ├── DistributionChart.tsx    R1–R4  [Frontend Coder]
│       │   ├── TokenTable.tsx           R1–R4  [Frontend Coder]
│       │   ├── ToastMessage.tsx         R11 R12  [Frontend Coder]
│       │   ├── Checkbox.tsx             R4 R11  [Frontend Coder]
│       │   └── EmptyState.tsx           OQ3  [Frontend Coder]
├── start.bat, scan.bat                  start the app; scan once for Task Scheduler
├── data/
│   └── tokens.db                        SQLite; created on server start or first scan  R10 A5
└── External
    ├── react-chartjs-2 + Chart.js       MIT
    ├── lucide-react                     MIT
    └── Tailwind CSS                     MIT
```

---

## Working Flow

```mermaid
flowchart LR
    User([User])
    Browser[React Frontend]
    FastAPI[FastAPI :8000]
    Scanner[TranscriptScanner\n+ AttributionEngine]
    DB[(tokens.db\nSQLite)]
    TF[/"Transcript Folder\nread-only"\]

    User -->|open localhost:8000| Browser
    User -->|pick date range or tab| Browser
    Browser -->|GET /api/summary or by-*\n?start= &end=| FastAPI
    FastAPI -->|date-filtered SELECT| DB
    DB -->|aggregated rows| FastAPI
    FastAPI -->|JSON| Browser
    Browser -->|render TokenCards + DistributionChart + TokenTable| User

    User -->|click Refresh| Browser
    Browser -->|POST /api/refresh| FastAPI
    FastAPI -->|scan request| Scanner
    Scanner -->|read .jsonl lines| TF
    TF -->|raw JSON lines| Scanner
    Scanner -->|replace changed sessions' turns| DB
    FastAPI -->|scan result JSON| Browser
    Browser -->|ToastMessage| User

    subgraph System["System trust boundary (127.0.0.1 only)"]
        FastAPI
        Scanner
        DB
    end
```

Caption: Token data flows read-only .jsonl → TranscriptScanner → SQLite → FastAPI → React. No data leaves the trust boundary. No external network calls (R8).

---

## Logic Flow

Main use case: Refresh scan.

```mermaid
flowchart TD
    A([User clicks Refresh]) --> B[List .jsonl files\nin transcript-folder]
    B --> C{For each file}
    C --> D{File size or modified time\nchanged since last scan?}
    D -->|no| E[Skip file]
    D -->|yes| F[Read next line]
    F --> G{End of file?}
    G -->|yes| H[One transaction: replace the turns the\nfile has, keep the others; save file size and modified time]
    G -->|no| I{Valid JSON?}
    I -->|no| J[Log error + file\ncontinue R12]
    J --> F
    I -->|yes| K{Attribution\nfields present?}
    K -->|no| L[Label: main_session R5]
    K -->|yes| M[Label: agent/skill/command\nR2 R3 R4]
    L --> N[Collect turn\ntoken counts only R7]
    M --> N
    N --> F
    H --> O{More files?}
    E --> O
    O -->|yes| C
    O -->|no| P[Return scan result R11]
    P --> Q[Browser: ToastMessage R12]
    Q --> R([Done])
```

Caption: A changed or new file is re-read in full. Stored turns that the file also has are replaced and the others are kept, so a growing session is not double-counted and a shortened one keeps its history (R11). A moved or copied transcript with the same file name keeps its session id. Limit: a copy under another name ("x - Copy.jsonl") counts as a new session. Every malformed line is skipped; app never crashes on a bad file (R12). Attribution falls back to main_session when fields are absent (R5).

---

## Data Model

```mermaid
erDiagram
    SESSION {
        string id PK "session UUID from .jsonl"
        string file_path "source .jsonl absolute path"
        string scanned_at "ISO-8601 timestamp of last scan"
        integer file_size "bytes at last scan"
        string file_mtime "file modified time at last scan"
        real cost_usd "last totalCostUSD, or null"
        string parent_path "parent transcript of a subagent file"
        string first_ts "first timestamp in the file"
    }
    TURN {
        integer id PK "auto-increment"
        string session_id FK "references SESSION.id"
        string timestamp "ISO-8601 from .jsonl"
        string attribution_type "agent|skill|command|main_session"
        string attribution_name "name of agent/skill/command"
        integer input_tokens
        integer output_tokens
        integer cache_read_tokens
        integer cache_write_tokens
        string model "model id or unknown"
        string mcp_server "MCP server or null"
        string parent_command "command that started the agent, or null"
    }
    TYPED_COMMAND {
        string session_id "SESSION.id"
        string timestamp "when it was typed"
        string name "command name, no arguments"
    }
    SESSION ||--o{ TURN : "contains"
    SESSION ||--o{ TYPED_COMMAND : "has"
```

Caption: Three tables. No prompt or response text stored (R7). Date-range queries filter on `TURN.timestamp`. Attribution columns serve R2–R5. `file_size` and `file_mtime` let Refresh detect a changed file.

---

## Type Add-on (Web App)

### Sequence diagram — GET /api/summary

```mermaid
sequenceDiagram
    actor User
    participant Browser as React Frontend
    participant FastAPI as FastAPI (:8000)
    participant DB as SQLite tokens.db

    User->>Browser: Select date range or switch tab
    Browser->>FastAPI: GET /api/summary?start=2026-10-31T17:00:00.000Z&end=2026-11-29T17:00:00.000Z
    FastAPI->>DB: SELECT SUM(tokens) WHERE timestamp >= ? AND timestamp < ?
    DB-->>FastAPI: aggregated rows
    FastAPI-->>Browser: JSON {total, rows}
    Browser->>Browser: render TokenCards + DistributionChart + TokenTable
    Browser-->>User: Updated dashboard (R1 R9)
```

### Deployment sketch

```
┌──────────────────────────────────────────────────────────┐
│ Windows 11 — 127.0.0.1 only (R8 R13)                     │
│                                                           │
│  ┌─────────────────────────┐   ┌───────────────────────┐ │
│  │ Browser                 │   │ uvicorn               │ │
│  │ http://localhost:8000   │◄─►│ FastAPI :8000         │ │
│  │ (React SPA from dist/)  │   │ Host: local names only│ │
│  └─────────────────────────┘   └──────────┬────────────┘ │
│                                           │              │
│                               ┌───────────▼────────────┐ │
│                               │ data/tokens.db (SQLite)│ │
│                               └────────────────────────┘ │
│                                                           │
│  ~/.claude/projects/<project>/                           │
│  *.jsonl  ← read-only; never written by this app (R6)    │
└──────────────────────────────────────────────────────────┘
No external network calls. Frontend assets in backend/dist/ (R13).
```

---

## Demo

**Path:** `my-project/token-usage-monitor/demo/demo.html`
**How to open:** Double-click in Explorer or `start demo\demo.html` from a terminal. No server required.

**R-numbers covered:** R1, R2, R3, R4, R5, R9, R11, R12.

**Not shown in demo (static file):**

| R | Reason |
|---|---|
| R6 | Live .jsonl file read requires filesystem access |
| R7 | SQLite data inspection requires a real database |
| R8 | Network inspector check is done in browser devtools on the real app |
| R10 | No tokens.db in demo |
| R13 | Demo itself is offline; real app bundle is a separate Vite build |

---

## Requirement Traceability

| R | Diagram element |
|---|---|
| R1 | TokenCard (Structure), GET /api/summary (Working flow, Sequence), TURN table (Data model), Overview screen |
| R2 | By Agent screen, GET /api/by-agent (Working flow), DistributionChart + TokenTable, attribution_type=agent (Data model) |
| R3 | By Skill screen, GET /api/by-skill, attribution_type=skill (Data model) |
| R4 | By Command screen, GET /api/by-command, attribution_type=command (Data model) |
| R5 | AttributionEngine fallback → main_session (Logic flow), attribution_type=main_session (Data model) |
| R6 | Transcript Folder node (Working flow), TranscriptScanner reads TF, deployment sketch |
| R7 | TURN table fields (Data model — no text columns) |
| R8 | "No external network calls" note (Working flow, deployment sketch) |
| R9 | FilterBar (Structure, Working flow), ?start=&end= params (Working flow, Sequence) |
| R10 | tokens.db (Structure, Data model, deployment sketch) |
| R11 | POST /api/refresh (Working flow, Logic flow), FilterBar Refresh button (Structure), SESSION.file_size/file_mtime (Data model) |
| R12 | "Log error + continue" (Logic flow), ToastMessage (Structure, Working flow) |
| R13 | dist/ served by FastAPI (Structure, deployment sketch), S10 offline bundle (Start→Goal) |
