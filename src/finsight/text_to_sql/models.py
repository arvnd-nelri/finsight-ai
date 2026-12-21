"""The model layer: one small interface, several ways to get SQL (task 3.5, D034).

Modes, chosen by one setting (FINSIGHT_MODEL, see `get_model`):
- "ollama:<name>"  a free local model through Ollama (D035), e.g. ollama:arctic-text2sql
- "gemini:<model>" Google's Gemini API free tier (D036), e.g. gemini:gemini-3.8-flash
- "replay"         answers saved from earlier real runs (no model, no key, no cost)
- "claude:<model>" the Claude API: on hold (D033, D036)

Every mode returns the same `Reply`, so the rest of the code never knows which
model answered.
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

from finsight.config import ConfigError, get_gemini_api_key

DEFAULT_MODEL = "ollama:arctic-text2sql"
OLLAMA_URL = "http://localhost:11434"
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta"
GEMINI_DEFAULT = "gemini-3.8-flash"  # listed "Free of charge" on Google's pricing page (Dec 20, 2026)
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


class Model(Protocol):
    name: str

    def reply(self, system: str, question: str) -> Reply: ...


class OllamaModel:
    """A model running on this laptop through Ollama's HTTP API."""

    def __init__(self, model: str = "arctic-text2sql", url: str | None = None,
                 timeout_seconds: float = 300, max_tokens: int = 800):
        self.model, self.name = model, f"ollama:{model}"
        self.url = (url or os.environ.get("OLLAMA_URL") or OLLAMA_URL).rstrip("/")
        self.timeout, self.max_tokens = timeout_seconds, max_tokens

    def reply(self, system: str, question: str) -> Reply:
        body = {"model": self.model, "stream": False,
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": question}],
                # temperature 0: the same question gives the same SQL.
                "options": {"temperature": 0, "num_predict": self.max_tokens, "stop": [STOP_AFTER_SQL]}}
        start = time.monotonic()
        try:
            r = httpx.post(f"{self.url}/api/chat", json=body, timeout=self.timeout)
            r.raise_for_status()
        except httpx.HTTPError as err:
            raise ModelError(f"Ollama at {self.url}: {err} (is `ollama serve` running?)") from err
        data = r.json()
        return Reply(data["message"]["content"], self.name, time.monotonic() - start,
                     data.get("prompt_eval_count"), data.get("eval_count"))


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

    def reply(self, system: str, question: str) -> Reply:
        body = {"systemInstruction": {"parts": [{"text": system}]},
                "contents": [{"role": "user", "parts": [{"text": question}]}],
                # maxOutputTokens includes thinking tokens, so it is kept generous.
                "generationConfig": {"temperature": 0, "maxOutputTokens": self.max_tokens,
                                     "stopSequences": [STOP_AFTER_SQL],
                                     "thinkingConfig": {"thinkingLevel": self.thinking}}}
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


def question_key(question: str) -> str:
    """Questions match in replay when they differ only in case, spaces or the final '?'."""
    return re.sub(r"\s+", " ", question.strip().lower()).rstrip(" ?.")


class ReplayModel:
    """Answers recorded from earlier real runs: for a demo with no model at all."""

    name = "replay"

    def __init__(self, path: Path = REPLAY_FILE):
        self.path = path
        self.saved = json.loads(path.read_text())["answers"] if path.is_file() else {}

    def reply(self, system: str, question: str) -> Reply:
        saved = self.saved.get(question_key(question))
        if saved is None:
            raise ModelError(f"replay: this question was not recorded ({len(self.saved)} are; "
                             "use the local model or Claude for new questions)")
        return Reply(saved["text"], f"replay of {saved['model']}", 0.0)


class Recorder:
    """Wraps a real model and saves each reply, so replay mode can show it later."""

    def __init__(self, model: Model, path: Path = REPLAY_FILE):
        self.model, self.name, self.path = model, model.name, path

    def reply(self, system: str, question: str) -> Reply:
        reply = self.model.reply(system, question)
        data = json.loads(self.path.read_text()) if self.path.is_file() else {"answers": {}}
        data["answers"][question_key(question)] = {
            "question": question.strip(), "model": reply.model, "text": reply.text,
            "recorded": date.today().isoformat()}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")
        return reply


def get_model(spec: str | None = None) -> Model:
    """The model named by `spec`, else FINSIGHT_MODEL, else the local model."""
    spec = spec or os.environ.get("FINSIGHT_MODEL") or DEFAULT_MODEL
    kind, _, name = spec.partition(":")
    if kind == "ollama":
        return OllamaModel(name or "arctic-text2sql")
    if kind == "gemini":
        return GeminiModel(name or GEMINI_DEFAULT)
    if kind == "replay":
        return ReplayModel()
    if kind == "claude":
        raise ModelError("Claude mode is on hold (D036): the free models are tried first")
    raise ModelError(f"unknown model {spec!r}: use ollama:<name>, gemini:<model> or replay")
