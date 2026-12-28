<!-- AUDIT.md — data consistency audit of the ingestion pipeline (before the database schema) -->

# Data Consistency Audit (December 11, 2026)

> **Where it stands (December 28, 2026):** this page records the audit as it
> was on December 11. Since then the confirmed bugs were fixed, all 15 companies
> pass the validation gate and are in the database. The issue table below shows
> what is fixed; what is still open is in `GAPS.md` (G5, G7, G16, G18).

**Scope:** the annual and quarterly cleaning code (`finsight.ingestion.annual`,
`annual_checks`, `quarterly`) and its output for the 15 downloaded companies,
with Microsoft in detail. **Read-only:** no project code or data was changed.
The audit scripts are temporary (session scratchpad), not part of the repo.

**Data audited:** 15 company-facts files (downloaded Nov 25, 2026); 9,547
annual metric-years and 34,967 metric-quarters with defaults.

## Summary

| # | Check | Result |
| --- | --- | --- |
| 1 | Fiscal years and periods | **PASS** (3 harmless date quirks) |
| 2 | Default selection | Annual **PASS**; quarterly **FAIL** (issue I2) |
| 3 | Quarters add up to the year | **WARNING** (59 of 3,972; the check cannot see issue I1) |
| 4 | Derived values | **FAIL** (issue I1: 183 wrong Q4 values; inputs not stored, I4) |
| 5 | Source references | **PASS** for traceability; **WARNING** for fields not kept (I4) |
| 6 | Precision and data types | **PASS** |
| 7 | Completeness and duplicates | **PASS** for duplicates and nulls; **FAIL** for one tag choice (I3) |
| 8 | Cross-checks | **PASS**: 68 of 68 Microsoft values match the filed statements |

**Ready to load into the database?** **Not yet.**
- **Annual data:** verified for Microsoft, except one confirmed bug at J&J (I3).
- **Quarterly data:** has two confirmed bugs (I1, I2) affecting 386 default
  values.
- **Schema:** issue I4 changes what the schema must store (calculation
  inputs), so it should be decided first.

---

## 1. Fiscal years and reporting periods: PASS

**Why it matters:** "FY2025 revenue" must mean Microsoft's year July 2024 –
June 2025, not the calendar year and not the year of the report that
contains the number.

**Evidence:**
- All 20 Microsoft year-ends found are June 30 (2007–2026). Each fiscal year
  has 4 contiguous quarters; e.g. FY2025 = Jul 1–Sep 30, Oct 1–Dec 31,
  Jan 1–Mar 31, Apr 1–Jun 30.
- **The FY2025 question:** the FY2025 quarterly revenue *defaults* show
  filing dates from October 2025 to July 2026, because each FY2026 10-Q
  repeats last year's quarter as a comparison column, and "latest filed"
  picks that copy. The periods are genuinely FY2025, and the values are
  identical to the original 10-Qs:

  | Quarter | Period | Value | First reported | Default copy from |
  | --- | --- | --- | --- | --- |
  | Q1 | 2024-07-01 – 2024-09-30 | 65,585,000,000 | 10-Q filed 2024-10-30 | 10-Q filed 2025-10-29 |
  | Q2 | 2024-10-01 – 2024-12-31 | 69,632,000,000 | 10-Q filed 2025-01-29 | 10-Q filed 2026-01-28 |
  | Q3 | 2025-01-01 – 2025-03-31 | 70,066,000,000 | 10-Q filed 2025-04-30 | 10-Q filed 2026-04-29 |

  So filing year and value year are not confused. Citing the latest copy is
  correct but less natural than the first report (issue I8).
- The labels come from the period's end date, never from the SEC `fy` field.
- Across 65,928 kept quarterly facts (15 companies), every 6-month period is
  Q2 and every 9-month period Q3.
- **Harmless quirks** (right quarter, odd dates):
  - Deere dates its year start Nov 1 while the year ended Nov 2.
  - Oracle has a stray 2019-06-01 year-end from a start-date typo.
  - Microsoft's FY2018 10-K dates Q1 FY2017 as starting July 2.

## 2. Default selection: annual PASS, quarterly FAIL

**How the code picks `is_default`:** among all versions of one metric for one
fiscal year (annual) or one fiscal quarter (quarterly), the one from the
**most recently filed report** wins. Ties are broken by accession number,
then period end (`mark_defaults`, `mark_quarter_defaults`). Older versions
are kept (D008).

**Evidence:**
- **Exactly one default:** 9,547 of 9,547 annual metric-years and 34,967 of
  34,967 metric-quarters have exactly one. There are no same-day ties with
  different values, and no same-filing conflicts in the quarterly facts.
- **Restatements:** 939 annual metric-years have more than one value; the
  default is the restated one, as D008 intends. In 68 of them the restated
  version uses a different tag than the original.
- **Annual:** 83 metric-years have versions with different period dates
  (Deere's 52/53-week dating); only 7 also differ in value, and those are
  real restatements.
- **Quarterly (FAIL):** 2,813 quarterly defaults come from a **10-K's
  quarterly table**. In 203 of them, the value differs from the company's
  own 10-Q. Many are legitimate later corrections:
  - J&J 2022, recast after the Kenvue spin-off.
  - Apple 2013 EPS, adjusted for the 7-for-1 split.
  - Deere, rounding to $0.1 million.

  But some are **confirmed filing errors** that "latest filed" turned into
  defaults (issue I2).

## 3. Quarters add up to the year: WARNING

**Why it matters:** for amounts that add up (revenue, costs, cash flows), the
four quarters should equal the full year. A gap means something is
inconsistent. The check is applied only to the 19 metrics that can be added
up: never to balances, per-share values or share counts.

**Evidence:**
- 59 of 3,972 checked metric-years (1.5%) do not add up:
  - 50 involve restated values, e.g. Microsoft FY2016 revenue: the quarters
    as first reported total 85.3B, but the FY2018 10-K restated the year to
    91.2B.
  - 9 involve different tags or meanings, e.g. Oracle's revenue error (I2).
- **Mixing versions, confirmed:** the defaults combine original quarters with
  a restated year. That is legitimate reporting (Microsoft never restated
  its FY2016 quarters), but answers must say which version they use (I5).
- **Limit of the check:** a Q4 calculated as year − 9 months always makes the
  sum equal the year, so the check cannot detect wrong derived Q4 values
  (issue I1, I6).

## 4. Derived values: FAIL

**Why it matters:** a calculated number is only correct if both inputs
describe the same thing under the same accounting.

**Evidence:**
- 6,830 derived quarters: 1,513 Q2, 1,562 Q3, 3,755 Q4.
- **Q4 = (latest) year − (latest) 9 months mixes versions.** In 258 cases
  the year was restated *after* the 9-month figure was filed. In **183** of
  them, Q4 changes by more than 1% when computed from the same-era pair
  (issue I1). Examples:

  | Company, metric | Our Q4 | Same-era Q4 | Why |
  | --- | --- | --- | --- |
  | IBM cost of revenue FY2019 | **−3.80B** (impossible) | 10.68B | Year recast after the Kyndryl spin-off; 9 months not |
  | Microsoft pretax income FY2016 | 9.23B | 3.35B | Year restated in the FY2018 10-K (new revenue rule) |
  | Exxon revenue FY2020 | 48.67B | 45.74B | Year restated in the FY2022 10-K |

- Annual formulas: all 1,036 derived annual values recompute exactly from
  the raw parts of their own filing.
- **Not kept:** derived quarters store their filings but **not their input
  values, input tags or start dates** (issue I4).

## 5. Source references and provenance: PASS (traceability), WARNING (fields)

**Why it matters:** every number in an answer must be citable to the SEC
filing it came from.

**Evidence:**
- **Traceable:** all 21,527 reported annual values and all 59,780 reported
  quarterly values match one raw SEC entry exactly (tag, unit, accession
  number, start, end, value). Form and filed date match too.
- **Formats:** every accession number has the SEC format
  `##########-##-######`, and no filing has two different forms or filing
  dates in the raw data.
- **Kept fields:**
  - Annual records keep tag or formula, accession number, form, filed date,
    start and end.
  - Quarterly records keep only the end date, the filings and the latest
    filing date: the start date, form and unit are dropped.
  - Derived records drop their input values (issue I4).

## 6. Precision and data types: PASS

**Why it matters:** money must not pick up rounding errors such as
0.30000000000000004.

**Evidence:**
- All 94,344 USD values and all 6,541 share counts are whole numbers
  (Python `int`), and every calculation on them is exact integer arithmetic.
- The 11,802 per-share values (EPS, dividends per share) are decimals
  (`float`). Each one prints back exactly as in the SEC file, and none is
  ever used in arithmetic.
- Division only happens for display, in the scripts.
- **For the database:** store amounts as `NUMERIC` and read the JSON with
  `parse_float=Decimal`, so per-share values stay exact (issue I9).

## 7. Completeness and duplicates: PASS, one FAIL (I3)

**Why it matters:** gaps must be real (the company did not report the item),
not losses in our code. Two copies of one fact must not be counted twice.

**Evidence:**
- **Clean:** no exact duplicate rows, no empty values. 41 entries in another
  unit ("pure") are ignored by design.
- **Microsoft gaps, all explained:**
  - FY2008 balances: the first machine-readable 10-K is FY2010, and its
    balance sheet only goes back to FY2009.
  - D&A and acquisitions after FY2011: custom tags.
  - Quarterly Q4 EPS after FY2020, and Q4 share counts: not reported and
    cannot be calculated.
  - Lease liabilities before FY2016: not reported under catalog tags.
- **Catalog gap:** Microsoft's short-term investments FY2009–FY2017 are
  missing because Microsoft used the older tag
  `AvailableForSaleSecuritiesCurrent`, which is not in the catalog (I7).
- **Several tags for one metric in one filing:** 594 annual and 1,046
  quarterly cases. The first tag in priority order is used.
  - **Usually right:** the first tag is the total and the other a part
    (inventory vs finished goods; cash and equivalents vs cash).
  - **One confirmed wrong choice (I3):** J&J tags a small sub-item as
    `ResearchAndDevelopmentExpense` (e.g. 0 in FY2021, 0.48B in FY2023) and
    its real R&D total as `ResearchAndDevelopmentExpenseExcludingAcquiredInProcessCost`
    (14.3B, 15.1B).
  - **Open definition question (I10):** Exxon revenue uses contract revenue
    (237B) rather than total revenues (244B).

## 8. Additional checks: PASS, with findings

- **Against Microsoft's filed statements:** 68 of 68 values match exactly.
  Sources: the FY2026 10-K (income statement, balance sheet and cash flow
  for FY2024–FY2026), the FY2018 10-K (restated FY2016: net income 20,539M,
  operating income 26,078M, revenue 91,154M) and the Q3 FY2026 10-Q (3- and
  9-month revenue and operating cash flow, FY2026 and FY2025). Pages were
  fetched from SEC EDGAR, read-only.
- **Against the SEC's own de-duplication (`frame`):** 5,663 of 5,673 annual
  defaults agree. The 10 differences all come from forms we exclude on
  purpose (a later 10-Q, 8-K or DEF 14A).
- **Accounting identity across metrics:** gross profit = revenue − cost of
  revenue holds in 98 of 99 years. The exception, Nike FY2011, mixes a
  restated revenue (FY2013 10-K) with an original cost (FY2011 10-K)
  (issue I5).
- **Impossible negatives:** 7, all derived Q4 values (IBM cost of revenue,
  J&J R&D), caused by I1 and I3.

---

## Issues

Confirmed bugs are marked **bug**. Legitimate reporting differences are
marked **reporting**. Fixed issues say so in the Type column; the detailed
sections below keep the original proposals.

| ID | Type | Severity | Affected | Short description |
| --- | --- | --- | --- | --- |
| I1 | bug, **fixed Dec 12** | High | 183 derived Q4 values (Microsoft 8) | Q4 = restated year − original 9 months |
| I2 | bug, **fixed Dec 12** | High | 203 quarterly defaults from 10-K tables (Microsoft 3) | Filer errors in 10-K quarterly tables become defaults |
| I3 | bug, **fixed Dec 15** | High | J&J R&D FY2021–FY2025 (5 years + 4 Q4 values) | "First tag wins" picks a sub-item |
| I4 | fixed Dec 16 (D024; checked Dec 28: every stored value equals the sum of its `value_sources` lines) | Medium | All 6,830 derived quarters, 1,036 derived annual values | Inputs (values, tags, periods) not stored |
| I5 | reporting | Medium | e.g. Microsoft FY2016, Nike FY2011 | Defaults mix original and restated versions |
| I6 | fixed Dec 12-16 (gate check "derived quarter same era", D016, D022) | Medium | Add-up check | Blind to wrong derived Q4 values |
| I7 | catalog gap | Low | Microsoft short-term investments FY2009–FY2017 | Older tag not in catalog |
| I8 | fixed Dec 17 (`first_reported` view, D028) | Low | Unchanged quarterly values | Default cites the latest copy, not the first report |
| I9 | design, **fixed Dec 16** | Low | 11,802 per-share values | Stored as binary floats; exact `numeric` in the database (D024) |
| I10 | bug, **fixed Dec 16** | High | 14 yearly and 53 quarterly revenues too low, among them Walmart FY2017-FY2026 (about 1%), Exxon FY2017-FY2019 (3-4%), Pfizer FY2021 (10%) | The contract-revenue tag comes first in the catalog, although the same filing also gives the larger `Revenues` total |
| I22 | fixed Dec 17 (D029) | Medium | Exxon revenue was the sales line in 13 filings (early 2012 to mid-2019): FY2009-2016 yearly and FY2017-2018 quarters, not only 6 quarters | Those filings put "Sales and other operating revenue" under `Revenues`; in all 34 of their periods Revenues - total costs is below income before tax (in all 27 later filings it is equal). Q1 2018 10-Q checked: sales 65,436, total 68,211. Now listed in `wrong_tags.toml`: kept as rejected, the years show "reported, not in our data" with the total worked out from the same filing (FY2016: 200,145 + 7,969 = 208,114M) |
| I11 | bug, **fixed Dec 16** | High | Wrong sign: Walmart FY2009 and Amazon FY2013 Q4 income tax, Oracle FY2008-09 interest expense | A later filing flips the sign and becomes the default |
| I12 | bug, **fixed Dec 12** | High | Per-share values and share counts at Apple, NVIDIA, Walmart, Amazon, Alphabet | Years before and after a stock split are mixed in one series |
| I13 | bug, **fixed Dec 12** | High | NVIDIA FY2009 shares (1,000x too small), AT&T FY2009 quarterly diluted shares (1,000,000x too small: 5,923) | Thousands or millions tagged as units |
| I14 | bug, **fixed Dec 16** | High | Nike total liabilities FY2014, FY2015, FY2017 Q1 (18.5B of 18.6B assets) | The formula's "equity incl. minority owners" value in those filings is a small sub-item |
| I15 | design (found Dec 15) | Medium | Annual `mark_defaults`, quarterly trust levels (D019), scale `apply_to_annual`, split `_adjust` | Four places choose the default version, each with its own rule (annual got a "proven wrong, never used" step on Dec 16, D023) |
| I16 | design (found Dec 15) | High | 118 10-K table quarters differ >1% from every 10-Q; in 38 the same 10-K also changed that year's full-year value | "10-Q first" (D019) can keep the original quarter when the 10-K restated it, so quarters and year sit on different bases |
| I17 | design (found Dec 15) | Medium | 1,404 of 1,472 "confirmed" 10-K table values are confirmed only by the next 10-K repeating its own table | A company repeating its own number is not independent confirmation |
| I18 | design (found Dec 15) | Medium | `MIN_AMOUNT` $10M, `ROUNDING` $2.5M; 36 of 86 rejected table values have only 2-3 significant digits | Absolute dollar thresholds assume large companies reporting in millions; coincidence depends on digits, not size |
| I19 | design (suspected Dec 15, not measured) | Medium | `find_splits` | Uses only share counts and per-share values; a split never changes net income, which is not checked |
| I20 | bug, **fixed Dec 16** | High | 79 derived quarters at 14 companies, e.g. IBM FY2020 Q4 cost of revenue −3,888M (should be 9,844M), revenue 1,926M (should be 20,367M) | The same-era rule (D017) dates the shorter total by its latest copy; a later 10-Q repeats it unchanged after the year was restated (Kyndryl spin-off), so it is paired with the restated year. The gate's same-era check uses the same rule, so it cannot see this |
| I21 | fixed Dec 17 (D029) | Medium | Apple depreciation FY2008-2017 was property-only, not the total (FY2014 6,900M vs 7,946M; Q4 FY2017 527M vs 2,484M) | Its 10-Ks filed 2010-2017 put the property-only part under the first catalog tag found (DepreciationAndAmortization, or in FY2017 DepreciationDepletionAndAmortization) and the total under DepreciationAmortizationAndAccretionNet. FY2017 10-K checked (prints 10,157 / 10,505 / 11,257; notes give $8.2 / 8.3 / 9.2 billion property-only); older years by a chain of equal numbers under the same tag. Listed in `wrong_tags.toml`; the total is used |
| I23 | gap (found Dec 17) | Medium | Deere long-term debt FY2022-FY2025 missing (FY2016 filled by the I28 fix); the FY2024 10-K shows "Long-term borrowings" 43,229M | Deere tags it with its own name (`de:LongTermDebtAndFinanceLeasesNoncurrent`); the SEC company-facts file holds only standard (us-gaap) names |
| I24 | gap (found Dec 17) | Low | AT&T R&D (955M in 2024) | Given only in the business-description text, not in the statements or XBRL; reachable with report text (Milestone 4) |
| I25 | bug, **fixed Dec 17** | Low | `primary_document` on inline-XBRL filings (about 2019 on) | The index links to the SEC viewer (`/ix?doc=...`), so a 6 KB viewer page was saved instead of the 10-K |
| I26 | catalog gap, **fixed Dec 17** | Medium | Cost of revenue missing for 36 company-years: J&J FY2007-2016, Deere FY2007-2017, Costco FY2008-2015, Nike FY2012-2016, Pfizer FY2014-2015 (found by FinanceBench question 04302; first counted as 25) | Those 10-Ks use the older tag `CostOfGoodsSold`, not in the catalog. Now accepted last (D026) |
| I27 | bug, **fixed Dec 17** | High | Gross profit as revenue - cost contradicted the company's own figures: Deere (would have been 11 years, by about 35-60%), Costco FY2016-2026 (about 20%, served since before I26) | The formula assumes the cost belongs to the whole revenue; Deere's revenue includes finance, Costco's membership fees. The gate only warned. Formula values now rejected where the company's own figures contradict them (D026) |
| I28 | bug, **fixed Dec 17** | Medium | A 10-K's previous-year balance dated a day differently was dropped: Deere FY2016 (the FY2017 10-K's restated column, 2016-10-30 vs 2016-10-31): total assets 57,981 -> 57,918.5, total liabilities 51,437 -> 51,374, long-term debt filled (23,703); Oracle FY2019 comparison column kept (same values) | `balance_sheet_dates` took only the latest date with the previous year's label. Found by the task 2.6 golden values (Deere 10-year table) |
| I29 | decided Dec 17 (D029) | Medium | Deere "operating income" FY2007-2026 is "Total operating profit", a sum of segments before corporate expenses, pension and currency items; the income statement has no operating income line | Deere tags the segment total `OperatingIncomeLoss`. Like Nike's EBIT, arguably "not reported". **Decided Dec 17 (D029): not reported.** Checked in the FY2012 10-K too (same layout); the segment table subtracts only 396 of 3,348M interest after it (the finance arm's interest is inside). All years kept as rejected |
| I30 | fixed Dec 17 (D029) | Medium | Year-end balances differ between our annual value and the 10-Q copies of the same date: Exxon accounts receivable FY2009-2025 (FY2024 35,282M vs printed 43,681M), Exxon long-term debt FY2016-17 (23,100M vs 24,406M), Pfizer short-term investments FY2019-20 (6,687M vs 8,525M) | 10-Ks tag a sub-item and the printed line; the catalog's first tag is the sub-item (Exxon: trade receivables only; debt without leases), or a newer 10-K tags only a sub-item (Pfizer). Found by comparing every annual balance with the 10-Q copies: 183 differ, 161 same tag (later restatements, expected), 22 a different tag. Alphabet FY2019/2023 long-term debt checked: annual right (2023 restated in the FY2024 10-K). Fixed with wrong_tags.toml entries: Exxon receivables (all years; FY2024 now 43,681M), Exxon debt in 21 filings 2013-2019, Pfizer short-term investments (all; `OtherShortTermInvestments` added to the catalog, Pfizer's line since FY2021, FY2024 now 19,434M). Two golden values had been read from note lines (Exxon receivables, Pfizer short-term investments) and were corrected |
| I31 | fixed Dec 17 (D029) | Medium | J&J acquisitions Q1-Q3 2026 were 17,500M, -17,237M, -17,148M | Its Q2 and Q3 2026 10-Qs attach 17,500M (about the full-year 2025 total) to the first three and first six months; the printed Q1 cash flow has no acquisitions line. Listed per filing and period in wrong_tags.toml; Q3 is now 89M (352 - 263), Q1-Q2 have no value. Adding acquisitions to the gate's never-negative list was tried and undone: real small negatives exist (Amazon Q1 2025 -48M, net of cash acquired) |

**I1. Derived Q4 mixes versions (bug, High).**
- **Root cause:** `build_quarters` uses the *default* (latest) annual value
  and the latest 9-month value. When the year is restated later (a spin-off
  recast or a new accounting rule) and the 9-month figure is not, Q4 absorbs
  the whole restatement.
- **Proposed fix:** compute Q4 from a same-era pair: the latest 9-month value
  and the first annual value filed on or after it. Store both inputs. Report
  any derived value that is negative where impossible, or that differs from
  a reported quarter.
- **Fixed (Dec 12, D017):** `quarterly._same_era` picks the pair for Q2, Q3
  and Q4. Gate: "derived quarter same era" 178 errors → 0; IBM FY2019 Q4
  cost of revenue −3.80B → 10.68B. Side effect, expected: "quarters do not
  add up" warnings 59 → 173. The quarters now add up to the year *of their
  own era*, while the default year can be a later restatement (IBM FY2019:
  quarters 40.66B, default year 26.18B after the Kyndryl spin-off). This is
  I5 (defaults mix versions), now visible instead of hidden inside Q4.
- Storing both inputs (I4) followed on Dec 16 with the database (D024).

**I2. 10-K quarterly tables override 10-Qs (bug, High).**
- **Root cause:** "latest filed wins" lets a later 10-K's unaudited quarterly
  table replace the 10-Q values. Confirmed filer errors:
  - Amazon's FY2012 10-K swapped its 2011 and 2012 quarterly columns:
    "2011 Q1" revenue shows 13.19B instead of 9.86B. Even the SEC's `frame`
    marks the wrong value.
  - AT&T's FY2019 10-K repeats 2018's quarterly values under 2017 dates.
  - Oracle's FY2018–FY2022 10-Ks tag the full year's revenue with 3-month
    dates.
  - Microsoft FY2009–FY2010 dividends: the 10-K table holds dividends
    declared, not paid.
- **Proposed fix:** for Q1–Q3, prefer 10-Q values, including later 10-Q
  comparatives. Use a 10-K quarterly value only for Q4, and only when it
  does not equal another period's value in the same filing.
- **Trade-off:** a few legitimate recasts that appear only in 10-K tables
  (J&J Kenvue, Apple's split) stay as non-default versions.
- **Fixed (Dec 12, D019):** every quarterly version gets a trust level:
  3 = 10-Q (incl. later restated comparatives) or a 10-K table correction
  confirmed by another filing; 2 = other 10-K table values (fallback, and
  Q4); 1 = derived (same era); 0 = 10-K table value with evidence of a
  filer error (`quarterly._table_problem`: equals another period's number
  AND disagrees with the 10-Q or the same-era subtraction; equal to the
  full year is accepted when the other quarters are about zero). Default =
  highest trust, then latest filed. Nothing deleted: 62 rejected values are
  kept with a note saying why. The gate now judges the default we serve.
- **Results:** "quarter from another period" 26 → 0. Also fixed, not
  counted before: Amazon FY2011 Q4 revenue 21.27B (2012's number) → 17.43B
  (Q4 had no 10-Q, so the old check could not see it); Oracle Q4 revenue =
  full year (39.5B) → derived 11.14B; 3 Amazon FY2013 quarterly tax sign
  flips from its FY2014 10-K table (now warnings: the wrong version is no
  longer served). No new errors; I1 and I12 fixes unchanged.
- **Review refinements (same day):**
  - A trust-0 value is never the default, even if nothing else exists: the
    quarter stays empty and the gate reports "unresolved quarter" (error,
    needs a person). 0 such quarters today.
  - Gate check "mixed basis" no longer judges with one chosen filing:
    every filing that reports both periods votes (error if most disagree,
    warning on a tie, nothing if most agree). Which filings vote is fixed
    by the raw data, not by our output. New honest warnings: Amazon FY2012
    Q2 net income (its swapped 10-K vs its 10-Q) and Costco dividends per
    share FY2013 Q2 (one filing includes the $7 special dividend, one not).

**I3. Wrong tag for J&J R&D (bug, High).**
- **Root cause:** the catalog's first R&D tag is the general
  `ResearchAndDevelopmentExpense`, which J&J uses for a small sub-item.
- **Proposed fix:** a rule that a total cannot be smaller than one of its
  parts. When a filing's "total" tag is smaller than its
  "excluding acquired in-process R&D" tag, use the larger, and report it.
  All other large tag disagreements were checked and are correct choices.
- **Fixed (Dec 15, D021):** `annual.PART_TAGS` + `map_to_metrics` pass over
  a total smaller than its part in the same filing, with a note. Only J&J
  of the 15 companies reports both tags (9 filing-periods, all affected).
  Before/after over all 75,581 versions: only J&J r_and_d changed (13
  versions); 9 defaults: FY2021-FY2025 years (e.g. FY2023 483M → 15,085M)
  and FY2022-FY2025 Q4 (e.g. FY2023 −10,122M → 4,480M). 9 errors removed,
  0 added.

**I4. Calculation inputs not stored (gap, Medium).**
- `QuarterValue` keeps filings but not input values, input tags, start date,
  form or unit.
- Derived annual values keep the formula but not the part values.
- **Proposed fix:** keep an inputs list per derived value (metric or tag,
  value, filing, period) and the start date and form for quarterly values.
  The database schema needs a table for these inputs.

**I5. Defaults mix reporting versions (reporting, Medium).**
- Examples:
  - Microsoft's FY2016 quarters are original; its FY2016 year is restated.
  - Nike FY2011 combines a restated revenue with an original cost.
  - In 240 of 280 company-years, the defaults come from more than one
    filing (mostly harmless: identical values repeated in later reports).
- **Proposed handling:** keep the filing on every value. Answers state the
  version ("as restated in the FY2018 10-K"), and the add-up warning stays.

**I6. The add-up check cannot see wrong derived Q4 values (check gap,
Medium).**
- **Proposed fix:** add checks for impossible negatives, derived vs
  reported (where both exist) and same-era inputs (see I1).

**I7. Catalog gap (Low).**
- `AvailableForSaleSecuritiesCurrent` holds Microsoft's short-term
  investments for FY2009–FY2017.
- **Proposed fix:** check it means the same thing (D011) before adding it.

**I8. Citation of unchanged values (design, Low).**
- **Proposed fix:** also store the first filing that reported the same
  value, so answers can say "first reported in the Q1 FY2025 10-Q".

**I9. Per-share values as floats (design, Low).**
- **Proposed fix:** use `NUMERIC` in the database and `Decimal` when reading
  the JSON.

**I10. Revenue definition (open question, Low).**
- Seen again on Dec 16 while reading the loaded database. In 14 company-years
  the default is contract revenue while the same filing tags a larger
  `Revenues`: Pfizer FY2021 73,636M vs 81,288M, Walmart FY2024 642,637M vs
  648,125M, Exxon FY2018 279,332M vs 290,212M. It also breaks trends: only
  some Exxon and Pfizer years are affected. 53 quarters had the same problem.
- The gate does not catch it: "chosen tag too small" needs a factor of 2.
- **Fixed (D025):** `Revenues` first, unless it is less than half of contract
  revenue in the same filing. 114 defaults changed (67 revenue, 47 Walmart
  and Pfizer gross profit), no others. New gate check "revenue below total":
  67 errors on the old order, 0 now. 15 of 15 pass. Left open: I22.

**I11. Sign errors in filings (bug, High; found by the validation gate on
Dec 12).**
- Some filings report a number with the wrong sign. Walmart's FY2011 10-K
  gives FY2009 income tax as −7,133 million; the original says +7,145
  million. Being the newest, the wrong sign became the default.
- Similar cases:
  - Amazon FY2013 quarterly income tax (10-K table vs 10-Q).
  - Oracle interest expense, negative in its FY2010 filings.
  - AT&T buybacks in one 10-Q.
- **Status:** fixed Dec 16 (D023, `finsight.ingestion.signs`): proven wrong
  signs are kept but never used; a corrected copy is added only if no filing
  gives the amount with the right sign (5 copies among the 15 companies).
- **Not changed, no proof:** a few small Amazon quarterly tax values, where
  both signs fit the filing about equally well. The 10-Q value is served.

**I12. Stock splits mix per-share series (bug, High; found Dec 12).**
- Each year's default comes from the latest report that contains that year.
  Reports before a split give pre-split numbers; later ones give
  split-adjusted numbers.
- So one series mixes both. Amazon diluted EPS: FY2019 **23.01** (pre-split,
  10-K filed 2022) then FY2020 **2.09** (after the 20-for-1 split, 10-K filed
  2023). Diluted shares jump 0.50B → 10.20B.
- Same pattern at Apple (FY2011→12, FY2017→18), NVIDIA (FY2019→20,
  FY2022→23), Walmart (FY2021→22) and Alphabet (EPS 49.16 → 2.93).
- "EPS growth" across a split would be wildly wrong. The "sudden jump" check
  (10x) misses splits of 2–7x.
- **Proposed fix (to decide):** detect splits (share counts and EPS jumping
  by the same ratio; the SEC tag `StockholdersEquityNoteStockSplitConversionRatio1`
  where reported). Then either adjust older per-share values to today's
  share basis, labelled derived with the split as the source, or mark the
  series as not comparable across the split.
- **Fixed (Dec 12, D018, option C):** `ingestion/splits.py` finds splits
  from the data: versions of share counts (or EPS) for the same period
  that differ by a simple factor, seen in at least 2 periods. Found all 10
  real splits in our companies, no false ones: Walmart 3:1 (2024), Nike
  2:1 (2012, 2015), Apple 7:1 (2014), 4:1 (2020), Amazon 20:1 (2022),
  NVIDIA 4:1 (2021), 10:1 (2024), Alphabet 20:1 (2022). A per-share or
  share-count default filed before a split gets a second version on
  today's basis (kind "adjusted", the factor and split in its source),
  which becomes the default; the original stays. Amazon FY2019 diluted
  EPS 23.01 → 1.1505; Apple FY2012 → 1.5775. Gate: 159 split errors → 0.

**I13. Share count 1,000x too small (bug, High; found Dec 12).**
- NVIDIA's FY2010 and FY2011 10-Ks report FY2009 diluted shares as 548,126
  (the number is in thousands, tagged as units). Later reports give
  549,574,000 for FY2010.
- The FY2009 default stays at 548,126. The "EPS rule" check shows it only as
  a warning (net income / shares = −54.8 vs EPS −0.05).
- **Proposed fix:** an error check for versions or neighbouring years that
  differ by about 1,000x, and for EPS-rule gaps of about 1,000x.
- **Fixed (Dec 12, D020, option C):** `ingestion/scale.py` reviews every
  as-filed share count with four kinds of evidence: the EPS check (net
  income / shares vs the reported EPS of the same filing and period, basic
  with basic and diluted with diluted, ±$0.005 + 3%), history (EPS-checked
  neighbouring periods on today's split basis), a sibling copy about
  1,000x larger, and the scale printed in the filed statement
  (`scripts/fetch_scale_evidence.py` downloads only the filings needed).
  A correct filed copy always wins; otherwise the statement decides
  (unless the EPS check contradicts it); otherwise EPS and history must
  agree; otherwise the year or quarter stays empty ("unresolved").
- **Results:** 18 corrections (NVIDIA 16, AT&T 2), every one by the filed
  statement ("In thousands, except per share data"; "(in millions)"),
  each also confirmed by the EPS check and history; 16 more wrong copies
  replaced by correct filed copies. 0 unresolved. Gate: 39 → 23 errors
  (14 mixed basis + 2 EPS rule resolved; 2 sudden-jump warnings gone);
  0 new errors or warnings. Of 44,514 defaults, exactly 16 changed, all
  NVIDIA/AT&T share counts, each exactly x1,000 or x1,000,000. Scale is
  fixed before splits: NVIDIA FY2009 basic shares 548,126 x 1,000 x 40 =
  21,925,040,000. 8 of 15 pass (+ NVIDIA, AT&T). 235 tests pass.
- **Limits:** only share counts are corrected (they have the EPS check);
  dollar amounts in the wrong scale are reported by the gate, not fixed.
  The statement reader matches the printed number in a sentence about
  shares and the nearest scale label above it; it gives no answer if
  places disagree.

## Gate Checks Added After Research (Dec 12)

Sources: common problems that others report with SEC XBRL data (XBRL US
Data Quality Committee rules on negative values and scale; SEC staff
observations on sign and cash-flow tagging errors; practitioner notes from
EdgarTools, Altova and others). Each check has a firing and a quiet test.

| Check | Catches | Result on 15 companies |
| --- | --- | --- |
| mixed basis (error) | Stock splits (I12) and 1,000x / 1,000,000x scale errors (I13) between neighbouring periods; evidence is a filing that reports both | 173 errors: Apple, NVIDIA, Walmart, Amazon, Alphabet, Nike splits; NVIDIA and AT&T scale |
| versions differ in scale | Two versions of one dollar amount about 1,000x apart | 0 |
| EPS rule, 1,000x off (now an error) | Shares or income in the wrong scale | 2 (NVIDIA FY2008, FY2009) |
| derived quarter same era (was Q4 only, now Q2-Q4) | I1 in year-to-date cash flows too | 178 errors |
| derivation differs from reported (warning) | Tests the subtraction rule where the quarter is also reported | 89 warnings (mostly restatements) |
| period dates | Years not 52/53 weeks, Q4 not ending at year-end, quarters out of order (wrong fiscal-year labels) | 0 (after allowing Costco's 17-week Q4) |
| diluted vs basic | Diluted shares < basic, or diluted EPS > basic EPS | 0 |
| balance sheet balances | Assets ≠ liabilities + equity + minority owners | 4 errors (Nike, I14), 2 warnings |
| inconsistent duplicate | One filing giving two values for one fact | 0 |

**Still not covered:**
- Golden values for the other 14 companies (High; only Microsoft is
  checked against its filed statements). **Done Dec 17 (task 2.6):** all 15
  companies, 2,146 values from filed 10-Ks and Q1 10-Qs.
- Cash flow: operating + investing + financing + FX = change in cash
  (needs a change-in-cash tag in the catalog).
- Quarterly accounting rules; SEC frame cross-check; data freshness.
- Company-specific (custom) tags: invisible by design.

## Validation Gate (Dec 12)

The checks from this audit, plus new ones, now run as a gate before loading
(D016, `scripts/validate_data.py`).

**Baseline before any fix:** 1 of 15 companies pass (Costco).
- 232 errors: 183 derived Q4 same era (= I1), 26 quarter from another period
  (I2), 12 never negative (I1, I3, Oracle signs), 6 sign flip (I11),
  5 chosen tag too small (I3).
- 0 golden-value errors: all 66 Microsoft values match.

**After adding the research-based checks (same day):** 1 of 15 pass
(Costco). 406 errors: 178 derived quarter same era (I1), 173 mixed basis
(I12, I13), 26 quarter from another period (I2), 12 never negative,
6 sign flip (I11), 5 chosen tag too small (I3), 4 balance sheet (I14),
2 EPS rule (I13). 188 tests pass.

**After fixing I1:** 3 of 15 pass (Costco, Deere, Pfizer). 227 errors:
173 mixed basis, 26 quarter from another period, 11 never negative,
6 sign flip, 5 chosen tag too small, 4 balance sheet, 2 EPS rule.

**After fixing I12 (splits):** 5 of 15 pass (+ Apple, Alphabet). 68
errors: 26 quarter from another period, 14 mixed basis (all scale errors,
I13: NVIDIA, AT&T), 11 never negative, 6 sign flip, 5 chosen tag too
small, 4 balance sheet, 2 EPS rule. 200 tests pass.

**After fixing I13 (scale):** 8 of 15 pass (+ NVIDIA, AT&T). 23 errors:
11 never negative, 5 chosen tag too small (I3), 4 balance sheet (I14),
3 sign flip (I11). 235 tests pass.

**After fixing I3 (J&J R&D tag, Dec 15):** 9 of 15 pass (+ J&J). 14
errors: 5 Oracle interest expense (negative sign in its FY2010 filings),
4 Nike balance sheet (I14), 3 sign flip (I11: Walmart 1, Amazon 2),
1 IBM Q4 (spin-off between the 9 months and the restated year), 1 Exxon Q4
(possibly real). 242 tests pass.

**After fixing I14 (Nike liabilities, Dec 16, D021 extended):** 10 of 15
pass (+ Nike). 10 errors: 5 Oracle interest expense, 3 sign flip (I11),
1 IBM Q4, 1 Exxon Q4. Before/after over all 75,581 versions: only Nike
total_liabilities changed (8 versions; 6 defaults, e.g. FY2014 18,509M →
7,770M); 4 errors removed, 0 added; 3 false "restated" notes gone. 244
tests pass.

**After fixing I20 (same-era quarters, Dec 16, D022):** 11 of 15 pass
(+ IBM). 9 errors: 5 Oracle interest expense (negative sign), 3 sign flip
(I11), 1 Exxon Q4. 79 derived quarter defaults changed, nothing else; e.g.
IBM FY2020 Q4 revenue 1,926M → 20,367M, cost of revenue −3,888M → 9,844M;
Pfizer FY2019 Q4 revenue 2,110M → 12,688M; Walmart FY2010 Q4 income tax
−12,313M → 1,925M. A plausibility script sorted all 79 (only the flagged
rows and a few cases were looked at individually): 55
plausible either way, 8 better, 13 odd either way (cash flows), 3 flagged
worse: IBM FY2020 income tax and J&J FY2012 Q2 investing are era-consistent
(as first reported), Apple FY2017 Q4 depreciation is worse (I21). Gate: 1
error removed, 0 added; 4 new era warnings (later revisions, Pfizer and
IBM); 37 more "quarters do not add up" warnings (quarters now in their own
era, I5). 256 tests pass.

**Exxon FY2013 Q4 interest expense (Dec 16): real, accepted exception.**
The filed 10-K (0000034088-14-000012) prints interest expense of $9 million
for 2013 against $161 million for the first 9 months; its notes explain a
net credit from "the favorable resolution of prior year tax positions".
Q4 = −152M is what Exxon reported. Recorded in `exceptions.toml` with this
evidence. 12 of 15 pass; 8 errors: 5 Oracle interest expense (negative
sign), 3 sign flip (I11).

**After fixing I11 (wrong signs, Dec 16, D023): 15 of 15 pass, 0 errors.**
Exactly 7 defaults changed, all only in sign: Walmart FY2009 income tax
(7,133M), Amazon FY2013 Q4 income tax (179M), Oracle interest expense FY2008
(394M) and FY2009 Q1-Q4 (159M, 157M, 154M, 159M). The four Oracle quarters
now add up to 629M against a filed year of 630M. 8 errors removed, 0 added.
Amazon FY2014 Q4 was a false alarm: the default was already right. Control:
with the sign review switched off, the gate reports the 7 wrong values. The
income-tax maths alone is not proof: it also "disagrees" with Pfizer FY2012
and FY2013 and J&J FY2021, whose only sign is positive; the likely reason is
income from discontinued businesses (not checked in the filings). 273 tests pass.

**After fixing I10 (revenue total, Dec 16, D025):** 15 of 15 pass. Pfizer
FY2021 revenue 73,636M → 81,288M, Walmart FY2024 642,637M → 648,125M, Exxon
FY2018 279,332M → 290,212M. Warnings: 10 removed, 3 added (Exxon, I22). 291
tests pass.

**Root causes of the 11 never-negative errors (investigated Dec 12, not yet
fixed):** 4 J&J R&D Q4 values are a side effect of I3 (wrong tag). 5 Oracle
interest_expense values (FY2008, FY2009 Q1–Q4) come from its FY2010 filings,
which tagged interest expense as negative; later filings report the same
FY2010 periods as positive (e.g. -754M vs +754M), but FY2008–09 exist only in
the negative-sign filings. 1 IBM cost_of_revenue FY2020 Q4 (-3.888B) pairs a
9-month value filed before the Kyndryl spin-off (28.202B) with an annual value
restated after it (24.314B); the original 10-K (38.046B) gives 9.844B. 1 Exxon
interest_expense FY2013 Q4 (-152M): 9 months 161M, full year 9M in both 10-Ks;
possibly a real reversal, to be checked in the filing text.

**After fixing I2 (10-K quarter tables):** 6 of 15 pass (+ Microsoft).
39 errors: 14 mixed basis (scale, I13), 11 never negative, 5 chosen tag
too small (I3), 4 balance sheet (I14), 3 sign flip (I11), 2 EPS rule
(I13). 209 tests pass.

## Verified vs Not Verified

- **Verified (this audit):** Microsoft periods, labels, defaults and 68
  filed values; traceability of every reported value for 15 companies;
  exact recomputation of every annual formula; precision; duplicates.
- **Not verified:**
  - Values for the other 14 companies against their own filed statements
    (only internal and SEC-frame checks).
  - Microsoft balance-sheet items that rely on "a missing line is zero"
    (intangibles, short-term debt; task 2.6).
  - The proposed fixes themselves.

## Missing-Value Check (December 17)

The test questions (`docs/QUESTIONS.md`) hit 13 missing FY2024 values. Each
one was checked in two places: the raw company-facts file (any standard tag
for it) and the company's own FY2024 10-K (its XBRL tags and statement text;
IBM's statements are in its Exhibit 13).

| Missing | Verdict | Evidence in the FY2024 10-K |
| --- | --- | --- |
| Operating income: Pfizer, J&J, Exxon, IBM | not reported | No such line, tag or wording; the statement goes from costs straight to income before tax |
| Operating income: Nike | not reported | No such line; MD&A gives EBIT (6,539M), a different measure |
| R&D: Walmart, Costco | not reported | No line and no amount |
| R&D: Nike | not reported | Included in "operating overhead expense"; no amount given |
| R&D: Amazon | not reported | "Technology and infrastructure" (own tag) includes R&D plus other costs: not the same thing |
| R&D: AT&T | **reported in text only** | 955M in the business section (I24) |
| Interest expense: Apple | not reported | Only a rate-sensitivity figure (+100 bp → +139M) |
| Interest expense: Nike | not reported | Only a net figure: "Interest expense (income), net" (161M of net income) |
| Long-term debt: Deere | **reported, not found** | "Long-term borrowings" 43,229M under Deere's own tag (I23) |

Result: 11 of 13 are truly not reported, so a blank is correct. 2 were
reported but not reachable from the company-facts file.

## Independent Check Against FinanceBench (December 17)

17 numeric FinanceBench answers (written by finance experts) about 7 of our
companies were compared with the database (`docs/QUESTIONS.md` section M):
13 match our default exactly, 2 match our "as first reported" version (J&J
FY2022, before the Kenvue restatement), 1 is close (J&J FY2022 sales growth:
expert 1.3%, ours 1.2% as first reported; to check), 1 hit a gap (I26).
After the I26 fix: 14 match our default (Nike FY2016-18 average cost share
55.1%), 0 gaps.

## Design Fixes Check (December 17, D028)

Rebuilt the database with the new columns and views and reloaded all 15
companies (15 of 15 pass).

| Check | Result |
| --- | --- |
| Stored data unchanged (fingerprints of values, sources, problems, filings) | identical: 76,250 / 86,059 / 527 / 1,021 |
| Calendar labels vs the SEC's own labels (frames), used values | 18,066 of 18,066 agree (5,421 annual, 12,645 quarterly) |
| First rule tried (middle day of the year) | disagreed for all 401 Microsoft annual values: changed |
| Two fiscal quarters with one calendar quarter | only Costco (586 values): its 12/12/12/16-week quarters; the SEC labels them the same way |
| Wide views: one row per company and period | 280 company-years, 1,079 company-quarters, as in the long views |
| 9 reference queries rewritten on the new views | same results |
| `first_reported` vs "earliest version of any status" | differs in 76 values, all where the earliest was rejected (wrong sign, contradicted formula) |

Found on the way: Deere's FY2015 and FY2016 10-Ks date the balance sheet
October 31 while the year ends November 1, 2015 and October 30, 2016 (as
filed; not an error). The first wide view split those years in two; it now
groups by company and fiscal year. The loader now refuses a company whose
metrics in one period get different calendar labels.

## Comparison With Filed Reports, 11 Companies (task 2.6, December 17)

Method: the printed tables of each company's FY2024 10-K (IBM: Exhibit 13),
read as text from the downloaded HTML (the visible numbers, not the XBRL
tags). A script found, for each printed line, the metric with exactly that
number in every year; every match was checked by its line label (e.g.
"Merchandise costs" = Costco cost of revenue). Matches became 945 golden
values (`golden.toml`), so the gate now guards them. Added the same day:
Alphabet, NVIDIA, Oracle (240 more, no differences: Alphabet and Oracle
SG&A are their two printed lines added up; NVIDIA's FY2024 10-K prints EPS
before the 2024 10-for-1 split, ours is that divided by 10). All 15
companies now have golden values: 1,251 in total. Not yet done: quarterly
values.

| Result | Count |
| --- | --- |
| Golden values added (FY2015-2024; most FY2022-2024) | 945, from 11 companies |
| Match exactly | 941 |
| Real differences, all Deere, from its 10-year table | 4, accepted with reasons |
| Bugs found | 1 (I28, fixed) plus a rounding fix in the golden check |
| Definition questions | 1 (I29, open) |

The 4 Deere differences: FY2015 R&D (1,410 printed vs 1,425 as last tagged)
and SG&A (2,868 vs 2,873), restated in later summaries but never tagged
again; FY2015 total assets (57,883 in summaries vs 57,948 on the balance
sheets); FY2016 total assets (57,918 vs 57,918.5, half a million).

Not printed as a line, so not compared (our sums or note values): lease
liabilities, current debt for companies that print its parts, total
liabilities for Walmart, Nike, Amazon and AT&T (assets minus equity), AT&T
equity attributable to AT&T (total minus noncontrolling interest, both
printed), gross profit by formula (Pfizer, Walmart, Amazon), most dividends
per share, Costco goodwill, Amazon intangibles, Exxon R&D (text), Apple
FY2022-2023 interest expense (not in the FY2024 10-K).

Definition notes (not errors): Exxon revenue is "Total revenues and other
income" (includes equity-affiliate and other income; sales alone are
339,247M in 2024), following D025; Walmart interest expense is the "Debt"
line (finance-lease interest separate). The golden check now rounds half
up, as statements do (Deere FY2016 inventory 3,340.5 prints as 3,341).

## Comparison With Filed 10-Qs, 15 Companies (task 2.6, December 17)

Each company's latest Q1 10-Q (Q1 is the only quarter whose cash flow covers
exactly three months). Method: a printed line matches a metric when it shows
two of our numbers side by side (this quarter and the same quarter a year
earlier; for balances the quarter end and the last year end), in either
order or with one column between (J&J prints "% of sales"). Labels checked
by eye; two second matches were coincidences (Deere "Expected return on plan
assets", Nike "Stock options exercised"), so the first match is used.

Results: 451 metrics matched; 895 golden values added (718 quarterly, 177
year-end balances), 2,146 in total; 15 of 15 pass the gate; 83 of 83 answers
unchanged. Year-end check without downloads: every annual balance against
the 10-Q copies of the same date, 183 differ: 161 later restatements (same
tag), 22 a different tag (I30).

Not matched, as expected: values we calculate (gross profit for Amazon,
Pfizer, Walmart; SG&A sums for Alphabet, Microsoft, Oracle; derived total
liabilities; AT&T equity without minority owners), lease liabilities, most
dividends per share (printed inside labels, e.g. Nike "$0.41 per share").

Noted, not changed:
- Pfizer dividends per share follow declaration dates (Q1 0, Q2 0.86, Q3 0):
  correct as filed, misleading for "quarterly dividend" questions.
- J&J short-term debt FY2025: 8,500M vs printed "Loans and notes payable"
  8,495M.
- AT&T inventory: quarterly values only; its 10-Ks do not tag it.
- Exxon accounts payable uses "Trade payables" (a note line): the balance
  sheet line also includes accrued liabilities, so trade payables fits the
  metric better.
- Not compared: derived Q4 values (no filing prints Q4), and Q2-Q3 cash flow
  (10-Qs print year-to-date only).

