"""One chat turn, start to finish (task 3.9): what the app runs for each question.

    typed question + earlier questions
      -> rewrite a follow-up (followup.py) -> ask with one retry (ask.py)
      -> readable answer with sources (answer.py)

Kept apart from the Streamlit page, so it is tested without a browser and
any interface (the terminal, a later web front end) can use it. A model or
setup problem becomes an "error" answer instead of a crash.
"""

import time
from dataclasses import dataclass, field

from finsight.config import ConfigError
from finsight.text_to_sql.answer import Answer, Lookup, build_answer
from finsight.text_to_sql.ask import APP_RETRIES, Attempt, ask
from finsight.text_to_sql.followup import Rewrite, rewrite
from finsight.text_to_sql.models import Model, ModelError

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


def run_turn(typed: str, history: list[str], model: Model, conn, system: str,
             lookup: Lookup | None = None, max_retries: int = APP_RETRIES) -> Turn:
    """Answer one typed question. `history` holds the earlier turns' standalone
    questions, oldest first; the caller appends `turn.asked` afterwards."""
    start = time.monotonic()
    lookup = lookup or Lookup(conn)
    typed = typed.strip()
    notes = []
    try:
        rw = rewrite(typed, history, model, lookup.companies())
    except ModelError as err:  # e.g. replay mode has no recorded rewrite
        rw = Rewrite(typed, typed, asked_model=True, reason=f"could not rewrite ({err})")
    if rw.reason:
        notes.append(f"follow-up kept as typed: {rw.reason}")
    try:
        attempt = ask(rw.question, model, conn, system, max_retries=max_retries)
    except (ModelError, ConfigError) as err:
        answer = Answer("error", "The AI model could not be reached", lines=[str(err)])
        return Turn(typed, rw.question, answer, None, rw, time.monotonic() - start, notes)
    answer = build_answer(attempt, lookup, typed=typed)
    return Turn(typed, rw.question, answer, attempt, rw, time.monotonic() - start, notes)
