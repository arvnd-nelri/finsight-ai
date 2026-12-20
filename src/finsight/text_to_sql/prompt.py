"""The prompt every model gets, and reading the SQL back out of its reply (task 3.5).

The same prompt goes to every model (Claude, the local model), so the
bake-off (task 3.6) compares models, not prompts. The system text (guide plus
examples) is the same on every call; only the question changes.
"""

import re
from dataclasses import dataclass

from finsight.text_to_sql.guide import Example

NO_QUERY = "NO_QUERY:"

RULES = f"""# How to reply

Reply with one SQL query in a ```sql code block, and nothing after it: no
explanation. If the database cannot answer the question (see "Missing values
and limits"), reply with one line instead: {NO_QUERY} <the reason, in one sentence>"""


def examples_text(examples: list[Example]) -> str:
    parts = ["# Solved examples", ""]
    for e in examples:
        parts += [f"Question: {e.question}", f"Teaches: {e.teaches}", f"The answer must say: {e.note}"]
        parts += [f"```sql\n{e.sql}\n```" if e.sql else f"{NO_QUERY} {e.note}", ""]
    return "\n".join(parts)


def system_prompt(guide: str, examples: list[Example]) -> str:
    """Guide, then the solved examples, then the reply rules."""
    return "\n\n".join([guide.rstrip(), examples_text(examples).rstrip(), RULES])


@dataclass(frozen=True)
class Draft:
    """What the model replied: a query, or the reason it cannot answer, or neither."""
    sql: str | None
    no_query_reason: str | None


_SQL_BLOCK = re.compile(r"```sql\s*\n(.*?)(?:```|\Z)", re.S | re.I)
_ANSWER = re.compile(r"<answer>(.*?)(?:</answer>|\Z)", re.S | re.I)
_THINK = re.compile(r"<think>.*?</think>", re.S | re.I)


def read_reply(text: str) -> Draft:
    """The SQL from a reply: inside <answer> if present, else the last ```sql block
    (an unclosed one counts: a stop sequence may cut the closing fence), else a
    bare query. Drafts inside <think> are ignored."""
    text = _THINK.sub("", text).strip()
    answer = _ANSWER.search(text)
    if answer:
        text = answer.group(1).strip()
    blocks = [b.strip() for b in _SQL_BLOCK.findall(text) if b.strip()]
    if blocks:
        return Draft(blocks[-1], None)
    for line in text.splitlines():
        if line.strip().upper().startswith(NO_QUERY):
            return Draft(None, line.strip()[len(NO_QUERY):].strip() or "no reason given")
    if re.match(r"(select|with)\b", text, re.I):
        return Draft(text, None)
    return Draft(None, None)
