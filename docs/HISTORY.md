<!-- HISTORY.md — what was done, day by day, and old working notes -->

# FinSight AI — History

What happened, oldest first. Current state and next step: `PROGRESS.md`. Not
needed at the start of a session: open it to look up how or why something was
done, for example for an interview. New entries go at the end of "Day by day".
Each entry says what was true that day; later entries can replace it.

1. **Finished milestones**: the goal, definition of done and task table of each closed milestone, moved here from `PROGRESS.md`.
2. **Milestone 2 working notes**: rules, surveys and findings from building the data.
3. **Day by day**: the working days since November 2026.

---

## Finished milestones

### Milestone 1 — Project Setup

**Goal:** Get a working development environment, an organized repository, and a
documentation system in place, so that every later milestone starts on a solid
foundation.

**Definition of done:** the environment runs, the project files are organized,
documentation can be updated locally and in Notion, and setup checks have
passed. No financial features are needed to finish this milestone.

#### Tasks

| # | Task | Status | Notes |
| --- | --- | --- | --- |
| 1.1 | Claude Code working in VS Code | Done | Used through the VS Code extension to read and edit project files |
| 1.2 | Local documentation set up | Done | `docs/` holds PROJECT, PROGRESS, ARCHITECTURE, DECISIONS, NOTION; `CLAUDE.md` defines when to read and update each |
| 1.3 | Notion MCP connection | Done | Claude Code read the `finsight-ai` page and created/edited child pages. Launched by `scripts/start-notion-mcp.sh`; the token is loaded from `~/.config/finsight-ai/notion.env`, outside the repo |
| 1.4 | Python virtual environment | Done | `.venv` (Python 3.14.0). Dependencies declared in `pyproject.toml`; project installed with `pip install -e ".[dev]"` |
| 1.5 | Git and `.gitignore` | Done | Repository on branch `main`, remote `origin` = `git@github.com:arvnd-nelri/finsight-ai.git` (SSH). First commit pushed. `.gitignore` excludes `.venv/`, secrets, `.DS_Store`, `.claude/.notion-pending` |
| 1.6 | Basic project structure | Done | src layout: `src/finsight/`, `tests/`, `data/` (raw/processed git-ignored), root `README.md`. Planned growth listed in `docs/ARCHITECTURE.md` |
| 1.7 | Basic test setup | Done | pytest 9.2.0, configured in `pyproject.toml`. `tests/test_setup.py`: 3 setup checks (import, installed, loads from `src/`), all passing |
| 1.8 | Notion knowledge base | Done | Overview on the `finsight-ai` page + "Milestone 1 — Project Setup" page, per `docs/NOTION.md`. Kept current as work continues |
| 1.9 | Automatic Notion sync | Done | Rule in `CLAUDE.md` + hooks in `.claude/settings.json` (`.claude/hooks/notion-sync.sh`). Notion read/write tools pre-approved; delete/move still ask |

**Milestone 1 is complete:** the definition of done is met (environment
runs, files organized, docs updated locally and in Notion, setup checks pass).

### Milestone 2 — Financial Data Collection & Database

**Goal:** Build a trustworthy, reproducible ETL pipeline that turns SEC
EDGAR data into a database of verified financial facts, each linked to its
source filing.

**Definition of done:** a reproducible pipeline and a PostgreSQL database (D015)
with verified, provenance-linked data for the initial companies; basic
analytical SQL works.

#### Tasks (proposed plan; adjust as work shows what fits)

| # | Task | Status | Notes |
| --- | --- | --- | --- |
| 2.1 | Download Microsoft's raw company-facts JSON | Done | `finsight.config`, `finsight.ingestion.sec`, `scripts/download_sec_data.py`; 29 tests pass. Live run Nov 24: HTTP 200, 4,938,072 bytes, checksum re-verified, `data/raw/` git-ignored |
| 2.2 | Explore the raw JSON structure | Done | Findings in `HISTORY.md`. Exploration was ad hoc (not project code); the rules it found become tested code in 2.4 |
| 2.3 | Choose the 3 metrics and their XBRL tags | Done | Revenue = 3 tags (see D008), `NetIncomeLoss`, `OperatingIncomeLoss`. Restatement policy: keep all versions, default latest annual report (D008) |
| 2.3b | Build the metric catalog | Done | 40 metrics in `src/finsight/catalog/metrics.toml` (D010, D011, D012), measured across 2,057 large non-financial companies and spot-checked on 15 companies' own 10-Ks (results in `HISTORY.md`). Re-runnable with `scripts/check_catalog_coverage.py` (`finsight.catalog.coverage`, frames download in `finsight.ingestion.sec`); 70 tests pass |
| 2.4 | Clean annual data | Done | Catalog-driven, all available years (D013), one meaning per metric (D014). `finsight.ingestion.annual` (filter, naming, fiscal year, default) and `annual_checks` (problem report); `scripts/clean_annual_data.py <CIK> [--table N] [--all]`. Microsoft: 694 defaults, FY2008–FY2026, 39 of 40 metrics; 120 tests pass |
| 2.4q | Clean quarterly data | Done | `finsight.ingestion.quarterly`: filter + fiscal-quarter labels, build quarters incl. derived Q4, defaults + add-up check; `scripts/clean_quarterly_data.py <CIK> [--year FY]`. Microsoft: 2,636 quarterly defaults (264 derived), 7 add-up warnings; 150 tests pass. Quarterly rules below |
| 2.5 | Load into PostgreSQL | Done | PostgreSQL 18.7 (D015), database `finsight`. Validation gate (D016): 15 of 15 companies pass. 6 tables + 3 views (D024, `finsight.db`, `scripts/load_database.py`). All 15 companies loaded Dec 16: 75,586 values (44,514 in use), 1,021 filings, 44 MB; 66 of 66 hand-checked values match in the database |
| 2.6 | Validate values against the real 10-K | Done | All 15 companies compared with a filed 10-K and their latest Q1 10-Q: 2,146 golden values (4 Deere old-year restatements accepted). Bugs I21, I22, I28, I30, I31 fixed; I29 decided (wrong-tag list, D029). Not compared: derived Q4 and Q2-Q3 cash flow (not printed as quarters) |
| 2.7 | Basic SQL queries | Done | Answer key (D027): `eval/questions.toml` (104 questions, 83 reference SQL queries, plain-English answers) and `eval/answer_key.json` (frozen results); `scripts/answer_key.py` checks them after data changes. 6 design drawbacks found (`docs/QUESTIONS.md`) |
| 2.8 | Add Apple | Done | Covered by task 2.5: Apple (fiscal year ends in late September) loaded with the other 14 and passes the gate and its golden values, so the pipeline is not Microsoft-specific |
| 2.9 | Decide the final company list | Done | The 15 loaded companies are the final list (D030), chosen Dec 19 over trimming to about 10 or adding more. All 15 pass with 2,146 golden values |

**Milestone 2 is complete:** the definition of done is met (reproducible
pipeline, PostgreSQL database with provenance-linked values for the 15
companies, 15 of 15 pass the validation gate, 2,146 golden values from
filed reports, 83 reference SQL queries with frozen answers).

Rules, surveys and findings behind these tasks: `HISTORY.md`, "Milestone 2 working notes".

### Milestone 3 — Text-to-SQL

**Goal:** let a user ask numerical financial questions in plain English and
get answers from the database, with figures, periods, units and sources.

**Definition of done:** a user can ask a small set of real financial
questions in plain English and get verified answers from the database.

#### Tasks (approved Dec 20; adjust as work shows what fits)

| # | Task | Status | Notes |
| --- | --- | --- | --- |
| 3.1 | Read-only database user and safe query runner | Done | D032. User `finsight_reader` (`db/reader.sql`, `scripts/create_reader.py`); `finsight.text_to_sql.runner.run_query()`: one SELECT/WITH, read-only transaction, 5 s, 1,000 rows, exact decimals. All 83 reference queries run as the reader, results identical to the key. 365 tests pass (30 new) |
| 3.2 | Check the 4 hand-entered tickers (Microsoft, Alphabet, NVIDIA, Oracle) against their 10-Ks | Done | All 4 match the cover's `dei:TradingSymbol`: GOOGL (GOOG = Class C, alias), NVDA, ORCL from FY2024 10-Ks; MSFT from its Sep 30, 2026 10-Q (no Microsoft 10-K downloaded). No ticker changed; new test: every ticker comes from a filing cover |
| 3.3 | Choose the LLM provider and model | Done | D033: Claude via the Anthropic API; build on Sonnet 5.5; the 3.6 bake-off picks the lightest accurate model. OpenAI and Google moved to Milestone 7 (`PROJECT.md`) |
| 3.4 | Schema guide for the AI plus 15–20 new, checked example questions | Done | `text_to_sql/guide.md` (rules) + `guide.py` (company and metric tables filled in from the database and catalog, ~3,100 tokens); 20 examples in `examples.toml` (19 queries + 1 'cannot answer'), each run as the reader with frozen checks. A near-copy check against the 104 test questions flagged 4 drafts, reworded. 392 tests pass (26 new); answer key unchanged |
| 3.5 | First working version: question → SQL → safe runner → result | Done | **Demo mode with 11 saved questions (D051, Dec 28).** Model layer with 3 modes: Claude API, local (Ollama), replay of saved answers (D034). Local model set up (D035). Model layer written: `prompt.py`, `models.py` (local, Gemini, Claude and replay modes; Claude not called for real yet, D044), `ask.py`, `scripts/ask.py`. Local model live: 4 of 4 new questions right; 55–60 s each (121 s on the first call). Gemini mode live (free key set up by the user): Gemini 3.8 Flash 4 of 4 right, SQL only as asked, 28–61 s (busy free-tier servers, retries) |
| 3.6 | Grader: compare results with `eval/answer_key.json`; first score | Done | **Default: Claude Sonnet (D050, Dec 28), 72 of 83.** Graded by results, not SQL text; all 83 reference queries are the test. Bake-off (D036): Arctic-Text2SQL-R1-7B (local) vs the Gemini free tier; set the accuracy bar; Claude (D033) only if neither clears it |
| 3.7 | Answer format: figure, period, units, "as of" date, source filing | Done | D037: built by code from a template (`text_to_sql/answer.py`); sources found by looking each number up among the stored values; a gap is "not available" with its reason, never zero. 63 of 83 reference answers get sources (the rest return only calculated numbers); 453 tests pass (17 new) |
| 3.8 | Error handling: retry on SQL errors, refuse unsupported questions, rewrite follow-ups | Done | One automatic retry with the failed query and the database's message (D038); off in the bake-off. Live: the laptop model's 5 crashed bake-off questions all ran on the retry (1 right, 3 partial, 1 no rows). Follow-ups rewritten by one model call when code sees one (D039): live 8 of 8, 2–8 s. Gaps explained by code: reason, what the filing shows, latest year we have. Clear refusals stay with the model (6 of 6 in the bake-off) |
| 3.9 | Simple Streamlit interface and final known-answer test run | Done | Chat page built: `scripts/start.sh` checks the setup and starts it (`--rebuild` rebuilds the database first); model picker, follow-ups, sources as links, "How this was answered" panel. Tested in the browser with the laptop model. Final known-answer test with Claude Sonnet (Dec 28): 72 of 83, 7 of 7 refusals, 45 of 48 real-user questions: passed |
| 3.10 | The model fills in a form, code checks it and writes the SQL | Done | D041. `form.py`, `form_sql.py`; free SQL stays for questions that do not fit. Laptop model on the 83: 35 -> 58 right by the automatic grader (70%), 62 (75%) with missing-value answers checked by hand; must-refuse 7 of 7; median 10 s. Still under the 80% bar |
| 3.11 | Second test set shaped like real users' questions | Done | D042. 48 questions in `eval/real_questions.toml` (24 open, 24 locked), after comparing ours with a study of 29,242 investor questions, the Finance Agent Benchmark and AlphaSense's examples. Laptop model with the form: open half 16 of 24, locked half 14 of 24 (30 of 48, 62%). All 12 must-refuse questions refused; of the 36 answerable ones, 18 right (50%) |
| 3.12 | Fix the mistakes found by the open half and the 83's misreads | Done in part | Fixed: conditions (D043), each company's newest year, chat corrections (D046), short answer (D047), pretend users' first round (D048). Not done, moved to `GAPS.md`: EBITDA (G24), company overview (G25), rankings and vague words (G26, G9), first reported vs now (G6), days definition (G10) |

**Milestone 3 is complete** (Dec 28, D052): plain-English questions get
checked answers from the database. Claude Sonnet: 72 of 83, 7 of 7 refusals,
45 of 48 real-user questions; 719 tests pass.

---

## Milestone 2 working notes

### Agreed So Far

- **Fetch approach:** call the SEC API directly with httpx (D007).
- **Restatements:** keep every version, default to the latest annual report (D008).
- **Building blocks, not just a few metrics:** store a complete set of basic
  metrics for every company so any ratio or comparison a user asks for can be
  computed from them. Use our own metric names, never raw tags, in the
  database and in tests. Derived values are labelled and keep their inputs'
  sources. (Agreed Nov 25; recorded as D012.)
- **Annual and quarterly:** the same building blocks serve both; only the
  period differs. Each catalog metric records whether it is a period total
  (duration) or a snapshot (instant) and whether it can be subtracted
  (EPS and share counts cannot). (Agreed Nov 25.)
- **SEC access rules:** a User-Agent with name and email on every request
  (stored outside the repo, never committed), at most 10 requests per
  second, download once and reuse the raw copy.
- **Company scope:** decided Dec 19 (D030): the 15 spot-checked companies are final. Earlier plan: decide at the end of Milestone 2 (task 2.9), once
  Microsoft and Apple show the real cost per company. The user and Claude
  decide the list together then; the user may bring their own picks.
  Starting shortlist: the 15 spot-checked companies (Nov 25). Two groups: the
  coverage check looks at all SEC filers (counts only, nothing stored);
  our database holds about 10 chosen companies.
- **Non-financial companies first** (D009). Banks and insurers are a later
  extension that needs about 8 bank-specific metrics. (Agreed Nov 25.)
- **Draft catalog: 40 metrics** (agreed Nov 25; final list after the
  coverage check). Chosen from what 10-K/10-Q readers ask (PROJECT.md,
  section 3). The 15 → 40 expansion adds the items marked + (25 new).

### Draft Metric Catalog (40, proposed)

| Statement | Metrics |
| --- | --- |
| Income (14) | revenue, cost of revenue, gross profit, R&D, +SG&A, operating income, +interest expense, +pretax income, +income tax, net income, +basic EPS, diluted EPS, +basic shares, diluted shares |
| Balance sheet (16) | cash, +short-term investments, +accounts receivable, +inventory, +current assets, +PP&E (net), +goodwill, +intangible assets, total assets, +accounts payable, +current liabilities, +short-term debt, long-term debt, +lease liabilities, total liabilities, total equity |
| Cash flow (10) | operating cash flow, +investing cash flow, +financing cash flow, capex, +depreciation & amortization, +stock-based compensation, +dividends paid, +dividends per share, +share buybacks, +acquisitions paid |

Why, by reader: investors (growth, margins, EPS, free cash flow, ROE,
shareholder returns); lenders (current/quick ratio, net debt, interest
coverage, lease liabilities); acquirers and competitors (R&D intensity,
goodwill, intangibles, acquisitions paid).

Not covered by the catalog: segment figures (e.g. Azure) and "why"
questions come from the filing text (Milestone 4, RAG); stock price and
valuation (P/E) are not in SEC filings (out of scope). FinSight AI is a
research assistant with cited sources, not a replacement for reading the
filing. FinanceBench (a public 10-K question set) is a candidate for
Milestone 6 evaluation.

### Coverage Survey, First Pass (Nov 25, 2026)

SEC frames API, 81 requests (77 candidate tags + 4 financial flags); raw
frames saved unchanged in `data/raw/sec/frames/`. Annual items: `CY2025`;
balance-sheet items: `CY2025Q4I`. Coverage = share of companies reporting
at least one candidate tag. Universe: 6,241 companies reporting `Assets`;
713 flagged as banks/insurers by a tag heuristic (approximation); measured
on the 2,193 non-financial companies with assets ≥ $1B. Survey script is
exploration code in the session scratchpad; it becomes a project script
when the catalog file is built.

- **Good (≥ 80%), 21 metrics:** revenue 86.1, pretax income 82.0, income
  tax 87.0, net income 89.4, EPS and share counts 83.9–85.5, cash 93.2,
  current assets 80.3, PP&E 82.1, total assets 100, current liabilities
  80.3, lease liabilities 83.5, total liabilities 80.7 (99.3 with the
  formula liabilities-and-equity − equity), total equity 96.5, operating /
  investing / financing cash flow 93.9 / 89.0 / 93.8, D&A 86.3,
  stock-based compensation 82.1.
- **Low because many companies don't have the item (expected), 9:** R&D
  36.3, inventory 53.6, short-term investments 23.8, goodwill 72.4,
  intangibles 71.4, dividends paid 51.4, dividends per share 41.8,
  buybacks 58.7, acquisitions 43.9.
- **Low because of other tag names (needs work), 10:** cost of revenue
  53.1, gross profit 38.5, SG&A 44.2, interest expense 36.8, operating
  income 75.7, receivables 69.9, payables 66.1, short-term debt 59.8,
  long-term debt 61.3, capex 73.0.
- **Our first two companies:** Microsoft has no single SG&A tag (reports
  sales & marketing and G&A separately) and no acquisitions tag in
  CY2025; Apple has no interest-expense, goodwill, intangibles, lease, or
  acquisitions tag in these frames.
- **Limits:** about 4–7% of companies fall outside a single calendar frame
  (fiscal-year timing), so no metric reaches 100% this way; frames cannot
  tell "doesn't have it" from "uses another name"; custom tags are invisible.

### Coverage Survey, Second Pass (Nov 25, 2026)

- **Filter tightened:** funds, lenders, and brokers (BlackRock, Interactive
  Brokers, Annaly, a gold trust, captive-finance arms) leaked through the
  first filter. Added 3 flag tags (one, `PayablesToCustomers`, later
  turned out to have no 2025 data and was dropped); universe 2,193 → 2,057.
- **Alternatives measured** with frames (34 extra tags), then the own files
  of 12 large companies checked (Amazon, Alphabet, Apple, NVIDIA, J&J,
  Exxon, Oracle, Pfizer, IBM, AT&T, Deere, Microsoft).
- **Frames API gap found:** across those 12, 461 of 466 expected frame
  entries matched; all 5 misses were `InterestExpenseNonoperating` CY2025
  (Amazon, Alphabet, NVIDIA, J&J, AT&T). Interest-expense coverage is
  therefore understated. The pipeline reads company files, so it is not
  affected.
- **Added (same meaning only, D011):** cost-of-revenue excl. D&A, interest
  and debt expense, operating interest expense, trade payables, capital
  improvements; formulas gross profit = revenue − cost of revenue, SG&A =
  S&M + G&A, long-term debt = total − current. Rejected broader tags
  (payables incl. accrued liabilities, net interest, receivables incl.
  notes) and costs-and-expenses as an operating-income substitute.
- **Marked may be absent:** cost of revenue and gross profit (single-step
  income statements: Exxon, AT&T, Oracle, Deere), operating income (not
  presented by J&J, Pfizer, IBM, Exxon), SG&A, interest expense (Apple
  does not disclose it separately), short- and long-term debt.
- **Result (2,057 companies, tag or formula):** every metric that should
  always exist is now ≥ 74% (receivables 74.0, payables 79.2, all others
  ≥ 80; total liabilities 97.9 with its formula). Gross profit 40.8 → 64.0
  and SG&A 47.0 → 60.7 thanks to formulas. Numbers per metric are in
  `metrics.toml`.

### Company Spot-Check (Nov 25, 2026)

Checked all 40 metrics in the latest 10-K of 15 companies' own files
(Walmart, Costco, Nike, Microsoft, Apple, Amazon, Alphabet, NVIDIA, Oracle,
IBM, J&J, Pfizer, Exxon, AT&T, Deere). Found per company: 30–39 of 40;
most gaps are genuine (no R&D at retailers, no dividends at Amazon, no
goodwill at Apple, no operating-income line at J&J/Pfizer/IBM).

- **Formula bug fixed:** total liabilities = (liabilities + equity) −
  parent-only equity overstated companies with minority owners (Walmart:
  by $6.3B). `formula` became an ordered `formulas` list; equity including
  minority owners is subtracted first. Temporary equity (Walmart: $0.3B)
  stays inside the result; documented in the catalog.
- **Added:** pretax = domestic + foreign (Oracle), long-term debt = total
  debt − current debt (Oracle), `InventoryFinishedGoodsNetOfReserves`
  (Nike's whole inventory), `AccountsReceivableNet` (Deere's unclassified
  balance sheet).
- **Known limits:** company facts contain only standard taxonomies (`dei`,
  `ecd`, `ffd`, `invest`, `srt`, `us-gaap`), so company-made custom tags are
  invisible (Deere's PP&E). Deere's balance sheet is unclassified (no
  current assets/liabilities). Exxon reports basic shares only and no
  stock-based-compensation line in its cash flow.
- **To check in 2.4:** warn when `InventoryFinishedGoodsNetOfReserves` is
  used while other inventory parts (raw materials, work in process) exist.

### Cleaning Rules for Task 2.4

From task 2.2 findings plus extra checks on Nov 25:

1. Derive each period from `start`/`end`; never from `fy`/`fp`.
2. Annual = duration of 350–380 days (Microsoft has 365 and 366; 52/53-week
   years such as Apple's give 364 or 371).
3. Keep only annual-report forms: `10-K` and `10-K/A`.
4. Keep only the metric's own unit (`USD`, `USD/shares`, or `shares`); report anything else.
5. Map tags to metrics (revenue = 3 tags, D008).
6. One row per company, metric, period, and filing; default = latest filed (D008).
7. Keep negative values (losses are real data).
8. Report, don't silently fix: same-filing conflicts, missing years,
   periods with several start dates.
9. Drop values dated after their filing (10-Ks contain forecasts, e.g. AT&T's
   10-K filed March 2011 has a "full year" ending December 2012).
10. Fiscal year-ends come from each 10-K's own latest completed year, then
   step back year by year; side periods that are not the company's fiscal
   year (calendar-year figures in Walmart's 10-K) are dropped.
11. Fiscal-year label = the calendar year the period ends in, except periods
   ending in the first week of January belong to the year before (J&J's
   fiscal 2009 ended 2010-01-03). The SEC `fy` field is not used (wrong in
   some filings, e.g. Walmart's year ending 2010-01-31 is `fy 2009`, but
   Walmart calls it fiscal 2010).

**Quarterly rules (task 2.4q):**

- Q1–Q3: use the 3-month value; if only year-to-date is reported, subtract
  (Q2 = 6-month − Q1, Q3 = 9-month − 6-month).
- Q4 = annual (10-K) − 9-month year-to-date (10-Q), labelled derived, both
  sources kept.
- Snapshot (balance-sheet) items: use the quarter-end value directly.
- Never subtract per-share values or share counts; Q4 EPS only where
  reported, otherwise "not available".
- Store fiscal quarter and real dates (Microsoft fiscal Q1 = Jul–Sep).
- Check Q1 + Q2 + Q3 + Q4 = annual wherever Q4 was reported.

Evidence (Microsoft, Nov 25): 10-Qs carry 3-, 6-, and 9-month values;
stand-alone Q4 appears in 10-Ks only through FY2020 (likely the 2021 SEC
rule change); Q4 operating cash flow is never reported stand-alone.

Extra checks on Microsoft's 967 relevant entries (of 33,058) found no unit,
conflict, start-date, gap, sign, or scale problems; the only catch was 366-day
leap years, which an exact-365 rule would have dropped.

### Task 2.2 Findings (Microsoft, file retrieved Nov 24, 2026)

Raw SEC values below are not yet validated against the filings (task 2.6).

- **Size:** 4 taxonomies (`us-gaap` 562 concepts, `dei`, `ecd`, `ffd`),
  33,058 fact entries. Entry fields: `start`, `end`, `val`, `accn`, `fy`,
  `fp`, `form`, `filed`, `frame` (`start` absent for point-in-time facts).
- **`fy`/`fp` describe the filing, confirmed.** Of 65 annual
  `NetIncomeLoss` entries, 47 have `fy` different from the period's year.
  The first entry is a 3-month figure (Jul–Sep 2007) labelled `fy 2010, fp FY`.
- **Annual reports contain quarterly data.** 10-K entries include quarters
  and 6/9-month spans, so duration must be computed from `start`/`end`.
- **Duplicates:** up to 5 copies of the same annual period across filings.
- **Non-financial-statement forms:** values also come from `8-K`,
  `DEF 14A` (proxy) and `10-Q/A`; the latest annual `NetIncomeLoss` entry
  is from a `DEF 14A`. Filter by form.
- **Revenue tag changed twice:** `Revenues` (FY2008–FY2010),
  `SalesRevenueNet` (FY2009–FY2017),
  `RevenueFromContractWithCustomerExcludingAssessedTax` (FY2016–FY2026).
  Overlap years agree for FY2009–2010 but not FY2016–2017.
- **Restatements:** FY2016 and FY2017 net income and operating income
  differ between filings (e.g. FY2016 net income 16,798,000,000 in the FY2016
  and FY2017 10-Ks, 20,539,000,000 in the FY2018 10-K). Likely cause: the new
  revenue accounting standard (ASC 606) adopted in FY2018; confirm in 2.6.
- **`frame`:** one entry per period carries a `frame` tag (the SEC's own
  de-duplication); for restated years it marks the latest value. Its label
  is calendar-based (`CY2016`), not the fiscal year.
- **Coverage:** annual net and operating income FY2008–FY2026; latest 10-K
  filed 2026-07-29.

---

## Day by day

### Before November 21, 2026
- Created the `finsight-ai` project folder and the first `CLAUDE.md`.
- Created `.venv` and `scripts/start-notion-mcp.sh` (November 20).

### November 21, 2026
- Created the four documentation files and moved them into `docs/`.
- Verified the Notion MCP connection by creating four child pages under
  `finsight-ai`. These pages are copies of local files and will be replaced.

### November 22, 2026
- Expanded `docs/PROJECT.md` into the full project vision (15 sections).
- Added `docs/NOTION.md`: how Notion is structured (by milestone),
  what "synchronized" means, and design and formatting rules.
- Rewrote `CLAUDE.md` to be short: a project summary, what to read when,
  and when to update each doc. Detailed content now lives only in `docs/`.
- Reviewed actual setup state: found an existing `.venv` and
  `scripts/start-notion-mcp.sh`; confirmed Git is not initialized.
- Cleared the `finsight-ai` Notion page: moved all five child pages
  (Documentation Setup Test, Project Plan, Progress, Architecture,
  Decisions) to Notion trash, to start fresh with the milestone layout.
- Set up automatic Notion sync: `CLAUDE.md` rule, PostToolUse + Stop hooks,
  Notion tool permissions. Hook script pipe-tested (6 cases) and confirmed
  firing live on a real edit.
- Built the Notion knowledge base: project overview on the main page and
  the "Milestone 1 — Project Setup" page.
- Set up Git: wrote `.gitignore`, ran `git init -b main`, scanned the staged
  files for secrets (none), made the first commit (10 files), linked the
  GitHub remote over SSH, and pushed `main`.
- Created the base project structure (src layout): `src/finsight/`,
  `tests/`, `data/` with a README, and a root `README.md`. Documented the
  current layout, planned growth, and placement rules in `ARCHITECTURE.md`.

### November 23, 2026
- Added `pyproject.toml` (setuptools build, Python >= 3.12, pytest as a
  `dev` extra, pytest settings). No runtime dependencies yet.
- Installed the project into `.venv` in editable mode (`pip install -e ".[dev]"`).
- Added `tests/test_setup.py` with 3 setup checks; `pytest` result: 3 passed.
- Added setup instructions to `README.md`.
- Milestone 1 complete. Committed and pushed as `3f0980a`.
- Started planning Milestone 2: walked through ETL, EDGAR, XBRL, CIK, fiscal
  years, and provenance; drafted tasks 2.1–2.9; agreed to decide the
  company list after Microsoft and Apple are working.
- Chose option A with httpx (D007). Created `~/.config/finsight-ai/sec.env`
  (placeholder, outside the repo). Added `httpx` dependency, `finsight.config`,
  `finsight.ingestion.sec`, `scripts/download_sec_data.py`, and 26 tests
  (29 total, all passing, no network). Confirmed the script stops with a
  clear error while the placeholder is still in place.

### November 24, 2026
- First live SEC download (Microsoft): HTTP 200, 4.9 MB, checksum verified.
  Task 2.1 done.
- Explored the raw JSON (task 2.2): confirmed the `fy` trap, found three
  revenue tags over time, duplicate copies, non-10-K forms, and restated
  FY2016–2017 values. Findings recorded above.

### November 25, 2026
- Committed and pushed task 2.1 as `fa18a85`.
- Chose option C for restatements (D008). Task 2.3 done.
- Checked Microsoft's 967 relevant entries for hidden issues (units,
  conflicts, gaps, signs, scale): none, except 366-day leap years.
  Wrote 8 cleaning rules for task 2.4.
- Scope discussion: 3 metrics are too narrow for a graduate-level project.
  Agreed to build a metric catalog of company-neutral building blocks first
  (task 2.3b), chosen by measured coverage across all SEC filers.
- Agreed to support quarterly questions too. Checked Microsoft: no
  stand-alone Q4 after FY2020 and never for operating cash flow, so Q4 will
  be derived (annual − 9 months). Added quarterly rules and task 2.4q.
- Reviewed who reads 10-K/10-Q reports and what they ask (investors,
  lenders, acquirers/competitors; FinanceBench question types). Grew the
  draft catalog from 15 to 40 metrics to cover their common questions.
- Chose non-financial companies first; banks and insurers later (D009).
- Ran the coverage survey (81 frames requests): 21 metrics ≥ 80%, 9 low
  because the item is often absent, 10 need more tags or formulas.
- Saved the catalog in the project: `src/finsight/catalog/metrics.toml`
  + `finsight.catalog.load_catalog()` (D010), 15 new tests (44 total,
  all passing). Confirmed the file matches the surveyed draft exactly.
- Second coverage pass: tighter financial filter, 12 companies' own files
  checked, same-meaning tags and 3 formulas added (D011), formula
  validation in the loader; 54 tests pass. Found an incomplete SEC frames
  file for `InterestExpenseNonoperating`.
- Company spot-check on 15 companies (added Walmart, Costco, Nike): fixed a
  total-liabilities formula bug (minority owners), added ordered formula
  lists and 4 same-meaning fixes; 56 tests pass. Custom tags confirmed
  invisible in company facts.
- Turned the survey into project code: `download_frame()` / `load_frame()`
  in `finsight.ingestion.sec` (404s recorded in metadata only),
  `finsight.catalog.coverage`, and `scripts/check_catalog_coverage.py`
  (`--companies`, `--year`, `--refresh`). Re-downloaded all 94 frames with
  metadata (38 s); results identical to the exploration. Removed 38
  exploration files without provenance. 70 tests pass. Task 2.3b done.
- Committed and pushed task 2.3b as `fa83f40`.

### November 26, 2026
- Agreed: keep every year the SEC has (D013); quarterly follows in 2.4q.
- Task 2.4 step 1 (filter): `finsight.ingestion.annual.annual_facts` keeps
  annual-report entries for catalog tags that are full-year totals or
  year-end balances. Found and handled: Microsoft's 2016-07-01 opening
  balance after a rule change (not a year-end, dropped) and its 2007-06-30
  balance (the day before FY2008 starts, kept). Real files: Microsoft
  32,880 → 2,041 entries from 17 10-Ks (year-ends 2007–2026); Apple
  25,507 → 2,090 from 19 filings incl. 10-K/A (2006–2026). 79 tests pass.
- Task 2.4 step 2 (map): `map_to_metrics` gives one value per metric,
  period, and filing: first catalog tag found = reported; else first formula
  whose parts are all in the same filing = derived (never mixes filings).
  Microsoft: 1,743 values (1,688 reported, 55 derived), all 40 metrics found.
- Checked every formula against the reported value wherever a filing has
  both (15 companies). Two catalog fixes (D011): removed `CostOfServices`
  from cost of revenue (only one cost line at Oracle FY2010–18 and Deere
  FY2011–17, so gross profit was overstated, e.g. Oracle FY2016 34.3B vs
  reported 22.4B) and the formula `LongTermDebt - LongTermDebtCurrent`
  (`LongTermDebt` means different things per company; disagreed at Amazon,
  Alphabet, Costco, Pfizer). Long-term debt coverage 66.4% → 65.0%.
  Remaining differences explained: Deere's domestic/foreign pretax split is
  rounded to $0.1B (0.7% off); the last-resort liabilities formula is off
  only for companies with minority owners, which earlier formulas cover;
  Costco's FY2019 10-K excluded membership fees from its own gross profit.
  88 tests pass. After these fixes the catalog has 88 tags and the filter
  keeps 2,008 Microsoft entries (was 2,041) and 2,078 Apple entries (was 2,090).
- Explained the whole data path from the SEC API to the database (added to
  Notion as "The Big Picture"), with a worked filter example on six real
  Microsoft receipts and how 40 metrics become 717 metric-years for Microsoft
  (1,743 rows including every report's copy; revenue: 19 years, 51 rows).
- Task 2.4 step 3 (fiscal year + default): `fiscal_year()` labels each
  value; `mark_defaults()` marks the most recently filed version per metric
  and fiscal year (ties: accession number, then end date). Found and fixed
  first: 10-Ks contain forecasts of future years (AT&T) and side periods
  (Walmart calendar-year figures); `year_ends()` now starts from each 10-K's
  own completed year and steps back, and values dated after their filing are
  dropped. SEC `fy` field found unreliable (Walmart, NVIDIA), so labels use a
  date rule, matching each company's latest 10-K on all 15 companies.
  Harmless quirks documented: Deere dated FY2014–16 as Oct 31 in older
  reports and the exact 52/53-week date later (same label, one default);
  IBM/Oracle start-date typos add a stray date with no values.
  Microsoft: 1,743 rows, 717 defaults, FY2007–FY2026; FY2016 net income
  default = 20,539,000,000 from the FY2018 10-K (originals 16,798,000,000
  kept), as D008 expects. 102 tests pass.
- Task 2.4 step 4 (problem report): `finsight.ingestion.annual_checks`
  with 8 checks (conflict, several start dates, tags disagree, never found,
  missing years, restated, source changed, partial tag, other unit) and
  `scripts/clean_annual_data.py`. Nothing is changed, only reported.
  15 companies: no same-filing conflicts; Nike's finished-goods inventory
  warning does not fire (no other inventory parts reported); Costco has 4
  other-unit cases. Microsoft: 45 restatements, 52 tag disagreements.
- Main finding: some catalog tags are narrower items, not synonyms, so a
  metric can change meaning between years when the main tag is missing.
  Examples: Walmart total equity includes minority owners FY2017–24 but not
  FY2025–26; Walmart lease liabilities are the non-current part only
  FY2020–25; Microsoft D&A comes from `Depreciation` (no amortization);
  short-term debt often comes from the current part of long-term debt only.
  Fix plan proposed (step 4b), not applied yet. 112 tests pass.
- Task 2.4 step 4b (D014): balances now come only from each report's own
  balance sheet (its own and previous year-end); narrower tags removed as
  stand-alone fallbacks and used only inside formulas (equity, leases,
  short-term debt, intangibles); `Depreciation` removed from D&A (no safe
  formula: depreciation + amortization differs from the reported total in 64
  of 102 checks). Formula checks: equity 229/229 agree, intangibles 63/63,
  leases 94/98 (Oracle rounds its parts). Result: equity has 18 years at all
  15 companies (J&J included) and Walmart's equity switch is gone. Coverage
  re-measured: short-term debt 56.6%, lease liabilities 86.6%, D&A 79.9%.
  Microsoft now: 1,919 values, 1,638 rows, 694 defaults, FY2008–FY2026,
  39 of 40 metrics (no D&A: its cash-flow line is a custom tag). To check
  in 2.6: Microsoft's intangibles and short-term debt rely on "a missing
  balance-sheet line is zero". Regression tests added; 119 tests pass.
- Task 2.4 step 5 (run on Microsoft): `--table N` prints the default values.
  Accounting checks pass in all 19 years (assets = liabilities + equity,
  gross profit = revenue − cost of revenue, diluted EPS ≈ net income /
  diluted shares, all within 2%). Found by eye: acquisitions paid exists only
  for FY2008–FY2011 (later 10-Ks use a custom combined line), so an empty
  FY2024 must not read as "no acquisitions" (Activision). Added a "stopped"
  warning (metric not found in recent years; not the same as zero). On 15
  companies it lists e.g. Exxon diluted shares after FY2013, Deere operating
  income after FY2024, Apple interest expense after FY2023; some are real
  changes (Pfizer buybacks), others tag changes. 120 tests pass. Task 2.4 done.

### November 28, 2026
- Committed and pushed task 2.4 as `2a600f6`.
- Task 2.4q step 1 (filter): `finsight.ingestion.quarterly.quarterly_facts`
  keeps 3-month periods (10-Qs, and 10-Ks, which report each quarter until
  about FY2020), 6- and 9-month year-to-date periods from 10-Qs starting on a
  fiscal-year start, and balances on a 10-Q's own quarter-end;
  `fiscal_quarter()` labels fiscal year and quarter (the year in progress is
  counted on from the last year-end). Found: 10-Q cash-flow statements are
  year-to-date only (Exxon: Q1 3-month values for cash-flow items, none for
  Q2/Q3), so those quarters must be derived; Costco's year is 12-12-12-16
  weeks, so period ranges were widened (quarter 80–115 days, 6 months
  160–199, 9 months 245–289). Microsoft: 5,626 values kept; FY2025 revenue
  Q1 65.6B + Q2 69.6B = 6-month 135.2B, + Q3 70.1B = 9-month 205.3B.
  Labels checked on 15 companies (6-month always Q2, 9-month always Q3).
  134 tests pass.
- Found: since FY2021 10-Ks carry no stand-alone Q4 except dividends per
  share (Microsoft: revenue, net income, EPS for Q4 through FY2020 only), so
  Q4 must be derived and Q4 EPS after FY2020 is "not available".
- Task 2.4q step 2 (build quarters): `name_quarterly` uses the annual naming
  rules; `build_quarters` keeps reported 3-month values (all versions),
  else derives from year-to-date totals (Q2 = 6 months − Q1, Q3 = 9 months
  − 6 months or − (Q1 + Q2), Q4 = annual default − 9 months) using the latest
  version of each input and recording every source filing; never for
  per-share values or share counts; balances Q1–Q3 from 10-Qs, Q4 = the
  year-end balance. Microsoft FY2025: revenue Q4 76.4B derived (281.7 −
  205.3), operating cash flow Q4 42.6B derived, Q4 diluted EPS not available.
  Check on 15 companies, deriving quarters that were also reported: Q2 2,554
  of 2,623 agree (within 1%), Q3 2,609 of 2,659, Q4 392 of 421; about 109 of
  the 148 differences involve restated values (inputs from different
  reports), the rest mostly different tags. Step 3 will report them via
  Q1+Q2+Q3+Q4 = year. 143 tests pass.

### December 9, 2026
- Task 2.4q step 3 (defaults + check): `mark_quarter_defaults` marks the
  latest filed version of each quarter (D008); `quarters_add_up` warns where
  default Q1+Q2+Q3+Q4 differs from the default year by more than 1% (and more
  than $2.5 million, the most rounding to $1 million can explain);
  `scripts/clean_quarterly_data.py`. 15 companies: 59 warnings out of 3,972
  checked metric-years (1.5%): 50 involve restated values, 9 different tags.
  Examples: Microsoft FY2016 quarters as first reported add to revenue 85.3B,
  but the year was restated to 91.2B in the FY2018 10-K (new revenue rule);
  Microsoft FY2009 dividends in the 10-K note are dividends declared (1.157B a
  quarter), not cash paid (10-Q: 0.998B in Q1); Oracle's 10-Ks for FY2018–22
  tag full-year revenue (e.g. 39.5B for FY2019) with 3-month dates, so it becomes Q4. Nothing
  fixed, only reported; to look at in 2.6. 150 tests pass. Task 2.4q done.
- Committed and pushed task 2.4q as `0b97ba1`.
- Task 2.5: compared DuckDB, SQLite, and PostgreSQL. Chose PostgreSQL (D015):
  industry standard, managed on every major cloud, read-only users for
  AI-written SQL. Found no Homebrew or PostgreSQL on the Mac yet; installing
  needs the user's password, so it is a user step.

### December 10, 2026
- Installed Homebrew (user step: needs the Mac password for `sudo`) and
  PostgreSQL 18.7 (`brew install postgresql@18`; 18 rather than the brand-new
  19.0, so local matches what cloud services offer). Runs as a background
  service on `localhost:5432` only; local connections need no password
  (Homebrew default). Created database `finsight`.
- `finsight.config.get_database_url()` reads `DATABASE_URL` from the
  environment or `~/.config/finsight-ai/db.env` (outside the repo); added
  `psycopg[binary]` 3 as a dependency. Python connected and ran a query.
  Setup steps in `README.md`. 154 tests pass.
- Proposed the table design (6 tables; separate yearly and quarterly value
  tables to avoid double counting). Not built.

### December 11, 2026
- Data consistency audit before the schema (read-only; full report in
  `docs/AUDIT.md`). Verified: Microsoft periods and labels (the FY2025
  quarterly defaults are FY2026 10-Qs' comparison columns, same values);
  exactly one default everywhere; every reported value traceable to its raw
  SEC entry (21,527 annual, 59,780 quarterly); annual formulas recompute
  exactly; no precision loss; no duplicates; 68 of 68 Microsoft values match
  the filed 10-K/10-Q statements; 5,663 of 5,673 defaults match the SEC's
  own `frame` marker (the rest come from forms we exclude).
- Confirmed bugs: I1 183 derived Q4 values mix a restated year with an
  original 9 months (e.g. IBM FY2019 Q4 cost of revenue −3.8B); I2 203
  quarterly defaults taken from 10-K quarterly tables that differ from the
  10-Q, including filer errors (Amazon's FY2012 10-K swapped 2011/2012
  quarters, AT&T's FY2019 10-K repeats 2018 under 2017 dates, Oracle Q4
  revenue); I3 J&J R&D FY2021–25 uses a sub-item tag (0.48B instead of
  15.1B). Also: derived inputs not stored (I4), defaults mix reporting
  versions (I5), the add-up check cannot see I1 (I6). Fixes proposed, not
  applied.

### December 12, 2026
- Agreed: a validation gate runs after cleaning and before loading; data
  enters the database only if it passes (D016). Built
  `finsight.ingestion.pipeline.clean_company()` (one entry point for all
  cleaning steps), `finsight.validation` (checks, golden values, accepted
  exceptions with reasons), and `scripts/validate_data.py` (PASS/FAIL per
  company, exit code 1 on failure).
- Error checks: one default, filing consistent, traceable to raw, never
  negative, sign flip, chosen tag too small, quarter from another period,
  derived Q4 same era, golden values (66 Microsoft values read from the
  filed statements). Warning checks: quarters add up, 10-K quarter differs
  from 10-Q, accounting rules, sudden jumps, the annual problem report.
- Tuned against false alarms: tiny negatives from rounding are warnings;
  "another period" only counts neighbouring columns; a sign flip is an error
  only when the default is the odd one out.
- Baseline before fixes: 1 of 15 companies pass (Costco); 232 errors, all
  known bugs plus a new one, I11 (wrong signs: Walmart FY2009 income tax
  default −7.13B, original +7.15B). All 66 golden values pass.
  21 new tests; 175 tests pass.
- Reviewed what the gate does not cover yet and probed the riskiest gap.
  Two more confirmed bugs:
  - I12, stock splits: per-share series mix pre- and post-split values, e.g.
    Amazon diluted EPS FY2019 23.01 → FY2020 2.09 (20-for-1 split); also
    Apple, NVIDIA, Walmart, Alphabet.
  - I13, scale error: NVIDIA FY2009 diluted shares 548,126 instead of
    548,126,000.
  The list of further checks is in `docs/AUDIT.md`.
- Researched common SEC XBRL data problems (XBRL US Data Quality Committee,
  SEC staff observations, practitioner notes) and added 8 gate checks:
  mixed basis (splits and scale), versions in scale, EPS 1,000x, same-era
  for Q2/Q3 too, derivation vs reported, period dates, diluted vs basic,
  balance sheet balances, inconsistent duplicates. New bugs found: AT&T
  quarterly diluted shares 1,000,000x too small (I13); Nike liabilities
  almost equal to assets (I14). Gate: 1 of 15 pass, 406 errors.
  13 new tests; 188 tests pass.
- Committed and pushed the gate (ed03f63).
- Fixed bug I1 (D017): derived quarters now subtract same-era totals
  (`quarterly._same_era`). Gate: 178 → 0 "derived quarter same era"
  errors; 406 → 227 errors; 3 of 15 pass (Costco, Deere, Pfizer). IBM
  FY2019 Q4 cost of revenue −3.8B → 10.68B. "Quarters do not add up"
  warnings 59 → 173 (quarters match their own era's year, not a later
  restated default; I5). 190 tests pass. Committed (c2d13b4).
- Fixed bug I12, stock splits (D018, option C): new `ingestion/splits.py`
  finds splits from the data (all 10 real ones in our companies) and adds
  a split-adjusted default next to each pre-split original (Amazon FY2019
  diluted EPS 23.01 → 1.15). Gate: 227 → 68 errors; 5 of 15 pass (Costco,
  Deere, Pfizer, Apple, Alphabet). 10 new tests; 200 tests pass.
  Committed (9bc69d8).
- Fixed bug I2, 10-K quarterly tables (D019): quarterly versions get
  trust levels; a quarter's own 10-Q comes first, confirmed 10-K
  corrections can win, 10-K tables are the fallback, and table values with
  evidence of a filer error are kept but not used (62 values). Gate: 68 →
  39 errors; "quarter from another period" 26 → 0; also fixed Amazon
  FY2011 Q4 revenue (21.27B → 17.43B), Oracle Q4 revenue (full year →
  11.14B) and 3 Amazon tax sign flips. No new errors; I1 and I12 fixes
  unchanged. 6 of 15 pass (+ Microsoft). 9 new tests; 209 tests pass.
- Review refinements: a trust-0 value is never a default (the quarter
  stays empty; new gate error "unresolved quarter", 0 today), and the
  "mixed basis" check uses a vote of every filing reporting both periods
  instead of the best-agreeing one (no circular validation). Same 39
  errors; 3 honest contradiction warnings (Amazon, Costco special
  dividend). 214 tests pass. Committed (9109ef4).
- Fixed bug I13, share counts in the wrong scale (D020, option C): new
  `ingestion/scale.py` and `scripts/fetch_scale_evidence.py`. A correct
  filed copy wins; else the filed statement's printed scale decides
  (checked first); else EPS check + history must agree; else unresolved.
  18 corrections (NVIDIA 16, AT&T 2), all by the statement and confirmed
  by EPS and history; 0 unresolved. Gate: 39 → 23 errors, 0 new findings;
  exactly 16 of 44,514 defaults changed (all x1,000 / x1,000,000 share
  counts); scale applied before splits, once. 8 of 15 pass (+ NVIDIA,
  AT&T). 21 new tests; 235 tests pass.

### December 15, 2026
- Agreed: fix all 23 remaining gate errors before building the database
  tables (rather than loading the 8 passing companies first). The 6-table
  design (separate yearly and quarterly value tables) is still waiting for
  approval. Next: I3 (J&J R&D tag).
- User chose "rule first": unify how defaults are chosen before more bug
  fixes, aiming at thousands of companies, not just the 15. Reviewed the code
  and measured the current rules on the 15 companies; findings recorded as
  I16-I19 in AUDIT.md. Proposed a 5-step design (collect, review, select,
  rebase, audit) and a phased plan; not built.
- Approved Phase 0 + 1 with conditions: the gate stays independent of
  cleaning decisions; keep originals, corrected and rebased values, factors,
  reference dates and full provenance; the baseline covers every version,
  default, value, missing value, source reference and gate result; results
  must not depend on input order or repeated runs; stay compatible with
  downstream code; no abstraction without clear benefit; no new correction
  rules. For Phase 2 and later testing: an amended filing is not automatic
  proof that earlier numbers were wrong; significant digits alone may not
  prove a match is coincidence; SEC frame agreement is a comparison metric,
  not ground truth; the 100-company hand check samples accepted numbers too.
- Paused all work: several recent decisions came through prompts relayed
  from ChatGPT that the user had not read. Next: a short catch-up, then the
  user decides the next step. Nothing was reverted; the four fixes stay.
- Catch-up done (5 parts, plain English). User chose path B: fix the
  remaining errors first, tidy up only when a fix needs it, then build the
  database; reason: it is the standard approach and the clearer interview
  story. Investigated I3: only J&J reports both R&D tags among the 15; in
  all 9 shared filing-periods the general tag (0 to 1.84B) is smaller than
  the "excluding acquired in-process" tag (14.1B to 17.2B).
- Fixed I3 (D021): a total tag smaller than its own part in the same filing
  is passed over, with a note. J&J R&D FY2023 483M → 15,085M; FY2023 Q4
  −10,122M → 4,480M. Before/after diff of all 75,581 versions: only J&J
  r_and_d changed; 9 errors removed, none added. Gate: 9 of 15 pass, 14
  errors. 242 tests pass (7 new). Correction: Amazon has 2 errors, not 3
  as said in chat earlier.

### December 16, 2026
- Fixed I14 (D021 extended to formula inputs): Nike's "equity including
  minority owners" tag held its accumulated other comprehensive income, so
  liabilities were 18.5B instead of 7.77B (FY2014). Only Nike's
  total_liabilities changed (6 defaults); 4 errors removed, none added.
  Gate: 10 of 15 pass, 10 errors. 244 tests pass (2 new, 1 updated).
- Investigated the IBM Q4 error: it is one symptom of bug I20 (79 derived
  quarters at 14 companies use a year restated after their 9-month figure;
  only 18 of them are negative, so 61 wrong values were invisible). The
  gate's same-era check copies the cleaning rule and cannot catch it.
  Options explained; awaiting choice.
- Fixed I20 (D022): derived quarters date the shorter total by its first
  appearance, prefer the same tag, and never subtract a sign typo from its
  correction. The gate's era check was rewritten to judge values
  (original vs revised) instead of copying the pipeline rule: 57 errors on
  the old code, 0 on the new. 79 derived quarters changed (e.g. IBM FY2020
  Q4 revenue 1.9B → 20.4B). A plausibility script sorted all 79; only the
  flagged rows and a few cases were looked at individually; one is worse (Apple FY2017
  Q4 depreciation, new issue I21). Gate: 11 of 15 pass, 9 errors. 256
  tests pass.
- Exxon FY2013 Q4 interest expense (−152M) checked in the filed 10-K: real
  (credits from resolved tax positions). Accepted exception with evidence
  in `exceptions.toml`. Gate: 12 of 15 pass, 8 errors.
- Fixed I11 (D023): numbers filed with the wrong sign are proven wrong, kept
  but never used, and corrected if no filing has the right sign (Walmart
  FY2009 income tax −7,133M → 7,133M; Amazon FY2013 Q4 income tax; Oracle
  FY2008 and FY2009 Q1-Q4 interest expense). The user chose the small fix
  over first merging all default-selection code (I15). Exactly 7 defaults
  changed, 8 errors removed, 0 added; the 8th error (Amazon FY2014 Q4) was
  a false alarm. **Gate: 15 of 15 pass.** 273 tests pass (17 new).
- Reviewed the table design against the cleaned data (22,857 yearly and
  52,729 quarterly rows from 1,021 filings): 6,833 quarterly rows come from
  two or more filings, which one filing column cannot hold. Proposed a 7th
  link table, `quarterly_value_filings`. Explained to the user; awaiting
  approval. Not built. Calculated yearly values (1,036 rows, 525 defaults)
  need no link table: each uses numbers from one filing only; a "how we got
  it" column stores the formula. Limit: for the 286 split-adjusted yearly
  defaults it names the split and its dates, not the filings that show it.
- Critical review of the 7-table design at the user's request. New proposal
  (awaiting approval, not built): 6 tables (`companies`, `metrics`,
  `filings`, `metric_values`, `value_sources`, `problems`) plus read-only views
  `annual_values` and `quarterly_values` that show only defaults. Reasons:
  31,072 of 75,586 rows are not defaults, so queries on the raw tables can
  still multiply-count (Microsoft FY2024 revenue is stored 3 times);
  subtraction inputs (amount, sign) are not stored; warnings link only to a
  company; period end dates, load time and code version must be stored;
  exact decimals instead of floats (I9).
- The user asked whether explanations need the hidden values. They do, so a
  third view was proposed (awaiting approval): `value_history`, every version
  of a number with its status (used, older, proven wrong), for questions
  about changes. Plan for later: an "explain this number" lookup by ID
  (history, sources, warnings) instead of free AI-written SQL.
- Built the database (D024, approved by the user): 6 tables, 3 views, loader
  with gate check and read-back verification. The cleaning code now keeps
  the filed numbers behind every value (`Input`); the gate checks all of
  them against the raw SEC file. No value changed (75,586 versions
  compared). Loaded Microsoft only. 286 tests pass (13 new).
- Loaded all 15 companies (code version 63550df). Reading the result showed
  that 14 yearly revenues are too low (I10, now High): Walmart, Exxon and
  Pfizer file contract revenue and a larger total, and we take the first.
- Fixed I10 (D025): total revenue first. Checked the rule on 569 companies
  before using it; the strict "total is never smaller" rule proposed first
  would have been wrong for 17 of them. 114 defaults changed (67 revenue, 47
  gross profit). New gate check. 15 of 15 pass, 291 tests pass (5 new).
  Reloaded all 15 companies.
- Dec 17: reviewed the 15 test questions against 3 expert benchmarks
  (Finance Agent Benchmark, SECQUE, FinanceBench) and credit checklists:
  too easy, no lender questions. Draft of 47 in `docs/QUESTIONS.md`.
  Checked the 13 missing FY2024 values they hit in each company's own 10-K:
  11 truly not reported, 2 reported but not in our data (AUDIT I23 Deere
  long-term debt under its own tag, I24 AT&T R&D in text only). Fixed I25
  (the filing downloader saved the SEC viewer page). 292 tests pass (1 new).
- Dec 17: question bank expanded to 76 own questions + 28 FinanceBench
  questions with expert answers (`docs/QUESTIONS.md`); every company, user
  group, quarterly and old-year slice now covered at least twice. First
  independent check: of 17 expert numeric answers, 13 match our default, 2
  match our first-reported version (J&J restated), 1 close, 1 gap (I26:
  older `CostOfGoodsSold` tag, 25 company-years).
- Dec 17: fixed I26 and I27 (D026). The older `CostOfGoodsSold` tag fills 36
  empty cost-of-revenue years; gross profit is no longer calculated where the
  company's own figures contradict the formula (Deere: none; Costco: only its
  own FY2019 figure). New gate check "formula contradicted"; control test
  catches Deere and Costco with the rule off. Measured first on all formula
  metrics; compared every version of all 15 companies: only cost of revenue
  and gross profit changed at Pfizer, J&J, Deere, Nike, Costco. 15 of 15 pass
  (0 errors), 303 tests pass (11 new). FinanceBench: 14 of 17 now match our
  default. Reloaded all 15 (code version 33eb84a): 76,250 values (44,653
  used, 434 rejected and kept), 86,059 sources, 527 problems (1 accepted
  error, Exxon). Gross profit FY2024: 10 companies (Costco left).
- Dec 17: built the answer key (task 2.7, D027): reference SQL for 83 of
  104 questions, run read-only and frozen; plain-English answers written from
  the results. All queries run; FinanceBench: 14 match, 2 match the
  first-reported version, 1 close. Found 6 design drawbacks (fiscal vs
  calendar years, company names, pivots for ratios, first-reported values,
  data dates, missing-value reasons), listed in `docs/QUESTIONS.md`.
  306 tests pass (3 new).
- Dec 17: fixed the 6 answer-key weak spots (D028): tickers and short names,
  calendar year/quarter labels (match the SEC's on all 18,066 labelled
  values), wide views, `first_reported`, `company_coverage`, and
  `missing_values` with the 13 checked reasons (the rest "not checked").
  Rebuilt and reloaded all 15: stored data identical, 83 of 83 answers
  unchanged after rewriting 9 queries on the new views. Found: Deere FY2015-16
  balance sheets dated a day before the year end. 317 tests pass.

- Dec 17 (idea, not decided): RAG as a backup for missing numbers. Verdict:
  useful with limits; only for gaps marked "reported, not in our data" or
  "not checked", labelled "from the 10-K, not checked", cited, and tested in
  Milestone 6. To decide in Milestone 5.
- Dec 17: committed 2855e16 (answer key, D027, D028) and reloaded all 15 on
  it: stored data identical, 83 of 83 answers unchanged, key re-frozen.
  Added the recommendations from Milestone 2 to Milestones 3-6 in
  `docs/PROJECT.md` (labelled "not decided").
- Dec 17: started task 2.6. Read the printed statements of 11 FY2024 10-Ks
  (text, not XBRL), matched every line to our metrics and checked the
  labels: 945 golden values, 941 match. Deere's 10-year table showed 4
  restated old values (accepted with reasons) and bug I28 (a previous-year
  balance dated a day differently was dropped; fixed: Deere FY2016 total
  assets 57,918.5, long-term debt filled). Found I29: Deere's "operating
  income" is a segment total. Golden check now rounds half up and compares
  per-share values. 15 of 15 pass, 83 of 83 answers unchanged, 320 tests.
- Dec 17: downloaded 5 filings (Alphabet, NVIDIA, Oracle FY2024 10-Ks; Apple
  FY2017 10-K; Exxon Q1 2018 10-Q; cleaning output unchanged). Alphabet,
  NVIDIA, Oracle: 240 golden values, no differences. I21 confirmed (correct
  Apple Q4 FY2017 D&A: 2,484M). I22: Exxon's Q1 2018 total revenue (68,211M)
  is under no standard tag, only the sales line (65,436M) is.
- Dec 17: wrong-tag list (D029, `catalog/wrong_tags.toml`). Apple D&A
  FY2008-2017 now the total (I21; Q4 FY2017 2,484M); Exxon revenue in 13
  filings was the sales line (I22, wider than thought: FY2009-2016 too),
  now rejected and "reported, not in our data"; Deere operating income
  "not reported" (I29; FY2012 10-K downloaded to check). 15/15 pass the
  gate; 80 of 83 answers unchanged, 3 changed as intended (Q14, Q55, Q56),
  key re-frozen; 333 tests pass; database reloaded.
- Dec 17: committed task 2.6 (ff318c8). Quarterly comparison started: the
  pair-matching reader matched 23 of 25 Exxon metrics in its Q1 2018 10-Q;
  comparing every annual balance with the 10-Q copies found I30 (22 tag
  differences; 161 differences are later restatements).
- Dec 17: quarterly comparison done. Downloaded the latest Q1 10-Q of all 15
  companies (31.5 MB). 451 metrics matched by number pairs; 895 golden values
  added (2,146 total). Fixed I30 (Exxon receivables and debt, Pfizer
  short-term investments; two golden values had been read from note lines)
  and I31 (J&J 2026 acquisitions, period-level wrong tags). 15/15 pass,
  83/83 answers unchanged, 335 tests pass, database rebuilt. Task 2.6 done.
- Dec 17: committed 6fc82ec (quarterly comparison, I30, I31). Started task
  2.9: compared keeping the 15, trimming to about 10, or adding more.
- Dec 19: the user chose to keep the 15 companies (D030). Tasks 2.8 (Apple,
  covered since task 2.5) and 2.9 done. **Milestone 2 complete.**

### December 20, 2026
- Milestone 3 started. Task list approved (9 tasks). The user chose new
  teaching examples over splitting the answer key, so all 83 reference
  queries stay the test (D031).
- Task 3.1 done (D032): read-only database user `finsight_reader` (read
  15 tables and views; no writes, no temporary tables, 5 s per query) and
  the safe runner `finsight.text_to_sql.runner`. Writes are refused twice:
  by the read-only transaction (even for the owner) and by the user's
  missing rights (even with read-only mode switched off). All 83 reference
  queries run as the reader (slowest 0.01 s), results identical to the
  key. 365 tests pass (30 new); 83 of 83 answers unchanged.
- Task 3.2 done: read the cover-page `dei:TradingSymbol` of the downloaded
  filings. Alphabet (GOOGL Class A, GOOG Class C), NVIDIA (NVDA) and Oracle
  (ORCL) match their FY2024 10-Ks; Microsoft (MSFT) matches its 10-Q for the
  quarter to Sep 30, 2026, the only Microsoft filing downloaded. No ticker
  changed; `companies.toml` now names each source. 366 tests pass (1 new);
  83 of 83 answers unchanged (tickers' sources are not stored in the database).
- Task 3.3 done (D033). Compared Claude, OpenAI/Google and a free local
  model. The user asked whether the strongest model is overkill and whether
  fine-tuning is needed first: not first (prompting baseline before
  fine-tuning, Milestone 7). Agreed: build on Claude Sonnet 5.5; a bake-off
  in task 3.6 (Haiku 5.5, Arctic-Text2SQL-R1-7B local, Sonnet 5.5, Opus 5.5)
  picks the lightest accurate model. OpenAI and Google models added to
  Milestone 7 in `PROJECT.md`. Competitor prices could not be confirmed
  (sources disagreed).
- Agreed D034 (the user's requirement): pay only when used, easy to switch
  off and restart for a demo. Model layer gets 3 modes (Claude API, local
  Ollama model, replay of saved answers); one command restarts everything.
  Clarified: the API is prepaid per use, not a subscription.
- Task 3.4 done. Schema guide for the AI: hand-written rules in
  `src/finsight/text_to_sql/guide.md` (which view to use, units in plain
  USD, outflows positive, fiscal vs calendar year, a gap is never zero,
  first reported vs restated, split-adjusted per-share values, common
  definitions) plus company and metric tables built from the database and
  catalog by `guide.py` (about 3,100 tokens). 20 new teaching examples in
  `examples.toml`, one per pattern (alias, quarter, calendar year by
  `calendar_year` or by adding 4 quarters, ratios, average-balance ratio,
  growth from a loss, CAGR, ranking with gaps, missing value, history,
  first reported, split, TTM, calculated Q4, latest year, net debt,
  source filing, and one question the data cannot answer). Every query was
  run as the reader; E04, E07, E08 match values read from filed 10-Ks.
  A near-copy check (same companies and metrics, or 60%+ same words)
  flagged 4 drafts (Google R&D, Oracle calendar 2023, Pfizer net debt,
  Nike revenue); they were reworded or moved to other companies.
  392 tests pass; 83 of 83 answers unchanged.
- Task 3.5 started. The user asked whether the models can run on this
  laptop: Claude cannot (its weights are not released), open models can.
  M4 with 16 GB fits a 7B model. Set up Arctic-Text2SQL-R1-7B (D035) from
  Snowflake's official files (15.2 GB, SHA-256 checked), converted with
  llama.cpp and shrunk to Q4_K_M (4.4 GB), loaded into Ollama 0.40
  (Ollama's own import failed: no Qwen2 support in its MLX path). The 29 GB
  of original and in-between files were deleted. First test, example E01:
  correct SQL and result ($131,107M); about 40 s per answer once loaded
  (86 s on the first call), mostly because it also writes an explanation.
- Task 3.5: model layer written. One interface, the model is one setting
  (`FINSIGHT_MODEL`, default `ollama:arctic-text2sql`). `prompt.py`: the
  same prompt for every model (guide + 20 examples + reply rules: one
  ```sql block, or `NO_QUERY: reason`), and reading the SQL back out of the
  reply. `models.py`: local mode (Ollama, temperature 0, stops after the
  closing fence), replay mode (answers saved by `--record` in
  `demo/replay.json`), Claude mode not yet built. `ask.py`: question →
  model → SQL → safe runner → rows, or a clear error. 410 tests pass (18
  new; no real model called). Live on 4 new questions (not test questions
  or examples): Costco FY2019 net income, Walmart FY2023 cash, IBM 2022 net
  margin all match the database; "Meta's revenue" correctly answered
  NO_QUERY (not one of our companies). Speed: prompt about 6,500 tokens;
  55–60 s per answer after the first call (121 s), because the model writes
  its step-by-step reasoning before the SQL despite the rule. One reasoning
  slip (it said Walmart's fiscal year ends May 31) did not change the
  query. Not tuned further: the bake-off (3.6) decides if speed matters.
- Agreed D036 (changes D033): free models first. The user has a claude.ai
  Pro plan (no API credits); no student API credits from Anthropic or
  OpenAI could be confirmed; Google has a free API tier. Bake-off: the
  laptop model vs the Gemini free tier; Claude only if neither is accurate
  enough. Gemini moves from Milestone 7 to now (`PROJECT.md` updated).
- Gemini mode built (`GeminiModel`, plain HTTPS with httpx, no new
  package): REST `generateContent` from Google's official docs; default
  model `gemini-3.8-flash` (listed "Free of charge" on the pricing page,
  Dec 20, 2026); thinking level LOW; clear errors for the free-tier limit
  (429), a refused key and a missing key. Key read from `GEMINI_API_KEY` or
  `~/.config/finsight-ai/gemini.env`, never from the repo. Google's docs
  say temperature is ignored on Gemini 3.6 Flash and newer, so answers may
  vary between runs. 416 tests pass (6 new, fake HTTP; no real call yet).
- The user created a free Gemini key (AI Studio, name "finsight-ai") and
  saved it in `~/.config/finsight-ai/gemini.env` (checked without printing
  it: permissions 600, one line, not in the repo). First call: HTTP 503
  "high demand" (the key was accepted). Added automatic retries for a busy
  server (500/503: wait 5 s, then 20 s); 417 tests pass. Same 4 new
  questions: Gemini 3.8 Flash 4 of 4 right (Costco $3,659M, Walmart
  $8,625M, IBM 2.7%, Meta refused), replying with SQL only as asked, in the
  examples' style (with period_end and unit); 28–61 s each, mostly waiting
  on busy servers. Gemini 3.6 Flash: 3 right, the 4th timed out after
  120 s. Only 4 easy questions: the 83-question bake-off (3.6) decides.
- Task 3.6 started. Agreed grading (option B): an answer is right when
  every number in the key's answer appears in the AI's result, allowing
  for USD vs USD millions/billions and fraction vs percent (small rounding
  tolerance); years and quarters are labels, not graded; every miss is
  checked by hand. Refuse-type questions with SQL are read by hand. Pass
  mark, set before any score: at least 80% of the 83 right and at least 6
  of the 7 must-refuse questions refused. Built `text_to_sql/grade.py`
  (17 tests) and `scripts/bake_off.py` (saves each answer to
  `eval/runs/<model>.jsonl` at once; a stopped run resumes). 434 tests
  pass. Trial on 4 questions with Gemini: 4 of 4 right, 2–4 s each when
  the servers were not busy. Full runs started for both models.
- First full Gemini run: 18 answered, then 72 refused with HTTP 429 (the
  free tier's per-minute limit, roughly one question a minute once hit).
  Fixed: on a per-minute 429 the code waits as long as Google says
  (RetryInfo, at most 90 s) and tries again, up to 3 times; a daily limit
  stops the run, which resumes the next day (2 new tests, 436 pass). The
  run was resumed; only the failed questions are asked again.
- The resumed run stopped at once: Gemini 3.8 Flash's free-tier *daily*
  limit was reached after about 25 requests today (all tests included).
  At that rate the 72 remaining questions take about 3 more days. Gemini so
  far: 14 right, 3 partial of the 17 graded. The laptop run continues
  (15 of 90 after 11 minutes, median 45 s each).
- Grading rule confirmed with the user: the strict rule stays. An answer
  must show its working (e.g. FCF with operating cash flow and capex), as
  `docs/PROJECT.md` asks ("show the figures ... used"); our users are
  analysts who check numbers. A helper count (main figure found, working
  missing) is reported but does not count toward the pass mark.
- Laptop model (Arctic 7B) full run, 90 questions in 44 minutes (median
  32 s): **35 of 83 right (42%)**, 15 partial, 25 wrong, 5 SQL errors,
  1 no rows; refusals 7 of 7. Hand check of the 2 refuse-type answers with
  rows: both gave no value (NULL / empty) rather than a wrong one, so they
  count as right: **37 of 83 (45%). Not passed** (bar 80%). Typical
  misses: refusing answerable questions (e.g. J&J dividend per share),
  columns that do not exist, wrong quarters for TTM, leaving out the
  working.

### December 21, 2026
- Gemini run resumed on the new day's free quota: 10 requests, then the
  daily limit again (6 right, 3 failed on busy servers (HTTP 503), 1 hit the
  limit). Gemini so far: 20 right, 3 partial of 23 answered; 60 of 83 still
  unanswered. At about 10 a day the rest takes about a week.
- Task 3.7 started: design proposed, not built. Option A: the code fills a
  template (figure, period, unit, "as of" date, source filing); the AI does
  not write the sentence. Sources are found by looking each result number up
  among the stored values: on the answers saved so far 189 numbers matched
  one value, 26 several (the company and year narrow them down), 121 none
  (calculated numbers such as margins, shown as "calculated from the figures
  above"). Option B (the AI writes the sentence, needs a number checker) is
  left for Milestone 5. Awaiting the user's choice.
- Task 3.7 done (D037, option A chosen by the user). `text_to_sql/answer.py`
  turns an attempt into an answer: one row gives a title (company | period)
  and lines, more rows a table; each figure formatted by its unit and marked
  [n] with its source filing (form, date filed, link); notes for calculated
  numbers, split-adjusted values, older versions and derived Q4s; "Data as
  of" from `company_coverage`; "not available (reason)" for gaps, "no
  figures found" for empty results. First version found few sources: older
  copies of the same number made every match look ambiguous; fixed by
  preferring the latest version. Found and closed a risk: a calculated
  number (AT&T's change in net income) matched an unrelated stored value
  when the row named no company; now the company must come from the row or
  the question, else nothing is traced. All 20 examples and all 83
  reference queries build answers (slowest 0.7 s); 63 of 83 get sources.
  Live: the laptop model answered a new question (Nike FY2022 free cash
  flow: $5,188M − $758M = $4,430M, source the 10-K filed Jul 25, 2024).
  `scripts/ask.py` now prints the answer (`--rows` for the raw rows).
  453 tests pass (17 new).

- The Gemini run is scheduled in the desktop app (task "FinSight: daily
  Gemini test run", every day around 10 AM local time, while the app is open
  and the laptop awake): it resumes the run, grades it and reports; it edits
  no files besides the run log. The user switches it off when the test is
  complete.
- Task 3.8 part 1 (D038): `ask()` sends a failed try back to the model with
  the failed query and the database's message; one retry in the app
  (`APP_RETRIES`), none in the bake-off; refusals and empty results are never
  retried; the answer notes a fixed query. `scripts/ask.py --no-retry` gives
  the first try only. 459 tests pass (6 new). Live, the laptop model re-asked
  its 5 crashed bake-off questions (22, 23, 28, 57, 63; slips such as
  "column a.fiscal_year does not exist" and "short_name is ambiguous"): all 5
  ran on the second try; Q22 right, Q28/57/63 partial (likely, from what the key needs: working, other
  quarters or the restated version missing), Q23 no rows (Apple FY2024
  interest expense is a gap and its join dropped the row). 41–161 s for both
  tries. The bake-off score is unchanged (first tries only).
- Task 3.8 part 2 (D039), task 3.8 done: `followup.py` rewrites a chat
  follow-up into a standalone question with one model call, only when code
  sees a follow-up; `scripts/ask.py --after "<earlier question>"` tries it.
  Live on the laptop model, 8 of 8 rewrites as meant (2–8 s), e.g. "And
  2023?" after Apple's 2024 revenue -> "What was Apple's revenue in fiscal
  2023?" ($383,285M, 92 s end to end); a Tesla question and a ranking
  question stayed unchanged. Answers now explain gaps: Q76 (Microsoft
  acquisitions, fiscal 2024) said only "no rows" and now gives the reason
  and "the latest ... in our data is fiscal 2011: $71 million"; Deere FY2024
  long-term debt also shows what the 10-K says (43,229M under Deere's own
  tag) and our last value (FY2021, $32,888M). The bake-off is unchanged.
  471 tests pass (12 new).
- Task 3.9 part 1: Streamlit installed (1.69, with pandas and pyarrow, about
  290 MB in .venv; user's OK). Chat page `scripts/app.py` on `chat.run_turn`
  (rewrite, ask with one retry, answer); `scripts/start.sh` checks the
  database and Ollama, then starts it at http://localhost:8501 (this
  computer only; no usage statistics sent). Browser test with the laptop
  model: Microsoft acquisitions 2024 showed the gap and the latest year
  (fiscal 2011, $71M) with its 10-K link, 122 s; Apple FY2024 $391,035M,
  then "And 2023?" -> $383,285M with "read as" note. Found: the rewriter
  reworded "pay for" as "spend on" and the SQL model refused; the rewrite
  prompt now keeps the earlier wording and both sides of a comparison
  (live 9 of 9, D039 update). Replay mode has no recordings yet (task 3.5).
  476 tests pass (5 new).
- Second look at refusals (D040, part of task 3.8's error handling): the
  user found "What's google revenue in 2015?" refused though we store
  $74,989M. `refusal.py` checks a refusal against the database (company,
  stored figure, covered years; never forecasts, advice, prices, non-GAAP,
  products) and asks once more with a note before the question. On the
  laptop model's bake-off refusals: 15 of 18 wrong ones get a second look,
  0 of 7 must-refuse. Live: Google 2015 answered with its source (a note
  after the question was ignored; first worked); J&J dividends per share
  answered (picked 2013-2022, not the latest 10 years). Name matching moved
  to `names.py`. 500 tests pass (24 new).

### December 27 and 28, 2026

- Dec 27, experiment only (app unchanged, nothing decided): the laptop model
  fills in a form (companies, figures, task, period) and code writes the SQL.
  Prompt and code were written from the guide and teaching examples, run once,
  not tuned on the test questions. Strict grader: 44 of 83 right vs 35 with
  free SQL (20 fixed, 11 broken); counting answers that correctly show a
  missing value (checked by hand), 48 vs 37 (58% vs 45%). Must-refuse 7 of 7
  both. Failed queries 0 vs 5, refusals on the 83: 4 vs 19, median 10 s vs
  32 s. On 20 randomly picked free-SQL failures: 6 fixed. Still under the 80%
  bar, and 20 vs 11 could partly be chance (sign test p = 0.15). Of the 9 real
  breakages, 5 are gaps in the test's SQL builder (span growth hides the years
  between; a share is dropped when its divisor is also listed) and 4 are
  incomplete forms (mostly the parts of a ratio instead of the ratio).
- Dec 27: the form design built for real (task 3.10, D041) and used by the
  chat page and `scripts/ask.py` (`--free-sql` for the old way). Results in
  D041. Practice questions for tuning: `eval/practice.toml`,
  `scripts/practice.py`. Tests caught two errors before the exam run (Oracle's
  calendar year; return ratios hid the two balances). Browser: "What's
  costco's profit in 2012?" -> $1,709M, with the "profit was read as net
  income" note. 533 tests pass (33 new).
- Dec 27: Gemini with the form not tested yet: the free daily quota was
  already used by the daily free-SQL run (0 of 25 questions asked). On the 60
  questions Gemini has answered so far with free SQL: 43 right, against 39 for
  the laptop model with the form and 23 for the laptop model with free SQL.
  3 to 17 answers a day fit in the free quota, so a full form run would take
  one to two weeks.
- Dec 27: test set compared with real use and a second set added (task 3.11,
  D042). The grader's first version marked a 36-row Costco "overview" from
  free SQL as right though most rows labelled other figures as revenue; long
  lists now count as "too many rows" (as in the first grader). The run also
  crashed on a form without an end year ("since 2020"); fixed with a test.
  That question is in the locked half, so only the crash was fixed, not how
  "since" is read. 540 tests pass (7 new).
- Dec 27: conditions read from the question (task 3.12, first mistake, D043).
  Real-user set with the laptop model: 36 of 48 right (75%), 30 before; open
  half 19 of 24, locked half 17 of 24; 6 fixed, 0 broken; refusals 12 of 12;
  answerable 24 of 36. The first test set's saved replies give the same
  queries for all 90 questions, so its score is unchanged (58 of 83). Practice:
  24 of 24 tune, 23 of 24 check; the miss ("more in dividends than they spent
  on buybacks") was ignored without a word, so that wording was fixed and
  unread "more X than Y" is now asked back. 612 tests pass (72 new). The run
  from before is kept as `...-form-before-conditions-real.jsonl`.
- Dec 27 (decided): "explain" questions wait for RAG (Milestone 4).
- Dec 27 (found by the user, fixed the same day, see below): "Which companies revenue growth is
  more than 30% last fiscal year?" gave NVIDIA for fiscal 2025 (114.2%); its
  latest year in our data is fiscal 2026 (65.5%). Cause: our code, not the
  model. `form_sql._common` picks one year for all companies. At 15% the list
  would miss Microsoft, Oracle and Apple.
- Dec 27 (decided by the user): Milestone 3 is not closed with the current
  answer quality, although its definition of done is close. Improve first,
  then evaluate more widely in Milestone 6.
- Dec 27 (proposed, waiting for the user): Claude Haiku 5.5 as the main model.
  It would read the question, say how it read it, and check the answer before
  it is shown; figures still come only from the database. Reason: on the same
  60 questions with free SQL, Gemini got 43 right and the laptop model 23. Cost
  estimate: about 15 cents for all 138 questions (not measured). The laptop
  model stays as the free fallback. Proposed bar: 80% on the first 83, and a
  better locked half.
- Dec 27 (idea the user likes, not started): pretend users. Separate AI helpers
  that have not seen the code write about 100 new questions from a one-page
  brief (companies, figures, known mistakes, question kinds already asked).
- Dec 27: places to run a model faster, checked on official pages. Modal: about
  $30 credit a month, card needed. Kaggle: about 30 GPU hours a week, batch
  runs only. Google Cloud: $300 once, 90 days; unclear if the trial allows GPUs
  on Cloud Run. CU Boulder Alpine: has Ollama, but student eligibility and
  class projects must be asked by email. None set up. The laptop had Low Power
  Mode on during the earlier runs (about 9 tokens a second); it is off now.
- Dec 27: switching models made safe and short (D044). Claude mode written;
  one-word choices; `scripts/check_setup.py`; `scripts/start.sh <model>` also
  starts Ollama and reloads the laptop model. Acted out: laptop AI off and
  deleted (with stand-in programs), typo, nothing ready, no key, no package;
  each gives a clear step and nothing crashes. The saved 4.4 GB file loads
  again in about 3 seconds. One real question on the laptop AI: right, 22 s.
  Page checked in the browser. 632 tests pass (20 new). Not done: a real
  Claude call.
- Dec 27: Anthropic's package installed (anthropic 2.25.0). Our Claude code
  tested through it with a fake connection: the request, the reply and six
  kinds of error. The form's shape is within the documented limits for Haiku
  5.5. Still to do: one real call, after the user adds a key and credit.
- Dec 27: Compared OpenAI, Claude and Google prices and outside test scores
  (full table in Notion, Milestone 3). Cheapest: Claude Haiku 5.5 and GPT-6
  Luna, both $0.10 in / $0.50 out per million tokens; both weak at writing SQL
  in AIMultiple's test (29% and 45%). Gemini Helium: 71% there, and it has a
  free tier. One free question with our key (R18, "How much of Costco's sales
  turns into profit?", which the laptop AI missed): right, 47 s. Proposed, not
  decided: test Helium free on our own questions before paying for anything.
- Dec 27: Fixed "last fiscal year" across companies (the user's NVIDIA find,
  3.12). The code picked one shared year (2025) for all; now each company is
  compared on its own newest year, last year's figure is shown beside it, and a
  note says when the years differ. Checked against figures computed separately;
  the saved answers to the test questions did not change. The user's question
  on the laptop AI: NVIDIA, fiscal 2026, 65.5% (22 s).
- Dec 27: The free daily limit blocks progress (user). Proposed: $5 of Claude
  credit, no daily question limit (limits are per minute). `sonnet` added as a
  one-word choice next to `claude` (Haiku); same key and credit. No real Claude
  call yet.
- Dec 27: First real Claude run (Sonnet 5.6, form design, 138 questions).
  Strict score on the 83: 59 (71%), laptop AI 58 (70%); refusals 7 of 7 both;
  real-user set 39 of 48 (81%), laptop AI 36 (75%): open 19/24 both, locked
  20/24 against 17/24. Median 1 s against 10 s. Cost $0.42 in all. The 80%
  pass mark on the 83 is not reached by either.
  Why so close: 23 of Sonnet's 24 misses on the 83 are also the laptop AI's,
  17 with the same form. 15 are partly right (an extra figure the key wants is
  missing: an older version, the calendar year, the parts of a ratio), 4 need a
  check by hand, 5 are wrong (4 on which definition days payable/receivable
  use, 1 EBITDA). In the open half, our own corrections overruled Sonnet on R14
  and R22, and EBITDA (R11, R12) is not in our list of figures.
- Dec 27: Claude's cache switched on for the instructions; the cost of each
  reply is now saved with the run. Token counts now include both calls when a
  question falls back to free SQL.
- Dec 27: Claude Sonnet writing the SQL itself: 71 of 83 (86%), 7 of 7
  refusals, 44 of 48 real-user questions (open 23/24, locked 21/24); $0.69.
  With the form it had 59 and 39. **First run over the 80% pass mark.** Sonnet
  now writes the SQL, the other models keep the form (D045). The user's own
  finds (NVIDIA last fiscal year, Google 2015, Costco profit 2012) all come out
  right. One run each. About $1.20 of the $5 used so far (counted from our
  own runs).
- Dec 28: Corrections in the chat (D046, asked for by the user). Claude Sonnet
  now sees the last 6 turns with its own queries and answers, says how it reads
  the message, and may ask one question back. 17 real chats, 26 follow-up
  messages ("hmm not that one, the profit before interest and tax", "drop
  oracle, add google", "i ment gross"): all read sensibly by our own reading,
  3 got a question back. Chat page run with a correction: no errors.
  $0.29 for the chats. 660 tests pass (13 new).
  Fixed on the way: a dollar total alone in its row had no "$"; a "why"
  question was asked twice for nothing.
  Seen, not fixed: extra columns and empty "Missing" lines in Sonnet's answers
  (part of the summary task); Costco's calculated gross profit gets a wrong
  "earlier version (rejected)" note because it equals a rejected stored value.
- Dec 28: Decision records checked for interviews: D001-D046 all have reasons
  and alternatives. Added one Notion page that tells the project as a story.
- Dec 28: Short answer on top (D047, asked for by the user). Claude Sonnet writes
  one to three plain sentences from the finished answer; code checks every
  number, then the table is folded below. 18 of 18 open real-user questions got
  one in the second round; 43 of 43 errors put in on purpose were caught.
  Page checked in the browser: "Is Nike doing well?", then "nah just tell me if
  profit went up over the last 3 years" -> "No, Nike's net income fell...", and
  the figures match the table. 688 tests pass (28 new). About $0.25 of credit.
  Also fixed: empty columns are left out; a change in a rate is shown in
  points, not "%"; the example buttons go away after the first question.
- Dec 28: Pretend users, first round (D048). Four AI helpers without the code
  wrote 68 chats (115 messages; `eval/pretend_users.json`), FinSight answered
  with Sonnet (`scripts/pretend_users.py`), and the helpers judged: 28 good,
  31 ok but annoying, 9 bad (`eval/runs/pretend-users-1-verdicts.json`). About
  30 figures recalculated by us: all right. Fixed: percentages 100 times too
  small, false units and sources (IBM 39.6 days as "$39,600 million", Oracle 29%
  as "$29 million"), old periods not said, "why" not answered honestly, share
  counts in millions, `$` on dividends for n shares, table opens when asked for.
  The chats were not judged again. $1.57 of credit. 704 tests pass (16 new).
- Dec 28 (found; fixed the same day, D049): our Exxon data stops at March 31, 2026. Exxon
  announced a move to Texas under a new parent, ExxonMobil Holdings Corporation,
  planned for July 1, 2026. Probable cause (not confirmed at the SEC): newer
  reports are filed under the new company's own SEC number. A note says so now.
- Dec 28 (seen, not fixed): "whats revenue" also lists 15 companies; "last month"
  is refused without offering the latest quarter; AT&T's equity and its assets
  minus liabilities differ without an explanation; short answers can be stiff
  ("3.043 cents"); no cause for AT&T's 2022 loss or J&J's 2023 gain (RAG).
- Dec 28: Exxon's missing reports added (D049). Confirmed at the SEC: since
  July 1, 2026 it files as ExxonMobil Holdings Corporation, number 2115436. Q2
  and Q3 2026 loaded and checked against the printed 10-Qs (54 of 54 figures
  right); 15 of 15 companies pass the gate; frozen answers unchanged (83 and
  36); 712 tests pass (8 new). "exon last quater how much they made" now gives
  the quarter to September 30, 2026 ($15,413 million).
- Dec 28 (noted): the other 14 companies were downloaded Nov 24-25, 2026.
  Reports filed since then are not in our data; answers show the date.
- Dec 28: final known-answer test, Claude Sonnet writing the SQL, one try per
  question: 72 of 83 (87%), 7 of 7 refusals, 45 of 48 real-user questions (open
  23/24, locked 22/24). Pass mark met (80%, 6 refusals). $0.67, median 2 s. The
  first run (Dec 27) had 71, 7 and 44; its files are now `...-run1*.jsonl`. The
  small gain is chance (3 fixed, 2 new misses; the SQL instructions are the
  same), so read it as "71-72".
- Dec 28: the 11 misses of the 83, read by hand (our reading; the strict score
  stays 72): none shows a wrong stored figure. 6 answer the question but not
  every number the grader wants (18, 23, 26, 51, 71, 76). 5 are real gaps: a
  restated figure given without saying the first one (63, FB-00711), a blank
  ratio without the reason (25), another definition of days payable (64), and
  "how many shares did Apple buy back?" refused without offering the dollars (73).
- Dec 28: all 138 saved answers go through today's page code without a crash;
  about 110 non-locked ones skimmed, no wrong unit seen. Cosmetic, not fixed:
  "$-0.0030 per share", some ratios as 0.247 instead of 24.7%.
  Short answers were not part of this test.
- Dec 28: Claude Sonnet is the default model (D050), set in one line. The page
  stays on the chosen model when it is not ready and says what is missing;
  before, it could move from the free laptop AI to a paid one.
- Dec 28: demo answers saved (D051): 11 questions with Claude Sonnet, in 37 s.
  Played back with every AI blocked: 11 of 11 answers identical, also on the
  page with its buttons. 719 tests pass.
- Dec 28: Milestone 3's definition of done is met (real questions in plain
  English, verified answers from the database). Open, for the user to decide:
  close it now and carry the rest of 3.12 and the 5 gaps of the final test to
  Milestone 6, or fix some first.
- Dec 28 (asked for by the user): all known drawbacks collected in
  `docs/GAPS.md`, each with an example, the milestone that should fix it and
  how we know it is fixed. `CLAUDE.md` now says to read it when a milestone
  starts or closes.
- Dec 28 (asked for by the user): whole project and Notion checked before the
  commit. No unused code or files; one duplicate start entry removed from
  `.claude/launch.json`; `eval/runs/README.md` added. Out-of-date statements
  fixed in README, ARCHITECTURE, PROJECT, AUDIT and QUESTIONS, and in Notion (the
  Milestone 2 page still said "in progress"). AUDIT I4, I6 and I8 were already
  fixed but not marked. All saved test runs graded again: same scores.
- Dec 28 (decided by the user): the daily Gemini run is switched off (paused,
  not deleted; saved answers kept). On the 63 questions both answered, Claude
  Sonnet got 55 right and Gemini 46. Gemini's strict score could reach at most
  66 of 83, under the pass mark of 67. Gemini stays a choice on the page.
- Dec 28 (asked for by the user): the history and the Milestone 2 working notes
  moved out of `PROGRESS.md` into this file. `PROGRESS.md` is read at the start
  of each session and had grown to 1,261 lines; it now has 122. A line-by-line
  comparison showed nothing was lost; the dates were put in order.
- Dec 28: Milestone 3 closed (D052); 719 tests pass. Milestone 4 planned, not
  built (D053 proposed). Found while planning: fiscal 2024 10-Ks of 14 of the 15
  companies are already on disk (downloaded earlier as scale evidence; not
  Microsoft), so the first RAG steps need no download. NVIDIA's gives the
  reason for its growth in Item 7. Claude prices checked: same as in the code.

### December 29, 2026
- Docs reorganized (asked for by the user): `PROGRESS.md` now covers only the
  current milestone. The task tables of Milestones 1-3 moved into this file
  ("Finished milestones"). The separate Milestone 4 design file written on
  Dec 28 was removed: its tasks and testing went to `PROGRESS.md`, its choices
  to D053. `CLAUDE.md` now has the rule for closing a milestone.
- Checking the two doubtful Pfizer answers was missing from the Milestone 4
  plan; it is now part of task 4.1.
- Milestone 4 goals widened by the user: any question about the report text,
  numbers missing from the database, math on them, and the "why" behind database
  numbers. Agreed: code does the math, with a disclaimer. Added for an
  interview-level project: comparing reports, search measured step by step,
  exact citations, a scorecard, a safety test. Training a search model, several
  agents and a knowledge graph are planned as later experiments (D053).
- The user asked for a robust model, with tests built from what the target users
  need. The Milestone 4 test set grew from 60 to 150 questions plus 30
  rewordings (D054).
- Task 4.1 done: 60 report questions on NVIDIA and Nike, made by separate agents
  (D054). 128 written by 4 Claude and 4 Gemini writers that never saw the report;
  answered twice; 95 kept by the judges; 15 repeats removed; 60 picked by code, 20
  of them locked. 13 open ones reworded. Cost: nothing from the API credit
  (Claude Code agents and the Gemini free tier).
- Problems found while making them: 4 answers held a figure no quote or
  calculation proved (all 4 were right; the proof was added), so the checker now
  tests every figure in an answer. It first took the day in "January 28" for a
  figure; fixed. The two halves of each report had not been compared for repeats;
  that check removed 15.
- Pfizer: our 2024 10-K says Upjohn was spun off on November 16, 2020, so the
  expert answer to FB-02419 is wrong. FB-00283 (77.78) needs the Q2 2023 10-Q,
  which we do not have. Neither is used for scoring.
- Test set improved with real people's questions (idea of the user, D055): 213
  collected online by agents, 53 added after rewording, answering, judging and
  checking. Part A now has 113 questions (38 locked). The locked set was drawn again
  from unread questions and is no longer harder than the open one. Facts went from 9
  to 22. 99 more real needs are saved for Part B. No API credit spent.
- Learned from it: the report fully answers only 12 of the 53 real questions, against
  48 of the 60 AI-written ones. "Partly" answers got their own line in the scorecard.
  Five checks were added from complaints about similar apps.
- Task 4.2 done: both reports are cut into pieces and stored (D056). NVIDIA 180, Nike
  190. All 334 quotes of the answer key are inside one piece, checked in the files and
  again in the database. 30 new tests, 770 in all, pass. No cost, nothing downloaded.
- Mistakes the tests caught on the way: Nike's segment table had lost its years and
  "(Dollars in millions)", because these rows open many pages and looked like a page
  header; Nike's note titles sit in small tables and were not seen as headings, so tax
  text was filed under the section before it; a piece with Note 2 and Note 3 was named
  only "Note 2". The older text reader also glued two column titles together
  ("FISCAL 2023% CHANGE"): 16 table headings repaired.
- Checked every word of both reports against the database (question of the user). Not
  stored: NVIDIA 870 of 50,931 words, Nike 1,078 of 56,155: only page headers and
  footers, the list of contents and the empty Item 6. New finding: 2 pictures in NVIDIA's
  report and 13 in Nike's are not read. Only one holds numbers we have nowhere else as
  far as we can tell: Nike's stock return graph (G27).
- Task 4.3 started: keyword search (BM25 in SQL) and its score, tests first. Top 5: 42 of
  61 open questions (69%). First 1,400 words: 46 of 61 (75%). About 35 ms per question.
- Card sizes compared (agreed with the user): 200 words beat 450 and 800 for the same
  reading, so both reports were cut again: 651 pieces, all 334 quotes still whole (D057).
- Learned: keyword search breaks when the words differ. With typos or other wording it
  finds 2 of 12 questions, against 8 of 12 as first asked. That is the case for meaning search.
- A mistake on the way: the first version of the comparison command left out the company
  names and gave 44 instead of 46; fixed, and it now repeats the first result.
- 781 tests pass. No cost, nothing downloaded.
- Task 4.3, step 2: meaning search (D058). Downloaded `qwen3-embedding:0.6b` (639 MB, free,
  approved by the user). 651 pieces turned into numbers in 79 s, once. Top 5: 44 of 61
  (keywords 42). Reworded questions: 8 of 12 (keywords 2). 789 tests pass, no cost.
- Not as hoped: only 2 more questions overall, and worse for lenders (2 of 9, keywords 6).
  "How many people work at NVIDIA?", our own example for it, is at place 7, not in the top 5
  (keywords: 138). The two searches miss different questions, so both together come next.
- The user asked how the top 5 was chosen and if card sizes were tested with meaning search.
  Honest answer: neither was tested, so both were measured. Meaning search finds 44 of 61
  with 5 cards, 51 with 8 and 58 with 15; "5" was a leftover from the time of 450-word cards.
  200-word cards stay (49, 46 and 40 for the same reading). Proposed: read 8 cards (D058).
- Task 4.3, step 3: both searches joined by place (D059). Top 5: 48 of 61 (79%), one short of
  the 80% target; keywords 42, meaning 44. Top 8: 51, the same as meaning alone. 797 tests
  pass. No cost, no download. Number questions stay at 7 of 12, the weakest kind.
- Learned: other settings of the method give 49 (80%). They were not adopted, because they
  would be chosen by the same questions that give the score.
- Reranking models compared from their public pages, nothing downloaded: D060, proposed.
- Task 4.3, step 4: reranking tested and dropped (D060). `gte-reranker-modernbert-base` (599 MB,
  approved by the user) gave 42 of 61 in the top 5, the joined search 48, and took about 4
  seconds per question. A second try without section titles gave 43. Code and libraries
  removed, 797 tests pass, no cost. All four search steps are done; the 80% target is missed
  by one question (G28).
- Learned: a step that usually helps can hurt on our data. The rule set before the test made
  the decision easy.
- Task 4.4 planned (D061, proposed): the AI points to numbered sentences and code shows them,
  Claude Haiku writes, about $0.26 in all. Measured for free with Claude's token counter:
  about 4,400 tokens per question. Simple word rules sort only 52 of 75 report questions
  correctly, so sorting by Haiku is proposed. Nothing built or spent.

### December 30, 2026

- Task 4.4 plan changed at the user's request (D061, still proposed): one short, natural answer
  for every question, from the database, the report or both, instead of an answer with a
  separate "Proof" part. Sources stay as small numbers that open. Ten mixed test questions are
  added, so the expected cost goes from $0.26 to $0.32. Nothing built or spent.
- Task 4.4, step 1 done (D061): `reports/lines.py` numbers sentences, table rows and database
  figures; `reports/writer.py` asks for one short answer, checks every figure and puts in the
  source numbers. No AI used; nothing spent.
- Real tables broke the first version three times: ranges ("31%-67%") were read as headers,
  NVIDIA's debt table and its Data Center table lost their years. Found by looking at all
  1,017 table rows, not by the small examples. Table rows with a known year: 721 before, 776 after.
- The figure check was measured on our own answer key and on copies with mistakes (table in
  D061). It now also tells two years in one sentence apart, which the check of Milestone 3
  (`summary.py`) does not. Both share one function, `summary.match`.
- 10 mixed questions, five per company, with traps: a wrong assumption, a reason the report
  does not give, and two figures that differ between the report and our database (NVIDIA
  buybacks $9.7 billion in the text, $9,533 million in ours; dividend $0.16 before the split,
  $0.016 after). Code checks every expected answer with the real writer.
- 885 tests pass (797 before).
- The user asked if the check hurts the answers. Tested on 10 hand-written sentences for two
  real lines: the 6 with other words but the report's own numbers, or none, pass. The 4 others
  are stopped: "$7.545 billion", "$7.5 billion", "almost 30,000" and "three quarters". Stopping
  correct rounding is a real drawback for readers: new gap G31, fix proposed, not built.
- Rounding built (D062, G31 fixed): 61 of 61 correctly rounded amounts of our key pass, 116 of
  122 roundings that are one tenth off are stopped.
- Task 4.4, step 2: the first 10 real answers by Claude Haiku, $0.0109. Questions drawn by
  chance before any answer was seen. Judged by reading: 4 good, 5 with something missing or
  confusing, 1 wrong; no wrong number. `eval/runs/answers_first_10.md`.
- The wrong one is "What was NVIDIA Data Center revenue in fiscal 2024? and why did it grow so
  fast?": the figure is right, the reason is missing. One reason was on a card at place 10 (the
  AI reads 8); the other was read, but the AI did not dare to use it. New gaps G32, G33.
- The check stopped 2 of 12 tries, both for nothing: a line number in round brackets, and a
  figure repeated in the sentence on what is missing. Both fixed with tests; each had cost a
  second try, no answer was lost.
- 917 tests pass (885 before).
- Task 4.4, step 3: the grading rules were written first (D063). Then Claude Haiku answered the 75
  open questions with 12 cards and with 8, and the 13 rewordings with 12. Paid $0.2055. The
  runner now answers several questions at once: the 88 took 2 minutes, one by one it is about 9.
- Both answers to each question were graded without knowing which had 12 cards. 31 of 61 right with
  12 cards, 24 with 8. The pass mark is 45, so it is missed. All 14 "not in the report" are right.
- All 15 wrong answers say "the report doesn't say" about something it does say (new gap G34).
  Mostly the search did not find the card: 22 of the 30 answers that are not right lacked one.
- Rewordings: 5 of 13 right, against 8 in the first wording (new gap G35).
- The figure check stopped 12 of 88 first tries, 8 of them for nothing. 7 fixed with tests: a year
  in the name of a table row, "Note 16" and "Item 8", and figures in the closing sentence. The
  planted mistakes are caught as before (111 of 118 digits, 70 of 70 units, 16 of 20 years).
- Measured for free: a second search for the missing part would complete 6 of those 22 questions.
- 922 tests pass (917 before).
- Learned: the average "79% found in the top 5" looked good, but it counts a question when one
  right card is found. Many answers need two or three. All of them are in 12 cards for only 35 of 61.
- Task 4.4, step 3b (D064): Claude Haiku writes search words in the report's language, and the code
  searches again for what is missing. Tests first. Checked on the search alone before paying for
  answers: a right card in the top 5 for 55 of 61 questions (48 before).
- The answers: 42 of 58 right, 29 of the same 58 before. Paid $0.1569. The money limit stopped the
  run after 69 of 75 questions; the last 6 wait for the user's OK. Slower: 10.7 s, not 5.7 s.
- "How many people work at NVIDIA?" is answered now. New gaps G36 (the check stops right amounts
  due in later years) and G37 ("the lines" in an answer). 933 tests pass (922 before).
- The user approved the last 6 questions ($0.0182). All 75: 44 of 61 right, pass mark 45 missed by one.
  The 17 others sorted by cause (table in D064); new gaps G38 (points left out) and G39 (card not found).
- Repo check before the push: every file scanned for secrets, private data and broken links; the
  docs that describe the current state were compared with the code. README, ARCHITECTURE, PROJECT,
  QUESTIONS, GAPS and PROGRESS were behind and are updated. AUDIT and the old entries of
  DECISIONS and HISTORY were not read line by line. Free checks: 83 of 83 answers of the answer key
  unchanged, the saved demo answers still work. Task 4.3 closed: 55 of 61 (90%), G28 and G34 fixed.
- Agreed: the fixes for the 17 weak answers are in the plan (step 3c, tasks 4.5 and 4.6); the
  details are planned later.
