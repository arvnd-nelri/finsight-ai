"""Corrections in the chat, in the user's own words (D046).

    "How much profit did Costco make in 2012?"  ->  net income
    "no, I meant operating profit"              ->  operating income, same company and year

A model that writes the SQL itself (models.SQL_WRITERS, D045) gets the chat so
far with its new message: what the user typed, the query it wrote, and the
answer the user saw. In one reply it says how it reads the message as a full
question (QUESTION:), then writes the query. If it cannot tell what is meant,
it asks one short question back (ASK:).

The user sees both lines, so code checks them: they may repeat figures already
in the chat, never bring a new one. Figures come from the database only.

A first question is sent as it is, with none of this, so the test scores hold
for it. Weaker models keep the separate rewriting step (followup.py).
"""

import re
from dataclasses import dataclass

MAX_TURNS = 6    # earlier turns sent, newest last
MAX_ROWS = 10    # rows of an earlier table sent
MAX_LENGTH = 300

RULES = """# The chat so far

The user's latest message continues this chat. Read it together with the
earlier questions, your queries and the answers the user saw.

- A follow-up ("and 2023?", "what about Nike?") keeps everything it does not change.
- A correction ("no, I meant operating profit", "that's not what I wanted")
  means your last answer missed what the user wanted. Work out what they want
  instead and write a new query; do not repeat the query they rejected.
- A message that stands on its own is a new question: ignore the earlier ones.

Reply with one line first, the full question you are answering, so that it can
be understood without the chat:
QUESTION: <the full question, with company, figure and period; short, no explanation>
Then the SQL query, or the NO_QUERY line, as the rules say.

If you cannot tell what the user wants and a wrong guess is likely, reply
instead with one line only, a question that offers two or three likely choices:
ASK: <the question, in 30 words or fewer>
Do this only when needed. Never put a figure in it that is not in the chat."""


@dataclass(frozen=True)
class ChatReply:
    question: str | None = None  # the message as a full question
    ask: str | None = None       # a question back to the user
    problem: str | None = None   # why a question back cannot be shown


def _shown(answer) -> str:
    """The answer as the user saw it, without the sources; a long table is cut."""
    out = [part for part in (answer.summary, answer.title) if part]
    out += [f"- {line}" for line in answer.lines]
    out += [" | ".join(row) for row in answer.table[:MAX_ROWS + 1]]
    if len(answer.table) > MAX_ROWS + 1:
        out.append(f"({len(answer.table) - MAX_ROWS - 1} more rows)")
    out += [f"Note: {note}" for note in answer.notes]
    return "\n".join(out)


def chat_prompt(message: str, turns: list) -> str:
    """The rules, the last turns (chat.Turn, oldest first), then the new message."""
    parts = [RULES]
    for turn in turns[-MAX_TURNS:]:
        parts.append(f"## User\n{turn.typed}")
        if turn.asked != turn.typed:
            parts.append(f"(read as: {turn.asked})")
        if turn.attempt is not None and turn.attempt.sql:
            parts.append(f"Your query:\n```sql\n{turn.attempt.sql}\n```")
        parts.append(f"Shown to the user:\n{_shown(turn.answer)}")
    parts.append(f"## The user's latest message\n{message}")
    return "\n\n".join(parts)


def _line(text: str, label: str) -> str | None:
    found = re.search(rf"^\W*{label}:\W*?(\w.*)$", text, re.M | re.I)
    if not found:
        return None
    line = found.group(1).strip().strip("*").strip()
    return line if len(line) <= MAX_LENGTH else line[:MAX_LENGTH].rsplit(" ", 1)[0] + "..."


def _figures(text: str) -> set[str]:
    """Numbers that could be a financial figure: not years, quarters or other small counts."""
    numbers = {n.rstrip(".,") for n in re.findall(r"\d[\d,.]*", text)}
    return {n for n in numbers if not re.fullmatch(r"(19|20)\d\d|\d\d?", n)}


def read_chat_reply(text: str, chat: str) -> ChatReply:
    """How the model read the message, or its question back. `chat` is what it was sent."""
    before_sql = text.split("```", 1)[0]
    ask = _line(before_sql, "ASK")
    if ask and "```" not in text:
        new = _figures(ask) - _figures(chat)
        if new:
            return ChatReply(problem=f"the question back had a figure that is not in the chat ({', '.join(sorted(new))})")
        return ChatReply(ask=ask)
    question = _line(before_sql, "QUESTION")
    return ChatReply(question=None if question and _figures(question) - _figures(chat) else question)
