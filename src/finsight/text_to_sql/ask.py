"""Question in, rows out: the first working Text-to-SQL path (task 3.5).

    question -> prompt (guide + examples) -> model -> SQL -> safe runner -> rows

With `max_retries` (task 3.8), a failed try is sent back to the model with
the query it wrote and the database's message, and the model writes a fixed
query. A try fails when the reply has no readable SQL, the runner rejects the
SQL, or the database refuses or stops it. An empty result is an answer and is
never retried. A refusal (NO_QUERY) gets a second look (`refusal.py`, D040):
if the question names one of our companies, a stored figure and years we
cover, the model is told so and asked once more; other refusals stand.

The bake-off (task 3.6) asks with `max_retries=0`, so every model is graded on
its first try, as before; the app uses retries.

In a chat (`chat`, the text of conversation.py, D046) the model sees the earlier
turns, says how it reads the message, and may ask one question back.

Nothing here formats the final answer (task 3.7, `answer.py`).
"""

from dataclasses import dataclass, replace

import psycopg

from finsight.text_to_sql.conversation import read_chat_reply
from finsight.text_to_sql.guide import build_guide, load_examples
from finsight.text_to_sql.models import Model, Reply
from finsight.text_to_sql.prompt import read_reply, system_prompt
from finsight.text_to_sql.refusal import second_look
from finsight.text_to_sql.runner import QueryFailed, QueryRejected, QueryResult, run_query

APP_RETRIES = 1  # one fix of a failed query: most need one look at the error (task 3.8)


@dataclass(frozen=True)
class Attempt:
    question: str
    reply: Reply
    sql: str | None                 # the query the model wrote, if any
    result: QueryResult | None      # rows, if the query ran
    no_query_reason: str | None     # the model said the data cannot answer
    error: str | None               # unreadable reply, rejected or failed query
    earlier: tuple["Attempt", ...] = ()  # failed or wrongly refused tries before this one, oldest first
    covered: str | None = None            # for a refusal that got a second look: what our data has
    form: dict | None = None              # the checked form, if the SQL was written from one (form.py, D041)
    form_notes: tuple[str, ...] = ()      # what the form took for granted ("profit" = net income)
    form_fixes: tuple[str, ...] = ()      # what code corrected in the model's form
    form_skipped: str | None = None       # why the form was not used and the model wrote the SQL

    asked_back: str | None = None         # the model's question to the user (conversation.py, D046)

    @property
    def outcome(self) -> str:
        if self.result is not None:
            return "rows"
        if self.asked_back:
            return "question"
        return "no query" if self.no_query_reason else "error"

    @property
    def tries(self) -> int:
        return len(self.earlier) + 1


def build_system(conn: psycopg.Connection) -> str:
    """The system prompt for today's data: guide plus the teaching examples."""
    return system_prompt(build_guide(conn), load_examples())


def retry_message(question: str, failed: Attempt) -> str:
    """The question again, with what went wrong, so the model can fix its query."""
    what = f"Your previous query failed.\n\n```sql\n{failed.sql}\n```\n\nDatabase error: {failed.error}" \
        if failed.sql else f"Your previous reply could not be used: {failed.error}."
    return (f"{question}\n\n{what}\n\nWrite a corrected query for the same question. "
            "Use only the views and columns listed in the guide. Reply as the rules say.")


def refusal_message(question: str, refused: Attempt) -> str:
    """The note goes before the question: on the laptop model, a note after the
    question (or the earlier refusal repeated) was ignored, a note first worked
    (D040)."""
    return f"Note: {refused.covered}, in annual_values and quarterly_values.\n\n{question}"


def ask(question: str, model: Model, conn: psycopg.Connection, system: str | None = None,
        max_retries: int = 0, check_refusal=second_look, chat: str | None = None) -> Attempt:
    """Ask one question. `conn` should be the read-only user's connection.
    `max_retries` is the number of extra tries for failed queries; with any
    retries, a refusal also gets one second look of its own (D040). `chat` is
    the chat so far with the question at its end (conversation.chat_prompt)."""
    system = system if system is not None else build_system(conn)
    earlier: list[Attempt] = []
    message = prompt = chat or question
    fixes_left, look_left = max_retries, max_retries > 0
    while True:
        attempt = _try(question, prompt, model, conn, system, tuple(earlier), chat)
        question = attempt.question  # in a chat: how the model read the message
        if attempt.outcome == "error" and fixes_left:
            fixes_left -= 1
            prompt = retry_message(message, attempt)
        elif attempt.outcome == "no query" and look_left and check_refusal:
            look_left = False
            covered = check_refusal(attempt.question, conn)
            if covered is None:  # our data does not cover it: the refusal stands
                return attempt
            attempt = replace(attempt, covered=covered)
            prompt = refusal_message(message, attempt)
        else:
            return attempt
        earlier.append(attempt)


def _try(question: str, prompt: str, model: Model, conn, system: str, earlier: tuple,
         chat: str | None = None) -> Attempt:
    reply = model.reply(system, prompt)
    if chat:
        read = read_chat_reply(reply.text, chat)
        if read.ask or read.problem:
            return Attempt(question, reply, None, None, None, read.problem, earlier, asked_back=read.ask)
        question = read.question or question
    draft = read_reply(reply.text)
    if draft.sql is None:
        error = None if draft.no_query_reason else "the reply had no SQL and no NO_QUERY line"
        return Attempt(question, reply, None, None, draft.no_query_reason, error, earlier)
    try:
        return Attempt(question, reply, draft.sql, run_query(draft.sql, conn), None, None, earlier)
    except (QueryRejected, QueryFailed) as err:
        return Attempt(question, reply, draft.sql, None, None, f"{type(err).__name__}: {err}", earlier)
