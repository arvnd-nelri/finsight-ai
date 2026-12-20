"""Question in, rows out: the first working Text-to-SQL path (task 3.5).

    question -> prompt (guide + examples) -> model -> SQL -> safe runner -> rows

Nothing here formats the final answer (task 3.7) or retries a failed query
(task 3.8): it reports exactly what happened at each step.
"""

from dataclasses import dataclass

import psycopg

from finsight.text_to_sql.guide import build_guide, load_examples
from finsight.text_to_sql.models import Model, Reply
from finsight.text_to_sql.prompt import read_reply, system_prompt
from finsight.text_to_sql.runner import QueryFailed, QueryRejected, QueryResult, run_query


@dataclass(frozen=True)
class Attempt:
    question: str
    reply: Reply
    sql: str | None                 # the query the model wrote, if any
    result: QueryResult | None      # rows, if the query ran
    no_query_reason: str | None     # the model said the data cannot answer
    error: str | None               # unreadable reply, rejected or failed query

    @property
    def outcome(self) -> str:
        if self.result is not None:
            return "rows"
        return "no query" if self.no_query_reason else "error"


def build_system(conn: psycopg.Connection) -> str:
    """The system prompt for today's data: guide plus the teaching examples."""
    return system_prompt(build_guide(conn), load_examples())


def ask(question: str, model: Model, conn: psycopg.Connection, system: str | None = None) -> Attempt:
    """Ask one question. `conn` should be the read-only user's connection."""
    reply = model.reply(system if system is not None else build_system(conn), question)
    draft = read_reply(reply.text)
    if draft.sql is None:
        error = None if draft.no_query_reason else "the reply had no SQL and no NO_QUERY line"
        return Attempt(question, reply, None, None, draft.no_query_reason, error)
    try:
        return Attempt(question, reply, draft.sql, run_query(draft.sql, conn), None, None)
    except (QueryRejected, QueryFailed) as err:
        return Attempt(question, reply, draft.sql, None, None, f"{type(err).__name__}: {err}")
