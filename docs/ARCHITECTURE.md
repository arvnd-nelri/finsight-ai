<!-- ARCHITECTURE.md — how components connect -->

# FinSight AI — System Architecture

## Current Status

Updated December 30, 2026. Milestones 1 to 3 are done; Milestone 4 (RAG) is
in progress. Built: SEC download, metric
catalog, cleaning, validation gate, the PostgreSQL database for 15 companies
(D030), and the SQL tool: a chat page where Claude Sonnet writes the query
(D045, D050), code runs it safely, adds the sources and checks the short answer
(D047). A demo mode works with no AI (D051). For two reports (NVIDIA, Nike): storage, search and
checked answers from the text (D056-D064), run from a script. Not built yet: these answers
on the chat page, and the agent with its evidence checks. Known weak spots: `GAPS.md`.

## Planned High-Level System

```
User
  |
  v
AI Financial Agent
  |
  +-- SQL Tool --> Financial Database (PostgreSQL)
  |
  +-- RAG Tool --> SEC Financial Reports
  |
  v
Evidence Verification
  |
  v
Final Answer
```

This is a proposed architecture.
It may change during implementation.

## Technologies

Chosen so far (each with its decision):

| Technology | Used for | Decision |
| --- | --- | --- |
| Python 3.14, setuptools, pytest | Language, packaging, tests | D006 |
| httpx | SEC EDGAR downloads | D007 |
| TOML files in the package | Metric catalog, wrong tags, golden values | D010, D029 |
| PostgreSQL 18 + psycopg 3 | Financial database | D015 |
| Claude Sonnet 5.6 via the Anthropic API | The default model: writes the SQL, reads the chat, writes the short answer. Paid; can be switched off. Haiku 5.5 can be chosen but was never scored on SQL | D044, D045, D050 |
| Claude Haiku 5.5 | Writes search words and the answers from report text; about $0.002 a question | D061, D064 |
| PostgreSQL full-text words with the BM25 formula, and qwen3-embedding:0.6b in Ollama (639 MB, free, local) | Report search: by words and by meaning, joined by place | D057-D059 |
| Ollama 0.40 with Arctic-Text2SQL-R1-7B (Q4_K_M, 4.4 GB) | Free backup model on this laptop; converted from Snowflake's official files with llama.cpp | D034, D035 |
| Gemini API free tier | Another free choice; its daily limit is too low for full tests | D036 |
| Streamlit | The chat page; a custom front end is planned for Milestone 8 | task 3.9 |

The agent framework is not chosen yet.

## Repository Layout

The project uses the **src layout**: application code lives in a Python
package under `src/`, separate from tests, data, and docs.

### Current

```text
finsight-ai/
├── src/finsight/        Python package (the application)
│   ├── config.py        settings from env vars / ~/.config/finsight-ai/
│   ├── catalog/         metric catalog: metrics.toml, loader, coverage checks
│   └── ingestion/       sec.py: SEC EDGAR client and raw downloads;
│                        raw.py: read a company's files, joined if it has two SEC numbers (D049)
│                        annual.py, annual_checks.py: yearly (10-K) cleaning and problem report (task 2.4)
│                        quarterly.py: quarterly cleaning and add-up check (task 2.4q)
│                        splits.py: find stock splits, add split-adjusted defaults (D018)
│                        scale.py: share counts in the wrong scale: review, correct (D020)
│                        signs.py: numbers filed with the wrong sign: prove, reject, correct (D023)
│                        formulas.py: formulas the company's own figures contradict: reject (D026)
│                        pipeline.py: clean_company(), every cleaning step for one company
│   ├── validation/      data quality gate before the database (D016)
│   ├── db/              schema.sql (7 tables, 8 views) and the loader (D024, D028);
│   │                    reader.sql: the read-only user finsight_reader (D032);
│   │                    reports.sql: the report text, 3 tables (D056, D058)
│   ├── text_to_sql/     runner.py: run one AI-written query safely (task 3.1, D032);
│                        guide.md + guide.py: schema guide for the AI; examples.toml:
│                        20 teaching examples (task 3.4, D031); ask.py, models.py,
│                        prompt.py: question to rows (task 3.5); grade.py (task 3.6);
│                        answer.py: rows to a readable answer with sources (task 3.7, D037);
│                        followup.py: chat follow-ups to standalone questions (task 3.8, D039);
│                        conversation.py: the whole chat for a strong model, corrections (D046);
│                        summary.py: the short answer on top, checked by code (D047);
│                        answer.py also reads the query to find a percentage's unit (D048);
│                        chat.py: one chat turn, start to finish (task 3.9)
│   └── reports/         text.py: a report's HTML to lines, one per paragraph or table row,
│                        with headings, tables, pages and link targets;
│                        pieces.py: lines to pieces of up to 200 words (D056, D057);
│                        store.py: one report into the database;
│                        search.py: keyword search over the pieces (D057);
│                        meaning.py: meaning search with a local model (D058);
│                        both.py: the two joined by place (D059), for one or several search texts;
│                        search_score.py: is the right piece found?
│                        lines.py: numbers sentences, table rows and database figures (D061);
│                        writer.py: one short answer from both, checked by code (D061;
│                        not on the chat page yet);
│                        second_look.py: search words by the AI, and a second search for what is missing (D064);
│                        answer_run.py: many test questions within a money limit;
│                        questions.py: checks the report answer key (task 4.1, D054)
├── tests/               pytest tests, mirroring src/finsight/
├── eval/                test questions: questions.toml (question, reference SQL, answer),
│                        answer_key.json (frozen results; scripts/answer_key.py, D027);
│                        real_questions.toml, practice.toml, pretend_users.json;
│                        report_questions_open.json, report_questions_locked.json (D054, D055),
│                        real_people_needs.json: what real people asked, for Part B (D055),
│                        mixed_questions.json: 10 that need database and report,
│                        report_question_prompts.md: how they were made;
│                        runs/: saved test results (see runs/README.md)
├── demo/                replay.json: saved AI replies for the demo with no AI (D051)
├── data/                local data; raw/ and processed/ are git-ignored
├── scripts/             commands: download, clean, validate, load, ask, test, start.sh
├── .streamlit/          settings of the chat page
├── docs/                project documentation
├── .claude/             Claude Code hooks and settings
├── CLAUDE.md            instructions for the coding assistant
├── README.md            project overview and setup steps
└── pyproject.toml       package metadata, dependencies, pytest settings
```

### Planned growth (proposal; created only when each milestone starts)

| Path | Milestone | Purpose |
| --- | --- | --- |
| more of `src/finsight/reports/` | 4 | Sorting questions (database, report or both); report numbers and math |
| `src/finsight/agent/` | 5 | Tool orchestration and evidence checks |
| a custom front end | 8 | Replaces the Streamlit page (`scripts/app.py`) |
| `notebooks/` | as needed | Exploration only; real logic moves into `src/` |

Names and boundaries may change once real code shows what fits.

### Placement rules

- Reusable logic goes in `src/finsight/`, never only in a notebook or script.
- `scripts/` holds thin entry points that call code in `src/finsight/`.
- Each module in `src/finsight/` gets matching tests in `tests/`.
- Downloaded or generated data goes in `data/`, never committed.

## Implemented Components

### Raw SEC download (Milestone 2, task 2.1)

```text
scripts/download_sec_data.py  (thin CLI: CIKs in, file paths out)
        |
        |-- finsight.config.get_sec_user_agent()
        |       env var SEC_USER_AGENT, else ~/.config/finsight-ai/sec.env
        |
        v
finsight.ingestion.sec
  SecClient            httpx client: User-Agent header, 30 s timeout,
                       min 0.2 s between requests (SEC limit: 10/s)
  download_company_facts(cik)
        GET https://data.sec.gov/api/xbrl/companyfacts/CIK##########.json
        check: valid JSON, response CIK == requested CIK
        save:  data/raw/sec/companyfacts/CIK##########.json (unchanged)
               + .meta.json (source URL, UTC time, status, size, SHA-256)
        skip if already downloaded (unless --force)
```

Tests use `httpx.MockTransport`, so they never call the real SEC.

### Metric catalog (Milestone 2, task 2.3b)

```text
src/finsight/catalog/metrics.toml   40 metrics: our name -> label, statement,
                                    period type, unit, subtractable,
                                    may_be_absent, us-gaap tags (priority
                                    order), fallback formulas (ordered),
                                    coverage_pct
finsight.catalog.load_catalog()     reads the file, validates every entry
                                    and formula (CatalogError on a bad
                                    one), returns {name: Metric}
finsight.catalog.formula_terms()    "a - B + c" -> [(+1,a), (-1,B), (+1,c)]
```

```text
scripts/check_catalog_coverage.py  [--companies CIK ...] [--year] [--refresh]
        |
        |-- finsight.ingestion.sec.download_frame(tag, unit, period)
        |       GET https://data.sec.gov/api/xbrl/frames/us-gaap/{tag}/{unit}/{period}.json
        |       save: data/raw/sec/frames/us-gaap_{tag}_{unit}_{period}.json + .meta.json
        |       404 (no data): recorded in .meta.json only, returns None
        |
        v
finsight.catalog.coverage
  comparison_group()   non-financial companies (tag heuristics), assets >= $1B
  metric_coverage()    per metric: companies found by a tag / by tag or formula
  company_status()     one company's latest 10-K: tag / formula / missing
```

The catalog is the single list of what the pipeline collects. The cleaning
step (2.4) reads it to know which tags to keep and how to map them to our
metric names.

### Annual cleaning (Milestone 2, task 2.4)

```text
data/raw/sec/companyfacts/CIK##########.json  +  metrics.toml
        |
        v
finsight.ingestion.annual
  wanted_tags(catalog)     every tag used in tags or formulas -> (unit, period type)
  year_ends(facts)         fiscal year-end dates: each 10-K's own completed year,
                           then step back (ignores forecasts and side periods)
  fiscal_year(end)         label: year the period ends in (first week of
                           January -> the year before)
  annual_facts(facts, wanted)   step 1 (done): keep 10-K / 10-K/A entries that are
                                full-year totals (350-380 days) or balances on that
                                report's own balance-sheet dates (D014)
                                -> list[Fact] (tag, unit, start, end, value,
                                   accession number, form, filed date)
  map_to_metrics(facts, catalog)  step 2 (done): one MetricValue per metric,
                                period, and filing; first tag found = "reported",
                                else first complete formula from the same filing
                                = "derived"; records the tag or formula used
  mark_defaults(values)    step 3 (done): per metric and fiscal year, the most
                           recently filed version is_default=True; all kept
finsight.ingestion.annual_checks   step 4 (done): check_annual() -> list[Problem]
                           (level warning/info, check, subject, fiscal year,
                           detail); reports only, never changes values

scripts/clean_annual_data.py CIK ... [--table N] [--all]   runs the cleaning, prints a
                           summary, optionally the default values for the last N
                           years, and the problem report (writes nothing)
```

### Quarterly cleaning (Milestone 2, task 2.4q)

```text
finsight.ingestion.quarterly
  fiscal_quarter(end, year_ends)   -> (fiscal year, quarter 1-4)
  quarterly_facts(facts, wanted)   step 1 (done): 3-month periods (10-Q, 10-K),
                                   6/9-month year-to-date from 10-Qs, 10-Q
                                   quarter-end balances -> list[QuarterFact]
  name_quarterly(facts, catalog)   step 2 (done): our metric names (same rules as
                                   annual) -> versions per (metric, FY, quarter, months)
  build_quarters(named, catalog, annual)   reported 3-month values, else derived
                                   from year-to-date (Q4 = annual default - 9 months)
                                   -> list[QuarterValue] (kind, source, all filings)
  mark_quarter_defaults(values)    step 3 (done): per metric and fiscal quarter, the
                                   most recently filed version is_default=True
  quarters_add_up(values, annual, catalog)   default Q1+Q2+Q3+Q4 vs the default
                                   year, beyond 1% and rounding -> list[Problem]
                                   (warning); reports only

scripts/clean_quarterly_data.py CIK ... [--year FY] [--all]   runs annual + quarterly
                                   cleaning, prints a summary, optionally one year by
                                   quarter, and the add-up warnings (writes nothing)
```

### Validation gate (Milestone 2, task 2.5, D016)

Cleaned data enters the database only if it passes. Every check compares our
values with independent evidence (raw SEC entry, another version, an
accounting rule, a value from the filed statements).

```text
raw company facts --> finsight.ingestion.pipeline.clean_company() --> CleanedCompany
                      (annual facts + values, quarterly facts + named versions + quarters)
                          |
                          v
finsight.validation.validate(company, catalog) --> GateResult (passed = no open errors)
  checks.py      error checks: one default, filing consistent, traceable to raw,
                 never negative, sign flip, sign correction traceable, chosen tag too small, quarter from
                 another period, derived quarter same era, period dates, mixed
                 basis (stock splits, scale), diluted vs basic, balance sheet
                 balances, inconsistent duplicate, golden values, formula
                 contradicted by the company's own figures (D026)
                 warning checks: quarters add up, 10-K quarter differs from 10-Q,
                 derivation differs from reported, versions differ in scale,
                 accounting rules (gross profit, EPS), sudden jumps, annual report
  golden.toml    values read from filed statements (2,180: 10-Ks, Q1 10-Qs and Exxon's Q2-Q3 2026 10-Qs; all 15 companies)
  exceptions.toml  reviewed findings accepted with a reason (1: Exxon FY2013 Q4)

src/finsight/catalog/wrong_tags.toml (+ wrong_tags.py)   tags a company used for the
                 wrong number, with evidence, optionally per period (D029); map_to_metrics passes them over,
                 or keeps the value rejected if nothing else gives the metric

scripts/fetch_scale_evidence.py CIK ... | --downloaded   downloads only the filed
                 statements the scale review asks for (data/raw/sec/filings/)
scripts/validate_data.py CIK ... | --downloaded [--all]   prints PASS/FAIL per company;
                 exit code 1 if any company fails (the loader will refuse those)
```

### Database (Milestone 2, task 2.5, D015, D024)

```text
CleanedCompany + GateResult --> finsight.db.load_company() --> PostgreSQL `finsight`
                                (refuses a company that fails the gate; one
                                transaction: replace, verify, then commit)

metric_values   every version of every number, with a status
  -> companies, metrics            who (with ticker, short name, aliases,
                                   download date: catalog/companies.toml), what
value_sources   receipt lines (sign, amount, as filed) -> metric_values, filings
problems        warnings and accepted errors -> metric_values
missing_reasons checked reasons for missing annual values (companies.toml)
views           annual_values, quarterly_values (used values only, with
                ticker and calendar year / quarter);
                value_history (every version); first_reported (earliest
                non-rejected version);
                annual_wide, quarterly_wide (one row per company and period,
                one column per metric; generated from the catalog);
                company_coverage (years, latest period, download date);
                missing_values (every gap, with its reason or "not checked")

scripts/load_database.py CIK ... | --downloaded [--rebuild]
```

### Report text (Milestone 4, task 4.2, D056)

```text
data/raw/sec/filings/CIK.../<report number>/*.htm + .meta.json
        |
        v
finsight.reports.store.load_report(conn, folder)     one transaction per report
  checksum and company checked           -> ReportError, nothing stored
  text.about()        company, year, year end, as tagged on the cover
  text.read_lines()   lines with heading, table, page, link target
  pieces.cut()        pieces of up to 200 words; tables whole
        |
        v
reports         one row per report (accn); cik as in companies, no foreign key
report_pieces   piece number, item, headings, page, url, words, has_table, content

scripts/load_reports.py <report number> ...

question + report number
        |
        v
finsight.reports.search.search(conn, question, accn, limit=5)   BM25 in one SQL query
  -> Found(piece, score, item, headings, page, url, content), best first

finsight.reports.meaning (needs Ollama with qwen3-embedding:0.6b)
  add_vectors(conn)                                pieces -> report_vectors (scripts/embed_reports.py)
  search_meaning(conn, question, accn, limit=5)    -> Found, closest meaning first; MeaningError
                                                      if Ollama, the model or a vector is missing

finsight.reports.both.search_both(conn, question, accn, limit=5)
  -> Found, both lists joined by place; score is the joined one; same MeaningError

finsight.reports.lines                            from_pieces(pieces), from_figures(answer)
  -> SourceLine(id "2.5" or "D1", text, cells, context, ...); a table figure's cell has the unit
     and year of its header
finsight.reports.writer.write(question, model, figures, pieces, report, typed="")
  figures: text_to_sql Answer or None; pieces: Found; model: any of models.py (Haiku in the tests)
  -> Written(text with [1] marks, found fully|partly|no, sources, problem, passages, missing, search, read, seconds, cost)
     figures checked with text_to_sql.summary.match, large amounts may be rounded (D062);
     one retry; then problem and passages, no text
finsight.reports.answer_run.run(questions, model, material, limit, path, workers=1, look_again=False, pieces=12)
  -> one saved row per question, `workers` at a time; stops before `limit` dollars could be passed
finsight.reports.second_look.answer(question, model, figures, find, report, typed="")   (D064)
  -> Looked(written, searches, pieces): AI search words -> both.search_many -> write -> search for what is missing -> write

scripts/answer_reports.py --ids NV07 ... | --all [--reworded] [--look-again] --limit DOLLARS [--pieces 12] [--at-once 6] [--save FILE] [--prompt]
  paid; open questions only; never overwrites a saved run

scripts/score_search.py [--by keywords|meaning|both] [--sizes 200 450 800] [--save FILE]   open questions only
```

### Safe query runner (Milestone 3, task 3.1, D032)

```text
SQL text (written by the AI, or by form_sql.py)
        |
        v
finsight.text_to_sql.runner.run_query(sql, conn=None, max_rows=1000, timeout_seconds=5)
  check_query()   layer 4: one statement, SELECT or WITH (strings and
                  comments ignored), final ";" dropped -> QueryRejected
  connect         as finsight_reader (READER_DATABASE_URL, else DATABASE_URL
                  with the user changed)                       layer 1
  transaction     SET TRANSACTION READ ONLY                    layer 2
                  statement_timeout for this query only         layer 3
  server cursor   fetch max_rows + 1, so `truncated` is known   layer 3
        |
        v
QueryResult(columns, rows (exact Decimals), truncated, seconds)
or QueryFailed("<database message>" / "stopped after 5 s (time limit)")

src/finsight/db/reader.sql (via finsight.db.create_reader, scripts/create_reader.py)
  finsight_reader: LOGIN, SELECT on every table and view in public (also
  future ones: default privileges), no CREATE, no TEMPORARY, read-only by
  default, 5 s statement timeout, 10 connections
```

### Schema guide and teaching examples (Milestone 3, task 3.4, D031)

```text
guide.md (hand-written rules, {companies} and {metrics} placeholders)
  + companies table   from companies + company_coverage (reader connection)
  + metrics table     from the catalog (load_catalog)
        |
        v
finsight.text_to_sql.guide.build_guide(conn) -> one text (~3,100 tokens),
  unchanged until the data change, so the model API can cache it

examples.toml -> load_examples() -> Example(id, question, teaches, note, sql, check)
  sql empty = the data cannot answer it
  near_copies(examples, test questions) must be empty (tests/text_to_sql/test_examples.py)
```

### Question to rows: the model layer (Milestone 3, task 3.5, D034, D035)

```text
typed question (+ earlier questions in the chat)
   |
   v
rewrite(question, history, model, companies)     text_to_sql/followup.py (task 3.8, D039)
   code decides: earlier questions exist and the new one names no company,
   starts like a follow-up ("and", "what about") or points back ("it", "that")
   -> one model call rewrites it ("And 2023?" -> "What was Apple's revenue in fiscal 2023?");
   otherwise, or if the reply is not a usable question, the typed question is kept
   |
   v
ask_form(question, model, conn)                  text_to_sql/form.py   (task 3.10, D041; not for Claude Sonnet, which writes the SQL: D045)
   model.reply(form_prompt, question, schema) -> a form as JSON: companies, figures,
      divide_by, task, period, years, quarters, answerable, asks_why
   check_form: the question's own words win over the form (names.py): companies, years,
      quarter, "last N years", named ratios; questions we never answer are refused here
      conditions_in(question)                    text_to_sql/conditions.py (task 3.12, D043):
      "net margin above 20%" -> net_margin > 0.2; used when the question picks companies;
      one that cannot be read is asked back, never dropped. The model is not told about them
   build_sql(form)                               text_to_sql/form_sql.py: code writes the SQL
      from fixed lists of tickers, stored metrics and CALCULATED ratios; with conditions,
      the figures of every company are wrapped in a WHERE that keeps those that pass
   run_query(SQL) as finsight_reader -> rows -> answer.py, with notes on what was assumed
   |
   |  the question does not fit the form ("other", or no query for it): free SQL
   v
ask(question, model, conn, max_retries)          text_to_sql/ask.py
   system prompt = guide + 20 examples + reply rules   (prompt.system_prompt)
   model.reply(system, question) -> Reply(text, model, seconds, tokens)
   read_reply(text) -> SQL, or NO_QUERY reason          (prompt.read_reply)
   run_query(SQL) as finsight_reader                    (runner.py)
   |
   v
   a failed try (no SQL, rejected, database error) goes back to the model with
   the failed query and the database's message: 1 retry in the app (APP_RETRIES),
   none in the bake-off (task 3.8, D038); empty results are not retried
   a refusal gets one second look (refusal.py, D040): if code finds one of our companies,
   a stored figure and covered years in the question, the model is asked again with
   "Note: our data has ... (metric, ticker, years)" before the question
   |
   v
Attempt(question, reply, sql, result | no_query_reason | error, earlier failed tries)

models.get_model(FINSIGHT_MODEL, else DEFAULT_CHOICE = Claude Sonnet, D050):
  ollama:<name>   OllamaModel   local, free (laptop = ollama:arctic-text2sql)
  gemini:<model>  GeminiModel   Gemini API free tier over HTTPS (default gemini-3.8-flash,
                                key: GEMINI_API_KEY or ~/.config/finsight-ai/gemini.env; D036)
  replay          ReplayModel   saved replies from demo/replay.json, no AI; found by what the user typed (D051)
  claude:<model>                the Claude API, paid per use, optional package (D044; sonnet = claude-sonnet-5-6)
  Recorder(model) + save_turn keep real replies for replay mode (scripts/record_demo.py; --check plays them back)
```

### The chat page (Milestone 3, task 3.9)

```text
scripts/start.sh          checks the database (read-only user) and Ollama, then:
streamlit run scripts/app.py   http://localhost:8501, this computer only (.streamlit/config.toml)
   sidebar: AI model (Claude Sonnet first; Haiku, laptop AI, Gemini free tier, replay), New chat
   each question -> run_turn(typed, earlier turns, model, conn, system)   text_to_sql/chat.py
                      Claude Sonnet: chat_prompt (conversation.py, D046) -> ask with 1 retry (ask.py)
                      other models:  rewrite (followup.py) -> ask_form (form.py)
                      both:          -> build_answer (answer.py), or the AI's question back to the user
                      Claude Sonnet: -> add_summary (summary.py, D047): short answer, every number checked
                    -> the answer (figures, sources as links, notes, "as of")
                    -> "How this was answered": rewritten question, SQL, failed try, model, time
   model or setup problems become an error answer, not a crash
```

### Rows to an answer (Milestone 3, task 3.7, D037)

```text
Attempt
   |
   v
build_answer(attempt, Lookup(conn), typed)       text_to_sql/answer.py
   no query  -> "cannot answer" + the model's reason
   error     -> "something went wrong" (after the retry, D038)
   no rows   -> "no figures found" (never zero), then for the companies the question
                names and the metrics the SQL names: the reason for the asked year
                (missing_values), what the filing shows, and the latest year we have
                ("the latest ... in our data is fiscal 2011: $71 million [1]") (task 3.8)
   rows      -> for each decimal in the first 25 rows:
                  company = row's ticker/short_name/company, else the one company
                            the question names, else none (then nothing is traced)
                  trace: metric_values with the same value (also x1e6, x1e9),
                         company, fiscal year, period, period end; the 'used'
                         version beats older copies, FY beats the same Q4 balance;
                         ambiguous -> no source; then value_sources -> filings
                  traced   -> formatted by the metric's unit + [n] source marks
                  untraced -> "calculated by the query" (percent / dollars by name)
                  NULL     -> "not available (reason from missing_values)", plus notes:
                              what the filing shows, and the latest year we have (task 3.8)
                one row -> title (company | period) + bullet lines; more -> a table
                notes (calculated, split-adjusted, older version, derived Q4),
                sources [n] (form, filed, URL), "Data as of" from company_coverage
   |
   v
Answer.to_text()    (scripts/ask.py prints it; --rows also shows the raw rows)
```

## Architecture Changes

Recorded as decisions in `DECISIONS.md`. The largest so far: the form design
(D041), and Claude Sonnet writing the SQL itself (D045).
