"""One chat turn, start to finish (task 3.9): what the app runs for each question.

    typed question + earlier turns
      -> a strong model sees the whole chat with the question (conversation.py,
         D046); for the others a follow-up is rewritten first (followup.py)
      -> the model fills in a form, code writes the SQL (form.py, D041);
         a question that does not fit, or a strong model (D045): the model
         writes the SQL, one retry (ask.py)
      -> readable answer with sources (answer.py)
      -> a strong model adds a short answer on top, checked by code (summary.py, D047)

Kept apart from the Streamlit page, so it is tested without a browser and
any interface (the terminal, a later web front end) can use it. A model or
setup problem becomes an "error" answer instead of a crash.
"""

import time
from dataclasses import dataclass, field

from finsight.config import ConfigError
from finsight.text_to_sql.answer import Answer, Lookup, build_answer
from finsight.text_to_sql.ask import APP_RETRIES, Attempt, ask
from finsight.text_to_sql.conversation import chat_prompt
from finsight.text_to_sql.followup import Rewrite, rewrite
from finsight.text_to_sql.form import ask_form
from finsight.text_to_sql.models import Model, ModelError, NotSaved, ReplayModel, writes_sql
from finsight.text_to_sql.summary import Summary, add_summary

EXAMPLES = [  # shown on the empty page; each shows one thing the answers do
    "What was Apple's revenue in fiscal 2024?",
    "What was Nike's free cash flow in fiscal 2022?",
    "How much did Microsoft pay for acquisitions in fiscal 2024?",
    "What was Tesla's revenue in 2024?",
]


@dataclass
class Turn:
    """One question and everything shown for it."""
    typed: str
    asked: str                      # the standalone question that was asked
    answer: Answer
    attempt: Attempt | None = None  # None if no query was tried (model unreachable)
    rewrite: Rewrite | None = None
    seconds: float = 0.0
    notes: list[str] = field(default_factory=list)  # how-it-was-answered details
    summary: Summary | None = None  # how the short answer went, if one was asked for


def run_turn(typed: str, history: list[Turn], model: Model, conn, system: str,
             lookup: Lookup | None = None, max_retries: int = APP_RETRIES, form_system: str | None = None) -> Turn:
    """Answer one typed question. `history` holds the earlier turns, oldest
    first; the caller appends the new one afterwards. With
    `form_system` (form.form_prompt) the form is tried first; without it, or if
    the model is better at it (models.SQL_WRITERS, D045), the model writes the SQL."""
    start = time.monotonic()
    lookup = lookup or Lookup(conn)
    typed = typed.strip()
    notes = []
    if isinstance(model, ReplayModel):  # demo mode: from here on, the model that gave the saved replies
        try:
            model = model.for_turn([*(t.typed for t in history), typed])
        except NotSaved as err:
            return Turn(typed, typed, Answer("error", "There is no saved answer for this question", lines=[str(err)]))
    chat = chat_prompt(typed, history) if history and writes_sql(model) else None
    try:
        rw = Rewrite(typed, typed, asked_model=False) if chat else \
            rewrite(typed, [t.asked for t in history], model, lookup.companies())
    except ModelError as err:  # e.g. replay mode has no recorded rewrite
        rw = Rewrite(typed, typed, asked_model=True, reason=f"could not rewrite ({err})")
    if rw.reason:
        notes.append(f"follow-up kept as typed: {rw.reason}")
    try:
        if form_system and not writes_sql(model):
            attempt = ask_form(rw.question, model, conn, form_system, system, max_retries)
        else:
            attempt = ask(rw.question, model, conn, system, max_retries=max_retries, chat=chat)
    except (ModelError, ConfigError) as err:
        answer = Answer("error", "The AI model could not be reached", lines=[str(err)])
        return Turn(typed, rw.question, answer, None, rw, time.monotonic() - start, notes)
    answer = build_answer(attempt, lookup, typed=typed)
    summary = add_summary(answer, attempt.question, model, typed)
    if summary and summary.problem:
        notes.append(f"no short answer is shown: {summary.problem}")
    return Turn(typed, attempt.question, answer, attempt, rw, time.monotonic() - start, notes, summary)
