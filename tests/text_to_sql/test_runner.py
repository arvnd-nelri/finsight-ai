"""Tests for the safe query runner and the read-only user (task 3.1).

The text checks need nothing. The rest need the local PostgreSQL server and
the `finsight_reader` user (scripts/create_reader.py); they are skipped
without them. Writes are only attempted where they must fail, and the few
that would be harmless if they ran (a name set to itself).
"""

from decimal import Decimal

import psycopg
import pytest
from psycopg import sql as pgsql

from finsight.config import ConfigError, get_database_url
from finsight.text_to_sql.runner import (QueryFailed, QueryRejected, check_query, reader_conninfo,
                                         run_query)


@pytest.mark.parametrize("sql, sent", [
    ("SELECT 1", "SELECT 1"),
    ("  select 1;  ", "select 1"),
    ("WITH t AS (SELECT 1 AS x) SELECT x FROM t", "WITH t AS (SELECT 1 AS x) SELECT x FROM t"),
    ("SELECT ';' AS semicolon", "SELECT ';' AS semicolon"),
    ("SELECT 'it''s; fine'", "SELECT 'it''s; fine'"),
    ('SELECT 1 AS "odd;name"', 'SELECT 1 AS "odd;name"'),
    ("-- revenue\nSELECT 1", "-- revenue\nSELECT 1"),
    ("SELECT 1; -- the end", "SELECT 1"),
])
def test_one_read_query_passes(sql, sent):
    assert check_query(sql) == sent


@pytest.mark.parametrize("sql, reason", [
    ("", "empty"),
    ("  ;  ", "empty"),
    ("-- only a comment", "empty"),
    ("DELETE FROM companies", "not DELETE"),
    ("DROP TABLE companies", "not DROP"),
    ("SET default_transaction_read_only = off", "not SET"),
    ("SELECT 1; DELETE FROM companies", "one statement"),
    ("SELECT 1; SELECT 2;", "one statement"),
    ("/* hide */ UPDATE companies SET name = 'x'", "not UPDATE"),
    ("SELECT $$; DROP TABLE x; $$", "dollar"),
])
def test_anything_else_is_rejected_before_the_database(sql, reason):
    with pytest.raises(QueryRejected, match=reason):
        check_query(sql)


@pytest.fixture
def owner():
    """The owner's connection (allowed to write), to show the runner's own limits."""
    try:
        conn = psycopg.connect(get_database_url(), connect_timeout=3, autocommit=True)
    except (ConfigError, psycopg.OperationalError) as err:
        pytest.skip(f"no database: {err}")
    with conn:
        yield conn


@pytest.fixture
def reader():
    try:
        conn = psycopg.connect(reader_conninfo(), connect_timeout=3, autocommit=True)
    except (ConfigError, psycopg.OperationalError) as err:
        pytest.skip(f"no read-only user (run scripts/create_reader.py): {err}")
    with conn:
        yield conn


def test_results_have_columns_exact_decimals_and_timing(owner):
    result = run_query("SELECT 2.07::numeric AS eps, 'MSFT' AS ticker", owner)
    assert result.columns == ("eps", "ticker")
    assert result.rows == [(Decimal("2.07"), "MSFT")]
    assert not result.truncated and result.seconds >= 0


def test_row_limit_keeps_the_first_rows_and_says_so(owner):
    result = run_query("SELECT n FROM generate_series(1, 50) n ORDER BY n", owner, max_rows=10)
    assert [r[0] for r in result.rows] == list(range(1, 11))
    assert result.truncated
    assert not run_query("SELECT 1", owner, max_rows=1).truncated


def test_time_limit_stops_a_slow_query(owner):
    with pytest.raises(QueryFailed, match="time limit"):
        run_query("SELECT pg_sleep(2)", owner, timeout_seconds=0.2)
    assert run_query("SELECT 1", owner).rows == [(1,)]  # the connection still works


def test_read_only_transaction_stops_writes_even_for_the_owner(owner):
    # Starts with WITH, so it passes the text check; layer 2 must stop it.
    with pytest.raises(QueryFailed):
        run_query("WITH x AS (UPDATE companies SET name = name RETURNING 1) SELECT count(*) FROM x", owner)


def test_database_errors_come_back_as_a_clear_message(owner):
    with pytest.raises(QueryFailed, match="no_such_view"):
        run_query("SELECT * FROM no_such_view", owner)


def test_the_reader_can_read_the_views(reader):
    result = run_query("SELECT count(*) FROM annual_values", reader)
    assert result.rows[0][0] > 0
    assert reader.execute("SHOW default_transaction_read_only").fetchone()[0] == "on"
    assert reader.execute("SHOW statement_timeout").fetchone()[0] == "5s"


@pytest.mark.parametrize("sql", [
    "UPDATE companies SET name = name",
    "CREATE TEMP TABLE scratch (x int)",
    "CREATE TABLE scratch (x int)",
    "CREATE VIEW scratch AS SELECT 1",
])
def test_the_reader_cannot_write_even_with_read_only_switched_off(reader, sql):
    # Layer 1 on its own: skip the runner, switch off read-only mode, try to write.
    reader.execute("SET default_transaction_read_only = off")
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        reader.execute(sql)


def test_the_reader_cannot_become_another_user(reader):
    superuser = reader.execute("SELECT rolname FROM pg_roles WHERE rolsuper LIMIT 1").fetchone()[0]
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        reader.execute(pgsql.SQL("SET ROLE {}").format(pgsql.Identifier(superuser)))


def test_without_a_connection_the_runner_uses_the_reader(reader):
    assert run_query("SELECT current_user").rows == [("finsight_reader",)]
