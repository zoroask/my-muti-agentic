Status: Draft

# Bot Auto Trading (folder: my-project/bot-auto-trading)

Phase A is in progress: question round 1 of 2 is open. Nothing here is approved.

## 1. Intake

- **Goal (draft):** an automatic bot that trades gold against US dollar or Thai baht, switchable between paper money and real money.
- **Name:** "Bot Auto Trading" comes from a voice-call transcript. The user did not type it and did not object (A1).
- **Also asked by the user:** research on bot trading, profitable strategies, loss risks, and 10 weighted variables that move the price of each candle. The user wants detailed requirements worked out together.
- **Not stated yet:** users, "done", broker or market, OS, online or offline, data kept, deadline, hours per day and days per week, capital, risk limits, strategy, timeframe.

## 2. Restatement

Build a bot that places gold trades by rule, in a paper mode or a real-money mode that the user chooses.

Profit is not a requirement or an acceptance criterion. No source read for this design shows a strategy that guarantees it.

## 3. Classification (provisional)

- **Operation:** unattended on market data, set up and watched by a person (A2).
- **Runs on:** not known.
- **Integrations:** market price data, a broker or exchange API for real mode, local storage for orders and logs (A3).
- **System type:** not chosen (step 5).

## 4. Requirement audit

### 4.1 Requirements

Priorities are proposed by the audit and need the user's confirmation. "Source: audit" means the user did not ask for it.

| ID | Statement | Type | Priority | Acceptance criterion | Source | Status |
|---|---|---|---|---|---|---|
| R1 | The bot decides and places gold trades automatically by a written rule | functional | Must | Given price data that meets the rule, an order is created with no manual step | user | needs answer (market, strategy, timeframe, automation level) |
| R2 | Paper mode simulates orders with paper money | functional | Must | In paper mode, zero orders reach any broker's live endpoint | user | needs answer (data source, fill costs) |
| R3 | Real mode places orders with real money | functional | Must | An order sent in real mode appears in the broker account | user | needs answer (broker, legal route) |
| R4 | The user can switch between paper mode and real mode | functional | Must | The active mode is shown, and each switch is logged | user | needs answer (when a switch is allowed) |
| R5 | Ten variables that move each candle's price are listed with weights | functional | Should | Ten named variables, each with a weight; weights total 100% | user | needs answer (document only, or used by the bot) |
| R6 | Paper mode is the default at every start | quality | Must | After any start or restart, the mode is paper | audit | needs answer |
| R7 | Real mode is off until the user confirms it explicitly | quality | Must | Without the typed confirmation, no live order is sent | audit | needs answer |
| R8 | New orders stop when the daily loss limit is reached | quality | Must | At the limit, the next signal creates no order | audit | needs answer (value) |
| R9 | No order may exceed the position limit | quality | Must | An order above the limit is rejected and logged | audit | needs answer (value) |
| R10 | An emergency stop halts all new orders | functional | Must | After stop, no new order until the user re-enables | audit | needs answer (also close open positions?) |
| R11 | Keys and passwords are never in files committed to git | constraint | Must | Git history holds no secret; `.env` is ignored | CLAUDE.md Rule 4, python-automation-standards | OK |
| R12 | Every signal, order, fill, error and mode switch is logged | quality | Must | Each of these events appears in the log with a time and mode | audit | needs answer (how long kept) |
| R13 | After a disconnect or restart, the bot checks broker positions before ordering | quality | Must | A forced restart creates no duplicate order | audit | needs answer |
| R14 | A strategy can be tested on past data with trading costs included | functional | Should | A backtest report shows return, worst drawdown, trade count and costs | audit | needs answer |

### 4.2 Coverage

| Row | Covered by | Gap |
|---|---|---|
| Goal: auto trading gold | R1 | market, strategy, timeframe |
| User task: run on paper | R2, R6 | — |
| User task: run with real money | R3, R7 | broker, legal route |
| User task: switch mode | R4 | — |
| User task: stop and limit losses | R8, R9, R10 | limit values, capital |
| Input: price data | R1, R14 | no source chosen |
| Input: the ten variables | R5 | data sources, update rate |
| Output: orders and records | R2, R3, R12 | how the user views results, alerts |
| "Done" | — | not defined |

Checklist gaps: users and roles, data retention, backup, language, alerts, install and update, run schedule, offline, success measure. Out of scope is not yet agreed. The audit cannot prove nothing else is missing.

### 4.3 Conflicts (open, none resolved)

| ID | Pair | Why they clash | Possible resolutions |
|---|---|---|---|
| X1 | R3 (gold vs USD, real) vs Thai law | See 5.1; an offshore gold or FOREX account may not be lawful | TFEX through an SEC-licensed broker; offshore pair in paper only; get legal advice first |
| X2 | R1 (automatic) vs R7 (explicit confirmation) | Confirming every order is not automatic | Confirm once per real session; confirm every order; alerts only |
| X3 | R2, R3 vs no data source or broker | They depend on things no requirement provides | Choose market and data source first; own paper simulator |
| X4 | "gold vs Thai baht" | Can mean a futures contract, a baht-settled app, or a price pair | User picks the exact product |
| X5 | R1 (unattended) vs a personal computer (A3) | Gold Online sessions run to 03:00 (reported) | PC stays on; rented server; trade day sessions only |

### 4.4 Assumptions

- A1: project name "Bot Auto Trading", folder `bot-auto-trading`.
- A2: the bot runs unattended, with a person setting it up and watching it.
- A3: orders and logs are stored locally on the machine that runs the bot.

### 4.5 Verdict

Not final. It would be **Blocked** today: the market, broker and legal route (R3, X1) and the meaning of "done" are Must-level gaps.

## 5. Research inputs (not requirements)

These come from web-search summaries gathered by the main session, not from full papers. They are unverified.

### 5.1 Legal and market (Thailand)

- Bank of Thailand, June 2026: it does not license retail FOREX businesses. Providing FOREX trading, or sending or receiving money to settle it, is reported as an offence under exchange control law.
- Whether an individual trading their own money offshore is liable is unclear. **This is an open legal question.** This design does not answer it.
- TFEX futures through an SEC-licensed broker is a regulated local route. Gold Online Futures: multiplier 300, tick USD 0.1 (mini multiplier 30). USD Futures: USD 1,000 per contract, tick 0.01 baht. Reported Gold Online sessions: 09:45-12:30, 14:15-16:55, 18:50-03:00.
- Settrade Open API exists for programmers. TFEX order support and a sandbox are not verified.
- Since 2026-03-01, baht-settled online gold trading is capped at 50 million baht per person per platform (futures and USD-settled excluded).

### 5.2 Strategy evidence

- No strategy guarantees profit.
- Trend following has the longest evidence (Hurst, Ooi, Pedersen, 1880-2016, 67 markets), with drawdowns up to about 25%. Huang et al. (2020) judge the evidence weak.
- Currency momentum: up to 10% a year, cut by costs (Menkhoff 2012). Carry has crash risk (Brunnermeier et al.). Simple FX moving-average rules lost their edge by the mid-1990s (Neely et al.).
- ML or LLM bots: no independent long live record was found. Martingale and grid: rare, very large losses (weak sources).
- Across 888 algorithms, backtests predicted live results poorly (R2 below 0.25).

### 5.3 Loss risks

- 74-89% of retail CFD accounts lose money (ESMA 2018). Of Brazil futures day traders who persisted over 300 days, 97% lost.
- Gold fell over 9% on 2026-01-30; CME then raised gold margin from 6% to 8%.
- Knight Capital lost over USD 440 million in 2012 from a software fault with weak controls.

## 6. Open questions

| ID | Topic | Risk if left open |
|---|---|---|
| Q1 | Market and broker for real money | Real mode cannot be designed; legal exposure |
| Q2 | Automation level | Wrong order and safety flow |
| Q3 | Meaning of "done" for version 1 | No success measure, no schedule scope |
| Q4 | Role of the ten variables | Untested weights could drive real orders |
| Q5 | OS, users, online, data kept, deadline, hours and days | No system type detail or schedule |
| Later | Strategy, timeframe, capital, loss and position limits | R1, R8, R9 stay untestable |
