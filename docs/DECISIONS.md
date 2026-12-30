<!-- DECISIONS.md — every choice: why, the alternatives, the trade-offs -->

# FinSight AI — Technical Decisions

This document records important
project decisions and their reasons.

## What Each Decision Records

New decisions should include:

- Date
- Decision
- Reason
- Alternatives considered
- Trade-offs
- Status

## Decision Log

### D001 — Incremental Development

Date: November 21, 2026

Decision:
Build FinSight AI incrementally,
following the eight project milestones.

Reason:
Focus on small working features,
understand each component, and avoid
unnecessary complexity.

Alternatives:
Implement the complete system upfront.

Status: Accepted

### D002 — Short CLAUDE.md, Other Docs Read on Demand

Date: November 22, 2026

Decision:
Keep `CLAUDE.md` to a short summary and rules. Read `docs/PROGRESS.md`
each session; read `PROJECT.md`, `ARCHITECTURE.md`, `DECISIONS.md`, and
`NOTION.md` only when the task needs them.

Reason:
`CLAUDE.md` loads into every session, so long content costs tokens
even on small tasks. Detail stays available when it matters.

Alternatives:
Import `PROJECT.md` into `CLAUDE.md` (~7–8k tokens every session).

Trade-offs:
The assistant must judge when a long doc is needed.

Status: Accepted

### D003 — Notion Organized by Milestone, Synced Automatically

Date: November 22, 2026

Decision:
Notion holds an overview page plus one page per milestone, written for a
human reader, not mirroring local files. It is updated in the same turn as
meaningful work, enforced by a `CLAUDE.md` rule plus a Stop hook.

Reason:
Notion should let someone understand the project well enough for
interviews without reading the code, and nothing should go undocumented.

Alternatives:
Mirror local Markdown files in Notion (tried first, dropped).
Instruction-only sync without a hook.

Trade-offs:
Each update costs tokens. The hook can only remind; content quality
still depends on the assistant.

Status: Accepted

### D004 — Git With a GitHub Remote Over SSH

Date: November 22, 2026

Decision:
Use Git on a single `main` branch, with a GitHub repository as the remote
(`origin`), connected over SSH. `.gitignore` is written before the first
commit and the staged files are scanned for secrets before pushing.

Reason:
Gives a full history and an off-machine backup. SSH reuses the existing
key and needs no token typed on each push.

Alternatives:
HTTPS with a personal access token. Feature branches and pull requests
(heavier than needed for a solo project at this stage).

Trade-offs:
Committing straight to `main` is simple but has no review step.
Revisit if the project gains collaborators or CI.

Status: Accepted

### D005 — src Layout, Folders Created Only When Needed

Date: November 22, 2026

Decision:
Put application code in a package at `src/finsight/`, with `tests/`,
`data/`, `scripts/`, and `docs/` alongside. Create sub-packages only when
the milestone that needs them starts; list the planned ones in
`ARCHITECTURE.md`.

Reason:
The src layout forces tests to import the installed package, which
catches packaging mistakes early. Creating folders on demand avoids empty
placeholders that guess at an architecture not yet designed.

Alternatives:
Flat layout (`finsight/` at the repo root): simpler, but tests can
silently import local files instead of the installed package.
Creating every planned folder now.

Trade-offs:
The src layout needs the package installed (`pip install -e .`) before
tests can import it.

Status: Accepted

### D006 — pyproject.toml With setuptools, pytest for Tests

Date: November 23, 2026

Decision:
Describe the project in a single `pyproject.toml`: setuptools as the build
backend, Python >= 3.12, runtime dependencies added only when a milestone
needs them, and development tools (pytest) in a `dev` optional-dependency
group. Install with `pip install -e ".[dev]"`. Use pytest for all tests.

Reason:
`pyproject.toml` is the current Python standard: one file holds metadata,
dependencies, and tool settings. setuptools is the most widely used and
documented backend. Editable install lets code changes take effect without
reinstalling. pytest is the de facto Python test tool.

Alternatives:
`requirements.txt` only (no package metadata; does not make `finsight`
importable). uv or Poetry (faster or richer, but extra tools to learn now).
hatchling backend (fine, but less familiar). unittest (built in, more verbose).

Trade-offs:
No lock file yet, so exact library versions are not pinned. Revisit
(e.g. `pip freeze` or uv) once real dependencies arrive in Milestone 2.

Status: Accepted

### D007 — Fetch SEC Data Directly With httpx

Date: November 23, 2026

Decision:
Download SEC EDGAR data by calling the `data.sec.gov` JSON API directly,
using the httpx library. Save each response unchanged in `data/raw/` with a
metadata file (source URL, UTC time, size, SHA-256). Read the required
User-Agent (name and email) from the `SEC_USER_AGENT` environment variable
or `~/.config/finsight-ai/sec.env`, never from the repository. Wait at least
0.2 s between requests (SEC limit: 10 per second).

Reason:
Direct calls keep every step visible and explainable, which is the point of
this milestone, with one small dependency. httpx has timeouts on by default
and a mock transport for network-free tests; its API mirrors `requests`.

Alternatives:
An SEC library such as `edgartools` (faster start, but hides the data
handling). Bulk `companyfacts.zip` (suits thousands of companies, overkill
for a few). `requests` instead of httpx (equally simple; no built-in mock
transport, no default timeout).

Trade-offs:
We write and maintain the parsing and cleaning logic ourselves.
Revisit the bulk download if the company list grows large.

Status: Accepted

### D008 — Keep Every Reported Version; Default to the Latest Annual Report

Date: November 25, 2026

Decision:
Store one row per company, metric, fiscal period, and source filing, so
every reported version of a number is kept with its accession number and
filing date. The default value is the one from the most recently filed annual
report (`10-K` or `10-K/A`). Revenue is the union of three tags
(`RevenueFromContractWithCustomerExcludingAssessedTax`, `SalesRevenueNet`,
`Revenues`) under the same rule; if one filing reports the same period under
two tags, that order is the tie-break.

Reason:
Microsoft restated FY2016 and FY2017 (e.g. FY2016 net income 16,798,000,000
in the FY2016 10-K, 20,539,000,000 in the FY2018 10-K; raw SEC values, not
yet validated). The latest version uses the same accounting rules across
years, so trends compare like with like, while the kept originals let answers
say a value was restated and cite both filings.

Alternatives:
Latest value only (simpler, but loses the restatement history). Originally
reported value only (mixes accounting standards across years, so trends
mislead).

Trade-offs:
More rows and a slightly more complex schema; queries must pick the default
version explicitly.

Status: Accepted

### D009 — Non-Financial Companies First; Banks and Insurers Later

Date: November 25, 2026

Decision:
The initial company list (about 10, final at task 2.9) contains only
non-financial companies. Banks and insurers are a planned extension.
(Final list: 15 companies, D030.)

Reason:
Banks and insurers report differently (loans, deposits, interest income;
no cost of revenue or inventory), so the draft 40-metric catalog does not
fit them. One shared catalog keeps cleaning, validation, and tests simpler
while Milestone 2 is still being built.

Alternatives:
Include one bank now (wider coverage, but about 8 extra bank-specific
metrics plus their own cleaning and checks during the first data milestone).

Trade-offs:
FinSight AI cannot answer questions about banks or insurers until the
extension is built. Adding them later also tests that the catalog is easy
to extend.

Status: Accepted

### D010 — Metric Catalog as a TOML File Inside the Package

Date: November 25, 2026

Decision:
Store the metric catalog in `src/finsight/catalog/metrics.toml`, read with
Python's built-in `tomllib` and validated by `finsight.catalog.load_catalog()`.

Reason:
The catalog is data, not logic: it should be easy to read and edit like a
table, with comments for evidence. TOML is readable, supports comments, and
needs no extra dependency. Validation on load turns typos into clear errors.

Alternatives:
A Python dictionary in a module (works, but harder to read for
non-programmers and mixes data with code). YAML (similar readability, but
needs a third-party library and has surprising type rules).

Trade-offs:
TOML is read-only in the standard library; the file is edited by hand.

Status: Accepted

### D011 — Catalog Tags Must Mean the Same Thing; Gaps Use Formulas or "May Be Absent"

Date: November 25, 2026

Decision:
A tag joins a metric only if it means the same thing. Where companies
report a metric in parts, a fallback formula combines same-meaning parts
(e.g. SG&A = sales and marketing + general and administrative). Where many
companies legitimately do not report a metric (no cost-of-revenue line, no
debt), it is marked `may_be_absent` instead of being forced.

Reason:
A broader tag raises coverage but silently changes the number's meaning
(payables including accrued liabilities; net interest instead of interest
expense). A wrong number with a citation is worse than an honest gap.

Alternatives:
Accept broader tags to maximise coverage (more answers, some subtly wrong).
Accept only the single most common tag (simple, but misses Microsoft's SG&A).

Trade-offs:
Lower measured coverage for some metrics; answers say "not reported" more
often. Formulas need validation and are labelled derived.

Status: Accepted

### D012 — Store Standardized Building-Block Metrics Under Our Own Names

Date: November 25, 2026

Decision:
The database stores a fixed set of 40 building-block metrics for every
company (the metric catalog), under our own names such as `revenue` and
`total_liabilities`, never raw SEC tags. Ratios (margins, EBITDA, current
ratio) are computed from them, not stored. Each value is labelled reported,
derived (from a formula), not applicable, or missing, and keeps its source.

Reason:
Companies tag the same item differently and change tags over time, so raw
tags cannot be compared across companies or years. Forty metrics chosen
from what 10-K/10-Q readers ask cover most numeric questions; explanations
and segment figures come from the filing text (Milestone 4).

Alternatives:
A few metrics only (too narrow for a graduate project). Every tag a company
reports (thousands, inconsistent across companies, hard for Text-to-SQL).

Trade-offs:
The catalog needs maintenance as the taxonomy changes; custom tags are
invisible in company facts; banks and insurers need their own set (D009).

Status: Accepted

### D013 — Keep Every Year the SEC Has

Date: November 26, 2026

Decision:
Clean and store every fiscal year available in a company's SEC data (for
Microsoft, year-ends 2007–2026), with no year limit in the cleaning code.

Reason:
The raw file is already downloaded, so older years cost nothing extra and
allow long-trend questions. Gaps in older years show up in the cleaning
report rather than being hidden by a cut-off.

Alternatives:
Last 10 years only (tidier and covers most questions, but discards data
already in hand).

Trade-offs:
Older years have fewer detailed tags (SEC machine-readable data starts
around 2009), so more values are "not reported". The app can still limit
what it shows later.

Status: Accepted

### D014 — Balances Only From the Balance Sheet; Narrower Items Only Inside Formulas

Date: November 26, 2026

Decision:
1. A year-end balance is taken from an annual report only for the two dates
   on its balance sheet (its own year-end and the previous one), not from
   side tables that repeat older balances (equity statement, start of the
   cash-flow statement).
2. A tag that means less than the metric (a part, or a narrower item) may
   appear only inside a formula, never as a stand-alone fallback tag. Total
   equity is equity without minority owners; lease liabilities, short-term
   debt, and intangible assets use their total, else their parts added up.
3. In such a sum, a part missing from that report's own balance sheet is
   taken as zero (e.g. no commercial paper), and the result is labelled
   derived.

Reason:
The task 2.4 problem report showed metrics changing meaning between years:
Walmart's equity included minority owners for FY2017–2024 (taken from later
reports' equity statements) but not for FY2025–2026; Walmart's lease
liabilities were only the long-term part for FY2020–2025. Rule 1 cost about
four balance values per company, almost all in the oldest one or two years.
Formula checks on 15 companies: equity 229 of 229 agree, intangibles 63 of
63, leases 94 of 98 (Oracle rounds its parts).

Alternatives:
Keep narrower tags as fallbacks (more values, but series that silently mix
meanings). Strict totals only (J&J would have no equity; most companies no
short-term debt).

Trade-offs:
Rule 3 is an assumption that holds only when every balance-sheet line is
tagged; Microsoft's intangibles and short-term debt depend on it, so task 2.6
checks them against the 10-K. Depreciation and amortization has no safe
formula, so companies whose cash-flow line is a custom tag (Microsoft, IBM,
Oracle, Alphabet) have no value. Coverage: short-term debt 63.0% → 56.6%,
lease liabilities 88.3% → 86.6%, D&A 91.2% → 79.9%.

Status: Accepted

### D015 — PostgreSQL for the Financial Database

Date: December 9, 2026

Decision:
Store the cleaned financial data in PostgreSQL, run locally on the
development Mac first. Connection settings live outside the repo
(`~/.config/finsight-ai/`).

Reason:
- Industry standard: the user wants to learn the database most used in jobs.
- Portable: every major cloud offers managed PostgreSQL (Google Cloud SQL,
  AWS RDS, Azure Database for PostgreSQL, Supabase, Neon), so deployment
  (Milestone 8) is not tied to one provider.
- Safety for Text-to-SQL (Milestone 3): a read-only database user with
  limited permissions can run the SQL an AI writes.

Alternatives:
DuckDB (the earlier candidate: one local file, no server, built for
analysis; no managed service on the big clouds, only coarse read-only
mode). SQLite (simple file, weaker for analysis queries).

Trade-offs:
A server must be installed and running, also for the database tests; one
more setting to keep outside the repo; managed cloud PostgreSQL has a monthly
cost unless a free tier is used. The data is small (thousands of rows per
company), so speed is not a factor either way.

Status: Accepted

### D016 — Validation Gate Before the Database

Date: December 12, 2026

Decision:
Cleaned data is loaded into the database only after it passes a validation
gate (`finsight.validation`, `scripts/validate_data.py`), run per company:
1. **Errors** (cannot be true: untraceable value, impossible negative, wrong
   sign, value from another period, version-mixed derived value, golden value
   mismatch) block the company until fixed or reviewed.
2. **Warnings** (real-world reporting differences such as restatements)
   never block.
3. A reviewed finding can be accepted in `exceptions.toml`, only with a
   written reason.
4. **Golden values** (`golden.toml`) are numbers read from the filed
   statements; any change in them fails the gate.
5. Checks use independent evidence, never the calculation they check.

Reason:
The data audit (docs/AUDIT.md) found bugs that passed our earlier checks
(the add-up check is blind to wrong derived Q4 values). Accuracy is the core
promise of FinSight AI, so wrong numbers must be stopped before they reach
answers.

Alternatives:
A data-quality library (Great Expectations, Pandera): more features, but a
new dependency and our checks need SEC-specific logic (filings, versions).
SQL checks after loading (dbt style): useful later, but bad rows would
already be in the database.

Trade-offs:
Errors must be resolved or reviewed one by one; the accepted-exceptions list
needs care so it does not hide real problems. Every check is unit-tested on
made-up data so the gate itself can be trusted.

Status: Accepted

## D017 — Derived Quarters Use Same-Era Inputs

Date: December 12, 2026

Decision:
A derived quarter (Q2 = 6 months − Q1, Q3 = 9 − 6 months, Q4 = year −
9 months) subtracts two totals from the same era: the latest shorter total
and the first longer total filed on or after it. If none was filed after
it, the latest longer total and the latest shorter one filed by then.

Reason:
Taking the latest version of each input (D008 applied per input) mixed an
old 9-month figure with a year restated years later, which put whole
restatements into one quarter (IBM FY2019 Q4 cost of revenue −3.8B; 178
gate errors, bug I1).

Alternatives:
Latest of each input (old rule): simple, but wrong after restatements.
Both inputs from one filing: cleanest, but a 10-Q never holds the full
year and rarely the previous year-to-date total, so most quarters could
not be derived.

Trade-offs:
Quarters now agree with the year of their own era, which can differ from
the default (latest) year after a restatement; the "quarters do not add
up" warning reports those cases (I5).

Status: Accepted

## D018 — Stock Splits: Keep the Original, Add an Adjusted Default

Date: December 12, 2026

Decision:
Find stock splits in the data (versions of share counts or EPS for the
same period that differ by a simple factor, in at least 2 periods). For
every per-share value or share count whose default was filed before a
split, keep the original as filed and add a split-adjusted version on
today's basis (EPS and dividends per share divided, share counts
multiplied; several splits multiply). The adjusted version is the default
and names the split in its source. Dollar amounts never change.

Reason:
Defaults come from different reports, so a series mixed pre- and
post-split values (Amazon diluted EPS FY2019 23.01 next to FY2020 2.09),
which makes growth and comparisons wrong (159 gate errors, bug I12).

Alternatives:
A. Replace old values with adjusted ones: comparisons work, but the filed
number is lost and cannot be cited.
B. Keep values as filed with a "pre-split" label: every query and chart
would have to handle splits itself.
Split list from the SEC tag StockholdersEquityNoteStockSplitConversionRatio1
or a hand-made table: the tag is missing for many filers; a table needs
upkeep. Detection from the versions works for all 10 splits found.

Trade-offs:
The adjusted default is calculated, not printed in the old report; its
source says how. Split dates are known only as a window between two
filings; a value filed inside that window would not be adjusted, and the
gate's mixed-basis check would catch it.

Status: Accepted

## D019 — Quarterly Defaults: Trust Levels, the Quarter's Own 10-Q First

Date: December 12, 2026

Decision:
Each quarterly version gets a trust level; the default is the most
trusted, then the latest filed (D008 within a level):
3 = a 10-Q value (including later 10-Q comparatives, which carry
restatements), or a 10-K quarterly-table value that differs from the 10-Q
and is confirmed by another filing (a verified correction);
2 = any other 10-K table value (the fallback when there is no 10-Q, and
the reported Q4);
1 = a derived value (same-era year-to-date subtraction, D017);
0 = a 10-K table value with evidence of a filer error: it equals another
period's number (a neighbouring year, another quarter in the same filing,
or the full year) and disagrees with an independent figure for its own
period (the 10-Q or the same-era subtraction). Equal to the full year is
fine when the other quarters are about zero.
All versions are kept, each with a note on its trust level. A trust-0
value is never the default, even when nothing else exists: the quarter
stays empty and the gate reports it as unresolved for a person to review.

Reason:
"Latest filed wins" let 10-K quarterly tables (unaudited, filed months
later) override 10-Qs, and those tables contain filer errors: Amazon's
FY2012 10-K swapped two years, AT&T's FY2019 10-K repeated 2018 under 2017,
Oracle tagged its full year as Q4 (26 gate errors, bug I2).

Alternatives:
A plain rule "10-Q always wins, 10-K only for Q4": simpler, but drops
verified corrections and would accept Oracle-style Q4 errors.
Keep "latest wins" and reject only values that copy another period: a
typo that copies nothing would still win over the 10-Q.
Ignore 10-K quarterly tables: loses about 10 years of reported Q4 values.

Trade-offs:
More logic than one rule; every rejection needs two pieces of evidence, so
a filer error with no independent figure for its period stays in use (the
gate still reports it).

Status: Accepted

## D020 — Share Counts in the Wrong Scale: Filed Copy, Then Statement, Then Two Checks

Date: December 12, 2026

Decision:
Review every as-filed share count for scale errors (thousands or millions
tagged as units). Evidence, none of it our own output: the EPS check (net
income / shares vs the reported EPS of the same filing and period; basic
with basic, diluted with diluted; ±$0.005 rounding + 3% scope), history
(EPS-checked neighbouring periods on today's split basis), a sibling copy
about 1,000x larger, and the scale printed in the filed statement.
1. A correct filed copy of the same period wins; the wrong copy is never
   used (needs two pieces of evidence).
2. Else the filed statement's scale ("in thousands") decides, unless the
   EPS check contradicts it.
3. Else the EPS check and history must give the same factor.
4. Else the period stays empty and the gate reports it as unresolved.
Corrections are new versions (kind "rescaled", factor and method in the
source) with a full record (original, corrected, factor, method,
evidence); originals are kept. Scale is fixed before stock splits are
adjusted; split detection ignores jumps of about 1,000x and anything above
100x, so no factor is applied twice.

Reason:
NVIDIA (2010-2011) and AT&T (2010) tagged printed share counts in
thousands or millions as full counts (548,126 for 548 million), and newer
wrong copies became defaults (16 gate errors, bug I13).

Alternatives:
A. Multiply by 1,000 whenever a value looks small: a guess without proof.
B. Use only correct filed copies, leave the rest empty: 5 periods
   (NVIDIA FY2008, FY2009, FY2010 Q1; AT&T FY2009 Q2, Q3) would stay empty
   although their statements state the scale.
D. A hand-made correction list: explicit, but every new company needs
   manual work.

Trade-offs:
Needs the filed statements downloaded (a small, targeted fetch). Only
share counts are corrected; dollar amounts in the wrong scale are left to
the gate. The statement reader is text-based and refuses to answer when
places disagree.

Status: Accepted

## D021 — A Total Is Never Smaller Than Its Part (Tag Choice)

Date: December 15, 2026

Decision:
When the catalog's first tag for a metric is a broader total and the same
filing gives it a smaller value than a tag the US-GAAP taxonomy defines as
a part of it, for the same period, that tag is not the total there: pass it
over, use the next catalog tag, and record why (`note` on the value). The
pairs live in `annual.PART_TAGS`; for now one pair:
ResearchAndDevelopmentExpense ⊇ ResearchAndDevelopmentExpenseExcludingAcquiredInProcessCost.
Applies to annual and quarterly values (both use `map_to_metrics`).

Extended Dec 16 (bug I14): the rule also applies to formula inputs. If an
input tag is smaller than its part, that formula is skipped and the next
one is tried. Second pair:
StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest ⊇
StockholdersEquity. Nike's 2015-2017 filings put its accumulated other
comprehensive income (85M, 1,246M, 399M) under the "including minority
owners" tag, so liabilities came out as 18.5B instead of 7.77B. Not a
strict identity: minority owners' equity can be slightly negative. The
next total_liabilities formula subtracts MinorityInterest itself, so the
result is the same when that is tagged. Rejected: choosing the formula
that makes the balance sheet balance (circular, because the gate checks
exactly that) and reordering the formulas (overstates liabilities for
companies with minority owners, e.g. Walmart by 6.3B).

Reason:
J&J uses ResearchAndDevelopmentExpense for a small separate line since its
FY2023 10-K (0, 483M, 1.84B, 109M) and reports its R&D total (14.1B-17.2B)
under the "excluding" tag. "First tag wins" stored R&D 30x too small and
made Q4 about -10B (bug I3, 9 gate errors).

Alternatives:
A. Put the "excluding" tag first: wrong for companies whose general tag is
   the real total (they would get the smaller number).
C. A J&J-only exception: does not scale.

Trade-offs:
Only pairs listed in `PART_TAGS` are checked; new pairs need evidence before
they are added. The rule compares values inside one filing only, so it is
direct evidence (the company's own numbers), not a guess.

## D022 — Same-Era Quarters: Date by First Appearance; an Independent Era Check

Date: December 16, 2026

Decision:
Refines D017. To derive a quarter (Q4 = year - 9 months, etc.):
1. The shorter total (latest version) is dated by its first appearance
   without a break, not by its latest copy; the longer total is the first
   one filed on or after that date.
2. Among those, one with the same tag as the shorter total comes first.
3. If two versions of the longer total are exact opposites (a sign typo in
   one), the one with the shorter total's sign is used, so a typo is never
   subtracted from its correction.
The gate's "derived quarter same era" check no longer copies the pipeline's
pairing rule. It labels each input "original" (equal to the first version on
file) or "revised" (any change) and reports an error when a revised longer
total is paired with an original shorter one although the original longer
total was filed after it and changes the quarter by more than rounding; a
warning for a revised shorter total with an original longer one that was
revised at some point; no claim when the data starts mid-story or the
original has a sign-typo twin.

Reason:
Later 10-Qs repeat last year's 9 months unchanged. IBM's Oct 2021 10-Q
repeated the 2020 9 months from before the Kyndryl spin-off, and the next
year on file (Feb 2022) was restated without Kyndryl: Q4 2020 cost of
revenue -3.9B, revenue 1.9B (20.4B from the originally filed year and 9 months). 79 derived quarters
at 14 companies were affected, only 18 visibly (bug I20). The old gate check
used the same rule and could not see any of them.

Alternatives:
B. Only reject pairs where the year is smaller than the 9 months: fixes 18,
   leaves 61 wrong values that look normal.
C. Leave IBM FY2020 Q4 empty: fixes 1.

Trade-offs:
Derived quarters now follow the era in which their inputs were first
reported; when the default year is a later restatement, the quarters do not
add up to it (37 more "quarters do not add up" warnings; I5). A filing whose
first catalog tag holds a sub-item now shows in Q4 (Apple FY2017
depreciation, I21). The gate check cannot tell two different revisions
apart. On the old code it reports 57 errors; on the new code 0.


## D023 — Wrong Signs: Reject Only with Proof, Correct Only if Needed

Date: December 16, 2026

Decision:
Applies only where two filings give the same amount (within 1%) for the same
period with opposite signs (`finsight.ingestion.signs`).
1. Income tax (may be negative): a version is wrong if profit before tax -
   tax = net income, using only its own filing's numbers, fits at least 4x
   better with the other sign, and the other filing's own numbers confirm
   that filing's sign.
2. Costs and payments (positive by definition; 8 metrics): the negative
   version is wrong if another filing gives the amount as positive. If that
   filing has no positive value of the metric at all, its other values of
   the metric are wrong too (Oracle FY2008, on file only once).
3. A wrong version is kept, marked `rejected` with the evidence, and never
   used as a default or in a subtraction. If no filing has the amount with
   the right sign, a corrected copy (x -1, kind "sign-corrected") is added;
   otherwise the filed copy is used.
4. Without proof nothing changes.
The gate judges the value actually served. For income tax it redoes the
maths from raw tags with its own code, and it traces every corrected value
back to the raw entry.

Reason:
"Newest wins" (D008) served Walmart's FY2009 income tax as -7,133M, and
Oracle's FY2010 filings give interest expense as negative throughout.

Alternatives:
B. First merge the four places that choose a default (I15), then fix signs:
   cleaner, but a large change for 7 values. Deferred.
C. Make every negative cost positive: wrong for Exxon FY2013 Q4, where
   interest expense really was negative.
D. List the cases in exceptions.toml: would load wrong numbers.

Trade-offs:
A wrong sign that no other filing contradicts is not corrected; the gate
still reports it for never-negative metrics, but not for income tax. Point 2
is an inference from the filing's own pattern, not a direct comparison. The
Oracle and Walmart filings themselves were not opened; the evidence is their
tagged data.

## D024 — Database Design: 6 Tables and 3 Views

Date: December 16, 2026

Decision:
- Tables: `companies`, `metrics`, `filings`, `metric_values`,
  `value_sources`, `problems` (`src/finsight/db/schema.sql`).
- All numbers, annual and quarterly, every version, are in `metric_values`
  with a status: used, older, not preferred, rejected. A unique index allows
  one used value per company, metric, year and period.
- `value_sources` is the receipt: value = sum of sign x amount, each line
  with its filing, SEC tag, period, the amount used and the amount as filed.
- Questions are answered from views: `annual_values` and `quarterly_values`
  (used values only) and `value_history` (every version, for questions about
  changes).
- A company is replaced in one transaction, only if it passes the gate, and
  is verified before the transaction is final.

Reason:
The first proposal (Dec 10) had separate yearly and quarterly value tables to
stop an AI from adding quarters to the year. That does not protect against
old versions in the same table (Microsoft FY2024 revenue is on file 3 times;
31,072 of 75,586 rows are not in use). Views protect against both, with one
place for the rules and one way to store sources.

Alternatives:
A. Two value tables plus a link table for quarterly sources (7 tables):
   rules written twice, calculation inputs lost.
B. One wide table with a column per metric: easy to query, no room for a
   source per number. Can be added later as a view.
C. Raw SEC facts in the database, cleaned with SQL: would replace tested
   Python rules.

Trade-offs:
Most questions need a join for names and sources. Nothing stops a person from
querying `metric_values` directly; the read-only AI user of Milestone 3 must
get access to the views only. For split-adjusted values the receipt names the
report of the number, not the reports that show the split. Which view shape
works best for Text-to-SQL is to be measured in Milestone 3.

## D025 — Revenue Is the Total, Not Contract Revenue

Date: December 16, 2026

Decision:
The `revenue` metric takes the SEC tag `Revenues` first and contract revenue
(`RevenueFromContractWithCustomerExcludingAssessedTax`) second; this replaces
the tag order of D008. `Revenues` is passed over only if it is less than half
of contract revenue in the same filing and period (`MIN_SHARE_OF_PART`). The
gate reports an error when the revenue served is below the `Revenues` value
of its own filing.

Reason:
People mean total revenue. Contract revenue leaves out Walmart's membership
income, Pfizer's alliance revenue (FY2021: 10% of the total) and part of
Exxon's revenue, and only in some years, so trends were wrong too (bug I10).

Evidence:
CY2025 frames, 569 companies with both tags in one filing: total equal in
261, larger in 268, smaller in 40. Of those 40, 17 are at least half (a real
total after e.g. hedging losses: Consolidated Edison, Dominion) and 23 are
less than half (a side item: BNSF 105M vs 23,421M).

Alternatives:
B. The strict rule of D021 ("a total is never smaller than its part"): wrong
   for revenue, as the 17 companies show.
C. Always the larger value: also wrong for those 17.

Trade-offs:
One half is a judgement; in the 2025 data only 4 companies lie between 50%
and 90%. Gross profit calculated as revenue - cost of revenue now includes
membership income for Walmart (FY2024 157,983M). A filing that puts a sales
line under `Revenues` is not detected (I22).

## D026 — No Formula Value Where the Company's Own Figures Contradict the Formula

Date: December 17, 2026

Decision:
For gross profit (`revenue - cost_of_revenue`), compare every period where the
company reports gross profit itself with our formula for the same period. If
they disagree (more than 1% and more than rounding) in at least 2 periods and
in most periods compared, the formula does not fit that company: every
calculated version is kept, marked `rejected`, and never used
(`finsight.ingestion.formulas`). Reported values are untouched. The gate
checks the same thing independently from the raw SEC file: serving a
contradicted formula is an error, and so is rejecting one without that
evidence. Also: the older tag `CostOfGoodsSold` is accepted last for cost of
revenue, so it only fills empty years (I26).

Reason:
A formula is only right if its parts belong together. Deere's revenue
includes its finance business, but its cost of sales covers only machines,
so the subtraction counted loan income as gross profit (FY2009 Q4: Deere
reports 828M, the formula gives 1,435M; 38 of 38 periods disagree). Costco's
own gross profit (FY2019, the only year it reported one) is net sales minus
merchandise costs, 16,465M; the formula includes membership fees, 19,817M.
We never serve a number that contradicts the company's own figures.

Evidence:
All 15 companies, all formula metrics measured first: gross profit is
contradicted at Deere (33 of 33 periods in the cleaning data) and Costco (6
of 6); it agrees at Microsoft (16 of 16) and Amazon (6 of 6). Balance-sheet
formulas disagree only in 1-2 periods by 1-4% (restatements), so they are
not reviewed. Control test: with the rule off, the new gate check flags
Deere (20 values served) and Costco (91); Microsoft and Amazon stay clean.

Alternatives:
A. Accept the formula values (gate only warned): wrong numbers served.
B. Leave `CostOfGoodsSold` out: 25 good company-years at J&J, Costco, Nike and
   Pfizer stay empty.
C. A Costco exception (keep its formula values): a company-specific rule.

Trade-offs:
Costco has gross profit only for FY2019 (its own figure); Deere has none. The
AI can still compute revenue minus cost from stored values, labelled as our
calculation. Walmart's formula gross profit includes membership income (D025)
because Walmart never reports gross profit itself, so nothing contradicts it:
the rule depends on the company publishing its own figure.

## D027 — The Answer Key: Reference SQL Plus Frozen Results

Date: December 17, 2026

Decision:
The test questions live in `eval/questions.toml`: each has the question, its
type, a reference ("gold") SQL query on the views, the expected behavior and
the correct answer in plain English (FinanceBench questions also keep the
expert's answer). `scripts/answer_key.py --freeze` runs every query in a
read-only transaction and stores the results in `eval/answer_key.json`;
without `--freeze` it compares the database with the frozen results.

Reason:
One source serves three uses: Milestone 2 (can the database answer real
questions?), Milestone 3 (Text-to-SQL is graded by comparing the results of
its SQL with the reference results, not the SQL text) and Milestone 6
(evaluation). Frozen results turn every later data change into a visible,
explained difference instead of a silent one.

Alternatives:
A. Answers written by hand only: no automatic check after data changes.
B. A pytest test against the real database: tests would need the loaded
   database; the existing tests run without it.

Trade-offs:
Most reference answers come from our own database, so they test whether the
database can answer, not whether its numbers are right; that is task 2.6
and the 17 FinanceBench answers. Questions 55 and 56 freeze values known to
be wrong (I22, I21) and will change when those are fixed.

## D028 — Easier Questions: Tickers, Calendar Labels, Wide and Helper Views

Date: December 17, 2026

Decision:
Fix the 6 weak spots the answer key showed (`docs/QUESTIONS.md`), without
changing any stored value:
1. Calendar labels in `annual_values` and `quarterly_values`, following the
   SEC's own labels ("frames"): fiscal years ending January-May count for the
   year before, June-December for the year they end in; a quarter gets the
   calendar quarter of the day 45 days before its end.
2. `companies` gets the ticker, a short name and aliases (from
   `src/finsight/catalog/companies.toml`; 11 tickers read from the FY2024
   10-K cover, 4 entered by hand and marked so).
3. `annual_wide` and `quarterly_wide`: one row per company and period, one
   column per metric, generated from the catalog.
4. `first_reported`: the earliest version that is not rejected, as printed
   (not split-adjusted).
5. `companies.downloaded_at` and the `company_coverage` view.
6. Partly: `missing_reasons` holds the 13 reasons checked by hand (FY2024);
   the `missing_values` view lists every other gap as "not checked".

Reason:
Each one made a test question hard or easy to get wrong (fiscal vs calendar
2024, "IBM" not matching, pivots for every ratio, restated vs first
reported, stale data, missing vs zero). The AI in Milestone 3 writes SQL on
these views, so simple SQL means fewer mistakes.

Evidence:
- Stored data identical before and after (fingerprints of all 76,250 values,
  86,059 sources, 527 problems, 1,021 filings).
- Calendar labels match the SEC's on all 18,066 used values that have one
  (5,421 annual, 12,645 quarterly). A first rule (the middle day of the
  year) disagreed for all 401 Microsoft years, so it was changed.
- 9 reference queries rewritten on the new views give the same results.

Alternatives:
A. Wait for Milestone 3 to see what the AI struggles with: the answer key
   already shows it, and the fixes are small.
B. A wide table instead of a view: a second copy of every number to keep in
   step.

Trade-offs:
- Costco's quarters are 12, 12, 12 and 16 weeks, so its Q2 and Q3 usually
  share a calendar quarter (the SEC labels them the same way): for Costco,
  use calendar years, not calendar quarters.
- Microsoft's year to June is split evenly; "calendar 2024" for it is best
  answered by adding up quarters.
- The full fix for missing reasons (checking every gap in the 10-K) is not
  done; most gaps say "not checked".

## D029 — A Reviewed List of Wrong Tags (wrong_tags.toml)

Date: December 17, 2026

Decision:
`src/finsight/catalog/wrong_tags.toml` lists, per company, a catalog tag
that some filings use for a different number: metric, tag, filings (or
"all"), reason and evidence. The loader refuses an entry without evidence,
with an unknown metric, or with a tag that is not one of the metric's tags.
The cleaner passes the tag over in those filings and tries the next tag or
formula (Apple: the total is under the next tag). If nothing else gives the
metric, the value is kept marked rejected (D023): stored with the reason,
never used, never an input to a formula. Missing years get a checked reason
in companies.toml where a person checked them.

First entries (bugs I21, I22; issue I29):
1. Apple depreciation: 10-Ks filed 2010-2017 tag property-only depreciation
   first; FY2008-2017 now use the total (FY2014: 7,946M, not 6,900M).
2. Exxon revenue: 13 filings (early 2012 to mid-2019) tag only the sales
   line. FY2009-2016 and 2017-2018 quarters are now "reported, not in our
   data" (34 versions rejected).
3. Deere operating income: every filing tags "Total operating profit", a
   segment total that already includes the finance arm's interest; no
   operating income line. Now "not reported", like Nike's EBIT (126
   versions rejected).

Reason:
A wrong number is worse than a gap: Deere's 17.5% margin was ranked next
to Apple's, and Exxon's revenue grew 21.8% from FY2016 to FY2017 in our data
but 17.4% in reality (208,114M to 244,363M): the tag changed meaning. Every entry rests on the company's own
numbers (printed statements, or arithmetic inside one filing), not a guess.

Alternatives:
B. A general rule (e.g. "prefer the larger depreciation tag"): would change
   other companies without evidence for them.
C. exceptions.toml (accept the findings): would load wrong numbers.
D. Fill Exxon's total as total costs + income before tax: possible (the
   same filing's numbers), but a company-specific formula; not done. The
   worked-out totals are in the missing-value evidence instead.

Trade-offs:
The list is per company and grows by hand. Apple FY2008-2014 rest on a chain
of equal numbers, not on printed statements. Exxon loses 8 years of revenue
(a gap, not a wrong figure); Q4 values derived from those years are gone too.

Extended Dec 17 (I30, I31): an entry may list `periods` (start/end dates),
because a filing can tag one period wrongly and others correctly (J&J Q2
2026 10-Q: the three months wrong, the six months right); the same tag may be
listed again for other filings. New entries: Exxon receivables and debt,
Pfizer short-term investments (with `OtherShortTermInvestments` added to the
catalog), J&J acquisitions 2026. Rejected: adding acquisitions to the gate's
never-negative list (real small negatives exist, net of cash acquired).

## D030 — The Final Company List: the 15 Loaded Companies

Date: December 19, 2026

Decision:
FinSight AI covers 15 non-financial companies in 8 industries: Apple,
Microsoft, Alphabet, NVIDIA, Oracle, IBM (tech); Amazon, Walmart, Costco
(retail); Johnson & Johnson, Pfizer (healthcare); Exxon (energy), Deere
(industrial), AT&T (telecom), Nike (consumer goods). The list is frozen for
the following milestones. Banks and insurers stay a later extension (D009).

Reason:
All 15 are loaded, pass the validation gate, and match 2,146 golden values
read from their filed 10-Ks and 10-Qs. The 83 reference SQL queries and the
FinanceBench questions use them. The "about 10" in D009 was set before the
real cost per company was known; the extra 5 are already done, and 8
industries give the comparisons users ask for (margins, debt, R&D).

Alternatives:
B. Trim to about 10: less filing text to index in Milestone 4, but throws
   away verified data and breaks test questions.
C. Add more now: more variety, but each company needed about 1-5 fixes;
   delays Milestone 3.

Trade-offs:
Tech-heavy (6 of 15). Milestone 4 has 15 companies' filing text to index;
it can start with a subset if needed.

## D031 — Teaching Examples Are New Questions; the Answer Key Stays the Test

Date: December 20, 2026

Decision:
The example questions shown to the AI in its instructions (with their
correct SQL) are written new, about 15–20 of them, in task 3.4. None of the
83 reference queries in `eval/questions.toml` is ever shown to the AI; all
of them stay the test set. Each new example is run against the database
and its result checked before use, and it must not be a near-copy of a
test question (same shape, metric and company with only the year changed).

Reason:
A test question the AI has already seen as an example measures copying,
not understanding. Keeping all 83 as the test gives a steadier score (one
question is about 1.2 points, against about 1.6 with 63).

Alternatives:
A. Split the 83 into about 20 examples and about 63 tests: no extra work,
   but a smaller test and a mixed role for the answer key.

Trade-offs:
About 15–20 extra queries to write and check. Examples must teach the use
of the views (periods, units, gaps, ratios) without leaking the test
questions' patterns.

## D032 — AI-Written SQL Runs as a Read-Only User Through a Safe Runner

Date: December 20, 2026

Decision:
Every query the AI writes goes through `finsight.text_to_sql.runner.run_query()`
and connects as the database user `finsight_reader` (`db/reader.sql`).
Four layers, strongest first: (1) the user may only read tables and views
in the public schema: no writes, no new objects, no temporary tables, cannot
switch to another user; (2) each query runs in a read-only transaction;
(3) 5 seconds and 1,000 rows at most, the result says if rows were cut;
(4) a text check sends only one statement starting with SELECT or WITH.
The reader may read every table, not only the views: source receipts
(`value_sources`, `filings`) are needed to cite answers. Numbers come back
as exact decimals. Locally the user logs in without a password, like the
owner; a hosted database will need one, kept outside the repo.

Reason:
The text check alone can be fooled (a WITH query can hide a DELETE); the
database's own permissions cannot. Limits keep a bad query from hanging
the app or flooding the AI with rows.

Alternatives:
A. Text check only (allow-list of keywords): easy to get wrong.
B. Read-only transaction only, as the owner: one setting away from writes.
C. Views only for the reader: cleaner, but blocks citing sources; the
   schema guide (task 3.4) steers the AI to the views instead.

Trade-offs:
The reader can see old and rejected versions in `metric_values`, so a
query on the raw table can still count a number twice; the grader (3.6)
and the schema guide must catch that. Revoking temporary tables from
PUBLIC affects every user of this database (today only the owner, who
keeps them).

## D033 — Claude for Text-to-SQL, Lightest Accurate Model Chosen by a Bake-Off

Date: December 20, 2026

Decision:
Milestone 3 uses Claude through the Anthropic API. Tasks 3.4–3.5 are built on
Claude Sonnet 5.5. In task 3.6 four models answer the same 83 test
questions: Claude Haiku 5.5 (small, hosted), Arctic-Text2SQL-R1-7B (trained
only for Text-to-SQL, runs locally through Ollama, free), Claude Sonnet 5.5,
and Claude Opus 5.5 (the strongest, as a reference). The lightest model that
clears the accuracy bar (set in task 3.6) becomes the default. The model is
one setting behind a small provider-neutral layer. OpenAI and Google models
are compared in Milestone 7, not now.

Reason:
The user pointed out that the strongest model may be more than this task
needs. The test set can show which model is enough instead of guessing.
Building on a capable model first means a wrong answer points at the prompt,
not at a weak model. Specialized SQL models learned on generic benchmark
databases; our hard part is our own rules (fiscal vs calendar years, gaps
are never zero, views not raw tables), which small models may follow less
reliably, so they must be measured, not assumed.

Alternatives:
A. Opus 5.5 only: strongest, about $2–5 per full test run (estimate), more
   than the task may need.
B. A specialized local model only: free and light, but untested on our rules,
   and slower to set up.
C. Add OpenAI and Google now: more setup (accounts, keys, SDKs) for little
   extra insight in Milestone 3; moved to Milestone 7 (`docs/PROJECT.md`).

Trade-offs:
The API needs a Claude Console account with credits, separate from the
Claude Code subscription. The local model needs a download of about 5 GB
(permission asked first). Prices are those listed on Dec 20, 2026: Haiku 5.5
$0.10 / $0.50, Sonnet 5.5 $2 / $10, Opus 5.5 $4 / $20 per million input /
output tokens.

## D034 — Pay Only When Used; Easy to Switch Off and Restart for a Demo

Date: December 20, 2026

Decision:
FinSight AI must cost nothing while it is not used, and must be easy to
start again later (for example for an interview demo) with little setup:
1. Nothing runs or bills in the background: the database and the app run on
   this laptop; the model API is called only when a question is asked.
2. The Anthropic API is paid per use from prepaid credits, with no monthly
   fee; keep automatic top-up off, so spending stops when credits run out.
3. Credentials stay outside the repo (`ant auth login`, or a key under
   `~/.config/finsight-ai/`); switching off means removing or not renewing
   them, and nothing in the code changes.
4. The model layer (task 3.5) supports three modes: the Claude API; a local
   model through Ollama (free, if the bake-off shows it is good enough);
   and replay of saved answers (SQL recorded in earlier runs), so a demo of
   prepared questions works with no key at all.
5. One documented command rebuilds and starts everything from the
   downloaded SEC files (task 3.9 for Milestone 3; Milestone 8 checks it on
   a clean setup).

Reason:
The user is a student and will switch the API off after the project, but
wants to run a demo later without a long setup.

Alternatives:
A. A hosted demo (cloud database and server): always ready, but it costs
   money every month.
B. API only: simplest code, but no demo without paying again.

Trade-offs:
Replay mode answers only questions recorded earlier; new questions need the
API or the local model. The local model needs about 5 GB of disk.

## D035 — The Local Model: Snowflake's Official Files, Converted on This Laptop

Date: December 20, 2026

Decision:
The local Text-to-SQL model (D033, D034) is Arctic-Text2SQL-R1-7B, built
from Snowflake's official files and shrunk on this laptop:
1. Download Snowflake's official weights from Hugging Face
   (`Snowflake/Arctic-Text2SQL-R1-7B`, 15.2 GB, bf16 safetensors) and check
   each file's SHA-256 against the values Hugging Face lists.
2. Convert them to one GGUF file with llama.cpp's `convert_hf_to_gguf.py`
   (f16, 15.2 GB), then shrink it with `llama-quantize` to Q4_K_M (4.4 GB).
3. Load the Q4_K_M file into Ollama as `arctic-text2sql` (temperature 0,
   16,384-token context).
4. Delete the original and in-between files. Everything lives outside the
   repo in `~/finsight-models/`: the Q4_K_M file (a backup for re-loading),
   `Modelfile.arctic`, and the converter (`llama-cpp-src/`, `convert-venv/`).

Reason:
The user chose the official source over a community copy, for safety.
Ollama 0.40 could not shrink the official files itself: its import path
(MLX) does not support this model's design ("Qwen2ForCausalLM").

Alternatives:
A. A ready-made 4.8 GB Q4_K_M copy made by a volunteer on Hugging Face
   (mradermacher): one download, but not from the model's maker.
B. The 15 GB unshrunk model: too large for 16 GB of memory.

Trade-offs:
More steps and about 1 GB of converter tools on disk. Q4_K_M loses a little
accuracy compared with the full model; the bake-off (task 3.6) measures our
accuracy with it. First test (Dec 20): the E01 example question gave correct
SQL ($131,107M), but writing took about 40 s on the M4 because the model also
wrote an explanation (391 tokens); task 3.5 asks for SQL only.

## D036 — Free Models First: the Laptop Model and the Gemini Free Tier (changes D033)

Date: December 20, 2026

Decision:
Milestone 3 runs on free models first: the local Arctic-Text2SQL-R1-7B
(D035) and Google's Gemini API free tier. The task 3.6 bake-off compares
these two on the 83 test questions. Claude (D033) is not set up now; if
neither free model clears the accuracy bar, Claude or another paid model is
reconsidered then. Gemini moves from Milestone 7 to now; OpenAI stays in
Milestone 7. The model layer stays provider-neutral, so Claude mode can be
added later without other changes.

Reason:
The user has a claude.ai Pro plan, which includes no API credits, and wants
to spend nothing if a free model is good enough. Google offers a free API
tier; Anthropic and OpenAI had no student API credits that could be
confirmed (Dec 20, 2026). Our use is small (83 questions per test run).

Alternatives:
A. Keep D033 (laptop model + Claude): about $5–10 for the bake-off
   (estimate, not measured).
B. All three now: most information, but pays before knowing it is needed.

Trade-offs:
- D033 built on a strong model so that a wrong answer points at the prompt;
  with free models a wrong answer may be the model's fault, so failures need
  a closer look.
- Google does not publish fixed free-tier limits (they show in AI Studio)
  and may change them; which models are free could not be confirmed before
  sign-up.
- Free-tier prompts may be used by Google to improve its products. Our data
  are public SEC filings and the prompt holds no secrets; questions must not
  contain personal information.
- Public text-to-SQL scores (Gemini Flash about 60–77% depending on the
  benchmark; Arctic 68.9% on BIRD-dev) are not comparable with each other
  or with our questions; only our own test decides.

## D037 — Answers Are Built by Code From a Template; Sources Found by Looking Numbers Up

Date: December 21, 2026

Decision:
Task 3.7 turns the query result into the answer with code, not with a
second model call (option A, chosen by the user). Every figure is copied
from the result and formatted by its unit (USD in millions where nothing is
lost, per share, shares); stored figures are never rounded. The source
filing of each figure is found by looking the number up among the stored
values of the same company and period (`metric_values`, then
`value_sources` and `filings`); a number that matches no stored value is
labelled as calculated by the query; an ambiguous match gets no source. A
missing value is "not available", with the reason from `missing_values`
when known, never zero. Every answer ends with the "as of" date of the data.

Reason:
A template cannot misstate a number, is instant and free, and works with
any model, including the slow laptop model and the rate-limited free tier.
The AI's SQL usually does not select source columns, so tracing by number
gives sources without changing the prompt. Measured on the answers saved
so far (Dec 21): 189 result numbers matched one stored value, 26 several,
121 none (calculated). On the 83 reference queries, 63 answers get sources;
the other 20 return only a calculated or rounded number.

Alternatives:
B. A model writes the sentence from the rows: reads naturally, but a second
   call (+30–60 s on the laptop, double the Gemini quota) and it can misstate
   a number, so it needs a number checker. Left for Milestone 5, where the
   agent combines SQL and filing text and checks every claim.
C. Ask the AI to select value ids and filings in every query: exact, but
   longer queries and one more rule a small model may break.

Trade-offs:
- The text reads a bit stiff.
- Tracing needs the company: from the row, else the one company the question
  names; without it nothing is traced, because a calculated number could
  equal an unrelated stored value by chance.
- Calculated numbers are formatted from their column names (our guide asks
  for fractions, so "margin" columns become percentages; "_pct" columns are
  already percentages). A model that ignores the guide can make a label wrong,
  never a number.


## D038 — One Automatic Retry With the Database's Error, Off in the Bake-Off

Date: December 21, 2026

Decision:
When a try fails (no readable SQL, the runner rejects it, or the database
refuses or stops it), `ask()` sends the question back to the model with the
failed query and the database's message, and the model writes a corrected
query. The app allows one retry (`APP_RETRIES = 1`). A refusal (NO_QUERY) and
an empty result are answers and are never retried. The bake-off asks with
`max_retries=0`, so every model is graded on its first try, as on Dec 20, and
retries do not use the Gemini free tier's daily requests. The answer says when
the first query had to be fixed.

Reason:
Many failures are small slips the database explains exactly ("column
a.fiscal_yr does not exist"); one more look usually fixes them. Keeping the
bake-off on first tries keeps the comparison fair while the Gemini run is
still going (the user asked that ongoing work must not affect the model
choice).

Alternatives:
A. No retry: simpler, but a small slip ends in "something went wrong".
B. Several retries: rarely helps after the second try and doubles the wait
   on the laptop model (about 40 s per try).
C. Retry an empty result too: an empty result is often the honest answer
   (a gap), and a retry would push the model to find some number.

Trade-offs:
- A retry costs one more model call (time on the laptop, a request on the
  free tier).
- The retry message is a new prompt, so replay mode needs it recorded too.

## D039 — Follow-Ups Rewritten by One Model Call When Code Sees One; Gaps Explained by Code

Date: December 21, 2026

Decision:
1. Follow-ups: before `ask()`, `followup.rewrite()` checks in code whether the
   question leans on earlier ones: there are earlier questions, and the new one
   names no company, starts like a follow-up ("and", "what about", "compare")
   or points back ("it", "that"). Only then one model call rewrites it into a
   standalone question, given the last 3 earlier (already rewritten)
   questions. A reply that is not a usable question (empty, SQL, too long)
   keeps the typed question. The answer shows how the question was read.
2. Gaps: when the result is empty, or a figure is "not available", code adds
   the reason for the asked year (`missing_values`, in plain words), what the
   filing shows when we checked it, and the latest year our data has, with its
   source. No model is involved.
3. Clear refusals (Tesla, forecasts, advice, non-GAAP) stay with the model:
   the laptop model refused all 6 such bake-off questions on Dec 20.

Reason:
The SQL model sees one question at a time, so "And 2023?" alone has no
company or figure. Rewriting keeps the SQL prompt the same for chats and for
the bake-off, and the user can check the rewrite. The gaps were the weak
spot found in the bake-off log: Q76 (Microsoft acquisitions, fiscal 2024)
ended in a bare "no rows" although our data has the figure up to fiscal
2011. Code knows the gaps exactly, so it can say them without a model.
Live (laptop model, Dec 21): 8 of 8 test follow-ups rewritten as meant,
2-8 s each, including two that had to stay unchanged ("Which company had
the highest revenue in 2024?", and a Tesla question after an Apple one).
Update (task 3.9, same day): in the app, "What about 2010?" after
"How much did Microsoft pay for acquisitions...?" was rewritten as "What
amount did Microsoft spend on acquisitions...", and the SQL model then
refused it. The rewrite prompt now says to reuse the earlier wording and
change only what the follow-up changes, and that a comparison keeps both
companies (the first fix alone made "Compare that with IBM" drop Oracle).
Live after both: 9 of 9.

Alternatives:
A. Send the chat history to the SQL model: one call, but a longer prompt
   unlike the bake-off's, and no visible rewrite to check.
B. Code rules only (swap the year or company in the last question): fast,
   but handles only the simplest follow-ups ("how did it change?" fails).
C. Fixed code checks before the model for refusals (company not in our 15,
   "should I buy"): not needed yet, since the model refused all 6 such
   questions; can be added if the chosen model refuses worse.

Trade-offs:
- A follow-up costs one more model call (2-8 s on the laptop model, one
  request on the Gemini free tier).
- The follow-up check is a guess: a standalone question that names no
  company (a ranking question) is sent to the model, which should return it
  unchanged (it did in the test).
- The gap notes find the metric by its name in the SQL; a query that names
  no stored metric gets only the general "no rows" line.
- Rewrites are new prompts, so replay mode needs them recorded too.

## D040 — A Second Look at Refusals, Checked by Code Against the Database

Date: December 21, 2026

Decision:
When the model refuses (NO_QUERY), `refusal.second_look()` checks the
question in code: it names one of our companies (aliases count, e.g.
Google), a figure we store or calculate from stored ones (by label, name or
an everyday word such as "sales" or "profit"), and only years inside that
company's coverage. Questions we never answer get no second look: forecasts,
advice, stock prices, non-GAAP figures, segments and product names. If the
check passes, the model is asked once more with a note placed before the
question: "Note: our data has revenue (metric 'revenue') for Alphabet
(ticker 'GOOGL') for fiscal years 2013-2025 ...". The second look has its
own try, apart from the one fix of a failed query (D038). It is off in the
bake-off (no retries there), and the answer says when it happened.

Reason:
The user asked "What's google revenue in 2015?" and the laptop model refused,
though we store $74,989M (its reason even said our data covers 2013-2025).
In the Dec 20 bake-off it refused 18 answerable questions; the check gives
15 of them a second look and none of the 7 must-refuse questions. On the
laptop model, the note was ignored when placed after the question or with
the earlier refusal repeated (both questions refused again) and worked when
placed first (both wrote SQL).

Alternatives:
A. Another teaching example (Google in an older year): changes the prompt,
   so the Gemini bake-off would no longer be fair while it runs.
B. Wait for the model choice: the laptop model stays the free fallback, so
   the bug would stay.
C. Let code answer such questions itself: that would be a second,
   hand-written Text-to-SQL; the model should write the query.

Trade-offs:
- One more model call, only after a refusal the database says is wrong.
- The check is word matching: a figure or product phrased in an unexpected
  way can be missed (3 of the 18 bake-off refusals) or let through (then
  the model can still refuse, or the answer shows a gap).
- Live: Google 2015 answered ($74,989M, after the second look and one error
  fix); J&J dividends per share answered (10 years with sources, though it
  chose 2013-2022, not the latest 10 years).

## D041 — The Model Fills In a Form; Code Checks It and Writes the SQL

Date: December 27, 2026

Decision:
The app no longer asks the model for SQL first. The model fills in a form
(companies, figures, task, period, years, quarters) as JSON. Code then
(1) checks it against the question's own words: companies, years, quarter,
"last N years" and named ratios in the question win over the form, and
questions we never answer are refused by code; (2) writes the SQL from fixed
lists of tickers, stored metrics and calculated ratios (`form_sql.py`);
(3) says what it assumed ("profit" = net income, fiscal years, newest year
available). A question that does not fit goes to the old path, where the
model writes the SQL (D038, D040). The bake-off keeps the old path by
default (`--design form` runs the new one), so the Gemini test is unchanged.

Reason:
Fixing free SQL one error at a time does not end. A smaller job for the model
removes whole kinds of errors: crashed queries, wrong tables, wrong joins.
Laptop model on the same 83 questions, first try, automatic grader:
35 right -> 58 right (42% -> 70%); with missing-value answers checked by
hand, 37 -> 62 (45% -> 75%). 28 fixed, 5 no longer right (2 of those only
need a hand check and are fine). Must-refuse 7 of 7. Median 32 s -> 10 s.
No crashed queries (5 before). Still under the 80% pass mark.

Alternatives:
A. Keep free SQL and wait for a stronger model: every model would still have
   the open job, and the laptop fallback would stay at 45%.
B. A form without free SQL behind it: simpler, but unusual questions would
   have no answer at all.

Trade-offs:
- New kinds of questions need new code, not just a better prompt.
- Tuned on new practice questions (`eval/practice.toml`: 16 of 18, then 18 of
  18 on the half not looked at), written by the same assistant that wrote the
  form. The 83 were not used for tuning, but their failures had been seen in
  the Dec 27 experiment, so the score is not fully blind.
- Known misses, left alone to keep the exam fair: "R&D as a share of revenue"
  in a ranking lost the share; "did X ever change?" read as growth; "adjusted
  for later splits" refused; EBITDA not a known figure. Many of the other
  misses give the asked number but not an extra one in the key (for example
  the value before a restatement), or use average instead of year-end
  balances for days payable / days sales outstanding.
- Gemini's form mode (`responseJsonSchema`) is written but not tested live.

---

## D042 — A Second Test Set Shaped Like Real Users' Questions

Date: December 27, 2026

Decision:
Add 48 questions (`eval/real_questions.toml`, frozen answers in
`eval/real_answer_key.json`) next to the first 83 + 7, which stay unchanged.
24 are "open" (mistakes may be read and fixed), 24 are "locked" (the tools
print only the total). Each half: 18 answerable, 6 that must be refused. The
key holds only what was asked, and a "which companies..." question must
return exactly the right companies.

Reason:
The first set is accurate (reference SQL, frozen, 17 expert answers) but not
shaped like real use. Compared with outside sources:
- 29,242 questions retail investors asked a chatbot in a brokerage app
  (Blankespoor, Croom, Grant 2025): 47.5% explain or interpret, 27.8% screen
  for companies, 8.6% assess a company, 3.6% look up a figure. 73.7% were
  about market data, which we do not have; 4.6% about financial numbers.
- Finance Agent Benchmark (Vals AI, 537 questions by bank and fund analysts):
  19% number lookups, 15% calculations, 13% beat-or-miss against guidance.
- AlphaSense's example questions: trends, comparisons, top-N lists, segments.
The first set had no screen with a condition ("net margin above 20%"), no
"how healthy is..." question, and one EBITDA calculation. It also mixes two
things: of the form's 21 real misses on the 83, 12 give the asked figure and
miss an extra one in the key (e.g. the value before a restatement), 4 use
another definition of days payable or receivable, 1 uses restated instead of
first-reported numbers, and 4 misread the question (Q19, Q32, Q53, FB-06741).
Vals AI's newer benchmark separates these too: "dealbreaker" facts versus
the rest.

Alternatives:
A. Change the first set's key: past scores would no longer be comparable.
B. About 700 generated questions: many copies of the same few shapes; it would
   not have shown the missing question kinds.

Trade-offs:
- The strict grader and the 80% bar on the 83 stay as agreed.
- Same assistant wrote the questions, the form and the code, so "locked" means
  not tuned on, not independent. Questions written by other people would be
  better evidence.
- Vague questions ("how healthy are Nike's margins?") accept any one relevant
  figure, so they check that the answer is on topic, not that it is complete.
- First result (laptop model with the form): 16 of 24 open, 14 of 24 locked.
  Refusals 12 of 12, so on answerable questions it is 18 of 36: well below the
  75% on the first set, as expected for question kinds the form was not built for.

---

## D043 — Code Reads Conditions From the Question

Date: December 27, 2026

Decision:
"Which companies had a net margin above 20%?" now lists only the companies
that pass. Code, not the model, reads the condition from the question's words
(`conditions.py`): the comparison, the value with its unit, and the figure it
is about. `form_sql.py` then filters the companies in SQL. The answer says how
many of the 15 passed and which could not be checked. "Nobody passes" is an
answer, not "no data". A condition code cannot read ("above average",
"margins over 40%") is asked back instead of ignored.

Reason:
The form had no field for a condition, so it was lost although the model read
the company, figure and year correctly. A number and a comparison word are
plain text that code reads the same way every time, like years and company
names (D041). The model's instructions do not change, so its other answers
cannot change either: replaying its saved replies gave the same query for all
90 questions of the first test set.

Alternatives:
A. A new field the model fills in: understands freer wording, but changes the
   instructions for every question, and code would still have to check it.
B. Let the model write the SQL for these questions: 42% right on the first
   set, against 70% with the form.

Trade-offs:
- Only wordings the code knows work; "more than half of their profit" is
  asked back. A stronger model could fill in conditions later (A).
- Not supported: changes in percentage points, and mixing several kinds of
  conditions over several years. These go to free SQL.
- "Which years was Apple's revenue above $300 billion?" (one company) is not
  filtered; the figures are shown.
- Result (laptop model, form): real-user set 30 -> 36 of 48 (open 16 -> 19,
  locked 14 -> 17), 6 fixed, 0 broken. The condition questions were written by
  the same assistant as the code, so other people's wording may do worse.

---

## D044 — Any Model Can Be Switched Off or Swapped in One Step (extends D034)

Date: December 27, 2026

Decision:
The user goes ahead with Claude Haiku 5.5, on the condition that the project
never depends on it: they will stop paying after the project and pay again
for a demo.
1. Five one-word choices: laptop, claude (Haiku), sonnet (Claude Sonnet 5.6,
   added later the same day; same key and credit), gemini, replay. One is picked with
   `scripts/start.sh <name>`, in the page's sidebar, or with FINSIGHT_MODEL.
2. A model that is off, deleted, without a key or out of credit gives a
   message with the step that fixes it. The others keep working. Nothing
   switches models silently.
3. `scripts/check_setup.py` checks the database and all models for free;
   `--test <name>` also asks one real question, which is the only way to see
   whether a paid account has credit.
4. `scripts/start.sh laptop` starts Ollama and loads the model again from
   `~/finsight-models` if it was deleted from Ollama.
5. Claude is called through Anthropic's official package, as an optional
   install (`.[claude]`). The key lives in `~/.config/finsight-ai/claude.env`.

Reason:
The model only reads the question; the database, checks and answers are ours.
A key was chosen over the browser sign-in because the sign-in runs out some
weeks after login, while a key keeps working when credit is added again.

Alternatives:
A. Fall back to another model automatically: smoother, but the answer quality
   would change without the user knowing.
B. Call Claude over plain HTTPS like Gemini: no package, but we would have to
   follow the API's changes ourselves.

Trade-offs:
- The key is always sent to api.anthropic.com, even if ANTHROPIC_BASE_URL is
  set (other tools on this laptop set it).
- Keep the 4.4 GB file in `~/finsight-models`. Without it, the laptop model
  must be downloaded (15 GB) and converted again (D035).
- Providers retire models. The Claude name is one line (`CLAUDE_DEFAULT`).
- Verified with real calls on Dec 27 (Sonnet 5.6, 138 questions, $0.42). The
  instructions are marked for Claude's 5-minute cache: about $0.002 a question
  when several are asked in a row, about $0.016 for a single one.
  No answers are saved for
  replay yet, so that mode is empty until the recordings are made (task 3.5).
- Which model is the default is still decided by the test scores (task 3.6).

## D045 — Claude Sonnet Writes the SQL Itself; Weaker Models Keep the Form (changes D041)

Date: December 27, 2026

Decision:
With Claude Sonnet 5.6, the model writes the SQL. The laptop AI, Haiku and
Gemini still fill in the form (D041). The list is `SQL_WRITERS` in models.py.

Reason:
Same 138 questions, one run each, strict grader:

| | Laptop AI, form | Sonnet, form | Sonnet, SQL |
| --- | --- | --- | --- |
| 83 number questions | 58 (70%) | 59 (71%) | **71 (86%)** |
| 7 to refuse | 7 | 7 | 7 |
| 48 real-user questions (open, locked) | 36 (19, 17) | 39 (19, 20) | **44 (23, 21)** |
| Cost of the run | free | $0.42 | $0.69 |

The form has fixed boxes, which helped the weak model (35 to 58 on the 83) and
limits the strong one. This is the first run over the 80% pass mark. No test
question is in the instructions, and nothing was changed to fit this result.

Alternatives:
A. Keep the form for every model: one path to look after, but 12 fewer right.
B. Drop the form: the free laptop mode would fall back to 35 of 83.

Trade-offs:
- Two paths to maintain and test.
- SQL written by a model can be wrong without looking wrong. The read-only
  user, the time and row limits, the source check of every stored figure and
  the notes stay as they are.
- Sonnet shows many columns, so answers can be wide tables; they need a
  readable summary.
- One run each: scores can move by a few questions between runs.
- Gemini and Haiku have not been compared both ways, so they keep the form.
- Replay asks with the form, so recordings made with Sonnet need a change
  there first (task 3.5).

---

## D046 — Claude Sonnet Sees the Whole Chat, So Users Can Correct It (changes D039)

Date: December 28, 2026

Decision:
A model that writes the SQL itself (D045) gets the last 6 turns with each new
message: what the user typed, its own query, and the answer the user saw
(`conversation.py`). In one reply it says how it reads the message as a full
question, then writes the query. If it cannot tell what is meant, it asks one
short question back. The answer shows how the message was read.
- A first question is sent exactly as before, so the D045 scores hold for it.
- Code checks the two lines the model writes for the user: a figure that is
  not already in the chat is not shown.
- Weaker models keep the separate rewriting step (D039), which now also
  notices "no, ...", "actually ...", "I meant ...".

Reason:
The user's point: in real life people say "no, that's not what I am expecting"
in their own words. D039 sent only the earlier questions, so the model could
not know what the user was unhappy with. D039 had rejected sending the history
because the weak laptop model needed one simple question at a time.

Alternatives:
A. Keep rewriting and add the answers to it: two calls, and the model that
   writes the SQL still does not see what it got wrong.
B. Send the chat as separate user and assistant messages: natural, but every
   model class would need its own version; one text works for any model.

Trade-offs:
- Later turns cost more: 26 follow-up messages in 17 test chats cost $0.29 with
  their first questions (about 0.7 cents a message).
- Checked by reading 17 chats, not by an independent test: all 26 were read
  sensibly; 3 got a question back ("no that's wrong", twice; "same thing for
  2021" after two different figures). The pretend users should test this.
- A first question that names no company is refused with a request to name one,
  or answered for all 15 companies; it is not asked back in the new way.
- `scripts/ask.py --after` still uses the rewriting step.

---

## D047 — A Short Answer on Top, Written by the AI and Checked by Code (changes D037)

Date: December 28, 2026

Decision:
When an answer has several figures, Claude Sonnet reads the finished answer and
writes one to three plain sentences that go on top (`summary.py`). The figures
are folded below; the sources stay visible.
- The AI may only copy numbers, never round or calculate.
- Code checks every number before it is shown: it is in the answer, with the
  same unit and sign; it belongs to the company named before it and to a year
  the sentence names; "fell" is not said of a rise. The number then gets the
  source mark of its cell.
- A failed text is sent back once with the reason. If it fails again, the user
  sees only the figures, as before. A model problem never loses the answer.
- One figure, a refusal or a question back gets no short answer. Models that
  use the form (laptop AI, Haiku, Gemini) are not asked.

Reason:
D037 let only code write answers, so that no number could be invented. But
Sonnet picks many columns ("How is Walmart doing on debt?": about 20), and the
user had to search for the answer. Copy-and-check keeps the promise of D037.

Alternatives:
A. Sentences from code templates: no extra call, but no template fits "is it
   doing well?".
B. Ask for fewer columns in the SQL: changes the instructions that scored 71
   of 83, and the detail is useful to some users.
C. Show the AI's text without a check: simplest, but one invented number breaks
   the core promise.

Trade-offs:
- One more call for these answers: 1-5 s and about 0.4 cents.
- Not checked: which figure a number is (revenue or profit), and words without
  a number ("strong", "manageable").
- Result: 18 of the open real-user questions, second round: all 18 shown, read
  through by us. First round: 4 not shown, 3 because the check misread a comma
  and 1 because our answer showed percentage points as "%"; both fixed.
  43 of 43 errors put in on purpose were caught (changed digits and units,
  swapped companies, a wrong direction).

---

## D048 — Pretend Users Find Mistakes; the Query, Not the Name, Decides the Unit (adds to D037, D047)

Date: December 28, 2026

Decision:
Four AI helpers that had not seen the code each played a user (a beginner, a
finance student, an analyst, a messy typer). They wrote 68 chats (115
messages), FinSight answered with Sonnet, and each judged the answers. We
checked the figures with separate queries and fixed causes, not single answers:
- Percentages: code reads how the query calculated a column. `a / b` is a
  fraction (0.1172 -> 11.7%); `100 * a / b` is already a percentage. Before,
  the name decided, and the AI uses `change_pct` for both.
- A calculated number only gets a stored figure's unit and source if the
  column is about that figure, or is in millions or billions by name. An older
  version of a figure only counts if the query reads older versions.
- Time: a note when "last year" gets an older year, when a calendar year gets a
  fiscal year, and when a company's newest report in our data is old.
- "Why": the short answer must say first that the figures cannot show why;
  code checks that it does.
- The table opens by itself when the user asks for a table, a list or a trend.

Reason:
Our own tests compare the query's numbers, not the text the user reads, so
they could not see a right number with a wrong unit.

Alternatives:
A. Tell the AI in the instructions to always return fractions: changes the
   instructions that scored 71 of 83, and it can still forget.
B. Real users first: best, but we have none yet.

Trade-offs:
- The judges are AI models and can be wrong: one called Costco's correct 16-week
  quarters a mistake. Their word is a hint; the database decides.
- Reading the query's text covers the usual forms, not every possible one.
- Result of the first round: 28 good, 31 ok but annoying, 9 bad. All figures we
  recalculated (about 30) were right; the mistakes were in units and wording.
  While fixing, two false units were found in the 83 reference answers: IBM's
  39.6 days shown as "$39,600 million" and Oracle's 29% margin as "$29 million",
  both with a source link.
- The chats were not judged a second time. 13 of the affected answers were
  written again from the saved queries and read by us; all 13 were sensible.
- Cost: $1.57 of Claude credit, plus the helpers on the Claude plan.

---

## D049 — One Company, Two SEC Numbers: Join the Files When Reading (adds to D024)

Date: December 28, 2026

Decision:
A company in `companies.toml` can list `later_ciks`: SEC numbers it files under
after moving to a new parent company. `ingestion/raw.py` joins the files when
they are read; the files on disk stay as the SEC sent them.
- The company keeps its first number (Exxon Mobil: 34088, later 2115436).
- Each report remembers who filed it, so its source link works.
- If the later file is missing, the scripts stop with a clear message.

Reason:
Exxon Mobil moved under ExxonMobil Holdings Corporation on July 1, 2026
(8-K12B). Its new reports are in the new number's file only, so our Exxon data
stopped at March 31, 2026, without any error. A pretend user noticed it (D048).

Alternatives:
A. Two companies in the database: every Exxon question would need both, and a
   year of quarters would be split.
B. Edit the downloaded file by hand: breaks "raw data is never changed", and
   the next download would undo it.

Trade-offs:
- The new number is added by hand. Nothing yet warns when a company simply
  stops filing, except the note in the answer (D048).
- Result: Q2 and Q3 2026 added, 54 figures. 49 are printed in the 10-Qs as we
  store them; the other 5 (cash flows) follow from the printed year-to-date
  totals. No earlier Exxon figure changed. 34 of them are now golden values.

---

## D050 — Claude Sonnet Is the Default Model (closes task 3.6; applies D044, D045)

Date: December 28, 2026

Decision:
Everything starts with Claude Sonnet 5.6 unless told otherwise: the page,
`scripts/ask.py` and the setup check. One line sets it, `DEFAULT_CHOICE` in
`models.py`. The page always starts on the chosen model, ready or not; it no
longer moves to another one that works.

Reason:
It is the only model tested that passed the 80% mark: 71 and 72 of 83 in two
runs. The laptop AI has 58. The user chose it after seeing both scores and costs.
The old page moved to the first model that worked, which could be a paid one
when the free laptop AI was off.

Alternatives:
A. Laptop AI as the default: free, but 58 of 83 and slower (10-40 s).
B. Claude Haiku: about 20 times cheaper per token, but its score is not measured.

Trade-offs:
- About 1 to 2 cents a question, and it needs a key with credit. Without them
  the page says what to do; `scripts/start.sh laptop` starts the free model.

---

## D051 — Demo Mode: Save the AI's Replies, Ask the Database Live (completes D034, D044)

Date: December 28, 2026

Decision:
`scripts/record_demo.py` asks 11 demo questions (9 chats, two with a follow-up) and saves
the AI's replies in `demo/replay.json`, under what the user typed. In demo mode
(`scripts/start.sh replay`) the replies come from that file; the SQL still runs
on the database, and code still checks the short answer against the figures.
The page offers the saved questions as buttons, with the follow-ups.

Reason:
The user will stop paying after the project and wants to show it in interviews
with little setup. The old version looked replies up by the exact text sent to
the AI; that text changes with the data, and it did not cover Sonnet's
follow-ups and short answers (D046, D047).

Alternatives:
A. Save the finished answers: needs no database either, but shows a picture of
   the project, not the project.
B. Keep the exact text as the key: breaks after every data refresh.

Trade-offs:
- Only the saved questions work, and PostgreSQL must run. An unsaved question
  gets a clear message.
- If a figure changes, its old short answer is not shown, only the live
  figures. `record_demo.py --check` finds this for free.

---

## D052 — Close Milestone 3 With Its Open Points Moved to Later Milestones

Date: December 28, 2026

Decision:
Milestone 3 is done. The unfinished parts of task 3.12 move to `GAPS.md`
(G6, G9, G10 extended; G24, G25, G26 new).

Reason:
The definition of done is met: Claude Sonnet 72 of 83 (pass mark 80%), 7 of 7
refusals, 45 of 48 real-user questions, 719 tests. None of the 11 misses, read
by hand, showed a wrong stored figure. On Dec 27 the user wanted better answers
before closing; that work has since been done in large part.

Alternatives:
A. Finish all of 3.12 first: better answers, but "why" questions wait and credit
   would go on more test runs.
B. Drop the open points: they would be forgotten.

Trade-offs:
- The pretend users' chats were not judged again after the fixes (G15).
- One or two runs only; the score moves by chance (G13).

---

## D053 — Milestone 4 Approach: Any Question the Reports Can Answer

Date: December 28, 2026; goals widened by the user December 29

Decision (goals agreed; the technical choices stay proposed until each is tested):
1. **Scope:** any question about the report text; numbers missing from the
   database; math on them; the "why" behind a database number; comparing reports.
2. **Math:** the AI finds the number, code calculates. Always with a disclaimer.
   The database comes first; a report number never replaces a stored one.
3. **Reports:** the whole 10-K, tables included. NVIDIA and Nike fiscal 2024
   first, then all companies (14 fiscal 2024 10-Ks are on disk; not Microsoft's),
   then a second year for the comparison questions.
4. **Splitting:** by headings and paragraphs, about 300-500 words; a table stays
   whole with its title, years and units.
5. **Search:** keywords, then meaning (embeddings), then both, then reranking.
   Each step must raise the score to stay.
6. **Storage:** the PostgreSQL we have.
7. **Writer:** Claude Haiku 5.5 from the passages; code checks each quote. With
   no AI, the passages are shown. Switching as in D044, demo mode as in D051.
8. **Who answers:** simple rules in code choose between database and reports.

Reason:
The first plan covered only "why" and risk questions from two sections. The user
wants every text question answered, and an interview-level project. Our 40
figures cover common number questions; the reports hold the rest. What makes it
credible is the measured score of each step, not the number of tools.

Alternatives:
1. "Why" and risks only: smaller, but competitors, employees or R&D stay
   unanswered.
2. Let the AI calculate: less code, but language models make arithmetic mistakes.
3. Items 7 and 1A only: less noise, but misses most tables and business facts.
   10-Qs too: more period mistakes; later if needed.
4. Fixed-length pieces: simplest, but cuts sentences and tables.
5. Everything switched on from the start: nobody could say what helped.
6. pgvector (needs an install; useful if search is slow); Chroma (a second
   database to keep running).
7. Claude Sonnet as the writer: about 20 times the price per token.

Placed later, each as an experiment with a test that decides (asked by the user):
- **Training our own search model:** Milestone 7, which is about fine-tuning. It
  needs question-passage pairs, which Milestone 4 produces.
- **Several agents:** Milestone 5, compared with one agent on the same questions.
- **Knowledge graph:** after 4.8, if comparison questions fail because facts are
  spread over many passages.

Trade-offs:
- Reading numbers from tables is the hardest part: a wrong year or unit looks
  right. Hence the disclaimer, the passage, and a separate score.
- Haiku was never tested by us (G19); ask before using Sonnet instead.
- More work and more cost than the first plan: at most $0.50 (D054).

---

## D054 — 150 Report Questions, Chosen From What the Target Users Need

Date: December 29, 2026

Decision (asked for by the user: a robust model, tested the way our users ask):
150 questions instead of 60: 90 open, 60 locked. The mix follows the target
users, plus 30 rewordings of open questions. Results are shown by kind and by
user group, not only as one score. Table in `PROGRESS.md`.

Reason:
- Size: a score of 80% on 24 locked questions could really be anywhere from
  about 60% to 91%; on 60 it is about 68% to 88% (95% interval).
- Kinds: the first 30 had only about 4 questions of each kind, too few to see
  which kind is weak.
- Users: in 29,242 real investor questions (D042), 47.5% asked to explain or
  interpret, so "why" is the largest group here.

Alternatives:
A. 60 questions: quicker, but the score is too uncertain.
B. 500 or more, generated: many copies of the same shapes, and the answers could
   not all be checked in the report. Milestone 6 can grow the set.

Trade-offs:
- More hours of writing and checking; each answer must be found in a report.
- All of it is still written by AI. Real people are better evidence (G15).
- The investor study was mostly about market data, so its shares are a guide,
  not a rule.

How they are made (decided by the user on December 29: separate agents, no lower
standards; prompts in `eval/report_question_prompts.md`):
1. Writers get only a user description, never the report, the code or the plan.
   Each user group has one Claude and one Gemini writer.
2. Two finders answer every question separately, with word-for-word quotes.
3. A judge settles differences and drops weak or repeated questions.
4. Code checks every quote, calculation and figure, picks the set and locks part
   of it. The text of locked questions is never printed.

Result for Part A: 128 written, 95 kept by the judges, 15 repeats removed, 60
picked from the 80 left. The finders gave the same answer on 125 of 128.
- Only 9 different fact questions survived, so facts are 9 instead of 13, numbers
  13 instead of 11, risks 8 instead of 6. Part B makes up for it. Rejected:
  taking weaker fact questions to fill the number.
- The locked set came out harder (8 of 20 hard, against 6 of 40 open). Fixed the
  same day with new, unread questions (D055).

---

## D055 — Report Questions Start From What Real People Asked

Date: December 29, 2026

Decision (idea of the user): collect questions real people asked online, keep the
link, reword them for NVIDIA and Nike, and answer them the same way as in D054.
Added to the 60, so Part A has 113 questions, 38 of them locked.

How:
1. Four agents collected 213 questions from 100 pages on 33 sites: forums, earnings
   calls, professional question sets, companies' own investor FAQs, and users of
   similar apps. They also noted 15 complaints about such apps.
2. Another agent opened 22 of the links at random: 18 confirmed, 2 were a tool
   maker's own demo examples, 2 could not be checked. That demo page, adverts and
   bank-only questions were removed: 175 left.
3. 76 were chosen by code and given to two agents that reworded them without seeing
   the reports: 67 written, 9 fitted neither company or were too vague.
4. Two finders, a judge and the code checks, as in D054. 7 repeats removed, 7 more
   dropped by the judges: 53 kept.
5. The locked set was drawn again, only from questions nobody building the search
   had read: 15 of 38 are hard, against 27 of 75 open.

Reason:
- Real people ask different things: only 7 of the 67 repeated another question.
- Real questions are harder. The report fully answers 12 of the 53, partly 24, not
  at all 17; of the AI-written 60 it fully answers 48. People build in wrong or old
  assumptions and rarely name a year.
- Of the 204 questions that were not adverts, 18% cannot be answered from a yearly
  report (price, forecast, advice), so "I don't know" must be tested well.

Alternatives:
A. Keep only the AI-written 60: the score would look better than real use.
B. Replace them all: real lenders and real "why" follow-ups are too few.
C. Copy the posts word for word: other people's text, and mostly about other companies.

Trade-offs:
- They are real needs in our words, not people using our app (G15).
- Reddit and Money Stack Exchange could not be opened. Quora is the largest single
  source, often seen only as a title. The shares above depend on where we looked.
- Few lender questions (2 of the 53).
- One judge opened the checker's code and three older answers, against its
  instructions. Kept: neither tells it anything about the search.

---

## D056 — How a Report Is Cut Into Pieces

Date: December 29, 2026 (built and tested in task 4.2)

Decision:
1. **Size** (changed to 200 words in D057; the numbers below are for 450):
   paragraphs under the same heading, at most 450 words. After 150 words
   a new heading starts a new piece, so very short sections share one.
2. **Tables** stay whole, with the short sentence before them and their footnotes.
   A longer table or paragraph is its own, longer piece.
3. **Never cut:** a paragraph, a table row, or from one Item of the 10-K to the next.
4. **Left out:** page headers and footers, and the list of contents. A sentence cut
   by a page break is joined again. Pictures cannot be read as text (G27).
5. **Each piece knows** its report, Item, headings, printed page and link. If it holds
   parts of two sections, it is named after what they share, not after one of them.
6. **Headings** are found by their look (all bold, or larger type), because the two
   companies write them differently.
7. **Stored** in two PostgreSQL tables, `reports` and `report_pieces`, apart from the
   number tables: loading a company's numbers again must not delete its report. The
   read-only user can read them.

Result: NVIDIA 180 pieces, Nike 190; half have under about 290 words. All 334 quotes
of the answer key are inside one piece, and table rows keep their years and unit.

Reason:
A number without its year or unit is the mistake we fear most. Small pieces make the
search exact and the AI cheaper; whole paragraphs and tables keep the meaning.

Alternatives:
A. Fixed length: simplest. We ran the same tests on pieces of 5 lines: they failed.
B. One piece per section: some risk or tax sections are thousands of words.
C. Pieces that overlap: the same sentence would be found twice. We can add it if the
   search misses answers at the edges.

Trade-offs:
- 12 of the 370 pieces are longer than 450 words, the longest 860 (Nike's list of
  executives). Many small search models read only about 350 words, so the length a
  model can read is a condition when we choose one in 4.3.
- The link opens the start of the section, not the sentence.
- Tested on two reports. Other companies' files may be laid out differently, so the
  same tests run again for each one in 4.7.

---

## D057 — Keyword Search First, With Pieces of 200 Words

Date: December 29, 2026 (task 4.3, step 1)

Decision:
1. **Keyword search** with the BM25 formula, written as one SQL query. Rare words
   count more, and long pieces get no advantage. No new library.
2. **Pieces of up to 200 words** instead of 450. Tables and paragraphs still stay whole.
3. The search also reads the company, year and section titles of each piece.
4. A follow-up ("why?") is searched together with the question before it. Task 4.6
   replaces this with a rewritten question.
5. **How it is scored:** the 61 open questions that have an answer in the report. A
   piece is right if it holds an expected quote, for a table row with its years.
   Two measures: the first 5 pieces (the target of 80%), and the first 1,400 words.

Result, same amount of text to read (1,400 words):

| Pieces up to | Questions found | Proof found | Top 5 |
| --- | --- | --- | --- |
| **200 words** | **46 of 61** | 53% | 42 |
| 450 words | 39 | 44% | 43 |
| 800 words | 35 | 40% | 45 |

Reason:
- The rule was fixed before the test: change the size only if another one finds at
  least 3 more questions for the same reading. Five large pieces hold more text than
  five small ones, so the top 5 alone would favour large pieces.
- 200 words was best at every amount tried, from 700 to 4,000 words.
- BM25 against PostgreSQL's own ranking: 42 and 39 in the top 5 (46 and 45 for the
  same reading). At 450 words, 43 and 37.

Weak points found:
- **Other words:** "How many people work at NVIDIA?" misses "29,600 employees".
- **Typos and rewordings:** 2 of 12 found, against 8 of 12 as first asked.
- Numbers (7 of 12) and "why" questions (10 of 16) are the weakest kinds in the top 5.

Alternatives:
A. PostgreSQL's own ranking: built in, but does not know which words are rare.
B. A search engine such as Elasticsearch: made for millions of texts, one more
   program to run.
C. Keep 450 words: fewer pieces, but fewer answers for the same reading.

Trade-offs:
- 61 questions are few. 46 against 39 could still be luck (about 7%), and the titles
  helped by only 2 questions. Checked again with meaning search: 200 words stays (D058).
- 88 of the 651 pieces are longer than 200 words, because a table or paragraph stays
  whole; 24 are longer than 350.

---

## D058 — Meaning Search With a Small Free Model on the Laptop

Date: December 29, 2026 (task 4.3, step 2; download approved by the user)

Decision:
1. **Model:** `qwen3-embedding:0.6b` (639 MB, Apache 2.0 license), run by Ollama, which
   was already installed. It turns each piece and each question into 1,024 numbers;
   similar meanings get similar numbers. Nothing leaves the laptop, no cost.
2. **Storage:** the numbers are in PostgreSQL (`report_vectors`, 3.7 MB for 651 pieces),
   and one SQL query compares them. No pgvector: a question takes 80 ms.
3. **It stays, together with keyword search**, not instead of it.
4. A text too long for the model, a missing model, or a piece without its numbers is
   an error with an instruction, never a silent gap.

Result on the 61 open questions (12 of them also asked in other words):

| | Keywords | Meaning |
| --- | --- | --- |
| Right piece in the top 5 | 42 (69%) | 44 (72%) |
| First 1,400 words | 46 (75%) | 49 (80%) |
| **Reworded questions, top 5** | **2 of 12** | **8 of 12** |
| "Why" questions, top 5 | 10 of 16 | 13 of 16 |
| Lender questions, top 5 | 6 of 9 | 2 of 9 |

Reason:
- The rule was fixed before the test: keep it if it finds at least 3 more of the 61, or
  at least 3 more of the 12 reworded. The first failed (+2), the second passed (+6).
- They miss different questions: 11 are found only by meaning, 9 only by keywords, 33 by
  both. Used together, at most 53 of 61 (87%) can be reached from their top 5 lists.
- Many misses are near: "How many people work at NVIDIA?" went from place 138 to 7.
  Moving good pieces up from places 6-12 is what reranking is for.

Alternatives:
A. `nomic-embed-text` (274 MB): smaller, older. `embeddinggemma` (622 MB): similar size.
   Neither was tested; the first model was enough to answer "does meaning help?".
B. A paid embedding service: costs money and sends the text away.
C. pgvector: worth an install only when search is slow, with many more reports.

Trade-offs:
- It needs Ollama running. Without it, keyword search still works (for 4.4).
- It always returns something, also when the report has no answer, so a good place in the
  list proves nothing. "I don't know" must come from reading the passages (4.4).
- Weak on exact terms such as "covenants" and "credit agreements", which lenders use.
- The instruction put in front of a question was written once and not tuned on the tests.

**Checked afterwards (Dec 29, the user asked): is 5 the right number, and is 200 words
also right for meaning search?** Neither had been tested. One-off measurement, same 61
open questions, nothing stored.

*How many pieces?* "The best 5" came from the first plan, when pieces had 450 words
(about 1,500 words to read). With 200-word pieces, 5 is only about 870 words.

| Pieces read | Keywords | Meaning | Reworded, meaning | Words to read |
| --- | --- | --- | --- | --- |
| 3 | 36 | 37 | 7 of 12 | 540 |
| 5 | 42 | 44 | 8 | 870 |
| **8** | **49** | **51 (84%)** | **10** | **1,400** |
| 10 | 49 | 52 | 10 | 1,750 |
| 15 | 50 | 58 | 12 | 2,600 |
| 20 | 52 | 59 | 12 | 3,500 |

- **Proposed, not decided:** the AI reads the best 8. That is the biggest step for the
  extra reading, and the same 1,400 words the sizes were compared with. To be confirmed
  with real answers in 4.4: more text costs more and can distract the AI.
- **The target stays 80% in the top 5.** Counting 8 instead would reach it without any
  better search. Both numbers are reported from now on.

*Which size, with meaning search?* Same rule as D057 (at least 3 more questions for
1,400 words, or no change):

| Pieces up to | Reading 1,400 words | Top 5 | Reworded, 1,400 words |
| --- | --- | --- | --- |
| **200 words** | **49 of 61** | 44 | 10 of 12 |
| 450 words | 46 | 49 | 12 |
| 800 words | 40 | 47 | 10 |

- 200 words stays. It was best for all 61 questions at every amount from 700 to 4,000
  words. The lead over 450 is small (3 questions), and 450 did slightly better on the
  reworded ones.
- In the top 5, 450 wins only because five such pieces hold 1,520 words, not 860.

---

## D059 — Both Searches Together, Joined by Place

Date: December 29, 2026 (task 4.3, step 3)

Decision:
1. Every question goes to both searches, and the two lists are joined by **place**:
   each piece gets 1 / (60 + its place) from each list, added up. The method is called
   reciprocal rank fusion (RRF). Scores are not used, because the two scales differ.
2. The usual value 60 and the first 100 of each list were set before the test and are
   not tuned on it.
3. Without Ollama the joined search is an error with an instruction, never a keyword
   result that looks like the full search. What the chat page does then: task 4.4.

Result on the 61 open questions:

| | Keywords | Meaning | Both |
| --- | --- | --- | --- |
| **Top 5** | 42 (69%) | 44 (72%) | **48 (79%)** |
| Top 8 | 49 (80%) | 51 (84%) | 51 (84%) |
| Reworded, top 5 (of 12) | 2 | 8 | 8 |
| Lender questions, top 5 (of 9) | 6 | 2 | 5 |
| Number questions, top 5 (of 12) | 7 | 7 | 7 |

Reason:
- The rule was fixed before the test: it stays if it finds at least 3 more than meaning
  search alone in the top 5 or the top 8, and does not lose 3 or more on the other one
  or on the reworded questions. Top 5: +4. Top 8 and reworded: the same.
- It repairs the weak spot of meaning search: lender questions with exact terms.

Not good enough yet:
- **One question short of the target** (49 of 61 is 80%). Four of five other settings
  give 49. They were tried only to see how stable the result is, so 48 stays: choosing
  a setting because it passes this test would make the score worth less.
- **Number questions stay at 58%**, under the floor of 70% per kind. Lenders, too, are
  at 56%.
- In the top 8 it is no better than meaning search alone: 5 questions gained, 5 lost.
- The gain over meaning search alone could be luck (7 gained, 3 lost: about 34%).
- **A bad keyword list pulls good pieces down.** "does nvidia make its own chips in its
  own factorys": first place by meaning, place 46 together.

For reranking (step 4): the best 20 by meaning already hold the right piece for 59 of 61.
So the second model should read the best of each list, not only the top of the joined one.

Alternatives:
A. Add the scores after bringing them to one scale: needs a weight, tuned on 61 questions.
B. Meaning search alone: simpler and as good in the top 8, but weak on exact terms.
C. Pick one search per question: needs a rule that knows which one is right.

Trade-off: 113 ms per question instead of 38 (keywords) or 80 (meaning).

---

## D060 — Reranking Tested and Dropped

Date: December 29, 2026 (task 4.3, step 4; download approved by the user)

Decision: **no reranking.** The search stays as in D059, both searches joined by place.

What was tested: `Alibaba-NLP/gte-reranker-modernbert-base` (599 MB, Apache 2.0, revision
`f7481e6`), run on the laptop with `onnxruntime`. It read the question together with each of
the best 20 cards of both searches (24-40 cards) and put them in a new order.

| | Joined search (D059) | With reranking | Reranking, card text without titles |
| --- | --- | --- | --- |
| **Top 5** (of 61) | **48** | 42 | 43 |
| Top 8 (of 61) | 51 | 47 | 48 |
| Reworded, top 5 (of 12) | 8 | 7 | 8 |
| Time per question | 0.1 s | 4.1 s, slowest 8.1 s | not measured on its own |

Reason:
- The rule was fixed before the test: at least 51 in the top 5, no loss of 3 or more in
  the top 8 or on the reworded questions, and about 3 seconds at most. It failed on the
  top 5, the top 8 and the time.
- It was not a mistake in our use of the model: it gives the scores its makers publish.
  The section titles were not the cause either (last column, same rule).
- The right card was among those it read for 59 of 61 questions, and it moved good ones
  down. "What is the total amount available under Nike's revolving credit facilities?":
  the right note went from place 1 to 16, behind a list of exhibits.
- It helped number questions (8 of 12 instead of 7) and hurt risk questions (7 of 14
  instead of 11).

Looked at, not adopted: joining the reranker's order with the search's order gives 50 and
53. That is below the 51 of the rule, thought of after seeing the result, and as slow.

Alternatives:
A. `ms-marco-MiniLM-L6-v2` (91 MB): smaller and probably faster. Not tested. Every further
   try on the same 61 questions makes a lucky result more likely.
B. `Qwen3-Reranker-0.6B`: larger, needs PyTorch, probably slower still.
C. Train our own on our question and passage pairs: planned for Milestone 7.

Correction: the estimate of 51 cards longer than 512 tokens was too high; it is 30 of 651.

The code and the two libraries were removed. The result per question is kept in
`eval/runs/search_reranked.json`. The model file is still in `~/finsight-models/`.

---

## D061 — One Natural Answer From the Database, the Report, or Both

Date: December 29, 2026; changed December 30 at the user's request, then approved step by
step (task 4.4). Step 1, the writer and its checks (points 1 and 3 to 6), is built; no AI has
written an answer with it yet. The rest is planned. (Later that day: step 2, the first ten
real answers, D062.)

Wanted by the user: FinSight is one product. Every question gets one short, natural answer,
whether the facts come from the database, the report or both. No separate parts and no
"Proof" heading; the sources are mixed into the text.

The design:
1. **One answer:** two to four plain sentences. A table only when the user asks for a list.
2. **Who supplies the facts:** Haiku sorts each NVIDIA or Nike question: database, report or
   both. All other questions go to the database as today. This changes point 8 of D053
   (simple rules in code).
3. **Sources stay, but quiet:** a small number after a sentence, only one when the next
   sentence has the same source. One closed "Sources" line under the answer opens to the
   filing, the page and the exact sentence. All database figures share one number.
4. **How a source is tied to a fact:** code numbers every report sentence, table row and
   database figure it gives to the AI. The AI returns the numbers used for each sentence and
   code shows those lines, so a shown quote is always the report's own text.
5. **A fixed form for the reply:** the sentences, each with its line numbers, and one sentence
   on what is missing. Code reads "fully", "partly" or "not found" from that. The user sees a
   normal sentence, such as "The report doesn't say why".
6. **A check on figures:** every figure must be in a line its own sentence names, with the
   same unit, year and sign; a table figure takes unit and year from the table's header.
   Rounding only as in D062; no calculation, also not in words ("doubled"), until 4.5. The AI is told that
   the database wins if both have a figure. If the check fails, one retry with the reason;
   after that the best passages are shown without a written answer.
7. **Writer:** Claude Haiku 5.5 for every answer that uses the report, reading 8 pieces (D058),
   5 as the comparison. Database-only answers keep Sonnet's tested short answer (D047); a
   single figure becomes a sentence written by code, which is free.
8. **When something is off:** without Ollama, keyword search alone, with a note. Without a
   paid AI, the best passages and no written answer.

Measured for this plan (free: Claude's token counter, 25 of the 75 open questions):

| Way of proving | Reads per question (average) | Works with |
| --- | --- | --- |
| **Numbered sentences, 8 pieces** | 4,382 tokens | every AI we use |
| Numbered sentences, 5 pieces | 2,993 | every AI we use |
| Claude's built-in citations, 8 pieces | 5,826 | Claude only |

- Price per question with Haiku: about $0.001 (4,382 tokens read, $0.10 a million; 1,000
  written, $0.50 a million). The 1,000 is an estimate until 10 questions are measured.
  Sonnet would be about 20 times that, more than the credit left for a full run.
- Sorting by simple word rules sends 52 of the 75 open report questions to the right place
  (69%). "does nike sell more thru other retailers or straight to shoppers" goes to the
  database, because "sell" sounds like revenue.

The check itself, measured (free) on the 61 answers of our own key, with copies that hold a
mistake on purpose:

| | Result |
| --- | --- |
| Right sentences accepted | 142 of 152. The other 10: 9 hold a calculation, 1 a year with "nothing due" |
| Wrong unit (million, billion) | caught 70 of 70 |
| Wrong digit | caught 111 of 118; the 7 others are, by chance, another figure of the same lines |
| Wrong year | caught 16 of 20; the 4 others are in text that names no year, or two |

Alternatives:
A. Claude's built-in citations: the quote is also exact by design, and Anthropic reports
   better quotes than with prompts alone. But it reads a third more, works only with Claude,
   and cannot be combined with a fixed form for the reply.
B. The AI copies the sentence itself: simple, but it can change a word, and it writes more.
C. Two parts on the page, figures and then "Proof" (the first plan, December 29): easier to
   build and to check, but it reads like two tools. The user turned it down.
D. A switch on the page (numbers or report): free and never wrong, but the user must know
   where an answer is. Kept in mind if sorting fails.

Trade-offs:
- An exact quote can still be the wrong proof, and code cannot check a sentence without a
  figure ("because of higher prices"). So the answers are also read by hand (G29).
- Other words are no problem, other numbers are (tested December 30): "Chinese shoppers brought
  in $7,545 million" passes for the row "Greater China | 7,545", "$7.5 billion" was stopped until D062.
- What others do (looked up December 30): a second model scores whether the passages support
  the answer, with a threshold (AWS Bedrock's contextual grounding check); numbers are checked
  by a solver, not by an AI (VeriFin, arXiv 2608.10213: on its own test 304 right answers
  accepted and 0 wrong ones, against 166 and 87 with an AI as judge). We have the check on
  numbers, not the one on meaning. Whether to add it is decided from the answers read in 4.4.
- In one flowing text the reader sees less easily what is checked data and what the AI read
  in the report. The small numbers and the disclaimer for report numbers keep that visible.
- Sorting adds one short AI call (about $0.0002) for NVIDIA and Nike questions.

## D062 — The Check Accepts Correctly Rounded Amounts

Date: December 30, 2026. Approved by the user and built (task 4.4). Changes point 6 of D061.

Problem: the check wanted every figure exactly as the source has it. "$7.5 billion" for 7,545
in millions was stopped, although it is right and easier to read (G31).

Rule: code converts or rounds the source's figure itself and compares.
- Only amounts of money, shares and counts from 1,000 up. Percentages, points and amounts per
  share stay exact, because there a small change is often the whole story.
- Correct to the last digit shown, and at most 5% off: "$7.6 billion" and "about $8 billion"
  are stopped for 7,545 million.
- A whole number needs a word such as "about". "Almost" and "over" must point the right way.
- Unit, year and sign are checked as before.
- Haiku is told to write amounts of a billion or more in billions with one decimal.

Measured (free) on our own answer key: 61 of 61 correctly rounded amounts pass. One tenth too
high or too low: 116 of 122 stopped; the other 6 are the rounding of another figure in the same
lines. The results of D061 did not change.

Alternatives: exact copies only (safe, stiff to read); a second AI as judge (costs money and can
make the same mistake); code rewrites the figures after the AI (cannot fix the words around
them).

Trade-off: answers from the database alone keep "$51,362 million" (D047), so the two kinds of
answer look slightly different. The sources always show the exact figure.

## D063 — How the Written Answers Are Graded, and How Many Cards the AI Reads

Date: December 30, 2026. The rules were written down before the run (task 4.4, step 3).

Runs: Claude Haiku 5.5 answers all 75 open questions with 12 cards and with 8 cards, and the 13
rewordings with 12 cards. Hard stop at $0.22 in all.

Grades, by reading, against the "must have" list of the answer key:
- **Right:** every must-have is in the answer, in any words, and nothing in it is false or
  misleading.
- **Partly:** a must-have is missing or unclear, but what is there is true.
- **Wrong:** something false, or "the report doesn't say" about something it does say, or no
  answer.
- For the 14 questions without an answer in the report, right means that it says so and makes
  up nothing.

The two runs are graded mixed together, without showing which answer had 8 or 12 cards.

Number of cards: 12 only if it gives at least 3 more right answers of the 61 than 8. Otherwise 8,
because it is cheaper and faster.

Pass marks (D061): at least 45 of 61 right; "I don't know" for all 14; the source supports the
answer in 90%.

### Result (December 30): 12 cards, and the pass mark for right answers is missed

| | 8 cards | 12 cards | Pass mark |
| --- | --- | --- | --- |
| Right, of the 61 the report answers | 24 | **31** | 45: **missed** |
| Partly | 18 | 15 | |
| Wrong | 19 | 15 | |
| Says it does not know, of the 14 it does not answer | 14 | 14 | 14: passed |
| Answers whose sources support every sentence | not checked | 59 of 65 (91%) | 90%: passed |
| Cost per question | $0.0010 | $0.0015 | |
| Time per question (the middle one) | 5.2 s | 5.7 s | |

**12 cards** win by 7, more than the 3 the rule asked for. Paid: $0.2055 in all.

- **All 15 wrong answers have the same fault:** "the report doesn't say", about something it does
  say. In 2 of them the answer is right and only the closing sentence is false. No wrong number
  and no invented reason was found.
- **Why:** 22 of the 30 answers that are not right were written without all the cards needed. When
  all were there, 27 of 35 answers are right (77%).
- 5 of the 15 "partly" answers only lack a calculation, which is task 4.5.
- By kind: why 12 of 16, numbers 7 of 12, facts 6 of 13, risks and debt 5 of 14, math 1 of 6.
  By user: analysts 14 of 20, everyday investors 8 of 17, people who study a company 6 of 15,
  lenders 3 of 9.
- Rewordings: 5 of 13 right; the same 13 in their first wording: 8. The grade changed for 4.
- Of 185 sentences, 179 are backed by the lines they name. The others: 4 times "the report
  doesn't say", one true claim with the wrong line, one link the AI made itself.
- Even 24 cards would hold all the proof for only 40 of the 61. A second search for what the AI
  calls missing would complete 6 of the 22 (measured for free). So neither is enough alone.

Limits: one grader, the assistant that builds the app; the user can check every verdict in
`eval/runs/answers_12_cards.md`. The search was tuned on the same questions, and 10 of them were
read before the instructions were changed. The locked questions decide in 4.9.

## D064 — Search in the Report's Words, and a Second Time for What Is Missing

Date: December 30, 2026. Approved by the user (task 4.4, step 3b). Rules written before the paid run.

What changes:
1. Before the search, Claude Haiku writes up to three search texts in the words a report uses. The
   question itself is always searched too; all lists are joined with equal weight (D059's method).
2. The AI reads the best 12 cards (D063) and answers. If something is missing, it gives search words
   for that part; the code searches again, and the AI answers once more from the cards it used plus
   up to 8 new ones. A worse second answer never replaces the first.
3. The answer says "I didn't find it", never "the report doesn't say": the AI reads about 12 of more
   than 300 cards, so it cannot speak for the whole report.

Alternatives: only read more cards (all the proof is in 24 cards for 40 of 61, in 12 for 35: dearer
and still short); a bigger search model (a new download, all cards again); only change the wording
(honest, but no answer gets better).

Grading: the rules of D063, unchanged where it matters. "I didn't find it" for something the report
does say still counts as **wrong** if it is the whole answer, and as **partly** if a must-have is
missing. So the new wording alone cannot raise the score. Pass marks unchanged: 45 of 61 right, 14 of
14 "not in the report", sources support 90%.

### Result (December 30): much better; the pass mark is not decided yet

The run stopped at its money limit after 69 of the 75 questions, so all counts are for those 69.

| | Before (D063) | With the second look |
| --- | --- | --- |
| Right, of the same 58 questions the report answers | 29 | **42** |
| Partly / wrong | 14 / 15 | 14 / 2 |
| Says it does not know, when the report has no answer | 11 of 11 | 11 of 11 |
| Answers whose sources support every sentence | 91% (59 of 65) | 98% (58 of 59) |
| A right card in the top 5 (all 61) | 48 | 55 |
| All the proof in the first 12 cards (all 61) | 35 | 43 |
| Cost per question | $0.0015 | $0.0022 |
| Time per question (the middle one) | 5.7 s | 10.7 s |

- To pass, all 3 answerable questions not asked yet (NV83, NV92, NV95) must be right.
- No answer claims any more that the report "doesn't say" something it does say.
- The 2 wrong ones have no answer: our own check stopped a right amount (G36).
- By kind: facts 12 of 12, numbers 10 of 12, why 13 of 16, risks 7 of 12, math 0 of 6 (task 4.5).
- 3 answers got worse, from right to partly: NK61, NK93, NV06.
- Limits of this test: graded by the assistant that built it, and not blind, because the new wording
  shows which run an answer is from. The search was built knowing which open questions had failed. The
  locked questions (4.9) are the fair test.
- Paid: $0.1569 (search words alone $0.0062, answers $0.1507).

### All 75 asked (December 30): 44 of 61, the pass mark is missed by one

The last 6 questions cost $0.0182: 2 of the 3 answerable ones are right, NV92 partly. In all **44 of 61
right**, 15 partly, 2 wrong; 14 of 14 "not in the report"; sources support 63 of 64 answers. Paid for
step 3b: $0.1751.

NV92 decides it. "Does nvidia have a monopoly on AI chips?" is answered well, but it does not say that
the report calls the market very competitive, which is a must-have (both earlier answers had it). The
rule was written before the run, so it stays "partly".

The 17 that are not right, by cause:

| Cause | Questions | Fix |
| --- | --- | --- |
| A calculation is missing | 5: NK29, NK50, NK60, NK61, NV41 | Task 4.5: code does the math |
| Our own check stopped a right amount | 2: NV22, NV62 (NV62 also needs a calculation) | G36, free |
| The AI had the card and left a point out | 6: NK93, NV06, NV10, NV14, NV78, NV92 | G38 |
| A needed card was not found | 4: NK04, NK64, NV17, NV73 | G39 |

Search score with the AI's words, per kind (top 5, measured free on December 30): why 15 of 16, facts
12 of 13, risks 13 of 14, numbers 9 of 12, math 6 of 6; 55 of 61 in all. Task 4.3 reaches both its
targets (80% overall, no kind under 70%).
