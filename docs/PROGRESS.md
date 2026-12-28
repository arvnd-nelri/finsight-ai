<!-- PROGRESS.md — current milestone and next tasks -->

# FinSight AI — Progress Tracker

## At a Glance

| | |
| --- | --- |
| **Current milestone** | 3 of 8 — Text-to-SQL |
| **Status** | In progress: tasks 3.1–3.11 done; 3.12 (fixing found mistakes) open |
| **Next step** | Proposed: close Milestone 3, keep its open points in `GAPS.md`, and plan Milestone 4 (RAG, "why" questions) |
| **Known gaps** | `docs/GAPS.md`: 22 open drawbacks, sorted by the milestone that should fix them. Read the matching section when a milestone starts and before it closes |
| **Blockers** | None. Claude key and $5 credit in place since Dec 27 |
| **Last updated** | December 28, 2026 |

## Milestone Overview

| # | Milestone | Status |
| --- | --- | --- |
| 1 | Project Setup | Done |
| 2 | Financial Data Collection & Database | Done |
| 3 | Text-to-SQL | In progress |
| 4 | RAG over SEC Filings | Not started |
| 5 | AI Agent & Evidence Verification | Not started |
| 6 | Evaluation & Improvement | Not started |
| 7 | Fine-Tuning & Model Comparison (optional) | Not started |
| 8 | Deployment & Presentation | Not started |

---

## Milestone 1 — Project Setup

**Goal:** Get a working development environment, an organized repository, and a
documentation system in place, so that every later milestone starts on a solid
foundation.

**Definition of done:** the environment runs, the project files are organized,
documentation can be updated locally and in Notion, and setup checks have
passed. No financial features are needed to finish this milestone.

### Tasks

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

---

## Milestone 2 — Financial Data Collection & Database

**Goal:** Build a trustworthy, reproducible ETL pipeline that turns SEC
EDGAR data into a database of verified financial facts, each linked to its
source filing.

**Definition of done:** a reproducible pipeline and a PostgreSQL database (D015)
with verified, provenance-linked data for the initial companies; basic
analytical SQL works.

### Tasks (proposed plan; adjust as work shows what fits)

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

---

## Milestone 3 — Text-to-SQL

**Goal:** let a user ask numerical financial questions in plain English and
get answers from the database, with figures, periods, units and sources.

**Definition of done:** a user can ask a small set of real financial
questions in plain English and get verified answers from the database.

### Tasks (approved Dec 20; adjust as work shows what fits)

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
| 3.12 | Fix the mistakes found by the open half and the 83's misreads | In progress | One at a time. (1) Conditions ("above 20%"): **done** (D043, `conditions.py`), open screens 4 of 4 right (1 of 4 before). "Last fiscal year" across companies uses each one's own newest year: **done** (Dec 27, found by the user). Corrections in the chat ("no, I meant..."): **done** for Claude Sonnet (D046, `conversation.py`). Short answer in plain words on top of the figures: **done** for Claude Sonnet (D047, `summary.py`). Pretend users, first round: **done** (D048): units, old periods and "why" fixed. Still to do: (2) EBITDA and EBITDA margin; (3) a company overview written by code; (4) keep the share in rankings, "did X change?" as first reported vs now, vague words ("growth" = revenue, "turns into profit" = net margin); (5) say which definition days payable/receivable use |

---

What was done day by day: `HISTORY.md`.
