"""A second look at a refusal (task 3.8, D040): is the data really missing?

The laptop model sometimes refuses questions our data answers ("What's
google revenue in 2015?": we store $74,989M). When the model refuses, code
checks the question against the database: it names one of our companies, a
figure we store (or calculate from stored ones), and only years inside that
company's coverage. If so, the model is asked once more, told what our data
covers. Questions we never answer (why something happened, forecasts, advice, stock prices, non-GAAP,
segments) get no second look, whatever they name.
"""

import re

from finsight.text_to_sql.names import companies_in, metrics_in, years_in

NEVER = re.compile(
    r"(?<!\w)(adjusted|non-gaap|ebitda|forecast\w*|guidance|predict\w*|projected|expect\w*|will|should|"
    r"buy(?!\s*back)|invest\w*|stock price|share price|market value|market cap\w*|p/e|valuation|segment\w*|"
    r"why|product\w*|division\w*|region\w*|countr\w*)(?!\w)", re.IGNORECASE)
# Product and segment names of our 15 companies: figures for these are not stored
PRODUCTS = re.compile(
    r"(?<!\w)(iphone|ipad|mac|wearables|services revenue|app store|azure|xbox|office|windows|linkedin|"
    r"bing|aws|prime|advertising|youtube|google cloud|search|data center|gaming|geforce|cuda|"
    r"pharmaceutical|vaccine|medtech|consumer health|comirnaty|paxlovid|"
    r"upstream|downstream|chemical|mobility|wireless|fiber|cloud|software|consulting|"
    r"jordan|converse|kirkland|sam'?s club|john deere financial)(?!\w)", re.IGNORECASE)


def second_look(question: str, conn) -> str | None:
    """What our data covers for this question, if it looks answerable; else None."""
    if NEVER.search(question) or PRODUCTS.search(question):
        return None
    companies = conn.execute("SELECT cik, ticker, short_name, name, aliases FROM companies").fetchall()
    ciks = companies_in(question, companies)
    if not ciks:
        return None
    labels = dict(conn.execute("SELECT name, label FROM metrics").fetchall())
    metrics = metrics_in(question, labels)
    if not metrics:
        return None
    short = {cik: (s, ticker) for cik, ticker, s, _, _ in companies}
    coverage = conn.execute("SELECT cik, first_fiscal_year, last_fiscal_year FROM company_coverage"
                            " WHERE cik = ANY(%s) ORDER BY short_name", (sorted(ciks),)).fetchall()
    years = years_in(question)
    covered = []
    for cik, first, last in coverage:
        # one year of slack at the end: a calendar year can fall in the next fiscal year
        if any(y < first or y > last + 1 for y in years):
            return None
        name, ticker = short[cik]
        covered.append(f"{name} (ticker '{ticker}') for fiscal years {first}-{last}")
    figures = ", ".join(f"{labels[m].lower()} (metric '{m}')" for m in metrics)
    return f"our data has {figures} for {' and '.join(covered)}"
