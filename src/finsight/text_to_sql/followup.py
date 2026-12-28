"""Turn a chat follow-up into a question that stands alone (task 3.8, D039).

    "What was Apple's revenue in 2024?"  then  "And 2023?"
    -> "What was Apple's revenue in 2023?"

The SQL model sees one question at a time, so a follow-up ("and 2023?", "what
about Microsoft?", "how did it change?") must be rewritten first. Code decides
whether a question needs it: there are earlier questions, and the new one names
no company, starts like a follow-up, or points back ("it", "that"). Only then
the model is asked to rewrite it, with the earlier questions; a question that
already stands alone is passed on unchanged, with no model call.

If the model's reply is not a usable question (empty, SQL, very long), the
original question is used. The bake-off never has earlier questions, so it is
not changed by this.
"""

import re
from dataclasses import dataclass

from finsight.text_to_sql.names import companies_in as _companies_in
from finsight.text_to_sql.models import Model

HISTORY = 3  # earlier questions sent with a follow-up, newest last
MAX_LENGTH = 300

SYSTEM = """You rewrite the latest question in a chat about public companies' financial figures so it can be understood on its own.

Rules:
- Keep the user's meaning. Fill in only what the earlier questions make clear: the company, the figure, the year or quarter.
- Reuse the wording of the earlier question and change only what the latest question changes ("And 2023?" changes only the year).
- A correction ("No, I meant operating profit") replaces the part of the earlier question it corrects.
- A comparison keeps both sides: "Compare that with X" names the earlier company and X.
- If the latest question already stands alone, repeat it unchanged.
- Never add a company the user did not name in the chat.
- Do not answer the question. Do not write SQL.
- Reply with one line: the rewritten question."""

_OPENER = re.compile(r"^\s*(and|but|what about|how about|same|also|then|now|ok|okay|compare|vs\.?|versus|"
    r"no|nope|not|wrong|actually|sorry|instead|i (mean|meant|wanted)|that'?s (not|wrong))\b", re.I)
_POINTER = re.compile(r"\b(it|its|it's|they|them|their|that|those|same|previous|prior)\b", re.I)


@dataclass(frozen=True)
class Rewrite:
    question: str        # the question to ask: rewritten, or the original
    original: str
    asked_model: bool    # a model call was made
    reason: str = ""     # why the original was kept after a model call, if it was

    @property
    def changed(self) -> bool:
        return self.question != self.original


def needs_rewrite(question: str, history: list[str], companies) -> bool:
    """Code's guess: does the question lean on earlier ones?"""
    if not history:
        return False
    if _OPENER.search(question) or _POINTER.search(question):
        return True
    return not _companies_in(question, companies)


def prompt(question: str, history: list[str]) -> str:
    earlier = "\n".join(f"{i}. {q}" for i, q in enumerate(history[-HISTORY:], 1))
    return f"Earlier questions, oldest first:\n{earlier}\n\nLatest question: {question}\n\nRewritten question:"


def read_rewrite(text: str) -> str | None:
    """The question from the model's reply, or None if the reply is not one."""
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S | re.I)
    answer = re.search(r"<answer>(.*?)(?:</answer>|\Z)", text, re.S | re.I)
    if answer:
        text = answer.group(1)
    if "```" in text:
        return None
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if not lines:
        return None
    line = re.sub(r"^(rewritten question|question)\s*:\s*", "", lines[0], flags=re.I)
    line = line.strip().strip("*").strip().strip('"\u201c\u201d\'').strip()
    if not line or len(line) > MAX_LENGTH or re.match(r"(select|with)\s", line, re.I):
        return None
    return line


def rewrite(question: str, history: list[str], model: Model, companies) -> Rewrite:
    """The question to ask, given the earlier (already standalone) questions."""
    if not needs_rewrite(question, history, companies):
        return Rewrite(question, question, asked_model=False)
    reply = model.reply(SYSTEM, prompt(question, history))
    new = read_rewrite(reply.text)
    if new is None:
        return Rewrite(question, question, asked_model=True, reason="the rewrite was not a usable question")
    return Rewrite(new, question, asked_model=True)
