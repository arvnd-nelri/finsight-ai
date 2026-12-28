"""Switching models never breaks the project (D044): no real model, key or package is needed."""

import json
import sys
from types import SimpleNamespace as NS

import httpx
import pytest

from finsight.config import get_claude_api_key
from finsight.text_to_sql import models
from finsight.text_to_sql.models import (CHOICES, CLAUDE_URL, ClaudeModel, GeminiModel, ModelError, OllamaModel,
                                         ReplayModel, get_model, writes_sql)


class APIError(Exception):
    def __init__(self, message="", status_code=None):
        super().__init__(message)
        self.message, self.status_code = message, status_code


class APIStatusError(APIError): pass
class AuthenticationError(APIStatusError): pass
class APIConnectionError(APIError): pass


@pytest.fixture
def package(monkeypatch):
    """A stand-in for Anthropic's package that records how it is used."""
    made = []
    fake = NS(APIStatusError=APIStatusError, AuthenticationError=AuthenticationError,
              APIConnectionError=APIConnectionError, made=made,
              Anthropic=lambda **kw: made.append(kw) or NS(messages=None))
    monkeypatch.setitem(sys.modules, "anthropic", fake)
    return fake


def client(result, seen=None):
    def create(**request):
        if seen is not None:
            seen.append(request)
        if isinstance(result, Exception):
            raise result
        return result
    return NS(messages=NS(create=create))


def message(text="{}", stop="end_turn"):
    return NS(stop_reason=stop, usage=NS(input_tokens=2700, output_tokens=90),
              content=[NS(type="thinking", thinking=""), NS(type="text", text=text)])


def test_claude_sends_the_form_and_skips_the_thinking(package):
    seen = []
    shape = {"type": "object", "properties": {"n": {"type": "integer"}}, "required": ["n"]}
    reply = ClaudeModel(client=client(message('{"n": 1}'), seen)).reply("THE SYSTEM", "the question", schema=shape)
    assert json.loads(reply.text) == {"n": 1} and reply.model == "claude:claude-haiku-5-5"
    assert (reply.input_tokens, reply.output_tokens) == (2700, 90)
    sent = seen[0]
    assert reply.cost == pytest.approx((2700 * 0.10 + 90 * 0.50) / 1e6)
    assert sent["system"] == [{"type": "text", "text": "THE SYSTEM", "cache_control": {"type": "ephemeral"}}]
    assert sent["messages"] == [{"role": "user", "content": "the question"}]
    assert sent["output_config"]["format"]["schema"]["additionalProperties"] is False
    assert "additionalProperties" not in shape           # the shared shape is not changed
    assert "temperature" not in sent                     # refused by this model


@pytest.mark.parametrize("error, said", [
    (APIStatusError("Your credit balance is too low to access the Anthropic API.", 400), "no credit left"),
    (APIStatusError("billing", 402), "no credit left"),
    (APIStatusError("You have reached your API usage limits: ...", 429), "spending limit"),
    (APIStatusError("slow down", 429), "wait a minute"),
    (APIStatusError("gone", 404), "retired"),
    (APIStatusError("overloaded", 529), "busy"),
    (AuthenticationError("invalid x-api-key", 401), "key was refused"),
    (APIConnectionError("no route"), "internet"),
])
def test_claude_problems_say_what_to_do(package, error, said):
    with pytest.raises(ModelError, match=said):
        ClaudeModel(client=client(error)).reply("s", "q")


@pytest.mark.parametrize("stop, said", [("refusal", "declined"), ("max_tokens", "cut off"),
                                        ("schema_enforcement_failed", "ask again")])
def test_an_unfinished_claude_reply_is_not_used(package, stop, said):
    with pytest.raises(ModelError, match=said):
        ClaudeModel(client=client(message("half", stop))).reply("s", "q")


def test_claude_without_a_key_says_where_to_put_it(package, monkeypatch, tmp_path):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setattr(models, "get_claude_api_key", lambda: get_claude_api_key(tmp_path / "claude.env"))
    assert "claude.env" in ClaudeModel().check()
    (tmp_path / "claude.env").write_text("ANTHROPIC_API_KEY=test-key\n")
    assert ClaudeModel().check() is None                 # adding the key is all it takes


def test_the_claude_key_only_goes_to_the_official_address(package, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "https://somewhere-else.test")
    assert ClaudeModel(api_key="test-key").check() is None
    assert package.made[0]["base_url"] == CLAUDE_URL == "https://api.anthropic.com"


def test_without_the_claude_package_only_claude_stops(monkeypatch):
    monkeypatch.setitem(sys.modules, "anthropic", None)  # as if it was never installed
    assert ".[claude]" in ClaudeModel(api_key="test-key").check()
    with pytest.raises(ModelError, match="extra package"):
        ClaudeModel(api_key="test-key").reply("s", "q")
    assert GeminiModel(api_key="test-key").check() is None


def test_every_choice_is_one_word_and_can_be_made_without_a_key(monkeypatch):
    monkeypatch.setitem(sys.modules, "anthropic", None)
    for name, (spec, _) in CHOICES.items():
        assert get_model(name).name == get_model(spec).name == spec
    monkeypatch.setenv("FINSIGHT_MODEL", "claude")
    assert get_model().name == "claude:claude-haiku-5-5"


@pytest.mark.parametrize("tags, said", [
    ({"models": [{"name": "arctic-text2sql:latest"}]}, None),
    ({"models": [{"name": "arctic-text2sql-other:latest"}]}, "not loaded"),
    ({"models": []}, "start.sh laptop"),
])
def test_a_deleted_laptop_model_is_noticed(monkeypatch, tags, said):
    monkeypatch.setattr(models.httpx, "get",
                        lambda url, timeout: httpx.Response(200, json=tags, request=httpx.Request("GET", url)))
    problem = OllamaModel().check()
    assert problem is None if said is None else said in problem


def test_asking_a_deleted_laptop_model_says_how_to_load_it(monkeypatch):
    monkeypatch.setattr(models.httpx, "post", lambda url, json, timeout:
                        httpx.Response(404, json={"error": "not found"}, request=httpx.Request("POST", url)))
    with pytest.raises(ModelError, match="start.sh laptop"):
        OllamaModel().reply("s", "q")


def test_ollama_switched_off_and_nothing_saved_are_noticed(tmp_path):
    assert "not running" in OllamaModel(url="http://127.0.0.1:9").check()
    assert "No answers are saved" in ReplayModel(tmp_path / "none.json").check()


# The same checks through Anthropic's real package, with a fake connection: no
# call leaves the computer. Skipped when the optional package is not installed.

@pytest.fixture
def real():
    return pytest.importorskip("anthropic")


def real_claude(anthropic, status, payload, seen=None):
    httpx2 = pytest.importorskip("httpx2")

    def handler(request):
        if seen is not None:
            seen.append(request)
        return httpx2.Response(status, json=payload)
    http = anthropic.DefaultHttpxClient(transport=httpx2.MockTransport(handler))
    return ClaudeModel(client=anthropic.Anthropic(api_key="test-key", base_url=CLAUDE_URL, max_retries=0,
                                                  http_client=http))


def test_the_real_package_sends_and_reads_what_we_expect(real):
    seen = []
    payload = {"id": "msg_1", "type": "message", "role": "assistant", "model": "claude-haiku-5-5",
               "stop_reason": "end_turn", "stop_sequence": None,
               "content": [{"type": "thinking", "thinking": "", "signature": "x"}, {"type": "text", "text": "{}"}],
               "usage": {"input_tokens": 2700, "output_tokens": 90}}
    shape = {"type": "object", "properties": {"n": {"type": "integer"}}, "required": ["n"]}
    model = real_claude(real, 200, payload, seen)
    assert model.reply("SYSTEM", "question", schema=shape).text == "{}"
    model.reply("SYSTEM", "question")
    form, free = (json.loads(r.read()) for r in seen)
    assert str(seen[0].url) == "https://api.anthropic.com/v1/messages"
    assert "test-key" in seen[0].headers["authorization"]  # the package decides how the key is sent
    assert form["model"] == "claude-haiku-5-5" and form["output_config"]["effort"] == "medium"
    assert form["output_config"]["format"]["type"] == "json_schema" and "stop_sequences" not in form
    assert "format" not in free["output_config"] and free["stop_sequences"]


@pytest.mark.parametrize("status, kind, text, said", [
    (400, "invalid_request_error", "Your credit balance is too low to access the Anthropic API.", "no credit left"),
    (402, "billing_error", "billing", "no credit left"),
    (401, "authentication_error", "invalid x-api-key", "key was refused"),
    (404, "not_found_error", "model", "retired"),
    (429, "rate_limit_error", "slow down", "wait a minute"),
    (529, "overloaded_error", "busy", "busy or down"),
])
def test_the_real_package_errors_say_what_to_do(real, status, kind, text, said):
    model = real_claude(real, status, {"type": "error", "error": {"type": kind, "message": text}})
    with pytest.raises(ModelError, match=said):
        model.reply("s", "q")


def test_only_models_that_do_it_better_write_the_sql_themselves():
    assert writes_sql(get_model("sonnet"))
    assert not any(writes_sql(get_model(name)) for name in ("laptop", "claude", "gemini", "replay"))
