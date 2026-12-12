Status: Approved

# my-tax - Design

## Phase A: Intake, restate, classify, requirement audit

Source: user requirement, Thai: "สำหรับคำนวณภาษีรายได้บุคคลของไทย" (for calculating Thai personal income tax). All findings and estimates are hypotheses until the user confirms them.

### Intake
- Project: my-tax, folder `my-project/my-tax/`, depth Full (more than 8 requirements)
- Goal: calculate Thai personal income tax for one person, for a tax year they pick
- Users: one person, calculating their own tax; paid a monthly salary (Q3, Q2 correction)
- Inputs: tax year (2024, 2025, 2026), salary income, common personal deductions
- Outputs: taxable income, tax due, bracket breakdown, printable or copyable summary
- Constraints: Windows, offline, nothing saved between sessions (Q4); no fixed deadline (Q7); capacity below
- Done (Q6 option b): enter income and deductions, pick a year, see taxable income, tax due and the bracket breakdown; results match the Revenue Department's worked examples; plus a printable or copyable summary

### Restate (step 2)
A Windows tool, working offline and saving nothing, in which one person with a monthly salary picks tax year 2024, 2025 or 2026, enters salary income (Section 40(1)) and common personal deductions, and sees taxable income, tax due and the bracket breakdown, with a printable or copyable summary.

Real constraints (user-stated): Windows, offline, nothing saved, Section 40(1) only, one person, years 2024-2026, common personal deductions only, no deadline.
Assumptions (not user-stated): see A-table.

### Classify (step 3)
- Operator: a person, interactively
- Runs: on a Windows desktop, offline (no server, no network)
- Data and integrations: no files saved, no APIs, no database; the per-year rule tables ship inside the tool (offline); no integration with the Revenue Department systems

### Tax-year decisions (user)
- Q1: user picks the year inside the tool (multi-year rules)
- Q5: option c, first tax year 2024, latest 2026 (filed in 2027): the tool offers 2024, 2025 and 2026, each its own verified data table

### Requirement audit (step 4)

#### Requirement table (priorities proposed by the audit; user to confirm or change)
| ID | Statement | Type | Priority | Acceptance criterion | Status |
|---|---|---|---|---|---|
| R1 | Calculate Thai personal income tax for one tax year from the entered income and deductions | functional | Must | Given valid inputs and a year, When calculated, Then tax due equals the Revenue Department's worked example for that year | OK |
| R2 | The user picks the tax year in the tool; offered years are 2024, 2025 and 2026 | functional | Must | Given the year list, Then exactly 2024, 2025 and 2026 are offered and each uses its own rules | OK |
| R3 | Accept salary income, Section 40(1) only (monthly salary; Section 40(2) dropped by the user) | functional | Must | Given a monthly salary and months worked, Then annual 40(1) income is shown and used; no 40(2) input exists | fixed (see A4, A5) |
| R4 | Accept common personal deductions only: personal, spouse, children, parents, social security, life insurance, provident fund | functional | Must | Given each listed deduction, Then it reduces taxable income by the amount allowed for the chosen year; no other deduction type is offered | needs answer (item list per year: A2, A3) |
| R5 | Single user calculating their own tax (one person, no multi-person use) | constraint | Must | Then the tool holds one taxpayer at a time and has no user list | OK |
| R6 | Rates, brackets, expense deduction and deduction caps for each year are held as a data table verified with the Revenue Department, never memorised | quality | Must | Each year's table lists its source (Revenue Department page and date checked); no value without a source | OK (A1, A2) |
| R7 | Show taxable income, tax due and the bracket breakdown (income per bracket, rate, tax per bracket) | functional | Must | Given a result, Then the three outputs are shown and the bracket taxes sum to the tax due | OK |
| R8 | Provide a printable or copyable summary of the result (no file is saved) | functional | Should | Given a result, Then the user can print it or copy it as text, and it contains year, inputs, deductions and results | OK (A7) |
| R9 | Validate inputs: reject empty, negative and non-numeric values; limit each deduction to its cap for the year and say when a cap is applied | functional | Must | Given an invalid value, Then a message names the field and the result is not shown; Given a value over the cap, Then the cap is applied and shown | OK |
| R10 | Apply the Section 40(1) standard expense deduction as the chosen year's rule says (added by the audit: implicit dependency of R1) | functional | Must | Given salary income, Then the expense deduction follows the year's table and is shown as its own line | OK (new) |

#### Coverage matrix
| Row | Covered by | Gap |
|---|---|---|
| Goal: calculate tax | R1 | none |
| User task: pick year | R2 | none |
| User task: enter salary | R3 | none |
| User task: enter deductions | R4 | none |
| Input: tax year / salary / deductions | R2, R3, R4 | none |
| Output: taxable income, tax due, breakdown | R7 | none |
| Output: printable or copyable summary | R8 | none |
| Done: matches worked examples | R1, R6, R7 | none |
| Quality: rule accuracy and sources | R6 | none |
| Error cases: empty, invalid, over cap | R9 | none |
| Implicit: expense deduction | R10 | none |

Checklist:
- data: covered (per-year tables, R6); volume and retention not applicable (nothing saved, Q4)
- users and roles: covered (R5)
- error and edge cases: covered for invalid and over-cap (R9); salary of zero or below the tax-free level gives tax 0 (A8); duplicate, large, interrupted: not applicable
- data lifecycle: nothing stored, so no create/update/delete; the user edits inputs on screen only
- quality: accuracy (R6, R1); performance, security, logging, backup: not applicable (offline, nothing saved); accessibility not stated (gap, A9); language: gap, assumed in A6
- environment: Windows, offline (C1, C2); install and update method not stated (open question OQ2)
- integrations: none
- out of scope: listed below
- success measure: R1, R7 and Q6

Out of scope (hypothesis, user to confirm): other income types (40(2) to 40(8)), other deductions and allowances, withholding tax credit and refund calculation, tax filing, saving or loading data, multiple taxpayers, tax years before 2024 or after 2026, non-resident rules.

#### Conflicts
- Nothing saved (C3) vs printable or copyable summary (R8): no clash if the summary is printed or copied, not saved as a file. Resolved by wording in R8. Confirm in the recap.
- Offline (C2) vs verified rule tables (R6): no clash; tables ship with the tool and are verified at build time. Residual risk: a table can go out of date (OQ1).
- Offline, one user, no deadline: no clash found.
- No Must-level conflict found.

#### Corrections and answers (all from the user)
- Q1 = c; Q2 = a after correction (40(2) dropped; the user is paid a monthly salary); Q3 = a; Q4 = a
- Q5 = c with first year 2024 and latest 2026; Q6 = b; Q7 = a; Q8 = "decide for me" (user's words)

### Assumptions
| ID | Assumption | Status |
|---|---|---|
| A1 | Tax rates, brackets and deduction amounts are NOT taken from memory. They must be verified against the Revenue Department (กรมสรรพากร) before any design relies on them. | open |
| A2 | Because the user chose several tax years (Q1, Q5), each year's rates, brackets and deduction amounts must be a data table, verified with the Revenue Department per year, never memorised. | open |
| A3 | The deduction list in R4 is the user's chosen "common personal deductions" set (Q3 option a); exact items and caps per year come from the A2 tables. | open |
| A4 | The user chose to drop Section 40(2) (freelance or service fees): changed from Q2 option b to option a, because the user is paid a monthly salary. | user |
| A5 | Salary input is monthly salary times months worked (default 12), plus an optional extra 40(1) amount for bonus and other salary-type income, entered as an annual figure. Not user-stated. | open |
| A6 | The screen language is Thai with English-labelled technical terms where needed; the design files stay English. Not user-stated. | open |
| A7 | The summary is printed from the tool or copied as plain text; no file export. Not user-stated. | open |
| A8 | When taxable income is at or below the tax-free level of the year, tax due shows as 0 with the breakdown still displayed. | open |
| A9 | Accessibility: readable fonts and keyboard use; no formal standard targeted. Not user-stated. | open |
| A10 | Q8 "decide for me" (user): capacity is 2 hours per day, 5 days per week (Monday to Friday), start Monday 14 December 2026, no blocked dates. | recommended |
| A11 | No fixed deadline (Q7, user): the schedule is planned by capacity and the end date is an estimate (hypothesis). | user |
| A12 | Tax due is the tax on the year's income before withholding tax credits; no refund or balance-after-withholding figure. Not user-stated. | open |

### Open questions and risks
| ID | Open question | Risk |
|---|---|---|
| OQ1 | Rule tables for 2024-2026 must be checked on the Revenue Department's pages; the latest year (2026) may not have final published examples | Done cannot be proven for 2026 if no worked example exists; accuracy of that year stays unverified |
| OQ2 | How is the tool installed and run on Windows (one file, installer)? | Left to the system-type step; no effect on Phase A |
| OQ3 | Does the user want the withholding tax credit (A12)? | If yes, a new requirement and inputs are needed |

Audit limit: the audit shows what the text, the goal and the checklist reveal. It cannot prove that nothing is missing.

### Audit verdict
Pass with assumptions. No Must-level conflict or gap is unresolved. Open: A5-A9, A12 and OQ1-OQ3 are for the user to confirm in the step 11 recap.

## Phase B: System type and UI

### System type (step 5)
- Q9 (user, not "decide for me"): TUI app (terminal screen), option 3. The recommended option was GUI app; the user chose differently.
- Build owner: NONE. Per `system-types.md` Gaps, a TUI app has no build cluster in this library. Desktop Automation Coder only controls existing desktop apps; it does not build them. This design is not assigned to any cluster. Options if a build is wanted later: (a) re-scope to a web app (Web App Lead) or automation (Python Automation Lead), or (b) design a new cluster via Architect Advisor (scaffold-agent). This project stops at design (and demo if chosen).
- Tension (named by Design Lead, user to confirm at the recap): R8 asks for a printable or copyable summary; a terminal fits this poorly.
  - A13: R8 is kept as "copyable text in the terminal, optional print through the OS". R8 is not changed. Not user-stated. (open)
- Related: A7 (print or copy plain text) is read together with A13.

### UI design (step 6)
Rounds for a TUI (ui-design-selection): Round 1 = TUI questions of Catalog D (library, layout, keys, colour); Round 2 = Catalog B without Typography and Responsiveness; Round 3 = Catalog C without Icons; Round 4 skipped.
Round 1 (batch 4), all answers from the user:
| Q | Question | Choice | Source |
|---|---|---|---|
| Q10 | Terminal library | Textual (Python) | user (Recommended option) |
| Q11 | Layout | Panes: inputs left, live result and bracket breakdown right, one screen | user (Recommended option) |
| Q12 | Keys | Arrows, Tab and Enter with an on-screen help bar | user (Recommended option) |
| Q13 | Colour | 256 colours | user (not the recommended 16) |

Rule kept: colour is never the only signal; add a symbol or label. Real colours follow the user's terminal theme and cannot be contrast-checked; avoid dim colours for essential text.
Risk: Thai text in a terminal depends on the terminal and its font (combining marks can render wrongly).

Round 2/3 (batch 5, merged), all answers from the user:
| Q | Question | Choice | Source |
|---|---|---|---|
| Q14 | Colour theme | Dark | user (Recommended option) |
| Q15 | Density | Comfortable | user (Recommended option) |
| Q16 | Screen language | Thai labels with English technical terms where needed (matches A6) | user (Recommended option) |
| Q17 | Demo | Yes | user (Recommended option) |

#### Defaults NOT asked (user can change at the recap)
The user was not asked about these items. The run's report cap (8) was the reason Design Lead merged Rounds 2 and 3 into one batch and defaulted the rest. These are Design Lead choices, not user answers.
| Item | Default | Source |
|---|---|---|
| Navigation | Tab and Shift+Tab move between fields; arrows move inside a list; help bar always visible | default, not asked |
| Motion | None | default, not asked |
| Minimum terminal size | 100 columns x 30 rows; below it, a message asks to enlarge the window | default, not asked (A14) |
| Accessibility | Full keyboard operation; colour never the only signal (symbol or label added); no dim colour for essential text | default, not asked |
| Components | Form fields, results table, message line, help bar, summary view | default, not asked |
| Icons | Unicode symbols only (for example ✓ ✗ ! ▶) | default, not asked |

### UI spec

#### Cross-check (every R mapped to components)
| R | Components |
|---|---|
| R1, R7 | ResultPane, BracketTable |
| R2 | YearSelect |
| R3 | SalaryForm (MonthlySalaryInput, MonthsInput, ExtraIncomeInput) |
| R4 | DeductionForm (seven DeductionInput fields) |
| R5 | none needed (one taxpayer; no user list) |
| R6 | SourceLine (shows the year's data table source and date checked) |
| R8 | SummaryView (plain text to copy; optional OS print; A13) |
| R9 | MessageLine, cap marker beside a capped DeductionInput |
| R10 | ExpenseDeductionLine inside ResultPane |
No requirement is left without a component; no conflict between answers found. Panes (Q11) with a live result suits R7. Copy and print (R8) needs the SummaryView screen, so there are two screens, not one: see the screen list.

#### Design tokens (256-colour indices; hypotheses, real colours follow the user's terminal)
| Token | Value (index) | Use |
|---|---|---|
| background | terminal default (dark) | all |
| surface | 235 | pane background |
| text | 252 | all essential text |
| muted | 245 | hints only, never essential text |
| accent | 75 | focus border, selected field |
| success | 78 | valid, shown with ✓ |
| warning | 214 | cap applied, shown with ! |
| danger | 203 | invalid, shown with ✗ |
| font | the user's terminal font; a Thai-capable monospace font is advised | - |
| spacing | comfortable: one blank line between field groups | Q15 |
| motion | none | default |
Contrast cannot be checked for terminal colours: stated, not verified.

#### Screen list
| Screen | Purpose | R |
|---|---|---|
| MainScreen | Pick year, enter salary and deductions on the left, see live result on the right | R1-R7, R9, R10 |
| SummaryScreen | Show the result as plain text to copy; hint to print through the OS | R8 |

#### Wireframes (ASCII, 100 columns)
MainScreen:
```
+- my-tax: ภาษีเงินได้บุคคลธรรมดา -------------------------------------------------------------+
| ปีภาษี: [ 2026 v ]                                                                           |
+- ข้อมูลรายได้ (SalaryForm) ---------------+- ผลคำนวณ (ResultPane) --------------------------+
| เงินเดือนต่อเดือน    [ 50,000 ]          | เงินได้ 40(1) ทั้งปี          600,000            |
| จำนวนเดือน           [ 12 ]              | หักค่าใช้จ่าย (ExpenseDeductionLine) xx,xxx      |
| รายได้อื่น 40(1)/ปี  [ 0 ]               | หักลดหย่อน                  xx,xxx               |
|                                          | เงินได้สุทธิ                xxx,xxx              |
+- ลดหย่อน (DeductionForm) ----------------+ ภาษีที่ต้องชำระ              x,xxx   ✓           |
| ส่วนตัว              [ xx,xxx ]          +- ขั้นภาษี (BracketTable) -----------------------+
| คู่สมรส              [ 0 ]               | ช่วง        อัตรา   เงินได้   ภาษี              |
| บุตร                 [ 0 ]               | ...                                              |
| บิดามารดา            [ 0 ]               +--------------------------------------------------+
| ประกันสังคม          [ xx,xxx ]          | แหล่งข้อมูล (SourceLine): กรมสรรพากร, ปี 2026,    |
| ประกันชีวิต          [ 0 ]               | ตรวจเมื่อ <date>                                 |
| กองทุนสำรองเลี้ยงชีพ  [ 0 ]  ! ถึงเพดาน  |                                                  |
+------------------------------------------+--------------------------------------------------+
| MessageLine: ✗ ช่องเงินเดือนต้องเป็นตัวเลข                                                    |
| HelpBar: Tab ถัดไป | ↑↓ เลือก | Enter คำนวณ | S สรุป | Q ออก                                  |
+----------------------------------------------------------------------------------------------+
```
All figures above are placeholders, not tax values.
SummaryScreen:
```
+- สรุปผล (SummaryView) -------------------------------------------------------+
| ปีภาษี / รายได้ / ลดหย่อน / เงินได้สุทธิ / ภาษีที่ต้องชำระ  (plain text)      |
| เลือกข้อความเพื่อคัดลอก; พิมพ์ผ่านระบบปฏิบัติการได้                           |
+------------------------------------------------------------------------------+
| HelpBar: C คัดลอก | Esc กลับ                                                  |
+------------------------------------------------------------------------------+
```

#### Component inventory (states: default, focus, disabled, empty, error, success)
| Component | States |
|---|---|
| YearSelect | default, focus; no empty state (2026 preselected, A15) |
| MonthlySalaryInput, MonthsInput, ExtraIncomeInput | default, focus, empty (result shows "-"), error (✗ + message) |
| DeductionInput (x7) | default, focus, empty (counts as 0), error (✗), capped (! + message) |
| ResultPane, BracketTable | empty ("-" until valid input), success (✓), error (not shown) |
| ExpenseDeductionLine, SourceLine | default |
| MessageLine | empty, error (✗), warning (!), success (✓) |
| HelpBar | default (changes by screen) |
| SummaryView | default, copied (✓) |
Loading state: not needed (offline, instant calculation).

#### Navigation map
| From | Action | To |
|---|---|---|
| MainScreen | Tab / Shift+Tab | next or previous field, same screen |
| MainScreen | Enter | calculate, same screen |
| MainScreen | S | SummaryScreen (only when a valid result exists) |
| SummaryScreen | C | copy text, same screen |
| SummaryScreen | Esc | MainScreen |
| any screen | Q | exit (nothing is saved) |

#### Accessibility and language notes
- Language: Thai labels with English technical terms where needed (Q16). Thai text depends on the terminal and font; combining marks may render wrongly. Risk recorded.
- Keyboard only; colour is never the only signal (✓ ✗ ! plus a label).
- Keys marked "S, C, Q" are placeholders; final key map is a design-step decision (C1).

### Names registry (Phase B)
TaxApp, MainScreen, SummaryScreen, YearSelect, SalaryForm, MonthlySalaryInput, MonthsInput, ExtraIncomeInput, DeductionForm, DeductionInput, ResultPane, ExpenseDeductionLine, BracketTable, SourceLine, MessageLine, HelpBar, SummaryView.

### Assumptions added in Phase B
| ID | Assumption | Status |
|---|---|---|
| A13 | R8 is "copyable text in the terminal, optional print through the OS"; R8 text is not changed. Not user-stated; user to confirm at the recap. | open |
| A14 | Minimum terminal size 100x30. Default, not asked. | open |
| A15 | The year list is preselected to the latest year whose table is verified (2026 once S1 is done) on start. Default, not asked. Revised by the challenge (step 9): was "2026", fixed in code. | open |
| A16 | The defaults table above (navigation, motion, accessibility, components, icons) was not asked. The run's report cap (8) was the reason rounds 2 and 3 were merged. The user can change any of them at the recap. | open |

### Demo
Q17: Yes (user). The demo is built by the main session after the final "yes"; not part of this file.

## Phase C1: Text design and diagrams

No question was asked in this phase. Missing items are recorded as A17-A19 and OQ4-OQ5. No tax value appears anywhere in this file; every number in the data-table samples is `null`, to be filled from the Revenue Department per year (A1, A2).

### Text design

#### Components and single responsibility
| Component | Responsibility | R |
|---|---|---|
| TaxApp | Start the Textual app, hold the session state in memory, switch screens | R5 |
| MainScreen | Layout of the panes; routes keys; owns the sub-components below | R1-R4, R7, R9, R10 |
| YearSelect | Choose tax year 2024, 2025 or 2026 | R2 |
| SalaryForm (MonthlySalaryInput, MonthsInput, ExtraIncomeInput) | Collect 40(1) salary inputs | R3 |
| DeductionForm (DeductionInput x7) | Collect the seven common deductions | R4 |
| ResultPane (ExpenseDeductionLine, BracketTable, SourceLine) | Show the result, expense deduction, bracket breakdown and the data source | R1, R6, R7, R10 |
| MessageLine | Show ✗ errors, ! cap warnings, ✓ success | R9 |
| HelpBar | Show the keys for the current screen | - |
| SummaryScreen / SummaryView | Show plain text of the result for copy or OS print | R8 |
| RulesLoader | Read one year's data table file and check its shape and verified flag | R2, R6 |
| InputValidator | Check inputs and apply deduction caps; return errors or capped values | R9 |
| TaxCalculator | Pure function: CalcInput + YearRules gives CalcResult | R1, R3, R4, R7, R10 |
| SummaryFormatter | Turn a CalcResult into plain text | R8 |

#### Contracts (names fixed; shapes are samples, no real values)
- `CalcInput`: `{ "year": int, "monthly_salary": number, "months": int, "extra_income_40_1": number, "deductions": { "personal": number, "spouse": number, "children": number, "parents": number, "social_security": number, "life_insurance": number, "provident_fund": number } }`
- `YearRules` (file `data/tax_year_<YYYY>.json`):
```
{
  "year": 2026,
  "verified": false,
  "source": { "name": "Revenue Department (กรมสรรพากร)", "url": null, "checked_on": null },
  "expense_deduction_40_1": { "rate": null, "cap": null },
  "deductions": [
    { "key": "personal", "label_th": null, "input_kind": null, "amount": null, "cap": null }
  ],
  "brackets": [ { "from": null, "to": null, "rate": null } ]
}
```
  `input_kind` is `amount` or `eligibility_or_count`, decided from the Revenue Department rules per deduction (A17). All `null` stays `null` until verified.
- `CalcResult`: `{ "year", "annual_income", "expense_deduction", "deductions_applied": [ {key, entered, applied, capped:bool} ], "taxable_income", "bracket_lines": [ {from, to, rate, income_in_bracket, tax} ], "tax_due" }`; the sum of `bracket_lines.tax` equals `tax_due` (R7).
- `ValidationError`: `{ "field", "message_th" }`.
- Worked-example files for tests: `tests/worked_examples_<YYYY>.json`, each case copied from a Revenue Department source with its source and date (R1, R6).
- Calls: MainScreen -> InputValidator -> TaxCalculator(CalcInput, YearRules from RulesLoader) -> CalcResult -> ResultPane. SummaryScreen -> SummaryFormatter(CalcResult).

#### Tech stack
Python 3 with Textual (Q10) for the TUI; Python `decimal` for money to avoid float errors (design hypothesis, A19); JSON files for data tables; pytest for the worked-example tests (hypothesis). No network library. Owner standards: none exist for a TUI (no cluster; python-automation-standards does not apply, as this is not an unattended automation).

#### File layout (under `my-project/my-tax/`; planned, nothing built)
See the Structure diagram (b).

#### Non-functional
- Secrets: none; no credentials, no network, no personal data stored (C3). Nothing is written to disk by the tool: no log file, no save file. Copy goes to the clipboard through the terminal; print goes through the OS.
- Error handling: invalid input gives ✗ and a field message with no result (R9); a data table with `verified: false`, a missing field or a bad shape blocks that year and shows ✗ "year not verified" (A18); no silent fallback to another year.
- Security: input is numbers only; nothing is executed from input; data tables are read-only files shipped with the tool.
- Money: `decimal`; rounding rule for tax due per Revenue Department practice is open (OQ4).

#### Out of scope
Other income types (40(2)-40(8)), deductions beyond the seven, withholding credit and refund, filing, saving or loading, multiple taxpayers, years outside 2024-2026, non-residents, auto-updating rule tables.

#### UI spec
In "UI spec" above (Phase B): tokens, screens, components, navigation map. Not repeated.

### Start -> Goal list
- Start: requirements and UI spec exist; no code and no verified rule data.
- Goal: the user picks 2024, 2025 or 2026, enters monthly salary and the seven common deductions, and sees taxable income, tax due and the bracket breakdown matching the Revenue Department's worked examples, with a copyable summary. This is the design hand-off checklist, not a build order, and no cluster owns it.

Owner for every item: unassigned (no cluster) (TUI gap). Est, Start, End and Critical are filled in step 8.

Milestone M1: smallest runnable slice (tax year 2026, salary income, personal deduction only, result on screen). Detailed.
| ID | Item | Serves | Owner | Depends on | Output | Done check | Est (d) | Start | End | Critical | Status |
|---|---|---|---|---|---|---|---|---|---|---|---|
| S1 | Fill `data/tax_year_2026.json` from Revenue Department sources; collect 2026 worked examples | R6, R1, R10 | unassigned (no cluster) | - | filled table with source and date; `tests/worked_examples_2026.json` | every value has a source and date; `verified` is true; at least 1 worked example exists, else OQ1 is raised | - | - | - | - | [ ] |
| S2 | RulesLoader: read and shape-check one year file | R2, R6 | unassigned (no cluster) | S1 | `core/rules_loader.py` | a good file loads; a file with `verified: false` or a missing field is refused with a message | - | - | - | - | [ ] |
| S3 | InputValidator: reject empty, negative, non-numeric; apply caps | R9 | unassigned (no cluster) | S1 | `core/validation.py` | each invalid case returns a field error; an over-cap value returns the capped value and `capped: true` | - | - | - | - | [ ] |
| S4 | TaxCalculator: income, expense deduction, deductions, taxable income, brackets, tax due | R1, R3, R4, R7, R10 | unassigned (no cluster) | S2, S3 | `core/calculator.py` | bracket taxes sum to tax due; 0 tax case shows breakdown (A8) | - | - | - | - | [ ] |
| S5 | Worked-example test for 2026 | R1, R6 | unassigned (no cluster) | S4 | `tests/test_worked_examples.py` | every 2026 worked example matches the tool to the baht (rounding per OQ4) | - | - | - | - | [ ] |
| S6 | MainScreen with YearSelect, SalaryForm, personal DeductionInput, ResultPane, MessageLine, HelpBar | R2, R3, R4, R5, R7, R9, R10 | unassigned (no cluster) | S4 | `ui/main_screen.py`, `app.py` | in Windows Terminal at 100x30, enter a sample, see result and bracket table; an invalid value shows ✗ and no result; Thai labels are readable (early Thai check, added by the challenge, step 9) | - | - | - | - | [ ] |
| S7 | M1 check: run S5 and S6 together | R1-R7, R9, R10 | unassigned (no cluster) | S5, S6 | a pass note in this file | the result on screen equals the S5 expected values for one example | - | - | - | - | [ ] |

Milestone M2: all years and all features (headline level only).
| ID | Item | Serves | Owner | Depends on | Output | Done check | Status |
|---|---|---|---|---|---|---|---|
| S8 | withdrawn: split into S13 and S14 because one item would exceed 3 days (IDs never renumbered) | - | - | - | - | - | withdrawn |
| S13 | Fill the 2024 table and worked examples | R2, R6 | unassigned (no cluster) | S1 | verified `data/tax_year_2024.json`, `tests/worked_examples_2024.json` | same check as S1 for 2024 | [ ] |
| S14 | Fill the 2025 table and worked examples | R2, R6 | unassigned (no cluster) | S1 | verified `data/tax_year_2025.json`, `tests/worked_examples_2025.json` | same check as S1 for 2025 | [ ] |
| S9 | DeductionForm with all seven deductions, caps shown | R4, R9 | unassigned (no cluster) | S6, S13, S14 | updated MainScreen | each deduction reduces taxable income up to its cap per year | [ ] |
| S10 | SummaryScreen with SummaryFormatter, copy key, print hint | R8 | unassigned (no cluster) | S7 | `ui/summary_screen.py` | summary text contains year, inputs, deductions, results | [ ] |
| S11 | Thai text check in the terminal | R2, R7 (A6 risk) | unassigned (no cluster) | S9 | a note of the result | labels readable in Windows Terminal; if not, record the font advice | [ ] |
| S12 | Final acceptance over all years | R1-R10 | unassigned (no cluster) | S13, S14, S9, S10, S11 | acceptance note | every worked example for 2024-2026 matches; all R1-R10 traced | [ ] |

### Diagrams

#### b. Structure (planned, nothing built; all owners unassigned: no cluster owns a TUI)
```
my-tax/
├── DESIGN.md — this file
├── demo/
│   └── demo.html — offline mock-up, built by the main session after the final "yes"
├── Data/
│   ├── data/tax_year_2024.json — YearRules 2024 — R2 R6 [unassigned (no cluster)]
│   ├── data/tax_year_2025.json — YearRules 2025 — R2 R6 [unassigned (no cluster)]
│   └── data/tax_year_2026.json — YearRules 2026 — R2 R6 [unassigned (no cluster)]
├── Core/
│   ├── core/rules_loader.py — RulesLoader — R2 R6 [unassigned (no cluster)]
│   ├── core/validation.py — InputValidator — R9 [unassigned (no cluster)]
│   ├── core/calculator.py — TaxCalculator — R1 R3 R4 R7 R10 [unassigned (no cluster)]
│   └── core/summary_formatter.py — SummaryFormatter — R8 [unassigned (no cluster)]
├── UI/
│   ├── app.py — TaxApp — R5 [unassigned (no cluster)]
│   ├── ui/main_screen.py — MainScreen — R1 R7 [unassigned (no cluster)]
│   │   ├── YearSelect — R2
│   │   ├── SalaryForm (MonthlySalaryInput, MonthsInput, ExtraIncomeInput) — R3
│   │   ├── DeductionForm (DeductionInput x7) — R4 R9
│   │   ├── ResultPane (ExpenseDeductionLine, BracketTable, SourceLine) — R1 R6 R7 R10
│   │   ├── MessageLine — R9
│   │   └── HelpBar
│   └── ui/summary_screen.py — SummaryScreen, SummaryView — R8 [unassigned (no cluster)]
├── Tests/
│   ├── tests/worked_examples_2024.json — R1 R6
│   ├── tests/worked_examples_2025.json — R1 R6
│   ├── tests/worked_examples_2026.json — R1 R6
│   └── tests/test_worked_examples.py — R1 [unassigned (no cluster)]
└── External/
    ├── Textual (Python library, openly licensed) — R5
    └── Revenue Department publications — source of the data tables, read by a person, not by the tool — R6
```
Caption: static containment; no calls drawn.

#### c. Working flow
```mermaid
flowchart LR
  U["User (one taxpayer, R5)"] -->|keys, numbers| MS
  subgraph B["my-tax process: offline, nothing saved, no secrets (trust boundary)"]
    MS["MainScreen: YearSelect, SalaryForm, DeductionForm (R2 R3 R4)"] -->|CalcInput| IV["InputValidator (R9)"]
    IV -->|ValidationError| ML["MessageLine (R9)"]
    IV -->|CalcInput capped| TC["TaxCalculator (R1 R3 R4 R7 R10)"]
    RL["RulesLoader (R2 R6)"] -->|YearRules| TC
    DF["data/tax_year_YYYY.json (R6)"] -->|file text| RL
    TC -->|CalcResult| RP["ResultPane, BracketTable (R1 R7 R10)"]
    TC -->|CalcResult| SF["SummaryFormatter, SummaryView (R8)"]
  end
  RP -->|screen text| U
  ML -->|screen text| U
  SF -->|plain text: copy or OS print| CB["Clipboard or OS printer"]
```
Caption: data leaves the boundary only as screen text and copied or printed text; no secrets enter; the Revenue Department is a human source, not a runtime link.

#### d. Logic flow (main use case: calculate tax)
```mermaid
flowchart TD
  A["Pick year (R2)"] --> B{"Table verified and complete? (R6)"}
  B -->|no| X1["✗ year not verified: stop, no result"]
  B -->|yes| C["Enter salary, months, extra, deductions (R3 R4)"]
  C --> D{"Inputs valid? (R9)"}
  D -->|no| X2["✗ field message: no result"]
  D -->|yes| E["Annual income = monthly x months + extra (R3)"]
  E --> F["Expense deduction per year table (R10)"]
  F --> G["Apply each deduction up to its cap; ! if capped (R4 R9)"]
  G --> H["Taxable income = income - expense - deductions, minimum 0 (R1)"]
  H --> I["Tax per bracket (R7)"]
  I --> J["Tax due = sum of bracket taxes (R1 R7); 0 shows breakdown (A8)"]
  J --> K["✓ Show result and source line (R6 R7)"]
  K --> L{"Key S?"}
  L -->|yes| M["SummaryScreen: copy or print (R8)"]
  L -->|no| C
```
Caption: end states are the stop at X1, the stop at X2, the result at K and the summary at M; R5 holds because only one taxpayer's inputs exist at a time.

#### e. Data model
ER does not apply: nothing is stored in a database and nothing is saved (C3); data is read-only files plus in-memory session state. File shapes are in Contracts above (`YearRules`, `CalcInput`, `CalcResult`). Session state held in memory:
```mermaid
stateDiagram-v2
  [*] --> Editing: start (year 2026 preselected, A15)
  Editing --> Editing: invalid input (✗ message)
  Editing --> Calculated: Enter, valid input (R1 R9)
  Calculated --> Editing: change a field
  Calculated --> Summary: key S (R8)
  Summary --> Calculated: Esc
  Editing --> [*]: Q, nothing saved (R5)
  Calculated --> [*]: Q, nothing saved
```
Caption: all state lives in memory and is lost on exit.

#### f. Type add-on: TUI navigation map (from the UI spec)
```mermaid
flowchart LR
  MS["MainScreen"] -->|Tab, Shift+Tab| MS
  MS -->|Enter: calculate| MS
  MS -->|S, valid result only| SS["SummaryScreen"]
  SS -->|C: copy| SS
  SS -->|Esc| MS
  MS -->|Q| EXIT["Exit, nothing saved"]
  SS -->|Q| EXIT
```
Caption: matches the navigation map in the UI spec (R2 R3 R4 R7 R8 R9 on MainScreen and SummaryScreen).

### Wireframe to component map
| Wireframe element | Component name | Structure file | R |
|---|---|---|---|
| ปีภาษี selector | YearSelect | ui/main_screen.py | R2 |
| เงินเดือนต่อเดือน / จำนวนเดือน / รายได้อื่น 40(1) | MonthlySalaryInput / MonthsInput / ExtraIncomeInput in SalaryForm | ui/main_screen.py | R3 |
| ส่วนตัว ... กองทุนสำรองเลี้ยงชีพ | DeductionInput x7 in DeductionForm | ui/main_screen.py | R4 R9 |
| ผลคำนวณ pane | ResultPane | ui/main_screen.py | R1 R7 |
| หักค่าใช้จ่าย line | ExpenseDeductionLine | ui/main_screen.py | R10 |
| ขั้นภาษี table | BracketTable | ui/main_screen.py | R7 |
| แหล่งข้อมูล line | SourceLine | ui/main_screen.py | R6 |
| MessageLine | MessageLine | ui/main_screen.py | R9 |
| HelpBar | HelpBar | ui/main_screen.py | - |
| สรุปผล screen | SummaryView in SummaryScreen | ui/summary_screen.py | R8 |

### Requirement traceability (final)
| R | Item | Diagram element | Component |
|---|---|---|---|
| R1 | S1, S4, S5, S7, S12 | b: calculator.py; c: TaxCalculator; d: H, J | TaxCalculator, ResultPane |
| R2 | S2, S6, S13, S14 | b: YearSelect; c: MainScreen, RulesLoader; d: A; e: start | YearSelect, RulesLoader |
| R3 | S4, S6 | b: SalaryForm; c: MainScreen, TaxCalculator; d: C, E | SalaryForm (3 inputs) |
| R4 | S4, S6 (personal only), S9 | b: DeductionForm; c: MainScreen; d: G | DeductionForm, DeductionInput |
| R5 | S6, S12 | b: TaxApp; c: User; d: caption; e: exit | TaxApp |
| R6 | S1, S2, S5, S13, S14 | b: data files, SourceLine; c: RulesLoader, data file; d: B, K | RulesLoader, SourceLine |
| R7 | S4, S6 | b: BracketTable; c: ResultPane; d: I, J | BracketTable, ResultPane |
| R8 | S10 | b: SummaryScreen, summary_formatter.py; c: SummaryFormatter; d: M; f: SummaryScreen | SummaryFormatter, SummaryView |
| R9 | S3, S6, S9 | b: validation.py, MessageLine; c: InputValidator; d: D, G, X2 | InputValidator, MessageLine |
| R10 | S1, S4, S6 | b: ExpenseDeductionLine; c: TaxCalculator; d: F | ExpenseDeductionLine, TaxCalculator |

## Phase C2: Schedule and challenge

No question was asked in this phase. All figures below are hypotheses, not commitments. Mode A (estimate for me): no deadline (Q7), so the end date is an estimate.

### Schedule inputs
- Capacity A10 (user's "decide for me"): 2 hours per day, Monday to Friday, start Monday 14 December 2026, no blocked dates. 1 "day" below = one 2-hour work day.
- A21: the builder is not decided (no cluster builds a TUI, OQ5). Estimates assume one serial work stream, Claude Code sessions with the user's review as the bottleneck. They are low-confidence hypotheses with no history of similar work.
- Thai public holidays, including 31 December and 1 January, are NOT blocked because the user named none. This is a risk (R-S2).
- Estimates are three-point: expected = (O + 4M + P) / 6, in days, rounded to 0.1.

### Schedule M1 (exact dates; all items serial, so all are on the critical path)
| ID | O | M | P | Expected (d) | Confidence | Basis | Start | End |
|---|---|---|---|---|---|---|---|---|
| S1 | 1 | 2 | 3 | 2.0 | Low | depends on what the Revenue Department publishes (OQ1) | Mon 14 Dec 2026 | Tue 15 Dec 2026 |
| S2 | 0.5 | 1 | 1.5 | 1.0 | Medium | small loader and shape check | Wed 16 Dec | Wed 16 Dec |
| S3 | 0.5 | 1 | 2 | 1.1 | Medium | rules per field; caps come from the table | Thu 17 Dec | Fri 18 Dec |
| S4 | 1 | 2 | 3 | 2.0 | Medium | pure function; rounding rule open (OQ4) | Fri 18 Dec | Tue 22 Dec |
| S5 | 0.5 | 1 | 2 | 1.1 | Low | needs worked examples to exist | Tue 22 Dec | Wed 23 Dec |
| S6 | 1 | 2 | 3 | 2.0 | Low | Textual layout and Thai text are new | Wed 23 Dec | Fri 25 Dec |
| S7 | 0.5 | 0.5 | 1 | 0.6 | High | a check, no new work | Fri 25 Dec | Fri 25 Dec |
| Sum | 5.0 | 9.5 | 15.5 | 9.8 | | | | Fri 25 Dec 2026 |
| Buffer (20% of 9.8, own line) | | | | 2.0 | | | Mon 28 Dec | Tue 29 Dec 2026 |

- M1 expected finish with buffer: Tue 29 December 2026.
- Pessimistic finish (every item at worst case at once; an upper bound, not a forecast; no buffer): 15.5 days, Mon 4 January 2027.
- All items serial. Items sharing a day (for example S3 and S4 on 18 Dec) share it because the estimates are fractions of a day.

### Schedule M2 (date range only, milestone level)
| ID | O | M | P | Expected (d) | Confidence |
|---|---|---|---|---|---|
| S13 | 1 | 2 | 3 | 2.0 | Low |
| S14 | 1 | 2 | 3 | 2.0 | Low |
| S9 | 1 | 2 | 3 | 2.0 | Low |
| S10 | 1 | 1.5 | 2.5 | 1.6 | Medium |
| S11 | 0.5 | 1 | 2 | 1.1 | Low |
| S12 | 1 | 2 | 3 | 2.0 | Medium |
| Sum | 5.5 | 10.5 | 16.5 | 10.7 | |
| Buffer (20%, own line) | | | | 2.1 | |

- M2 expected range: Wed 30 December 2026 to about Fri 15 January 2027 (10.7 + 2.1 days after M1's buffered end). S8 was withdrawn and split into S13 and S14 so that no item exceeds 3 days.
- Whole project expected finish with both buffers: about 15 January 2027. Upper bound without buffers: about Tue 26 January 2027 (15.5 + 16.5 = 32 days).
- All of these are hypotheses. No fixed deadline exists, so no feasibility gap applies.

### Diagram a. Roadmap
```mermaid
gantt
  title my-tax roadmap (hypothesis; bars rounded up to whole days; 2 h/day, Mon-Fri)
  dateFormat YYYY-MM-DD
  excludes weekends
  section M1 slice, done check S7: R1 R2 R3 R4 R5 R6 R7 R9 R10
  S1 2026 table (R6)           :s1, 2026-12-14, 2d
  S2 RulesLoader (R2 R6)       :s2, 2026-12-16, 1d
  S3 InputValidator (R9)       :s3, 2026-12-17, 2d
  S4 TaxCalculator (R1 R3 R7 R10) :s4, 2026-12-18, 3d
  S5 2026 examples test (R1)   :s5, 2026-12-22, 2d
  S6 MainScreen (R2 R3 R4 R7)  :s6, 2026-12-23, 3d
  S7 M1 check                  :s7, 2026-12-25, 1d
  Buffer 20%                   :b1, 2026-12-28, 2d
  section M2 all years, done check S12: R1-R10
  M2 range S13 S14 S9 S10 S11 S12 :m2, 2026-12-30, 13d
```
Caption: the bars start on the dates in the table and use explicit dates, not `after`, because items share days. Bars round up to whole days. Exact estimates are in the tables.

### Risks (three least certain items)
| ID | Risk | Item | Effect |
|---|---|---|---|
| R-S1 | Rule data for 2026 or worked examples may not exist or may differ by year (OQ1, OQ4) | S1, S5, S13, S14 | Low confidence, accuracy cannot be proven; schedule may stretch to P |
| R-S2 | The user's capacity, New Year holidays and review time are not blocked | all, M2 range | The M2 range crosses 31 Dec and 1 Jan; dates may slip |
| R-S3 | Textual and Thai text rendering are unknown work | S6, S11 | Re-work of the layout; early Thai check added to S6 |
Other: nobody owns the build (OQ5); the tool needs yearly table updates after 2026 (see the challenge).

### Challenge (step 9, challenge-plan)
| Question | Finding | Result |
|---|---|---|
| Break it | Most likely failure: a wrong or unverified rule table or rounding (S1, S4, OQ4), and Thai text unreadable in the terminal (S6 vs S11 late). | Revised: S6 done check now includes an early Thai readability check; unverified years are blocked (A18); tests compare worked examples. |
| Skip it | Without SummaryScreen (R8, Should) the tool still calculates; without S11 as a separate item the Thai check is partly in S6. R6 data tables and R9 validation cannot be skipped. | Kept: R8 stays as the user asked (Q6 option b). S11 kept as the full check. |
| Minimize it | Smallest slice is M1 (one year, personal deduction only). A smaller R8 is a copy key on MainScreen with no second screen. | Kept: M1 is the smallest slice. The two-screen R8 is kept from the UI spec; the one-screen option is listed for the user to choose at the recap (A22). |
| Maintain it | Each new tax year needs a new table and examples verified with the Revenue Department; no owner exists after the build (OQ5). A hard-coded "2026" would go stale. | Revised: A15 now preselects the latest verified year, not a fixed 2026. The yearly update stays a stated maintenance cost with an unassigned owner. |
Nothing was dropped. Two items were revised (S6 check, A15) and S8 was split.

### Assumptions and open questions added in Phase C2
| ID | Item | Status |
|---|---|---|
| A21 | Builder not decided; estimates assume one serial stream, Claude Code sessions plus the user's review; low-confidence hypotheses | open |
| A22 | R8 may be reduced to a copy key on MainScreen (no SummaryScreen) if the user prefers; not changed without the user | open |
| A23 | The effective schedule depends on capacity A10 ("decide for me"); the user did not give real capacity or holidays | open |
| A24 | Demo form: a guided tour plus a free-click mode (the Design Lead's default; not asked). Every tax figure in the demo is masked as `xx,xxx` because no year table is verified (A1, A18); only input validation and navigation really run. Set by the main session at the final gate. | open |

### Status
Phase C2 done. DESIGN.md is complete as a draft for the step 11 recap. Status stays Draft; it becomes Approved only after the user's "yes". Demo (Q17 yes) is built by the main session after the "yes". Build owner: none (TUI gap; not assigned to any cluster).

### Assumptions and open questions added in Phase C1
| ID | Item | Status |
|---|---|---|
| A17 | Personal, spouse, children and parents deductions may be entered as an eligibility flag or a count, not an amount; each deduction's `input_kind` comes from the Revenue Department rules in the year table. The Phase B wireframe shows amount boxes as placeholders and must follow the table. Not user-stated. | open |
| A18 | A year whose table has `verified: false` or a missing field is shown but cannot be calculated; it is never silently replaced by another year. Not user-stated. | open |
| A19 | Money uses Python `decimal`; pytest checks worked examples; JSON data files. Design hypotheses. | open |
| A20 | The two milestones: M1 = 2026, salary, personal deduction, result; M2 = 2024-2025, all seven deductions, summary. Not user-stated; the schedule step may change it. | open |
| OQ4 | Rounding rule for taxable income and tax due (to the baht or satang) must be taken from the Revenue Department for each year. Risk: results differ from worked examples by 1 baht. | open |
| OQ5 | A TUI has no build cluster: who builds it is unresolved. Risk: the design cannot be built by this library without a re-scope or a new cluster. | open |

### Status of later phases
Phase C1 done; Phase C2 follows below (schedule, roadmap diagram a, challenge, final traceability).
