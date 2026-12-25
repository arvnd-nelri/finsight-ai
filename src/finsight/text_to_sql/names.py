"""Finding companies and figures named in a question (tasks 3.7, 3.8).

Plain text matching, no model: used to trace answer sources, to spot a
follow-up, and to give a refusal a second look.
"""

import re

# Everyday words for stored figures, besides each metric's own label and name.
# Longer phrases are tried first, so "earnings per share" is not read as "earnings".
METRIC_WORDS = {
    "revenue": ["revenues", "sales", "net sales", "total revenue", "top line", "sell", "sold"],
    "net_income": ["profit", "net profit", "earnings", "net earnings", "bottom line"],
    "eps_diluted": ["eps", "earnings per share"],
    "r_and_d": ["r&d", "research and development"],
    "sga": ["sg&a"],
    "capex": ["capital expenditure", "capital spending"],
    "share_buybacks": ["buybacks", "buyback", "buy back", "bought back", "stock repurchases",
                       "share repurchase"],
    "dividends_paid": ["dividends", "dividend"],
    "dividends_per_share": ["dividend per share", "dividends per share"],
    "long_term_debt": ["long-term debt", "debt"],
    "operating_cash_flow": ["operating cash flow", "cash from operations"],
    "stock_based_comp": ["stock-based compensation", "share-based compensation"],
    "cash": ["cash"],
    "total_equity": ["shareholders' equity", "stockholders' equity", "equity"],
    "acquisitions_paid": ["acquisitions"],
    "depreciation_amortization": ["depreciation"],
    "gross_profit": ["gross margin"],
    "operating_income": ["operating margin"],
}
# Figures we calculate from stored ones (the guide defines them)
CALCULATED = {"free cash flow": ["operating_cash_flow", "capex"], "net margin": ["net_income", "revenue"],
              "net debt": ["long_term_debt", "cash"], "interest coverage": ["operating_income", "interest_expense"],
              "days payable outstanding": ["accounts_payable", "cost_of_revenue"],
              "days sales outstanding": ["accounts_receivable", "revenue"]}


def companies_in(question: str, companies) -> set[int]:
    """Companies the question names: names and aliases in any case, tickers in capitals."""
    found = set()
    for cik, ticker, short, name, aliases in companies:
        for n in (short, name, *(aliases or [])):
            if n and re.search(rf"(?<!\w){re.escape(n)}(?!\w)", question, re.IGNORECASE):
                found.add(cik)
        if ticker and re.search(rf"(?<!\w){re.escape(ticker)}(?!\w)", question):
            found.add(cik)
    return found


def metrics_in(question: str, labels: dict[str, str]) -> list[str]:
    """Stored metrics the question asks about, by label, name or everyday word.
    `labels` maps metric name -> label."""
    phrases: dict[str, list[str]] = {}
    for name, label in labels.items():
        for phrase in (re.sub(r"\s*\(.*\)", "", label).lower(), name.replace("_", " "),
                       *METRIC_WORDS.get(name, [])):
            if name not in phrases.setdefault(phrase, []):
                phrases[phrase].append(name)
    for phrase, names in CALCULATED.items():
        phrases[phrase] = [m for m in names if m in labels]
    text, found = question.lower(), []
    for phrase in sorted(phrases, key=len, reverse=True):
        pattern = rf"(?<!\w){re.escape(phrase)}(?!\w)"
        if re.search(pattern, text):
            found += [m for m in phrases[phrase] if m not in found]
            text = re.sub(pattern, " ", text)  # a longer phrase uses up its words
    return found


def years_in(text: str) -> list[int]:
    """Years written as 2015 or as FY15 / FY 2015."""
    years = {int(y) for y in re.findall(r"(?<!\d)(19[89]\d|20\d\d)(?!\d)", text)}
    years |= {2000 + int(y) for y in re.findall(r"(?<![\w])FY\s?'?(\d{2})(?!\d)", text, re.IGNORECASE)}
    return sorted(years)
