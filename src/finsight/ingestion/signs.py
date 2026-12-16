"""Numbers filed with the wrong sign: find, prove, and correct (bug I11, D023).

Some filings give a number the wrong sign. Walmart's FY2011 10-K tags its
income tax for three years as negative; Oracle's FY2010 filings tag interest
expense as negative throughout. Being the newest (or the only) version, the
wrong sign became our default.

Every case starts from a conflict: two filings give the same amount for the
same period with opposite signs. That only says one of them is wrong. Which
one needs proof:

1. Income tax can be negative (a refund), so its sign alone proves nothing.
   Profit before tax - tax must come close to net income, using only numbers
   from the version's own filing. The version is wrong if the opposite sign
   fits far better AND the other filing's own numbers confirm its sign.
2. Costs and payments (`COSTS`) are positive amounts by definition. The
   negative version is wrong if another filing gives the same amount as
   positive. Such a filing usually flips every value of that metric, also for
   periods no other filing reports (Oracle FY2008): those are wrong too, but
   only if the filing has no positive value of the metric at all.

A negative cost alone is never proof: Exxon's FY2013 Q4 interest expense
really was negative (credits from settled tax positions). Without proof
nothing changes, and the validation gate reports it.

A wrong version is kept, marked `rejected`, and never used. If no filing
gives its amount with the right sign, a corrected copy (value x -1, kind
"sign-corrected") is added; otherwise the filed copy is used.
"""

from collections import defaultdict
from dataclasses import dataclass, replace

from finsight.ingestion.annual import MetricValue, corrected_inputs
from finsight.ingestion.quarterly import Key

# Positive by definition in the US-GAAP taxonomy. No catalog formula may use
# one of these (or income_tax): a formula would carry the wrong sign along.
COSTS = frozenset({
    "r_and_d", "sga", "interest_expense", "depreciation_amortization",
    "stock_based_comp", "capex", "dividends_paid", "share_buybacks",
})
SAME_AMOUNT = 0.01  # a later filing may restate slightly (Walmart FY2009: 7,145 -> 7,133)
CLEAR_FIT = 4  # the right sign must leave a gap at least this many times smaller


@dataclass(frozen=True)
class SignReview:
    annual: list[MetricValue]  # as filed, wrong ones marked rejected, plus corrected copies
    named: dict[Key, list[MetricValue]]  # the same for quarterly and year-to-date values


def _opposite(a: MetricValue, b: MetricValue) -> bool:
    """Same amount, opposite sign."""
    return (a.value * b.value < 0
            and abs(a.value + b.value) <= SAME_AMOUNT * max(abs(a.value), abs(b.value)))


def review_signs(annual: list[MetricValue], named: dict[Key, list[MetricValue]]) -> SignReview:
    """Review every as-filed version (see the module docstring)."""
    groups = defaultdict(list)  # one period of one metric -> its versions
    for v in annual:
        groups["year", v.metric, v.fiscal_year].append(v)
    for key, vs in named.items():
        groups[key].extend(vs)
    amount = {(v.metric, v.accn, v.start, v.end): v.value for vs in groups.values() for v in vs}

    def sign_fits(v: MetricValue) -> bool | None:
        """Does the sign of this income tax fit its own filing? None: cannot tell."""
        pretax, net = (amount.get((m, v.accn, v.start, v.end)) for m in ("pretax_income", "net_income"))
        if pretax is None or net is None:
            return None
        as_filed, flipped = abs(pretax - v.value - net), abs(pretax + v.value - net)
        if CLEAR_FIT * as_filed <= flipped:
            return True
        return False if CLEAR_FIT * flipped <= as_filed else None

    wrong: dict[int, str] = {}  # id(version) -> evidence
    for vs in groups.values():
        for v in vs:
            others = [o for o in vs if o.accn != v.accn and _opposite(v, o)]
            if v.kind != "reported" or not others:
                continue
            if v.metric == "income_tax" and sign_fits(v) is False:
                if good := next((o for o in others if sign_fits(o)), None):
                    wrong[id(v)] = (f"wrong sign: profit before tax - tax = net income fits only with "
                                    f"{-v.value:,} in this filing; filing {good.accn} gives {good.value:,}")
            elif v.metric in COSTS and v.value < 0:
                wrong[id(v)] = (f"wrong sign: a cost is a positive amount; filing {others[0].accn} "
                                f"gives {others[0].value:,}")

    filing = defaultdict(list)  # (metric, filing) -> its values of that cost
    for vs in groups.values():
        for v in vs:
            if v.metric in COSTS and v.kind == "reported":
                filing[v.metric, v.accn].append(v)
    for vs in filing.values():
        proven = [v for v in vs if id(v) in wrong]
        if proven and not any(v.value > 0 for v in vs):
            p = proven[0]
            for v in vs:
                if v.value < 0 and id(v) not in wrong:
                    wrong[id(v)] = (f"wrong sign: this filing gives every {v.metric} value as negative; "
                                    f"proven for {p.start} to {p.end}: {wrong[id(p)]}")

    def apply(vs: list[MetricValue]) -> list[MetricValue]:
        out = []
        for v in vs:
            if id(v) not in wrong:
                out.append(v)
                continue
            out.append(replace(v, rejected=True, note=wrong[id(v)]))
            if not any(o.value == -v.value and id(o) not in wrong for o in vs):
                out.append(replace(v, value=-v.value, kind="sign-corrected", note=wrong[id(v)],
                                   inputs=corrected_inputs(v, -v.value)))
        return out

    years = defaultdict(list)
    for v in annual:
        years[v.metric, v.fiscal_year].append(v)
    return SignReview([v for vs in years.values() for v in apply(vs)],
                      {key: apply(vs) for key, vs in named.items()})
