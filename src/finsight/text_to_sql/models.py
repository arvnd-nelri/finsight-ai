"""The model layer: one small interface, several ways to get SQL (task 3.5, D034).

Modes, chosen by one setting (FINSIGHT_MODEL, see `get_model`):
- "laptop"  a free local model through Ollama (D035); any other: ollama:<name>
- "claude"  the Claude API, paid per use (D044); any other: claude:<model>
- "gemini"  Google's Gemini API free tier (D036); any other: gemini:<model>
- "replay"  answers saved from earlier real runs (no model, no key, no cost)

Every mode returns the same `Reply`, so the rest of the code never knows which
model answered. A model that is switched off, deleted, or out of credit raises
`ModelError` with what to do about it; it never breaks the others. `check()`
says beforehand, for free, whether a model is ready.
"""

import json
import os
import re
import time
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Protocol

import httpx

from finsight.config import ConfigError, get_claude_api_key, get_gemini_api_key

DEFAULT_CHOICE = "sonnet"  # what everything starts with unless told otherwise (D050); a name from CHOICES
LAPTOP_MODEL = "ollama:arctic-text2sql"
OLLAMA_URL = "http://localhost:11434"
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta"
GEMINI_DEFAULT = "gemini-3.8-flash"  # listed "Free of charge" on Google's pricing page (Dec 20, 2026)
CLAUDE_DEFAULT = "claude-haiku-5-5"
CLAUDE_SMARTER = "claude-sonnet-5-6"
# Dollars per million tokens (Dec 27, 2026): input, written to the cache, read from it, output
CLAUDE_PRICES = {CLAUDE_DEFAULT: (0.10, 0.125, 0.01, 0.50), CLAUDE_SMARTER: (2.0, 2.5, 0.10, 10.0)}
# Models that scored better writing the SQL themselves than filling in the form (D045)
SQL_WRITERS = {CLAUDE_SMARTER}
# Always the official address: other tools on this computer may set
# ANTHROPIC_BASE_URL for themselves, and our key must not follow it.
CLAUDE_URL = "https://api.anthropic.com"
# Stop after the closing fence, so no explanation is written after the SQL.
STOP_AFTER_SQL = "\n```\n"
REPLAY_FILE = Path(__file__).resolve().parents[3] / "demo" / "replay.json"


class ModelError(RuntimeError):
    """The model could not be reached or gave no reply."""


@dataclass(frozen=True)
class Reply:
    text: str            # the model's whole reply
    model: str           # e.g. "ollama:arctic-text2sql"
    seconds: float
    input_tokens: int | None = None
    output_tokens: int | None = None
    cost: float | None = None  # dollars, for a paid model


class Model(Protocol):
    name: str

    def reply(self, system: str, question: str, schema: dict | None = None) -> Reply:
        """`schema`: the reply must be JSON of this shape (the form, D041)."""

    def check(self) -> str | None:
        """None if the model is ready, else what is missing and how to fix it.
        Quick and free: no question is asked."""


class OllamaModel:
    """A model running on this laptop through Ollama's HTTP API."""

    def __init__(self, model: str = "arctic-text2sql", url: str | None = None,
                 timeout_seconds: float = 300, max_tokens: int = 800):
        self.model, self.name = model, f"ollama:{model}"
        self.url = (url or os.environ.get("OLLAMA_URL") or OLLAMA_URL).rstrip("/")
        self.timeout, self.max_tokens = timeout_seconds, max_tokens

    def reply(self, system: str, question: str, schema: dict | None = None) -> Reply:
        body = {"model": self.model, "stream": False,
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": question}],
                # temperature 0: the same question gives the same SQL.
                "options": {"temperature": 0, "num_predict": self.max_tokens, "stop": [STOP_AFTER_SQL]}}
        if schema:
            body["format"] = schema  # Ollama only lets the model write JSON of this shape
        start = time.monotonic()
        try:
            r = httpx.post(f"{self.url}/api/chat", json=body, timeout=self.timeout)
            if r.status_code == 404:
                raise ModelError(self._not_loaded())
            r.raise_for_status()
        except httpx.HTTPError as err:
            raise ModelError(f"Ollama at {self.url}: {err} (is `ollama serve` running?)") from err
        data = r.json()
        return Reply(data["message"]["content"], self.name, time.monotonic() - start,
                     data.get("prompt_eval_count"), data.get("eval_count"))

    def _not_loaded(self) -> str:
        return (f"The model {self.model} is not loaded in Ollama. `scripts/start.sh laptop` loads it again "
                "from the copy in ~/finsight-models")

    def check(self) -> str | None:
        try:
            r = httpx.get(f"{self.url}/api/tags", timeout=2)
            r.raise_for_status()
            names = [m["name"] for m in r.json()["models"]]
        except (httpx.HTTPError, ValueError, KeyError):
            return "Ollama is not running. Start it with `scripts/start.sh laptop` or `ollama serve`"
        return None if self.model in names or f"{self.model}:latest" in names else self._not_loaded()


def _limit_info(r: httpx.Response) -> tuple[bool, float]:
    """From a 429 reply: (is it the daily limit?, seconds Google says to wait).

    Google lists the broken quota (e.g. "...PerDay...") and a RetryInfo
    retryDelay such as "34s"; without them, assume a per-minute limit, 60 s.
    """
    daily, wait = False, 60.0
    try:
        details = r.json().get("error", {}).get("details", [])
    except ValueError:
        return daily, wait
    for d in details:
        for v in d.get("violations", []):
            daily = daily or "PerDay" in v.get("quotaId", "")
        delay = d.get("retryDelay")
        if isinstance(delay, str) and delay.endswith("s"):
            try:
                wait = min(float(delay[:-1]) + 1, 90.0)
            except ValueError:
                pass
    return daily, wait


class GeminiModel:
    """Google's Gemini API (free tier, D036), called over plain HTTPS.

    Free-tier prompts may be used by Google to improve its products: our data
    are public SEC filings, but questions must not contain personal details.
    """

    def __init__(self, model: str = GEMINI_DEFAULT, api_key: str | None = None,
                 timeout_seconds: float = 120, max_tokens: int = 4000, thinking: str = "LOW",
                 transport: httpx.BaseTransport | None = None, retry_waits: tuple[float, ...] = (5, 20),
                 limit_retries: int = 3, sleep=time.sleep):
        self.model, self.name = model, f"gemini:{model}"
        self._key = api_key  # read lazily, so building the model never needs the key
        self.timeout, self.max_tokens, self.thinking = timeout_seconds, max_tokens, thinking
        self._transport = transport  # tests pass a fake one; no real call is made
        self.retry_waits = retry_waits
        # The free tier allows only a few requests per minute: on a per-minute
        # limit, wait as long as Google says and try again (a daily limit stops).
        self.limit_retries, self._sleep = limit_retries, sleep

    def reply(self, system: str, question: str, schema: dict | None = None) -> Reply:
        body = {"systemInstruction": {"parts": [{"text": system}]},
                "contents": [{"role": "user", "parts": [{"text": question}]}],
                # maxOutputTokens includes thinking tokens, so it is kept generous.
                "generationConfig": {"temperature": 0, "maxOutputTokens": self.max_tokens,
                                     "stopSequences": [STOP_AFTER_SQL],
                                     "thinkingConfig": {"thinkingLevel": self.thinking}}}
        if schema:
            body["generationConfig"] |= {"responseMimeType": "application/json", "responseJsonSchema": schema}
        try:
            headers = {"x-goog-api-key": self._key or get_gemini_api_key()}
        except ConfigError as err:
            raise ModelError(str(err)) from err
        start = time.monotonic()
        url = f"{GEMINI_URL}/models/{self.model}:generateContent"
        try:
            with httpx.Client(transport=self._transport, timeout=self.timeout) as client:
                busy_waits, limit_tries = list(self.retry_waits), self.limit_retries
                while True:
                    r = client.post(url, json=body, headers=headers)
                    if r.status_code in (500, 503) and busy_waits:
                        # A busy server is usually brief: wait and try again.
                        self._sleep(busy_waits.pop(0))
                    elif r.status_code == 429 and limit_tries and not _limit_info(r)[0]:
                        limit_tries -= 1
                        self._sleep(_limit_info(r)[1])
                    else:
                        break
        except httpx.HTTPError as err:
            raise ModelError(f"Gemini: could not connect ({type(err).__name__})") from err
        if r.status_code == 429:
            if _limit_info(r)[0]:
                raise ModelError("Gemini: free-tier daily limit reached; try again tomorrow")
            raise ModelError("Gemini: free-tier limit reached; wait a minute and try again")
        if r.status_code in (401, 403):
            raise ModelError(f"Gemini: key refused ({r.status_code}); a new key can take a minute to work")
        if r.status_code != 200:
            message = (r.json().get("error", {}).get("message", "") if "json" in r.headers.get("content-type", "") else "")
            raise ModelError(f"Gemini: HTTP {r.status_code} {message[:200]}")
        data = r.json()
        candidates = data.get("candidates") or []
        if not candidates:
            raise ModelError(f"Gemini: no answer (blocked? {data.get('promptFeedback', {})})")
        parts = candidates[0].get("content", {}).get("parts", [])
        text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
        if not text and candidates[0].get("finishReason") == "MAX_TOKENS":
            raise ModelError("Gemini: ran out of output tokens while thinking; raise max_tokens")
        usage = data.get("usageMetadata", {})
        output = (usage.get("candidatesTokenCount") or 0) + (usage.get("thoughtsTokenCount") or 0)
        return Reply(text, self.name, time.monotonic() - start, usage.get("promptTokenCount"), output or None)

    def check(self) -> str | None:
        try:
            self._key or get_gemini_api_key()
        except ConfigError as err:
            return str(err)
        return None


class ClaudeModel:
    """The Claude API, paid per use from prepaid credit (D044), through
    Anthropic's own package. The package is optional: without it, or without a
    key or credit, only this mode stops working.
    """

    def __init__(self, model: str = CLAUDE_DEFAULT, api_key: str | None = None, timeout_seconds: float = 120,
                 max_tokens: int = 8000, effort: str = "medium", client=None):
        self.model, self.name = model, f"claude:{model}"
        self._key, self._client = api_key, client  # tests pass a client; no real call is made
        # max_tokens includes the model's thinking, so it is kept generous.
        self.timeout, self.max_tokens, self.effort = timeout_seconds, max_tokens, effort

    @staticmethod
    def _package():
        try:
            import anthropic
        except ImportError as err:
            raise ModelError("Claude needs one extra package: .venv/bin/pip install -e '.[claude]'") from err
        return anthropic

    def _connect(self):
        anthropic = self._package()
        if self._client is None:
            try:
                key = self._key or get_claude_api_key()
            except ConfigError as err:
                raise ModelError(str(err)) from err
            self._client = anthropic.Anthropic(api_key=key, base_url=CLAUDE_URL, timeout=self.timeout)
        return anthropic, self._client

    def reply(self, system: str, question: str, schema: dict | None = None) -> Reply:
        anthropic, client = self._connect()
        output, extra = {"effort": self.effort}, {}
        if schema:
            output["format"] = {"type": "json_schema", "schema": {**schema, "additionalProperties": False}}
        else:
            extra["stop_sequences"] = [STOP_AFTER_SQL]
        start = time.monotonic()
        try:
            r = client.messages.create(model=self.model, max_tokens=self.max_tokens,
                                       # The instructions are the same for every question: Claude keeps them
                                       # for 5 minutes, and reading them again costs a tenth or less.
                                       system=[{"type": "text", "text": system,
                                                "cache_control": {"type": "ephemeral"}}],
                                       messages=[{"role": "user", "content": question}],
                                       output_config=output, **extra)
        except anthropic.AuthenticationError as err:
            raise ModelError("Claude: the key was refused. Create a new one at "
                             "https://platform.claude.com/keys/api-keys and save it again") from err
        except anthropic.APIStatusError as err:
            raise ModelError(self._status_problem(err.status_code, str(err.message))) from err
        except anthropic.APIConnectionError as err:
            raise ModelError("Claude: could not connect. Check the internet connection") from err
        if r.stop_reason == "refusal":
            raise ModelError("Claude declined to answer this question")
        if r.stop_reason == "max_tokens":
            raise ModelError("Claude: the reply was cut off; raise max_tokens")
        if r.stop_reason == "schema_enforcement_failed":  # Sonnet 5.6: the reply is not usable
            raise ModelError("Claude: the reply did not follow the form; ask again")
        text = "".join(b.text for b in r.content if b.type == "text")  # skips the thinking blocks
        used = (r.usage.input_tokens, getattr(r.usage, "cache_creation_input_tokens", 0) or 0,
                getattr(r.usage, "cache_read_input_tokens", 0) or 0, r.usage.output_tokens)
        prices = CLAUDE_PRICES.get(self.model)
        cost = sum(n * p for n, p in zip(used, prices)) / 1e6 if prices else None
        return Reply(text, self.name, time.monotonic() - start, sum(used[:3]), used[3], cost)

    def _status_problem(self, status: int, message: str) -> str:
        if status == 402 or "credit balance" in message:
            return ("Claude: no credit left. Add credit under Billing at https://platform.claude.com "
                    "(the same key keeps working), or pick another model")
        if "usage limits" in message:
            return "Claude: your spending limit is reached. Raise it at https://platform.claude.com, or pick another model"
        if status == 429:
            return "Claude: too many questions at once; wait a minute and try again"
        if status == 404:
            return f"Claude: the model {self.model} was not found; it may have been retired"
        if status >= 500:
            return f"Claude is busy or down ({status}); try again in a minute"
        return f"Claude: HTTP {status} {message[:200]}"

    def check(self) -> str | None:
        try:
            self._connect()
        except ModelError as err:
            return str(err)
        return None


def writes_sql(model) -> bool:
    """Should this model write the SQL itself, instead of filling in the form (D045)?"""
    return model.name.partition(":")[2] in SQL_WRITERS


def question_key(question: str) -> str:
    """Questions match in replay when they differ only in case, spaces or the final '?'."""
    return re.sub(r"\s+", " ", question.strip().lower()).rstrip(" ?.")


class NotSaved(ModelError):
    """Demo mode has no saved reply for this question."""


class SavedTurn:
    """The replies saved for one chat turn, handed out in the order they were given."""

    def __init__(self, turn: dict):
        self.name, self.left = turn["model"], list(turn["replies"])

    def reply(self, system: str, question: str, schema: dict | None = None) -> Reply:
        if not self.left:
            raise ModelError("the saved answers have nothing more for this question")
        return Reply(self.left.pop(0), f"replay of {self.name}", 0.0)

    def check(self) -> str | None:
        return None


class ReplayModel:
    """The AI's replies from earlier real runs: a demo with no AI at all (D051).

    They are saved under what the user typed ("chat": the questions up to this
    one), not under the prompt, which changes with the data. The database is
    still asked live, and a saved short answer is checked against today's figures.
    """

    name = "replay"

    def __init__(self, path: Path = REPLAY_FILE):
        turns = json.loads(path.read_text())["turns"] if path.is_file() else []
        self.turns = {_chat_key(t["chat"]): t for t in turns}

    def for_turn(self, chat: list[str]) -> SavedTurn:
        """The saved replies for the last question of `chat` (what the user typed,
        oldest first). A first question may come at any point; a follow-up only
        after the questions it follows."""
        key = _chat_key(chat)
        for start in range(len(key)):
            if key[start:] in self.turns:
                return SavedTurn(self.turns[key[start:]])
        raise NotSaved("Only the saved questions work without an AI. Pick one of them, or choose another AI model.")

    def next_questions(self, chat: list[str]) -> list[str]:
        """Saved questions to offer: follow-ups to this chat, else first questions not asked yet."""
        key = _chat_key(chat)
        follow_ups = [t["chat"][-1] for k, t in self.turns.items() if len(k) > 1 and key[-len(k) + 1:] == k[:-1]]
        return follow_ups or [t["chat"][0] for k, t in self.turns.items() if len(k) == 1 and k[0] not in key]

    def reply(self, system: str, question: str, schema: dict | None = None) -> Reply:
        return self.for_turn([question]).reply(system, question, schema)

    def check(self) -> str | None:
        return None if self.turns else "No answers are saved yet. Save some with `scripts/record_demo.py`"


def _chat_key(chat: list[str]) -> tuple[str, ...]:
    return tuple(question_key(q) for q in chat)


class Recorder:
    """Wraps a real model and keeps its replies, so that `save_turn` can save them."""

    def __init__(self, model: Model):
        self.model, self.name, self.replies = model, model.name, []

    def reply(self, system: str, question: str, schema: dict | None = None) -> Reply:
        reply = self.model.reply(system, question, schema=schema) if schema else self.model.reply(system, question)
        self.replies.append(reply.text)
        return reply

    def check(self) -> str | None:
        return self.model.check()


def save_turn(path: Path, chat: list[str], model: str, replies: list[str]) -> None:
    """Save one turn for demo mode, in place of an earlier one with the same questions."""
    turns = json.loads(path.read_text())["turns"] if path.is_file() else []
    turn = {"chat": [q.strip() for q in chat], "model": model, "recorded": date.today().isoformat(), "replies": replies}
    at = next((i for i, t in enumerate(turns) if _chat_key(t["chat"]) == _chat_key(chat)), None)
    if at is None:
        turns.append(turn)
    else:
        turns[at] = turn
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"turns": turns}, indent=2, ensure_ascii=False) + "\n")


CHOICES = {  # the one-word names; label = what the page shows
    "laptop": (LAPTOP_MODEL, "Laptop AI (free, 10-40 s)"),
    "claude": (f"claude:{CLAUDE_DEFAULT}", "Claude Haiku (paid per question)"),
    "sonnet": (f"claude:{CLAUDE_SMARTER}", "Claude Sonnet (smarter, about 1 cent a question)"),
    "gemini": (f"gemini:{GEMINI_DEFAULT}", "Gemini (free, a few questions a day)"),
    "replay": ("replay", "Saved answers (no AI)"),
}


def get_model(spec: str | None = None) -> Model:
    """The model named by `spec`, else FINSIGHT_MODEL, else DEFAULT_CHOICE."""
    spec = spec or os.environ.get("FINSIGHT_MODEL") or DEFAULT_CHOICE
    spec = CHOICES[spec][0] if spec in CHOICES else spec
    kind, _, name = spec.partition(":")
    if kind == "ollama":
        return OllamaModel(name or "arctic-text2sql")
    if kind == "gemini":
        return GeminiModel(name or GEMINI_DEFAULT)
    if kind == "replay":
        return ReplayModel()
    if kind == "claude":
        return ClaudeModel(name or CLAUDE_DEFAULT)
    raise ModelError(f"unknown model {spec!r}: use {', '.join(CHOICES)}")
