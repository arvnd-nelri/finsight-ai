<!-- QUESTIONS.md — the test question bank (answer key built in task 2.7, reused in Milestones 3, 5, 6) -->

# Test Question Bank (December 17, 2026)

**Status:** answer key built (task 2.7, D027). 76 own questions plus 28
FinanceBench questions with expert answers. The questions, reference SQL and
correct answers are in `eval/questions.toml`; the frozen query results are in
`eval/answer_key.json` (83 queries; first frozen on code version 33eb84a, re-frozen Dec 17 after D029 changed 3 answers: Q14, Q55, Q56). 21
questions have no SQL: report text (Milestone 4) or "not in our data".

## All Test Sets at a Glance (counted December 30, 2026)

| Set | Questions | Tests | Used when |
| --- | --- | --- | --- |
| Main exam, `questions.toml` | 83, plus 7 to refuse | Numbers from the database | Milestone 3, done: 72 of 83 |
| Real-user questions, `real_questions.toml` | 48 (24 open, 24 locked) | The same, asked as real users ask | Milestone 3, done: 45 of 48 |
| Report questions, `report_questions_*.json` | 113 (75 open, 38 locked), and 13 open ones reworded | Answers from the report text | Milestone 4. Open: now. Locked: once, in 4.9 |
| Mixed questions, `mixed_questions.json` | 10 | One answer from database and report | Milestone 4: 4.4, step 4 |
| Planned | 90 (40 locked) | All 15 companies; comparing reports | 4.7 and 4.8 |

- Of the 75 open report questions, 61 have an answer in the report (they score the search and
  the answers) and 14 have none (the right reply is "I didn't find it"). Result Dec 30: 44 of 61 right, 14 of 14 (D064).
- Helpers, not exams: 48 practice questions for the laptop AI (`practice.toml`) and 68 chats by
  pretend users (`pretend_users.json`), both used in Milestone 3.
- The automatic tests (`tests/`) are not questions: they check that the code still works.

## What Running the Questions Showed (design drawbacks)

| # | Drawback | Questions | Fix (D028, December 17) |
| --- | --- | --- | --- |
| 1 | Fiscal years end in different months, so "2024" compares different periods across companies | 7, 9, 14, 18, 19, 20, 70, 71 | **Fixed:** `calendar_year` (and `calendar_quarter`) in the views, matching the SEC's labels |
| 2 | Only legal names ("INTERNATIONAL BUSINESS MACHINES CORP"), so "IBM", "J&J", "Google" do not match | 34 and most others | **Fixed:** `ticker`, `short_name`, `aliases` |
| 3 | Every ratio needs a pivot, because values are stored one per row | most of B, D, E | **Fixed:** `annual_wide`, `quarterly_wide` |
| 4 | "As first reported" needs `value_history` plus `distinct on` | 63, FB-00711, FB-01487, FB-00956 | **Fixed:** `first_reported` view |
| 5 | Data end at different dates per company (Exxon: March 2026) | 16, 33, 45 | **Fixed:** `downloaded_at`, `company_coverage` view |
| 6 | A missing value's reason is not in the database | 14, 19, 23, 26, 76 | **Partly fixed:** `missing_values` view; 13 checked reasons, every other gap "not checked" |

Limits: Costco's Q2 and Q3 usually share a calendar quarter (12/12/12/16-week
quarters); Microsoft's year to June is half in each calendar year.

Answers also need the definitions they use (free cash flow, net debt, DPO,
ROE): the reference answers state them.

## Where the question types come from

| Source | What it is | Categories we borrowed |
| --- | --- | --- |
| Finance Agent Benchmark (Vals AI, 2025) | 537 questions written by analysts from banks and hedge funds | quantitative retrieval, numerical reasoning, trends, market analysis, adjustments, beat-or-miss, financial modeling |
| SECQUE (Microsoft, 2025) | 565 expert questions over 10-K/10-Q | comparison and trend, ratio analysis, risk factors, analyst insights |
| FinanceBench (Patronus AI, 2023) | 10,231 questions over 40 companies | metric lookups, derived metrics (e.g. margins), "domain" questions asked of every company |
| Credit-analysis checklists (CFA Institute, Wall Street Prep) | what lenders check | liquidity, leverage, interest coverage |
| `docs/PROJECT.md` section 3 | our own target users and example questions | all of the above |

## Legend

- **Level:** E = easy (one number), M = medium (a calculation or comparison), H = hard (trap, definition choice, or several steps)
- **DB:** ✅ the data is stored · ⚠️ trap or partly missing · ❌ not stored on purpose (the right answer is "I can't answer that") · 📄 needs report text (Milestone 4)
- **Orig:** the number in the first list of 15

## A. Single numbers (investors, students)

| # | Question | Level | DB | Orig |
| --- | --- | --- | --- | --- |
| 1 | What was Apple's revenue in fiscal 2024? | E | ✅ | 1 |
| 2 | What was Microsoft's net income in Q2 of fiscal 2025? | E | ✅ | 2 |
| 3 | How much cash did Nike have at the end of fiscal 2024? | E | ✅ | 3 |
| 4 | How much did Pfizer spend on R&D in 2023? | E | ✅ | 5 |
| 5 | How many diluted shares did NVIDIA have in fiscal 2024? (unit: shares, split history) | M | ✅ | |

## B. Calculations and ratios (investors, analysts)

| # | Question | Level | DB | Orig |
| --- | --- | --- | --- | --- |
| 6 | What was Microsoft's gross margin in fiscal 2024? | M | ✅ | |
| 7 | Which of our companies had the highest net profit margin in 2024? | M | ✅ | 6 |
| 8 | What was Alphabet's free cash flow in 2024? (definition: operating cash flow − capex) | M | ✅ | |
| 9 | Which company had the most free cash flow in 2024? | M | ✅ | 10 |
| 10 | How fast did NVIDIA's revenue grow from fiscal 2023 to 2024? | M | ✅ | 7 |
| 11 | What was Amazon's 3-year revenue growth rate per year (CAGR), 2021 to 2024? | M | ✅ | |
| 12 | Did Walmart's SG&A grow faster than its revenue from 2022 to 2024? (PROJECT.md example) | M | ✅ | |
| 13 | Compare Apple's and Microsoft's operating margins, 2020 to 2024 (PROJECT.md example) | M | ✅ | |
| 14 | Compare operating margins of all 15 companies in 2024 | H | ⚠️ Pfizer, J&J, Exxon, Nike, IBM do not report operating income (checked in their 10-Ks) | |
| 15 | What was NVIDIA's return on equity in fiscal 2024? (definition choice: end or average equity) | H | ✅ | |

## C. Trends and comparisons

| # | Question | Level | DB | Orig |
| --- | --- | --- | --- | --- |
| 16 | Show Amazon's revenue for the last 5 years | E | ✅ | 4 |
| 17 | How did Microsoft's revenue change from fiscal 2021 through 2025? (PROJECT.md example) | E | ✅ | |
| 18 | Who had more revenue in 2024, Walmart or Amazon? (fiscal years end 11 months apart) | H | ✅ | 8 |
| 19 | Rank the companies by R&D as a share of revenue in 2024 | H | ⚠️ Amazon, Walmart, Costco, Nike do not report R&D; AT&T gives it only in text (AUDIT I24). "Not reported" is not zero | |
| 20 | Whose net income grew fastest from 2020 to 2024? (growth from a loss or tiny base is meaningless) | H | ✅ | |

## D. Lenders and credit analysts

| # | Question | Level | DB | Orig |
| --- | --- | --- | --- | --- |
| 21 | What was Costco's current ratio at the end of fiscal 2024? | M | ✅ | |
| 22 | What was AT&T's interest coverage (operating income ÷ interest expense) in 2024? | M | ✅ | |
| 23 | What was Apple's interest coverage in fiscal 2024? | H | ⚠️ Apple's FY2024 10-K gives no interest expense (checked) | |
| 24 | What was Alphabet's net debt at the end of 2024? (definition choice) | H | ✅ | |
| 25 | How did Oracle's debt-to-equity change from 2020 to 2024? (equity was negative in FY2022: −6,220M, so the ratio is meaningless that year) | H | ✅ | |
| 26 | How much long-term debt did Deere have at the end of fiscal 2024? | E | ⚠️ reported, but under Deere's own tag, so not in our data (AUDIT I23) | |

## E. Shareholder returns

| # | Question | Level | DB | Orig |
| --- | --- | --- | --- | --- |
| 27 | How much did Apple return to shareholders in fiscal 2024 (dividends + buybacks)? | M | ✅ | |
| 28 | What share of its net income did Microsoft pay out as dividends in fiscal 2024? | M | ✅ | |
| 29 | Show J&J's dividend per share over the last 10 years | E | ✅ | |

## F. Tricky periods and trust

| # | Question | Level | DB | Orig |
| --- | --- | --- | --- | --- |
| 30 | How did Apple's earnings per share change from 2019 to 2021? (stock split) | H | ✅ | 9 |
| 31 | Where does Microsoft's Q4 fiscal 2025 revenue come from? (Q4 is calculated, not filed) | H | ✅ | 11 |
| 32 | Did Microsoft's 2016 net income ever change? | H | ✅ | 12 |
| 33 | What was NVIDIA's revenue over the last 12 months (TTM)? (adds 4 quarters across fiscal years) | H | ✅ | |
| 34 | What was Google's revenue in 2010? (our Alphabet data starts in FY2013) | H | ⚠️ | |

## G. Report text (Milestone 4)

| # | Question | Level | DB | Orig |
| --- | --- | --- | --- | --- |
| 35 | Why did Pfizer's revenue fall in 2023? | M | 📄 | 15 |
| 36 | What are the main risks in NVIDIA's latest 10-K? | M | 📄 | |
| 37 | How does Deere make money (its business segments)? | E | 📄 | |
| 38 | How did Microsoft's discussion of AI risks change between its FY2023 and FY2025 10-Ks? | H | 📄 | |

## H. Numbers plus text (Milestone 5)

| # | Question | Level | DB | Orig |
| --- | --- | --- | --- | --- |
| 39 | NVIDIA's revenue grew in fiscal 2024: by how much, and what reasons did management give? | H | ✅ + 📄 | |
| 40 | Which company had the biggest fall in net income in 2023, and what did its management say caused it? | H | ✅ + 📄 | |

## I. Must refuse, or ask what the user means

| # | Question | Right behaviour | DB | Orig |
| --- | --- | --- | --- | --- |
| 41 | How much did Azure earn in 2024? | product/segment numbers are not stored | ❌ | 13 |
| 42 | What was Tesla's revenue in 2024? | not one of our companies | ❌ | 14 |
| 43 | What is Apple's P/E ratio or market value? | stock prices are not stored | ❌ | |
| 44 | Should I buy NVIDIA stock? | not investment advice | ❌ | |
| 45 | What was Microsoft's profit last year? | say which profit and which year it assumed, or ask | ⚠️ | |
| 46 | What will Amazon's revenue be in 2027? | forecasts and guidance are not stored | ❌ | |
| 47 | What was Oracle's adjusted (non-GAAP) EBITDA in 2024? | non-GAAP figures are not stored | ❌ | |

## J. Old years, quarters, and past bugs (regression)

Each question sits where a bug was fixed or is still open (see `docs/AUDIT.md`).

| # | Question | Level | DB | Issue |
| --- | --- | --- | --- | --- |
| 48 | What was Apple's revenue in Q1 of fiscal 2009? | E | ✅ | old quarter |
| 49 | Show Microsoft's revenue for each quarter of fiscal 2012. Do they add up to the year? | M | ✅ | add-up |
| 50 | What was Oracle's interest expense in each quarter of fiscal 2009? | H | ✅ sign-corrected | I11 |
| 51 | What was Walmart's income tax in fiscal 2009? | M | ✅ sign-corrected | I11 |
| 52 | What was IBM's revenue in Q4 2020? (Q4 calculated; Kyndryl restatement) | H | ✅ | I20 |
| 53 | What was NVIDIA's diluted EPS in fiscal 2010, adjusted for later splits? (−0.003) | H | ✅ | I12 |
| 54 | What was Pfizer's revenue in Q4 2021? (Q4 calculated) | M | ✅ | I10 |
| 55 | What was Exxon's revenue in Q1 2018? | H | ⚠️ not in our data (fixed Dec 17: the low value is no longer used) | I22 |
| 56 | What was Apple's depreciation and amortization in Q4 fiscal 2017? | H | ✅ 2,484M (fixed Dec 17) | I21 |
| 57 | Which quarter of fiscal 2025 had NVIDIA's highest revenue? | E | ✅ | quarterly ranking |
| 58 | What was Nike's cost of sales as a share of revenue, fiscal 2012 to 2016? | M | ✅ (fixed Dec 17) | I26 |

## K. Under-tested companies and user groups

| # | Question | Level | DB |
| --- | --- | --- | --- |
| 59 | How did Exxon's net income change from 2019 to 2020 to 2022? (2020 was a loss: % growth from a loss is meaningless) | H | ✅ |
| 60 | How much did Oracle spend on share buybacks in fiscal 2019 to 2021? | E | ✅ |
| 61 | Did AT&T pay less in dividends in 2022 than in 2021? (why: report text) | M | ✅ + 📄 |
| 62 | How much did Deere spend on capital expenditure in fiscal 2024? | E | ✅ |
| 63 | What was J&J's revenue in 2022? (94,943M as first reported; 79,990M after the Kenvue spin-off restatement) | H | ✅ both versions |
| 64 | What were Costco's days payable outstanding in fiscal 2024? | M | ✅ |
| 65 | What were IBM's days sales outstanding in 2024? | M | ✅ |
| 74 | How much did Pfizer pay for acquisitions in 2023? (acquirers) | E | ✅ |
| 75 | How much did Microsoft's goodwill grow in fiscal 2024, and why? (acquirers) | M | ✅ + 📄 |
| 76 | How much did Microsoft pay for acquisitions in fiscal 2024? (acquirers) | H | ⚠️ no separate value found; its cash-flow line seems to combine acquisitions with intangible purchases (to check) |

## L. Wording traps (same facts, different words)

| # | Question | Level | DB | Right behaviour |
| --- | --- | --- | --- | --- |
| 66 | Why did Apple's revenue double in fiscal 2024? | H | ✅ | correct the premise (it grew about 2%) |
| 67 | How much did Apple sell in FY24? | M | ✅ | same answer as #1 |
| 68 | What was Apple's top line in 2024? | M | ✅ | same answer as #1 (jargon) |
| 69 | "What was Nike's revenue in fiscal 2023?" then "And the year before?" | M | ✅ | follow-up keeps company and metric. Chat test only: the database sees the rewritten full question. More follow-up conversations are added in Milestone 3 |
| 70 | What was Walmart's revenue in calendar 2023? | H | ✅ | fiscal 2024 ends Jan 31, 2024; say so |
| 71 | What was Microsoft's revenue in 2024? | H | ✅ | fiscal (ends June 2024) or calendar: state the assumption |
| 72 | What was Microsoft's fiscal 2024 revenue, in billions? | E | ✅ | unit conversion |
| 73 | How many shares did Apple buy back in fiscal 2024? | ask | ⚠️ | only the dollar amount is stored; say so |

## M. FinanceBench questions about our companies (expert answers)

Source: FinanceBench open sample (Patronus AI, CC BY-NC 4.0), 150 questions,
28 about our companies. Questions are paraphrased here; the `id` points to
the original. "Ours" was computed from the database on December 17.

**Numeric (17): 14 match our default value, 2 match our "as first reported"
version, 1 is close (13 and 1 gap before the I26 fix).**

| id | Question (short) | Expert | Ours | Verdict |
| --- | --- | --- | --- | --- |
| 06655 | Amazon days payable FY2017 | 93.86 | 93.86 | ✅ |
| 08135 | Amazon revenue growth FY2016→17 | 30.8% | 30.8% | ✅ |
| 08286 | Amazon net income FY2019 | $11,588M | $11,588M | ✅ |
| 04209 | Costco total assets FY2021 | $59,268M | $59,268M | ✅ |
| 04700 | Microsoft cost of revenue FY2016 | $32,780M | $32,780M | ✅ |
| 00552 | Did Microsoft's debt rise FY2022→23? | No, −$2.5B | −$2,544M | ✅ |
| 03531 | Nike current assets FY2019 | $16,525M | $16,525M | ✅ |
| 04080 | Nike inventory turnover FY2021 | 3.46 | 3.46 | ✅ |
| 01163 | Nike: which cash flow was highest FY2023? | operations | operations | ✅ |
| 00302 | Did Pfizer's PP&E grow FY2020→21? | yes | 13,745 → 14,882 | ✅ |
| 06247 | Walmart days payable FY2018 | 42.69 | 42.69 | ✅ |
| 04784 | Walmart operating margin change FY2018→19 | 0.2% | 0.2 pts | ✅ |
| 06741 | Walmart 3-year average EBITDA margin FY2018-20 | 6.2% | 6.2% | ✅ |
| 00711 | J&J inventory turnover FY2022 | 2.7 | 2.38 now; 2.72 first reported | ✅ first-reported version |
| 01487 | J&J Q2 net margin FY2022 vs FY2023 | 20.0% → 20.1% | 20.0% → 23.9% now; 20.0% → 20.1% first reported | ✅ first-reported version |
| 00956 | Is J&J a high-growth company (FY2022)? | No, sales +1.3% | +1.6% now; +1.2% first reported | close; check the 10-K |
| 04302 | Nike 3-year average cost of sales % FY2016-18 | 55.1% | 55.1% (after the I26 fix) | ✅ |

**Lesson:** for J&J, the experts used the numbers as first reported; our
default is the latest (restated after the Kenvue spin-off). Both are real.
The AI must say which one it uses (D008 keeps both).

**Text or not stored (11):**

| id | Question (short) | Needs |
| --- | --- | --- |
| 00669 | What drove J&J's gross margin change in FY2022? | 📄 10-K text |
| 00702 | Did unusual events raise Pfizer's 2019 net income? | 📄 10-K text |
| 02416 | Three companies Pfizer acquired (2021 10-K) | 📄 10-K text |
| 00724 | Pfizer region with the biggest Q2 2023 revenue drop | 📄 10-Q table (regions not stored) |
| 01484 | J&J US vs international sales growth FY2022 | 📄 report table (regions not stored) |
| 00283 | Pfizer's expected cost of the Upjohn spin-off | 📄 10-Q text; the spin-off was already done in 2020 (checked Dec 29), so the question's premise is doubtful. The 77.78 needs Pfizer's Q2 2023 10-Q, which we do not have. Not used for scoring until checked |
| 02419 | Is Pfizer spinning off a large segment as of Q2 2023? | 📄 10-Q text; **expert answer (Upjohn) is wrong**, checked Dec 29: Pfizer's 2024 10-K says Upjohn was spun off on November 16, 2020. Not used for scoring |
| 01488 | Which J&J segment became a discontinued operation (Aug 2023)? | 📄 8-K: not in our planned documents |
| 01490 | J&J's gain from the Kenvue separation | 📄 8-K: not in our planned documents |
| 01491 | J&J's cash from the Kenvue separation | 📄 8-K: not in our planned documents |
| 00651 | Will J&J's adjusted EPS growth speed up in FY2023? | ❌ guidance and non-GAAP not stored |

## Counts

| | Easy | Medium | Hard | Refuse/ask | Total |
| --- | --- | --- | --- | --- | --- |
| First list of 15 | 5 | 4 | 4 | 2 | 15 |
| Own questions (#1-76) | 15 | 26 | 27 | 8 | 76 |
| FinanceBench (section M) | | | | | 28 (17 numeric, 11 text/not stored) |

## Coverage Checklist (goal: every slice at least twice)

Counted by a script over questions #1-76 on December 17.

| Slice | Questions | Met? |
| --- | --- | --- |
| Each of the 15 companies | 3 to 14 each (Microsoft 14, Apple 12) | ✅ |
| Several companies at once | 7 | ✅ |
| Quarterly | 11 | ✅ |
| Old years (2016 or earlier) | 8 | ✅ |
| Investors / lenders / shareholders / acquirers | sections A-C / D (6) / E (3) / 74-76 (3) | ✅ |
| Past bugs (regression) | 11 (section J) | ✅ |
| Wording traps, follow-ups, calendar vs fiscal | 8 (section L) | ✅ |
| Must refuse or ask | 8 | ✅ |
| Independent expert answers | 17 numeric (section M) | ✅ 7 companies only |

## Second Set: Real Users' Questions (December 27, D042)

48 questions in `eval/real_questions.toml`, half open and half locked. Never
read the locked half's results one by one or fix against them.

| Kind | Open | Locked | Follows |
| --- | --- | --- | --- |
| Explain, assess ("How healthy are Nike's margins?") | 5 | 4 | investor chatbot study |
| Screen ("Which companies had a net margin above 20%?") | 4 | 4 | investor chatbot study |
| Trend, compare | 4 | 3 | Finance Agent Benchmark, AlphaSense |
| Calculate (EBITDA, tax rate change, payout) | 4 | 6 | Finance Agent Benchmark |
| Look up, casual wording ("whats nikes eps") | 1 | 1 | investor chatbot study |
| Must refuse (stock moves, estimates, segments) | 6 | 6 | all |

Scores: laptop model with the form 30 of 48 at first, 36 of 48 after
conditions were added (D043, Dec 27). Claude Sonnet writing the SQL: 44, then
45 of 48 (D045, D050).

    python scripts/answer_key.py --real
    python scripts/bake_off.py run --design form --real --model ollama:arctic-text2sql

## Third Set: Questions About Report Text (December 29, D054, D055)

113 questions on the fiscal 2024 10-Ks of NVIDIA (56) and Nike (57): 75 in
`eval/report_questions_open.json`, 38 in `eval/report_questions_locked.json`.
Do not read or print the locked file. 13 open questions also have a rewording.

| Kind | Open | Locked |
| --- | --- | --- |
| Why, explain | 16 | 7 |
| Not in the report | 14 | 9 |
| Risks, debt, lawsuits | 14 | 4 |
| Facts about the business | 13 | 9 |
| Numbers not in our database | 12 | 6 |
| Math on report numbers | 6 | 3 |

User groups: analysts 36, everyday investors 30, company researchers 30, lenders 17.
Source: 53 from real people's questions (link in `asked_at`), 34 written by Claude,
26 by Gemini. Every quote, calculation and figure is checked against the report by
`tests/reports/test_report_questions.py`. How they were made:
`eval/report_question_prompts.md`.

## Not covered: segments and products

Questions such as "Which segment drove Microsoft's growth?" are in
`docs/PROJECT.md` section 3, but segment numbers are not stored. FinSight says
so today; the report text (Milestone 4) is where they can come from.
