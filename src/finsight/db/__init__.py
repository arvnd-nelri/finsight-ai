"""Load cleaned companies into the PostgreSQL database (task 2.5, D024).

`load_company` replaces one company in a single transaction: either all of it
is loaded and verified, or the database stays as it was. A company that fails
the validation gate is refused.
"""

from dataclasses import dataclass
from decimal import Decimal
from importlib import resources

import psycopg

from finsight.catalog import Metric
from finsight.ingestion.annual import inputs_of
from finsight.ingestion.pipeline import CleanedCompany
from finsight.ingestion.scale import _key as scale_key
from finsight.ingestion.sec import filing_index_url
from finsight.validation import GateResult, accepted_reason, load_exceptions

VIEWS = ("annual_values", "quarterly_values", "value_history")
TABLES = ("problems", "value_sources", "metric_values", "filings", "metrics", "companies")


class LoadError(RuntimeError):
    """The company was not loaded; the database is unchanged."""


def create_tables(conn: psycopg.Connection, rebuild: bool = False) -> None:
    """Create the tables and views that do not exist yet. `rebuild` drops ours
    first (after a design change); everything can be loaded again from data/raw."""
    with conn.transaction():
        if rebuild:
            conn.execute("DROP VIEW IF EXISTS " + ", ".join(VIEWS))
            conn.execute("DROP TABLE IF EXISTS " + ", ".join(TABLES))
        conn.execute(resources.files("finsight.db").joinpath("schema.sql").read_text())


def sync_metrics(conn: psycopg.Connection, catalog: dict[str, Metric]) -> None:
    """Copy the metric catalog (metrics.toml) into the metrics table."""
    with conn.cursor() as cur:
        cur.executemany(
            """INSERT INTO metrics VALUES (%s, %s, %s, %s, %s, %s)
               ON CONFLICT (name) DO UPDATE SET label = EXCLUDED.label, statement = EXCLUDED.statement,
               unit = EXCLUDED.unit, period_type = EXCLUDED.period_type,
               can_add_quarters = EXCLUDED.can_add_quarters""",
            [(m.name, m.label, m.statement, m.unit, m.period_type, m.subtractable) for m in catalog.values()])


@dataclass(frozen=True)
class Row:
    """One row of metric_values with its receipt."""

    metric: str
    fiscal_year: int
    period: str
    period_end: object
    value: Decimal
    how: str
    status: str
    filed: object
    note: str | None
    inputs: tuple


HOW = {"adjusted": "split adjusted", "rescaled": "scale corrected", "sign-corrected": "sign corrected"}


def _exact(x: int | float) -> Decimal:
    return Decimal(str(x))  # 2.07 stays 2.07, not 2.069999...


def value_rows(c: CleanedCompany) -> list[Row]:
    """Every version of every number, annual and quarterly, with its status."""
    scale_notes = {**c.scale.unresolved, **c.scale.wrong}
    versions = []  # (value, period, rejected, note)
    for v in c.annual:
        note = v.note
        rejected = v.rejected
        if v.kind in ("reported", "derived") and scale_key(v) in scale_notes:
            rejected, note = True, scale_notes[scale_key(v)]
        versions.append((v, "FY", rejected, note))
    versions += [(v, f"Q{v.quarter}", v.trust == 0, v.note) for v in c.quarters]
    used_filed = {(v.metric, v.fiscal_year, p): v.filed for v, p, _, _ in versions if v.is_default}

    rows = []
    for v, period, rejected, note in versions:
        inputs = inputs_of(v)
        if v.is_default:
            status = "used"
        elif rejected:
            status = "rejected"
        else:
            used = used_filed.get((v.metric, v.fiscal_year, period))
            status = "older" if used is not None and v.filed < used else "not preferred"
        if v.kind in HOW:
            how = f"{HOW[v.kind]}: {v.source}"
        else:
            how = "as filed" if v.kind == "reported" and len(inputs) == 1 else f"calculated: {v.source}"
        rows.append(Row(v.metric, v.fiscal_year, period, v.end, _exact(v.value), how, status, v.filed,
                        note or None, inputs))
    return rows


def _filings(c: CleanedCompany, rows: list[Row]) -> list[tuple]:
    needed = {i.accn for r in rows for i in r.inputs}
    found = {}
    for tag in c.raw.get("facts", {}).get("us-gaap", {}).values():
        for entries in tag["units"].values():
            for e in entries:
                if e["accn"] in needed:
                    found[e["accn"]] = (e["accn"], c.cik, e["form"], e["filed"], filing_index_url(c.cik, e["accn"]))
    return list(found.values())


def load_company(conn: psycopg.Connection, c: CleanedCompany, gate: GateResult, catalog: dict[str, Metric],
                 code_version: str, raw_sha256: str, exceptions: list[dict] | None = None) -> int:
    """Replace one company in the database; returns the number of values loaded."""
    if gate.cik != c.cik or not gate.passed:
        raise LoadError(f"{c.name} (CIK {c.cik}) did not pass the validation gate: "
                        f"{len(gate.errors)} open errors")
    exceptions = load_exceptions() if exceptions is None else exceptions
    rows = value_rows(c)
    with conn.transaction(), conn.cursor() as cur:
        sync_metrics(conn, catalog)
        cur.execute("DELETE FROM companies WHERE cik = %s", (c.cik,))  # cascades to all its rows
        cur.execute("INSERT INTO companies (cik, name, code_version, raw_sha256) VALUES (%s, %s, %s, %s)",
                    (c.cik, c.name, code_version, raw_sha256))
        with cur.copy("COPY filings (accn, cik, form, filed, url) FROM STDIN") as copy:
            for f in _filings(c, rows):
                copy.write_row(f)
        cur.execute("SELECT nextval(pg_get_serial_sequence('metric_values', 'id')) "
                    "FROM generate_series(1, %s)", (len(rows),))
        ids = [r[0] for r in cur.fetchall()]
        with cur.copy("COPY metric_values (id, cik, metric, fiscal_year, period, period_end, value, how, "
                      "status, filed, note) FROM STDIN") as copy:
            for id_, r in zip(ids, rows):
                copy.write_row((id_, c.cik, r.metric, r.fiscal_year, r.period, r.period_end, r.value, r.how,
                                r.status, r.filed, r.note))
        with cur.copy("COPY value_sources (value_id, line, accn, tag, period_start, period_end, sign, "
                      "amount, as_filed) FROM STDIN") as copy:
            for id_, r in zip(ids, rows):
                for n, i in enumerate(r.inputs, 1):
                    copy.write_row((id_, n, i.accn, i.tag, i.start, i.end, i.sign, _exact(i.amount),
                                    _exact(i.as_filed)))
        used = {(r.metric, r.fiscal_year, r.period): id_ for id_, r in zip(ids, rows) if r.status == "used"}
        for f in [*gate.open, *gate.accepted]:
            if f.level == "info":
                continue
            period = None if f.fiscal_year is None else f"Q{f.quarter}" if f.quarter else "FY"
            known = f.metric in catalog  # some checks are about an SEC tag, not one of our metrics
            cur.execute(
                """INSERT INTO problems (cik, value_id, level, check_name, metric, fiscal_year, period,
                   detail, accepted_reason) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)""",
                (c.cik, used.get((f.metric, f.fiscal_year, period)), f.level, f.check,
                 f.metric if known else None, f.fiscal_year, period,
                 f.detail if known or not f.metric else f"{f.metric}: {f.detail}",
                 accepted_reason(f, exceptions)))
        _verify(cur, c, rows)
    return len(rows)


def _verify(cur: psycopg.Cursor, c: CleanedCompany, rows: list[Row]) -> None:
    """Read back what was loaded, before the transaction is final."""
    def one(sql: str) -> int:
        return cur.execute(sql, (c.cik,)).fetchone()[0]

    defaults = sum(v.is_default for v in c.annual) + sum(v.is_default for v in c.quarters)
    problems = []
    if (n := one("SELECT count(*) FROM metric_values WHERE cik = %s")) != len(rows):
        problems.append(f"{n} values loaded, {len(rows)} expected")
    if (n := one("SELECT (SELECT count(*) FROM annual_values WHERE cik = x) + "
                 "(SELECT count(*) FROM quarterly_values WHERE cik = x) FROM (SELECT %s::bigint AS x) t")) != defaults:
        problems.append(f"{n} values in the views, {defaults} expected")
    if n := one("""SELECT count(*) FROM metric_values v WHERE cik = %s AND value IS DISTINCT FROM
                   (SELECT sum(sign * amount) FROM value_sources s WHERE s.value_id = v.id)"""):
        problems.append(f"{n} values differ from the sum of their sources")
    if n := one("""SELECT count(*) FROM value_sources s JOIN metric_values v ON v.id = s.value_id
                   JOIN filings f USING (accn) WHERE v.cik = %s AND f.cik <> v.cik"""):
        problems.append(f"{n} sources point to another company's filing")
    if problems:
        raise LoadError(f"{c.name}: " + "; ".join(problems))
