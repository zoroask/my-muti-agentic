Status: Approved

# Bot Auto Trading (folder: my-project/bot-auto-trading)

The user approved this design and the demo on 2026-12-31. Requirement audit verdict: **Pass with assumptions**. The approval does not cover building the bot or using real money.

## 1. Intake

- **Goal (version 1):** an automatic bot that trades gold against the US dollar (XAU/USD) on paper, using a MetaTrader 5 (MT5) demo account. It has a real-money mode that is built but locked.
- **Name:** "Bot Auto Trading" comes from a voice-call transcript. The user did not type it and did not object (A1).
- **Also asked by the user:** research on bot trading, profitable strategies, loss risks, and 10 weighted variables that move each candle's price. The research summary has been presented (reported by the main session).
- **User:** the owner only.
- **Runs on:** a Windows PC first (paper), a rented server before real money.
- **Capacity:** 1 hour a day, 5 days a week. No fixed deadline. Start on approval day; no blocked dates.
- **Money:** real capital 5,000 baht. Paper starts with 5,000 baht, with trade size scaled down.
- **"Done" for version 1:** backtest and paper trading work for XAU/USD; real mode is built but locked.

### Answers in force

| ID | Topic | User's choice |
|---|---|---|
| Q2 | Automation | Fully automatic inside hard limits; confirm once to turn real mode on |
| Q3 | "Done" | Backtest and paper work; real mode built but locked until paper passes |
| Q4 | Ten variables | Show and log as a score; a simple trend rule decides trades |
| Q5 | Intake | Only me; Windows PC then server; 1 hour a day, 5 days a week; no deadline |
| Q7 | Decision frequency | Once a day |
| Q8 | Limits | Stop after losing 1% in a day or 5% in total |
| Q9 | Paper pass limits | At least 3 months and 20 closed trades, drop from peak under 10%, no unresolved safety errors, profit above zero after costs |
| Q10 | Real capital | 5,000 baht; "paper first, save more" |
| Q12 | Holding time | At most 5 trading days per trade |
| Q15 | Paper money | 5,000 baht, trade size scaled down |
| Q17 | Currency route | Foreign pairs, real money later (told of the legal risk, section 4.4) |
| Q21 | Platform | MT5 |
| Q22 | Version 1 scope | "try gold with the dollar first": XAU/USD only, MT5 demo. **Replaces Q1, Q6 and Q11** |
| Q23 | System type | Web page in the browser, with the bot running behind it |
| Q24 | Direction | Both: buy first and sell first |
| Q25 | Loss per planned exit | 50 baht (1%), after being told one planned loss then hits the daily limit and stops the bot until restarted, and that a price jump can lose more |
| Q26-Q29 | Look | Soft rounded style, dark, overview cards with top menu, medium density |
| Q30 | Screen language | Thai, keeping terms such as XAU/USD. **Replaces "English screens" in D9** |
| Q31, Q32 | Devices, demo | Computer and phone; demo yes |
| D1-D5, D7-D13 | Defaults | Accepted. D12 is read as one open trade. D6 (gold weights) applies again |

## 2. Restatement

Build a bot for one user that trades XAU/USD by a daily trend rule, on paper first. It holds no trade longer than 5 trading days, enforces the loss limits, and keeps real mode locked until paper results, real capital and the legal question all pass.

No source read for this design shows a strategy that guarantees profit.

## 3. Classification

- **Operation:** unattended on market data; the owner sets it up and watches it.
- **Runs on:** Windows PC, later a rented Windows server (to verify).
- **Integrations:** MT5 terminal with a demo account, a phone alert service, local storage.
- **System type:** web app (Q23). Owner: Web App Lead (React and FastAPI). The bot runs behind the web page.

## 4. Requirement audit

### 4.1 Requirements

"audit" means the user did not ask for it directly.

| ID | Statement | Type | Priority | Acceptance criterion | Source | Status |
|---|---|---|---|---|---|---|
| R1 | The bot trades XAU/USD automatically by a trend rule, decided once a day | functional | Must | Given price data that meets the rule, a paper buy or sell-first order is created with no manual step | Q2, Q4, Q7, Q22, Q24 | OK; both directions |
| R2 | Paper mode simulates orders with 5,000 baht, including spread, overnight financing and weekend gaps | functional | Must | Zero real orders are sent; each paper trade shows these costs in baht | Q15, audit | OK |
| R3 | Real mode can place real-money orders through MT5, and is locked | functional | Must | With any lock unmet (R15, R19, R27), no real order is sent | Q3, Q17 | OK; never run in version 1 unless unlocked |
| R4 | The user can switch between paper mode and real mode | functional | Must | The active mode is shown, and each switch or refusal is logged | user | OK |
| R5 | A score from ten weighted gold variables is shown and logged, and places no orders | functional | Should | Weights total 100%, editable; score appears in the log | Q4, D6 | OK |
| R6 | Paper mode is the default at every start | quality | Must | After a start or restart, no real order until confirmed again | D4 | OK |
| R7 | Real mode is off until the user confirms it once | quality | Must | Without the typed confirmation, no real order is sent | Q2 | OK |
| R8 | Trading stops when the loss in one trading day reaches 1% | quality | Must | Waiting orders cancelled, position closed, no new order until re-enabled | Q8, D3 | OK |
| R9 | No more than one trade is open at a time | quality | Must | A second order while a trade is open is rejected and logged | D12 | OK |
| R10 | An emergency stop cancels waiting orders, closes the trade and stays stopped | functional | Must | After stop, no new order until re-enabled; a closed market follows D11 | D3, D11 | OK |
| R11 | Keys and passwords are never in files committed to git | constraint | Must | Git history holds no secret; `.env` is ignored | CLAUDE.md Rule 4, python-automation-standards | OK |
| R12 | Every signal, order, fill, error and mode switch is logged and kept | quality | Must | Each event has a time and mode; nothing is deleted automatically | D1 | OK |
| R13 | After a disconnect or restart, the bot checks positions before ordering | quality | Must | A forced restart creates no duplicate order; the user is alerted | D4 | OK |
| R14 | The trend rule can be tested on past data with costs, limits, size rule and the 5-day cap | functional | Must | A report shows return, worst drawdown, trade count, costs and limit stops | Q3, Q12 | OK; data O2 |
| R15 | Real mode stays locked until paper results pass the limits | quality | Must | Unlock only if all hold: 3 months, 20 closed trades, drop under 10%, no unresolved safety errors, profit above zero after costs | Q9 | OK |
| R16 | The bot runs on a Windows PC, and on a rented server before real money | constraint | Must | Paper runs on the PC; real mode runs on the server | Q5 | OK |
| R17 | The user is alerted on the phone about orders, errors and stops | functional | Should | Each event produces a message on the phone | D5 | OK |
| R18 | Trading stops when the loss from the highest balance reaches 5% | quality | Must | Same actions as R8; applies in paper and real | Q8 | OK |
| R19 | Real mode stays locked unless real capital can hold the smallest real trade size within the limits | quality | Must | With capital below the minimum in 4.3, real mode cannot be turned on | Q10 | OK; minimum open (O3) |
| R20 | Loss limits are checked continuously while the market is open | quality | Must | A price crossing a limit triggers the stop without waiting for the next decision | audit (A6) | proposed |
| R21 | withdrawn (gold futures expiry) | — | — | — | — | withdrawn |
| R22 | No trade is held longer than 5 trading days | functional | Must | The trade is closed by day 5; the opening day is day 1 | Q12, D13 | OK |
| R23 | Each trade is sized by the size rule | quality | Must | An order larger than the rule allows is not sent, and the reason is logged | audit | OK |
| R24 | The bot reads XAU/USD prices from an MT5 demo account | constraint | Must | Past and live prices are read from the MT5 terminal | Q21, Q22 | unverified (O1, O2) |
| R25 | withdrawn from version 1 (DW; see section 5) | — | — | — | — | withdrawn |
| R26 | withdrawn (currency product; now covered by R1) | — | — | — | — | withdrawn |
| R27 | Real mode stays locked until the user confirms the legal question is resolved | quality | Must | Without that separate typed confirmation, real mode cannot be turned on; it is logged | Q17 | OK |
| R28 | The web page needs a login when it is reached from another device or a server | quality | Must | By default only the bot's machine can open the page; from elsewhere, no screen or control works without a login, and no port is opened to the internet | audit, Q23, Q31 | proposed |
| R29 | The web page works on a computer and a phone | quality | Must | All screens are usable from 360 px wide with no sideways scrolling | Q31 | OK |
| R30 | Screens are in Thai, keeping common terms such as XAU/USD | quality | Must | Every label and message is in Thai with a Thai-capable font | Q30 | OK |

### 4.2 Score weights (R5)

Estimates by the main session for a daily candle, not measured. The user accepted them as editable.

| # | Variable | % |
|---|---|---|
| 1 | US dollar strength | 19 |
| 2 | Fed policy, real yields | 19 |
| 3 | Order flow, ETF and fund flows | 15 |
| 4 | Surprise news (jobs, CPI, GDP) | 12 |
| 5 | Momentum | 11 |
| 6 | War, politics, market fear | 11 |
| 7 | Volatility, liquidity, margin changes | 6 |
| 8 | Central bank action | 4 |
| 9 | Oil, trade and growth | 3 |
| 10 | Gold price effect on the baht | 0 |
| | Total | 100 |

A variable with no automatic data is typed by hand or shown as "no data" (D7).

### 4.3 Size rule and money (R19, R23)

C = capital (5,000 baht), r = baht per US dollar, S = planned exit distance in USD per ounce, P = gold price, G = gap size, F = costs in baht.

`ounces = the smaller of (B - F) / (S x r) and (5% of C - F) / (G x P x r)`

- B = 1% of C = 50 baht (Q25). Expected costs F (spread and financing for up to 5 days) are inside the 50 baht. Slippage, jumps or higher costs can still push a loss above it.
- S and G are measured against the trade: a fall for a buy, a rise for a sell-first trade.
- G = 10% for gold (A15). It is not the worst case; an upward jump has no upper limit.
- Example only, with r = 34, S = 40 and F = 0: 50 baht allows about 0.037 ounce. S comes from the backtest.
- Overnight financing can differ between buy and sell-first trades (to check, O3).

**What Q25 means in practice (the user's informed choice):**
- A trade that loses its full 50 baht within one trading day trips the daily stop. The bot stays stopped until the user restarts it (D3, A17).
- About 5 such losses in a row reach the 5% total stop. In paper, that restarts the pass count (A9).
- A trade that loses over several days may not trip the daily stop. A trade that gives back 50 baht in one day can trip it, even while still in profit.

**What MT5 does in version 1:** it supplies prices. Paper orders are filled by the bot's own simulator, which allows fractions of an ounce. MT5 demo orders cannot be that small (reported smallest common size 0.01 lot = 1 ounce). Optional 0.01 lot demo orders may test the order path; they are kept out of the paper results.

**Real capital (R19):** the minimum is the larger of two lines for the smallest real size (1 ounce). The stop line, with S = 40, is about 136,000 baht. The gap line is 20 x (G x P x r), about 68 x P baht. At an illustrative gold price of USD 4,000 (not a quote) that is about 272,000 baht, so the gap line decides. Not verified; the bot computes it from live values. Real mode stays locked below it.

**The gap line also limits paper size.** At the same illustrative price it allows about 0.018 ounce, not 0.037. The planned loss is then about 25 baht, not 50, and one stopped trade would not trip the daily stop. This follows from A15, which the user has not confirmed for gold (X21).

**Warning:** paper results with sizes a broker may not offer may not carry over to real money. A stop cannot guarantee a loss stays under its limit.

### 4.4 Legal flag (not resolved here)

Web-search summary, unverified: in June 2026 the Bank of Thailand said it does not license retail FOREX businesses, and that providing FOREX trading or sending money to settle it is an offence. An individual's legal risk for offshore trading is unclear. XAU/USD at an offshore broker falls under the same risk. The user should get legal advice before real money. This design names and recommends no offshore broker.

### 4.5 Coverage

| Row | Covered by |
|---|---|
| Goal: auto trading gold vs US dollar | R1, R24 |
| User task: test on past data | R14 |
| User task: run on paper | R2, R6, R16, R23 |
| User task: unlock real money | R3, R7, R15, R19, R27 |
| User task: switch mode | R4 |
| User task: stop and limit losses | R8, R9, R10, R18, R20, R22 |
| User task: recover from faults | R13 |
| Input: price data | R14, R24 |
| Input: ten variables | R5 |
| Output: orders, records, alerts | R2, R12, R17 |
| "Done" | R2, R14, R3 |

Checklist: users (owner only), retention (D1), language Thai (R30), security (R11, R28), environment (R16), success measure (R15), out of scope (D10, section 5). Screens and accessibility are in section 7. Backup, install and update are settled in design. The audit cannot prove nothing is missing.

### 4.6 Conflicts

| ID | Conflict | Resolution |
|---|---|---|
| X1 | Real XAU/USD trading vs Thai law | Demo only; real mode locked, including R27 |
| X2 | Automatic vs explicit confirmation | Confirm once |
| X3 | Bot depends on MT5 demo and data not yet checked | Carried as O1, O2 |
| X7 | 5,000 baht vs the smallest real gold size | Scaled size in own simulator; R19 |
| X8 | Daily decision vs daily loss limit | R20 |
| X9 | 5% total stop vs 10% paper drop limit | The 5% stop acts first, also in paper |
| X11 | 5-day cap vs trend following | Accepted (Q12); the cap cuts long trends; backtest must show the effect |
| X12 | 20 closed trades vs 3 months | Limit kept. With this rule 3 months gives about 11 trades if each runs 5 days, so expect 6 months or more (9.3) |
| X14 | "Close all" vs a closed market | D11; weekend gaps can pass the limit |
| X15 | MT5 Python package vs a rented server | Windows server assumed, to verify |
| X17 | MT5 demo cannot fill tiny sizes | Own simulator (A4) |
| X19 | "Fully automatic" (Q2) vs a stop after one full loss (Q25, D3) | Accepted by the user: automatic only between stops. The stop alert (R17) matters, or the bot may sit stopped unnoticed |
| X20 | 3 months and 20 trades (Q9) vs the 1% and 5% stops | Limits kept. Stops and count restarts may delay unlocking for long (hypothesis; the backtest must show how often) |
| X21 | 50 baht per planned exit (Q25) vs the 10% gap line (A15) | The gap line is kept, as the more cautious. It often makes the planned loss smaller than 50 baht. Show at the recap |
| X22 | Phone alerts (R17) vs a stopped PC, which cannot send them | An outside heartbeat check sends that alert (A27) |

X4-X6, X10, X13, X16 and X18 are settled, merged or moved to later versions.

### 4.7 Defaults in force

D1 keep all history; D2 start on approval day; D3 limits and emergency stop close all and stay stopped; D4 wait for confirmation after restart; D5 phone alerts; D7 hand entry or "no data"; D8 free or broker data, ask before paying; D9 safety Must, score and alerts Should (screen language now Thai, R30); D10 no other users, no AI prediction, martingale or grid, and no other markets in version 1; D11 close at first chance if the market is closed, stay stopped; D12 one open trade; D13 opening day is day 1, close by day 5, no reopening that day.

### 4.8 Assumptions (show at the final recap)

- A1: name and folder "bot-auto-trading".
- A2: the bot runs unattended.
- A3: orders and logs are stored on the machine that runs the bot.
- A4: paper orders use the bot's own simulator.
- A5: an MT5 demo account with XAU/USD data and automated access is available.
- A6: loss limits are checked continuously while the market is open.
- A7, A8, A11: withdrawn. A12 is not used.
- A9: a 5% stop in paper restarts the pass count. In real mode, re-enabling needs a new typed confirmation.
- A10: the trading day is the MT5 daily candle; the day loss includes the open trade.
- A13: stock gap size; moved to later versions.
- A14: withdrawn (replaced by Q24).
- A15: gold gap size G = 10%, against the trade in either direction.
- A16: withdrawn (replaced by Q25).
- A17: a restart after a daily stop allows new orders from the next trading day.
- A18: phone access during paper uses a private VPN; no port is opened (section 7.7).
- A19: phone alerts are in Thai.
- A20: Backtest and Event log are tabs inside Trades, so the top menu stays as chosen.
- A21: the 1% and 5% limits are shown in Settings but cannot be edited there.
- A22: the emergency stop asks for one confirmation.
- A23: trend rule version 1 as in 8.3. No profit target; nothing is added to an open trade.
- A24: changing the rule or its numbers restarts the paper pass count.
- A25: score formula as in 8.3.
- A26: the mode cannot be switched while a trade is open.
- A27: alerts use a Telegram bot, plus an outside heartbeat check for a dead machine (free tiers, to verify).
- A28: the day loss compares current value with the value at day start. The 5% limit compares it with the highest value seen. Sizing uses the day-start value.
- A29: limits are checked every second; a price older than 60 seconds is stale; the page refreshes every 5 seconds.
- A30: Claude Code sessions build; the user reviews and runs things. The user's hour a day sets the pace.
- A31: the example calendar starts Monday 2027-01-04, Monday to Friday, with no holidays taken off.

### 4.9 Open items

| ID | Item | Risk |
|---|---|---|
| O1 | Check that an MT5 demo gives XAU/USD and allows automated access | No price feed or order test |
| O2 | Check how much past data MT5 provides, and its quality | Backtest weak |
| O3 | Check r, smallest real size, spread and overnight financing cost | Paper costs and minimum capital wrong |
| O4 | Check Windows requirement of the MT5 Python package and server cost | Server plan wrong |
| O5 | The legal question (4.4) | Real mode must stay locked |
| O6 | Check a USD/THB rate source (MT5 symbol, else typed by hand) | Baht values wrong |
| O7 | Check that the broker holds the stop-loss on its server | A PC or internet outage could leave a real trade unprotected |

## 5. Later versions (not version 1 requirements)

- Thai stocks: up to 5 named by the user (names not given); buy only; weights: SET market 20, earnings 18, foreign flows 12, Thai rate and yields 10, momentum 10, sector news 8, volume 7, US and global markets 7, baht 4, dividends 4.
- DW: call and put; cost at most 50 baht per buy (changed from 250). Other DW rules not confirmed.
- Other currency pairs (dollar/baht weights: 25, 18, 10, 10, 5, 7, 3, 6, 8, 8).
- With several markets: one shared pot, one open trade in total; each market passes the paper gate on its own.
- D16-D18 (score use, build order, signal priority) not confirmed.

## 6. Research inputs (not requirements)

Web-search summaries gathered by the main session, not full papers. Unverified.

- No strategy guarantees profit.
- Trend following has the longest evidence (Hurst, Ooi, Pedersen, 1880-2016, 67 markets), with drawdowns up to about 25%. Huang et al. (2020) judge the evidence weak.
- Currency momentum: up to 10% a year, cut by costs (Menkhoff 2012). Carry has crash risk (Brunnermeier et al.). Simple FX moving-average rules lost their edge by the mid-1990s (Neely et al.).
- ML or LLM bots: no independent long live record was found. Martingale and grid: rare, very large losses (weak sources).
- Across 888 algorithms, backtests predicted live results poorly (R2 below 0.25).
- 74-89% of retail CFD accounts lose money (ESMA 2018). Of Brazil futures day traders who persisted over 300 days, 97% lost.
- Gold fell over 9% on 2026-01-30. Knight Capital lost over USD 440 million in 2012 from a software fault with weak controls.
- The MetaTrader5 Python package has `order_send` and works through a running MT5 terminal.

## 7. UI design

Screens are shown in Thai. This document names components in English; those names are the registry for the diagrams.

### 7.1 Choices

| Question | Choice | Source |
|---|---|---|
| Visual style | Soft modern: rounded corners, light shadows | user (Q26) |
| Theme | Dark only | user (Q27) |
| Layout | Overview page of cards, top menu for trades, score and settings | user (Q28) |
| Density | Balanced | user (Q29, recommended) |
| Language | Thai, common terms such as XAU/USD kept | user (Q30) |
| Devices | Computer and phone (responsive) | user (Q31) |
| Demo | Yes, after design approval, with made-up numbers, offline | user (Q32) |
| Demo form | Free-click | default, not asked |
| Font | Noto Sans Thai (open licence), shipped with the app, no CDN | default, not asked |
| Accent colour | Blue | default, not asked |
| Charts | Simple SVG price and balance charts drawn by the app, no chart library | default, not asked |
| Icons | Lucide, stored locally, always with a text label | default, not asked |
| Navigation on phone | The same four items as a bottom bar | default, not asked |
| Motion | Subtle, 200 ms or less; off when reduced motion is set | default, not asked |
| Components | Cards, data tables, forms, charts, dialogs, toast messages | default, not asked |
| Accessibility | WCAG 2.2 AA with full keyboard operation | default, not asked |
| Styling | Plain CSS with design tokens | default, not asked |
| Minimum width | 360 px (phone) | default, not asked |

### 7.2 Design tokens (dark)

| Token | Value |
|---|---|
| background / surface / raised | `#12141C` / `#1C1F2B` / `#262A3A` |
| text / muted | `#ECEEF5` / `#A9AEC1` |
| accent | `#7AA2F7` |
| success / warning / danger | `#5FD39A` / `#F2C14E` / `#FF7A85` |
| text on accent or danger buttons | `#0E1020` |
| font | "Noto Sans Thai", system sans; sizes 13, 15, 18, 24, 32; line height 1.6 |
| spacing | 4, 8, 12, 16, 24, 32 |
| radius | 8 controls, 14 cards |
| shadow | `0 4px 16px rgba(0,0,0,0.35)` |
| motion | 150 ms |

Contrast was calculated by hand: each text and status colour on `surface`, and button text on its button, is above 4.5:1. The build must re-check it.

### 7.3 Screens

| Screen (label) | Purpose | Requirements |
|---|---|---|
| Login ("เข้าสู่ระบบ") | Only when reached from outside the machine | R28 |
| Overview ("ภาพรวม") | Bot state, mode, loss limits, open trade, score, paper gate | R1, R4, R8, R15, R18, R20, R22 |
| Trades ("การเทรด"), tabs History, Backtest, Event log | Orders, costs, backtest report, events | R2, R12, R14, R23 |
| Score ("คะแนน") | Ten variables, weights, hand entry | R5 |
| Settings ("ตั้งค่า") | Mode, real-money locks, alerts, connection, rate and costs (`SettingsForm`), fixed limits | R3, R6, R7, R15, R17, R19, R24, R27 |

The top bar is on every screen: `ModeBadge` ("เงินจำลอง" or "เงินจริง"), bot state and `EmergencyStopButton` ("หยุดฉุกเฉิน").

### 7.4 Wireframes

Overview, computer:

```
+-----------------------------------------------------------------+
| TopBar: [ModeBadge PAPER]  Overview Trades Score Settings [STOP]|
| StatusBanner: running / stopped (reason) / connection lost      |
| +--StatusCard--+ +--LossLimitCard--+ +--OpenTradeCard--------+  |
| | balance      | | today  -x / 50  | | buy or sell-first     |  |
| | today P/L    | | total  -y / 5%  | | size, exit, day n/5   |  |
| +--------------+ +-----------------+ +-----------------------+  |
| +--PriceChart----------------------+ +--ScoreCard-----------+   |
| | XAU/USD with entries and exits   | | score, "no data" n   |   |
| +----------------------------------+ +----------------------+   |
| +--GateProgressCard------------------------------------------+  |
| | months n/3 | trades n/20 | drop | safety errors | profit    |  |
| +------------------------------------------------------------+  |
+-----------------------------------------------------------------+
```

Overview, phone:

```
+---------------------------+
| ModeBadge         [STOP]  |
| StatusBanner              |
| LossLimitCard             |
| OpenTradeCard             |
| StatusCard                |
| ScoreCard                 |
| GateProgressCard          |
| PriceChart                |
| Overview Trades Score Set |
+---------------------------+
```

Settings, real-money panel:

```
+--RealModePanel----------------------------------------+
| Real money: LOCKED                                    |
| [x/ ] Paper results pass                    (R15)     |
| [x/ ] Capital meets the minimum             (R19)     |
| [x/ ] You confirm the legal question  [button] (R27)  |
| [Turn on real money]  disabled until all three pass   |
|   -> ConfirmDialog: type the confirmation word (R7)   |
+-------------------------------------------------------+
```

### 7.5 Components and states

All interactive components have default, hover, focus and disabled states. All data components have loading, empty, error and success states.

| Component | Key states or rule |
|---|---|
| `TopBar`, `ModeBadge` | Paper and real differ by text, icon and colour |
| `EmergencyStopButton` | Always visible; one confirm step; shows "stopping", then "stopped" or "close failed" |
| `StatusBanner` | Running, stopped with reason, waiting for confirmation, connection lost, no price data. Stopped shows `ResumeButton` ("เริ่มทำงานต่อ") |
| `ResumeButton` | States when new orders may start (A17, A9) |
| `StatusCard`, `LossLimitCard` | Warning colour and text near a limit |
| `OpenTradeCard` | Empty: "no open trade" |
| `ScoreCard`, `ScoreTable` | "no data" shown per variable |
| `WeightForm`, `ManualInputForm` | Weights must total 100; error beside the field |
| `GateProgressCard` | Each of the five checks shows pass or not yet |
| `PriceChart`, `EquityChart` | Text summary beside each chart |
| `TradeTable`, `EventLog` | Become stacked cards on a phone. `EventLog` lets the user mark a safety error reviewed |
| `SettingsForm` | Alert target, USD/THB rate and costs; limits shown read-only |
| `BacktestPanel` | Running, done, failed; limit stops listed |
| `RealModePanel`, `ConfirmDialog` | Disabled until all locks pass |
| `LoginForm` | Wrong password, locked after repeated failures |
| `Toast` | Confirms actions; safety events also stay in `StatusBanner` |

### 7.6 Navigation map

```
Login -> (success) -> Overview
Overview <-> Trades <-> Score <-> Settings   (top menu; bottom bar on phone)
any screen -> EmergencyStopButton -> ConfirmDialog -> Overview (stopped)
Overview (stopped) -> ResumeButton -> ConfirmDialog -> Overview (running or waiting)
Settings -> RealModePanel -> legal confirmation -> real-mode ConfirmDialog
```

### 7.7 Phone access and security

- Default: the web page answers only on the machine that runs the bot. No router port is opened.
- Safe phone option during paper on the home PC: a private VPN between the phone and the PC, plus the login. Without it, the phone gets alerts only, and the stop button is not reachable from the phone.
- On the rented server: private VPN or HTTPS, plus the login. Never an open page without a login.
- A phone alert is not a control. The bot's limits must work with no page open.

### 7.8 Accessibility and language

- Colour is never the only signal: profit, loss, mode and state also use text or a sign.
- Keyboard reaches every control; focus is visible; touch targets are at least 44 px.
- Thai text is not letter-spaced or cut mid-word; numbers align in tables.
- The demo works offline: font and icons are embedded or local, with a system Thai font as fallback.

## 8. Text design

### 8.1 Tech stack and owner

Python, FastAPI, SQLite, the MetaTrader5 package, React and plain CSS. One backend process runs both the API and the engine, so only one writer can place orders. A lock file stops a second copy. Owner: Web App Lead, with Web App Backend Coder, Web App Frontend Coder and Web App Reviewer.

### 8.2 Components

| Component | File (`backend/app/`) | Single job |
|---|---|---|
| `ApiServer` | `main.py` | Serve the page and API; listen on 127.0.0.1 by default |
| `AuthService` | `auth.py` | Login and sessions |
| `Engine` | `engine.py` | Run the loop and hold the bot state |
| `MarketFeed` | `market_feed.py` | Read-only MT5 prices, symbol costs, freshness |
| `TrendRule` | `strategy.py` | Turn closed daily candles into buy, sell or none |
| `Sizer` | `sizing.py` | Apply the size rule |
| `LossMonitor` | `risk.py` | Daily and total limits |
| `OrderGate` | `gate.py` | The only way to a broker |
| `PaperBroker` | `brokers/paper_broker.py` | Simulated fills; has no order call to MT5 |
| `Mt5LiveBroker` | `brokers/mt5_live_broker.py` | The only application file that calls `order_send` |
| `RealLock` | `real_lock.py` | The four real-mode locks |
| `PaperGate` | `paper_gate.py` | Judge the five paper checks |
| `Recovery` | `recovery.py` | Reconcile after a restart or outage |
| `ScoreService` | `score.py` | Compute the score; no link to orders |
| `Backtester` | `backtest.py` | Run `TrendRule`, `Sizer` and limits on past data |
| `Store` | `store.py` | SQLite access |
| `Alerter` | `alerts.py` | Phone alerts and heartbeat |
| `OrderPathTest` | `tools/order_path_test.py` | Optional 0.01 lot test; refuses any non-demo account |

`OrderPathTest` is the one other place that may call `order_send`. A test fails if the call appears anywhere else.

### 8.3 Trend rule version 1 (untested starting rule)

Inputs: closed daily XAU/USD candles from MT5. A trading day is one daily candle.

| Part | Rule |
|---|---|
| Buy signal | Last close above its 50-day average and above the close 20 days earlier |
| Sell-first signal | Last close below its 50-day average and below the close 20 days earlier |
| Otherwise | No new trade |
| When | Once, after the daily candle closes; the order uses the next live price |
| Stop distance S | 1.5 x average true range of the last 14 days, fixed at entry and never widened |
| Fill side | Buy opens at ask and closes at bid; sell-first is the reverse |
| Exit 1 | Stop price reached (checked continuously) |
| Exit 2 | At a daily decision, the trade's signal is no longer true |
| Exit 3 | Day 5: close 30 minutes before that candle closes |
| Exit 4 | Daily limit, total limit or emergency stop |
| Reopen | Never on the day a trade closed |

Size in ounces, with f = cost per ounce in baht and C = value at day start: the smaller of `0.01 x C / (S x r + f)` and `0.05 x C / (G x P x r + f)`. Paper rounds down to 0.001 ounce. Real rounds down to the broker's step and refuses below its minimum.

**Against overfitting (R14):**
1. The numbers 50, 20, 14 and 1.5 are fixed before the first test. There is no parameter search.
2. The newest two years are kept unseen. Older data is used to check the code. The unseen period is run once. If MT5 gives less data, the report says so (O2).
3. Spread, financing, slippage and gaps are included. If the order of prices inside a candle is unknown, the stop is assumed hit first.
4. Every run is stored with its rule version, and the report shows how many versions were tried. After a change, the unseen period is no longer unseen; only new paper results count.
5. The backtest applies the same size rule, limits and 5-day close, and counts every limit stop. After a daily stop it resumes the next day (A17).

A good backtest does not predict live profit. A bad one does not block paper trading; it is shown plainly.

**Score (R5):** each variable reads +1 (helps gold), 0 or -1. Score = sum of weight x reading, divided by the weight that has data, x 100. The page shows the score and how much weight has data. Variables without an automatic source are typed by hand (D7).

### 8.4 One order gate

Every order, paper or real, goes through `OrderGate`. The first failed check refuses it, and the refusal is logged.

| # | Check for an opening order |
|---|---|
| 1 | Engine is running: not stopped, stopping or reconciling |
| 2 | Mode is known and the broker matches it |
| 3 | Real only: paper gate passed (R15) |
| 4 | Real only: capital above the computed minimum (R19) |
| 5 | Real only: legal question confirmed by the user (R27) |
| 6 | Real only: typed confirmation given since this start (R6, R7) |
| 7 | Daily and total limits not reached (R8, R18) |
| 8 | No open trade and no unanswered order, in either mode (R9) |
| 9 | Decision key (mode, trading day, rule version) not used before |
| 10 | Market open, price fresh, no trade closed today |
| 11 | Size within the rule, with a stop price attached (R23) |

A **closing** order goes through the same gate but needs only checks 2, a market that accepts it, and a matching open trade with no close already pending. Limits, stops and locks never block a close.

The decision key is saved before sending. If no answer comes back, the bot does not resend; it asks the broker for that order by its key.

### 8.5 Paper and real paths

- `PaperBroker` and `Mt5LiveBroker` share one interface: open, close, list positions.
- In paper mode, `Mt5LiveBroker` is not created. Prices still come from `MarketFeed`.
- Every order, trade and event row carries its mode. Paper and real balances are separate.
- A real order is refused on a demo account. `OrderPathTest` results never enter paper results.

### 8.6 When MT5, the internet or the PC stops

| Case | Bot alive? | What happens |
|---|---|---|
| MT5 closed or disconnected | Yes | No new orders, "connection lost" banner, alert, reconnect attempts |
| Internet down | Yes, blind | Same; the alert may not leave. The outside heartbeat alerts instead |
| PC off or bot crashed | No | Only the heartbeat check can alert |

- **Real trade:** it is opened only with a stop-loss held by the broker (to verify, O7). That stop can still slip. The broker does not enforce the daily limit, the 5% limit or the day-5 close while the bot is away.
- **Paper trade:** nothing runs while the bot is away. On return, `Recovery` replays the missed MT5 price bars in time order and fills at the stop or at the worse gap price.
- **On return:** state is reconciling. The bot compares broker positions with `Store`, then applies limits and the day-5 rule. A breach closes the trade and stays stopped. An unknown or missing position stops the bot and alerts; it is never "fixed" by a new order.
- **After a restart:** the mode is paper. An open real trade is still watched and can be closed; no new order opens until the user confirms (D4).
- **Safety errors (R15):** a monitoring gap with an open trade, a failed close, a position mismatch or a duplicate attempt. Each stays unresolved until the user reviews it.
- **Failed close:** check the position still exists, then retry every 60 seconds; stay stopped; alert (D11).

### 8.7 API

All calls except login need a session when reached from outside the machine. Errors return `{"error": code, "message": Thai text}`.

| Call | Body or reply |
|---|---|
| `POST /api/auth/login`, `POST /api/auth/logout` | `{password}` |
| `GET /api/status` | `{mode, state, reason, balance, day_loss, total_loss, trade, score, gate, connection, price_age_s}` |
| `GET /api/prices`, `/api/balance`, `/api/trades`, `/api/events` | Lists |
| `GET /api/score`, `PUT /api/score/weights`, `PUT /api/score/inputs` | `{variables: [{id, weight, reading}]}` |
| `POST /api/backtest`, `GET /api/backtest/{id}` | `{id, status, report}` |
| `POST /api/emergency-stop`, `POST /api/resume` | `{confirm: true}` |
| `POST /api/safety-events/{id}/resolve` | `{note}` |
| `GET /api/real-mode` | `{locks: [{name, passed, detail}], armed}` |
| `POST /api/real-mode/legal`, `POST /api/real-mode/arm` | `{typed_word}` |
| `POST /api/mode/paper` | `{confirm: true}` |
| `GET /api/settings`, `PUT /api/settings` | Alert target, rate, costs; limits are read-only |

### 8.8 Non-functional and out of scope

- **Secrets:** MT5 login, alert token, heartbeat address, session secret and password hash live in `.env`; ship `.env.example` (CLAUDE.md Rule 4). No secret in logs or API replies.
- **Logging:** `Store` keeps events for good (D1); a rotating text log in `logs/`.
- **Errors:** every MT5 and network call has a timeout. Any unexpected error in the loop stops new orders and alerts.
- **Security:** hashed password, login attempt limit, same-origin only, no open port (7.7).
- **Out of scope:** other markets, more than one user, AI prediction, martingale, grid, profit targets, parameter search, an offshore broker recommendation.

### 8.9 Start to Goal

**Start:** an approved design and no code. **Goal:** backtest and paper trading work for XAU/USD from the web page, and real mode is built and stays locked.

Milestones: **M1** prices and backtest. **M2** safe paper trading with the web page. **M3** locked real mode and hand-over. Only M1 is detailed. The 3-month paper run starts after M2 and is not part of the build items.

| ID | Item | Serves | Owner | Depends on | Output | Done check | Est (d) | Start | End | Critical | Status |
|---|---|---|---|---|---|---|---|---|---|---|---|
| S1 | Check MT5 demo: prices, history, costs, rate, server stop | R24 (O1-O3, O6, O7) | Web App Lead | — | Findings note | Each open item answered yes, no or unknown | 2.0 | 01-04 | 01-05 | yes | [ ] |
| S2 | Project skeleton, `.env.example`, `Store` | R11, R12 | Web App Backend Coder | — | Running empty backend | Starts; tables created; no secret in git | 1.7 | 01-06 | 01-07 | yes | [ ] |
| S3 | `MarketFeed` | R24 | Web App Backend Coder | S1, S2 | Daily and live prices | Candles saved; stale price detected | 2.0 | 01-07 | 01-11 | yes | [ ] |
| S4 | `TrendRule` and `Sizer` | R1, R23 | Web App Backend Coder | S2 | Tested functions | Fixed examples pass for both directions | 1.7 | 01-11 | 01-13 | yes | [ ] |
| S5 | `LossMonitor` | R8, R18, R20 | Web App Backend Coder | S2 | Tested limits | Limit reached at the exact boundary | 1.1 | 01-13 | 01-14 | yes | [ ] |
| S6 | `Backtester` core | R14, R22 | Web App Backend Coder | S3, S4, S5 | Simulation on history | Costs, limits and 5-day close applied in tests | 2.0 | 01-14 | 01-18 | yes | [ ] |
| S15 | Backtest report and unseen-period run | R14 | Web App Backend Coder | S6 | Report on real history | Shows return, drawdown, trades, costs, stops | 1.1 | 01-18 | 01-19 | yes | [ ] |
| S7 | Review M1 | R14 | Web App Reviewer | S15 | Pass or findings | No open finding | 1.1 | 01-19 | 01-20 | yes | [ ] |
| S8 | M2: engine loop and paper broker | R1, R2, R10, R22 | Web App Backend Coder | S7 | Paper orders | A stop closes the paper trade | 2.6 | M2 | M2 | yes | [ ] |
| S16 | M2: order gate | R9 | Web App Backend Coder | S8 | All checks in 8.4 | A second order is refused | 2.0 | M2 | M2 | yes | [ ] |
| S9 | M2: recovery | R13 | Web App Backend Coder | S16 | Restart and outage handling | Forced restart makes no duplicate | 2.8 | M2 | M2 | yes | [ ] |
| S17 | M2: alerts and heartbeat | R17 | Web App Backend Coder | S9 | Phone messages | A test alert arrives | 1.1 | M2 | M2 | yes | [ ] |
| S10 | M2: paper gate and score | R5, R15 | Web App Backend Coder | S16 | Gate results and score | Five checks and a score are returned | 2.0 | M2 | M2 | yes | [ ] |
| S11 | M2: API and login | R4, R28 | Web App Backend Coder | S17, S10 | API in 8.7 | No control works without a session from outside | 2.6 | M2 | M2 | yes | [ ] |
| S12 | M2: page frame and Overview, Thai | R29, R30 | Web App Frontend Coder | S11 | Overview screen | Works at 360 px in Thai | 2.7 | M2 | M2 | yes | [ ] |
| S18 | M2: Trades screen with tabs | R12, R14 | Web App Frontend Coder | S12 | Trades screen | History, report and log shown | 2.3 | M2 | M2 | yes | [ ] |
| S19 | M2: Score and Settings screens | R5, R30 | Web App Frontend Coder | S18 | Two screens | Weights and settings save | 2.3 | M2 | M2 | yes | [ ] |
| S20 | Review M2 | R2, R13, R15 | Web App Reviewer | S19 | Pass or findings | No open finding; paper run can start | 1.7 | M2 | M2 | yes | [ ] |
| S13 | M3: real locks and live broker | R3, R6, R7, R19, R27 | Web App Backend Coder | S20 | Locked real mode | Every locked case sends nothing | 2.8 | M3 | M3 | yes | [ ] |
| S14 | M3: final review, run guide, PC and server steps | R16 | Web App Reviewer | S13 | Review and guide | Goal sentence shown true | 1.7 | M3 | M3 | yes | [ ] |

M2 and M3 are dated at milestone level only.

## 9. Roadmap and schedule

Mode A (estimated for the user). One "day" is one of the user's 1-hour working days, with a Claude Code session building (A30). All figures are estimates, not commitments. All items are serial, so all are on the critical path.

### 9.1 Milestones

| Milestone | Done check | Work | 20% buffer | Weeks | Example dates (2027) |
|---|---|---|---|---|---|
| M1 Prices and backtest (R1, R14, R24) | Backtest report on real history | 12.7 d | 2.5 d | 1-4 | 01-04 to 01-25 |
| M2 Paper trading and web page (R2, R5, R15, R28-R30) | Paper bot runs from the page | 22.1 d | 4.4 d | 4-9 | 01-25 to 03-02 |
| M3 Locked real mode (R3, R19, R27) | Every locked case sends nothing | 4.5 d | 0.9 d | 9-10 | 03-02 to 03-09 |
| **Build total** | | **39.3 d** | **7.8 d** | **about 10** | **finish 03-09** |

- Estimate basis: the size of each component. There is no history of similar work, so confidence is Low for S1, S9 and S13 and Medium at best for the rest.

- Upper bound if every item hits its worst case: 65 days, week 13 (2027-04-02). It is not a forecast.
- **Paper wait, separate from build:** starts after M2 and can run while M3 is built. At least 3 months, so no earlier than 2027-06 in the example.

```mermaid
gantt
  dateFormat YYYY-MM-DD
  excludes weekends
  section M1
  S1 MT5 check        :s1, 2027-01-04, 2d
  S2 Skeleton         :s2, after s1, 2d
  S3 MarketFeed       :s3, after s2, 2d
  S4 Rule and size    :s4, after s3, 2d
  S5 Loss limits      :s5, after s4, 2d
  S6 Backtester       :s6, after s5, 2d
  S15 Report          :s15, after s6, 2d
  S7 Review           :s7, after s15, 2d
  M1 buffer           :b1, after s7, 3d
  section Later
  M2 with buffer      :m2, after b1, 27d
  M3 with buffer      :m3, after m2, 6d
  section Waiting
  Paper run, minimum  :p, 2027-03-03, 2027-06-03
```

Bars are rounded up to whole days, so the chart ends later than the table.

### 9.2 Three least certain items

| Item | Why |
|---|---|
| S1 MT5 check | Demo access, data history, costs and broker-held stop are all unverified. A "no" changes the design |
| S9 Recovery | Outages and restarts are hard to test |
| S13 Live broker | It can be tested only on a demo, and real terms are unknown |

### 9.3 How long 20 trades may take

One trade is open at most. A trade that runs 5 days, plus the no-reopen day, takes about 6 trading days. So 3 months gives about 11 such trades. Twenty then needs about 6 months. Days with no signal, user restarts and a 5% stop (which restarts the count) add time. **Expect 6 to 12 months or more** (hypothesis; the backtest gives the real trade frequency). Early stops make trades shorter. The test may also never pass, if the rule does not profit after costs.

## 9A. Challenge

| Question | Finding | Change |
|---|---|---|
| Break it | An unverified MT5 point fails; a home PC sleeps and leaves monitoring gaps and safety errors; paper sizes cannot be traded for real | Stop-or-go after S1. The run guide (S14, draft at S20) covers keeping the PC awake |
| Skip it | Without the bot, a backtest alone still shows whether the rule is worth anything | M1 is built first. Stop-or-go after M1 |
| Minimize it | Smallest useful milestone: M1, about 13 days of work, about 4 weeks with buffer. It needs no web page and sends no orders | Later cuts if the user wants them: score hand-entry screen; alerts; M3 |
| Maintain it | The user runs the PC, MT5, token, rate and hand-typed values. Code fixes go to Web App Lead | Hand entry of variables is optional; the score shows its coverage |

**Too big for 5 hours a week?** About 47 hours of the user's time is workable if built in stages (hypothesis). It is large for a first trading bot. The long part is the paper wait, not the build. The challenge removes no requirement.

## 10. Structure

The static parts and what each delivers.

```
bot-auto-trading/
├── frontend/ — React web page [Web App Frontend Coder]
│   ├── LoginForm — R28
│   ├── TopBar — R30
│   │   ├── ModeBadge — R4
│   │   └── EmergencyStopButton — R10
│   ├── Overview screen
│   │   ├── StatusBanner — R13
│   │   ├── ResumeButton — R10
│   │   ├── StatusCard — R2
│   │   ├── LossLimitCard — R8 R18
│   │   ├── OpenTradeCard — R9 R22
│   │   ├── PriceChart — R1 R29
│   │   ├── ScoreCard — R5
│   │   └── GateProgressCard — R15
│   ├── Trades screen
│   │   ├── TradeTable — R2 R12
│   │   ├── EquityChart — R2
│   │   ├── BacktestPanel — R14
│   │   └── EventLog — R12
│   ├── Score screen
│   │   ├── ScoreTable — R5
│   │   ├── WeightForm — R5
│   │   └── ManualInputForm — R5
│   ├── Settings screen
│   │   ├── RealModePanel — R3 R7 R19 R27
│   │   └── SettingsForm — R17 R24
│   ├── ConfirmDialog — R7 R10
│   └── Toast — R30
├── backend/ — one process [Web App Backend Coder]
│   ├── ApiServer — R4 R28
│   ├── AuthService — R28
│   ├── Engine — R1 R6 R16
│   ├── MarketFeed — R24
│   ├── TrendRule — R1 R22
│   ├── Sizer — R23
│   ├── LossMonitor — R8 R18 R20
│   ├── OrderGate — R7 R9 R15 R19 R27
│   ├── PaperBroker — R2
│   ├── Mt5LiveBroker — R3
│   ├── RealLock — R6 R19 R27
│   ├── PaperGate — R15
│   ├── Recovery — R13
│   ├── ScoreService — R5
│   ├── Backtester — R14
│   ├── Store — R11 R12
│   ├── Alerter — R17
│   └── OrderPathTest — R24
├── data/
│   ├── bot.db — R12
│   └── logs/ — R12
├── .env.example — R11
└── External
    ├── MT5 terminal and account — R24 R3
    ├── Telegram — R17
    └── Heartbeat service — R17
```

## 11. Working flow

What moves between parts. The box is the trust boundary.

```mermaid
flowchart LR
  U[User: computer or phone]
  MT5[MT5 terminal and account]
  PH[Telegram and heartbeat]
  ENV[".env secrets"]
  subgraph Bot["Bot machine"]
    API[ApiServer]
    EN[Engine]
    FEED[MarketFeed]
    RULE["TrendRule + Sizer"]
    GATE[OrderGate]
    PB[PaperBroker]
    LB[Mt5LiveBroker]
    DB[(Store)]
    AL[Alerter]
  end
  U -- "login, stop, resume, confirm" --> API
  API -- "commands" --> EN
  MT5 -- "prices" --> FEED
  FEED -- "candles, ticks" --> EN
  EN -- "signal, size" --> RULE
  EN -- "order intent" --> GATE
  GATE -- "paper order" --> PB
  GATE -- "real order, locks open" --> LB
  LB -- "real order leaves machine" --> MT5
  EN -- "events, trades" --> DB
  EN -- "stop, error, order" --> AL
  AL -- "message leaves machine" --> PH
  ENV -. "secrets enter" .-> EN
```

## 12. Logic flow

### 12.1 Engine cycle (R1, R8, R13, R18, R20, R22)

```mermaid
flowchart TD
  A[Each second] --> B{Price fresh?}
  B -- no --> C[No new orders, alert] --> R["On return: Recovery reconciles (R13)"] --> A
  B -- yes --> D{"Loss limit reached? (R8 R18)"}
  D -- yes --> E[Close trade, STOPPED, alert]
  D -- no --> F{Open trade?}
  F -- yes --> G{"Stop price, day 5 or signal gone? (R22)"}
  G -- yes --> H[Close through OrderGate]
  G -- no --> A
  H --> A
  F -- no --> I{New daily candle closed?}
  I -- no --> A
  I -- yes --> J{"TrendRule signal? (R1)"}
  J -- none --> A
  J -- "buy or sell" --> K["Size, then OrderGate"] --> A
  E --> L[Wait for the user to resume]
```

### 12.2 Order gate for an opening order (R7, R9, R15, R19, R23, R27)

```mermaid
flowchart TD
  A[Order intent] --> B{Running and within limits?}
  B -- no --> X[Refuse and log]
  B -- yes --> C{Real mode?}
  C -- yes --> D{"Paper gate, capital, legal, typed word?"}
  D -- "any fails" --> X
  D -- all pass --> E{"No open or pending trade, new key?"}
  C -- no --> E
  E -- no --> X
  E -- yes --> F{Fresh price, size and stop valid?}
  F -- no --> X
  F -- yes --> G[Save key, send to the mode's broker]
  G --> H{Answer?}
  H -- filled --> I[Trade open]
  H -- rejected --> X
  H -- none --> J["Query by key; never resend"]
```

## 13. Data model

One SQLite database.

```mermaid
erDiagram
  GATE_RUN ||--o{ TRADE : counts
  TRADE ||--|{ ORDER_INTENT : "opened and closed by"
  TRADE ||--o{ SAFETY_EVENT : "may raise"
  BACKTEST_RUN }o--|| RULE_VERSION : tests
  GATE_RUN }o--|| RULE_VERSION : uses
  VARIABLE ||--o{ READING : has
  GATE_RUN { int id PK string started string status float high_value }
  TRADE { int id PK int gate_run_id FK string mode string side float ounces float entry float stop float exit float cost_baht float pnl_baht int day_count }
  ORDER_INTENT { string decision_key UK int trade_id FK string kind string status string broker_ref }
  RULE_VERSION { int id PK string params }
  BACKTEST_RUN { int id PK int rule_version_id FK string report }
  SAFETY_EVENT { int id PK int trade_id FK string type bool resolved }
  VARIABLE { int id PK float weight }
  READING { int id PK int variable_id FK string day int value }
  EVENT { int id PK string time string mode string type string detail }
  EQUITY { string time string mode float value }
  APP_STATE { string key PK string value }
```

`APP_STATE` holds the stop reason and the legal confirmation. The typed real-mode confirmation is kept in memory only, so a restart clears it.

## 14. Type add-on: web app

### 14.1 Emergency stop (R10)

```mermaid
sequenceDiagram
  User->>ApiServer: POST /api/emergency-stop
  ApiServer->>Engine: stop
  Engine->>OrderGate: close open trade
  OrderGate-->>Engine: filled or failed
  Engine->>Store: STOPPED and event
  ApiServer-->>User: stopped, or close failed and retrying
```

### 14.2 Status and arming real mode (R4, R7)

```mermaid
sequenceDiagram
  User->>ApiServer: POST /api/auth/login
  User->>ApiServer: GET /api/status (every 5 s)
  ApiServer-->>User: state, limits, trade, score
  User->>ApiServer: POST /api/real-mode/arm
  ApiServer->>RealLock: check all locks
  RealLock-->>ApiServer: pass or list of failures
  ApiServer-->>User: armed, or refused with reasons
```

### 14.3 Deployment

```
Phone or computer --(private VPN, login)--> [ Windows PC, later Windows server ]
                                             ApiServer 127.0.0.1:8000 (page + API, same origin)
                                             Engine -> MT5 terminal -> broker account
                                             Engine -> Telegram, heartbeat service
```

## 15. Requirement traceability

| R | Diagram element |
|---|---|
| R1, R22 | 12.1, `TrendRule` |
| R2, R3 | 11, `PaperBroker`, `Mt5LiveBroker` |
| R4, R7 | 14.2, `ModeBadge`, `RealLock` |
| R5 | `ScoreService`, `ScoreCard` |
| R6, R19, R27 | `RealLock`, 12.2 |
| R8, R18, R20 | 12.1, `LossMonitor` |
| R9, R23 | 12.2, `OrderGate`, `Sizer` |
| R10 | 14.1 |
| R11, R12 | `.env.example`, `Store`, 13 |
| R13 | 12.1, `Recovery` |
| R14 | `Backtester`, `BacktestPanel` |
| R15 | `PaperGate`, `GateProgressCard` |
| R16 | 14.3 |
| R17 | 11, `Alerter` |
| R24 | 11, `MarketFeed` |
| R28, R29, R30 | `AuthService`, `LoginForm`, frontend tree, 14.3 |

## 16. Demo

Chosen by the user (Q32). Built only after approval, at `my-project/bot-auto-trading/demo/demo.html`. Open it by double-clicking; it works offline. It is free-click, in Thai, with made-up numbers. It is not working software and sends no orders.

| Shown as screens or mock controls | Not shown (needs the real build) |
|---|---|
| R3, R4, R5, R7, R8, R9, R10, R12, R14, R15, R18, R19, R22, R27, R28, R29, R30 | R1, R2, R6, R11, R13, R16, R17, R20, R23, R24 |
