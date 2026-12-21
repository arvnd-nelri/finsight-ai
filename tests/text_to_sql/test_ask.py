"""Tests for the prompt, the model layer and the question-to-rows path (task 3.5).

No real model is called: a fake model returns fixed replies. Reading replies,
replay and the prompt need nothing; `ask()` needs the local database and the
read-only user (skipped without them).
"""

import psycopg
import pytest

from finsight.config import ConfigError
from finsight.text_to_sql.ask import ask, build_system
from finsight.text_to_sql.guide import load_examples
from finsight.text_to_sql.models import (ModelError, OllamaModel, Recorder, Reply, ReplayModel,
                                         get_model, question_key)
from finsight.text_to_sql.prompt import NO_QUERY, read_reply, system_prompt
from finsight.text_to_sql.runner import reader_conninfo


class FakeModel:
    name = "fake"

    def __init__(self, text: str):
        self.text, self.calls = text, []

    def reply(self, system: str, question: str) -> Reply:
        self.calls.append((system, question))
        return Reply(self.text, self.name, 0.01)


@pytest.mark.parametrize("text, sql", [
    ("```sql\nSELECT 1\n```", "SELECT 1"),
    ("Here it is:\n```sql\nSELECT 1\n", "SELECT 1"),  # closing fence cut by the stop sequence
    ("```SQL\nSELECT 2\n```\n\n### Explanation\nblah", "SELECT 2"),
    ("<think>maybe ```sql\nSELECT 9\n```</think><answer>```sql\nSELECT 3\n```</answer>", "SELECT 3"),
    ("```sql\nSELECT 1\n```\nBetter:\n```sql\nSELECT 4\n```", "SELECT 4"),
    ("WITH t AS (SELECT 1) SELECT * FROM t", "WITH t AS (SELECT 1) SELECT * FROM t"),
])
def test_the_sql_is_read_from_the_reply(text, sql):
    assert read_reply(text).sql == sql


def test_a_no_query_reply_gives_the_reason():
    d = read_reply(f"{NO_QUERY} Stock prices are not stored.")
    assert d.sql is None and d.no_query_reason == "Stock prices are not stored."


def test_a_reply_with_neither_is_neither():
    d = read_reply("I think the answer is 42.")
    assert d.sql is None and d.no_query_reason is None


def test_the_prompt_has_the_guide_every_example_and_the_rules():
    examples = load_examples()
    text = system_prompt("THE GUIDE", examples)
    assert text.startswith("THE GUIDE")
    for e in examples:
        assert e.question in text
    assert NO_QUERY in text and text.rstrip().endswith("<the reason, in one sentence>")


def test_questions_match_in_replay_despite_case_spaces_and_question_mark():
    assert question_key("  What was  Apple's revenue? ") == question_key("what was apple's revenue")


def test_recorded_replies_are_replayed(tmp_path):
    path = tmp_path / "replay.json"
    recorder = Recorder(FakeModel("```sql\nSELECT 1\n```"), path)
    recorder.reply("system", "What was X?")
    replayed = ReplayModel(path).reply("other system", "what was x")
    assert replayed.text == "```sql\nSELECT 1\n```" and replayed.model == "replay of fake"
    with pytest.raises(ModelError, match="not recorded"):
        ReplayModel(path).reply("system", "Something new?")


def test_the_model_is_one_setting(monkeypatch):
    monkeypatch.delenv("FINSIGHT_MODEL", raising=False)
    assert get_model().name == "ollama:arctic-text2sql"
    monkeypatch.setenv("FINSIGHT_MODEL", "replay")
    assert get_model().name == "replay"
    assert get_model("ollama:other").name == "ollama:other"
    with pytest.raises(ModelError, match="unknown"):
        get_model("gpt:4")


def test_an_unreachable_local_model_is_a_clear_error():
    with pytest.raises(ModelError, match="ollama serve"):
        OllamaModel(url="http://127.0.0.1:9", timeout_seconds=1).reply("s", "q")


@pytest.fixture(scope="module")
def reader():
    try:
        conn = psycopg.connect(reader_conninfo(), connect_timeout=3, autocommit=True)
    except (ConfigError, psycopg.OperationalError) as err:
        pytest.skip(f"no database or no read-only user: {err}")
    with conn:
        yield conn


def test_a_question_becomes_rows(reader):
    model = FakeModel("```sql\nSELECT value FROM annual_values WHERE ticker = 'ORCL' "
                      "AND metric = 'total_assets' AND fiscal_year = 2021\n```")
    a = ask("Oracle's total assets, fiscal 2021?", model, reader)
    assert a.outcome == "rows" and str(a.result.rows[0][0]) == "131107000000"
    system, question = model.calls[0]
    assert "# Solved examples" in system and question == "Oracle's total assets, fiscal 2021?"


def test_a_failed_query_is_reported_not_raised(reader):
    a = ask("q", FakeModel("```sql\nSELECT nope FROM annual_values\n```"), reader, system="s")
    assert a.outcome == "error" and "QueryFailed" in a.error and "nope" in a.error


def test_a_write_is_rejected_before_the_database(reader):
    a = ask("q", FakeModel("```sql\nDELETE FROM companies\n```"), reader, system="s")
    assert a.outcome == "error" and "QueryRejected" in a.error


def test_no_query_is_its_own_outcome(reader):
    a = ask("q", FakeModel(f"{NO_QUERY} Product revenue is not stored."), reader, system="s")
    assert a.outcome == "no query" and a.error is None


def test_the_system_prompt_is_built_from_todays_data(reader):
    text = build_system(reader)
    assert "| ORCL | Oracle |" in text and "# Solved examples" in text and "# How to reply" in text


# Gemini mode, with a fake HTTP transport: no real call, no key needed.

import httpx  # noqa: E402

from finsight.text_to_sql.models import GeminiModel  # noqa: E402


def gemini_with(status: int, payload: dict, seen: list | None = None) -> GeminiModel:
    def handler(request: httpx.Request) -> httpx.Response:
        if seen is not None:
            seen.append(request)
        return httpx.Response(status, json=payload)
    return GeminiModel("gemini-test", api_key="test-key", transport=httpx.MockTransport(handler), retry_waits=(),
                       limit_retries=0)


def test_gemini_sends_the_prompt_and_reads_the_sql():
    seen = []
    payload = {"candidates": [{"content": {"parts": [{"text": "planning", "thought": True},
                                                     {"text": "```sql\nSELECT 1\n"}]}, "finishReason": "STOP"}],
               "usageMetadata": {"promptTokenCount": 6500, "candidatesTokenCount": 20, "thoughtsTokenCount": 80}}
    reply = gemini_with(200, payload, seen).reply("THE SYSTEM", "the question")
    assert read_reply(reply.text).sql == "SELECT 1" and "planning" not in reply.text
    assert reply.model == "gemini:gemini-test" and (reply.input_tokens, reply.output_tokens) == (6500, 100)
    request = seen[0]
    assert request.url.path.endswith("/models/gemini-test:generateContent")
    assert request.headers["x-goog-api-key"] == "test-key"
    body = request.read().decode()
    assert "THE SYSTEM" in body and "the question" in body and "stopSequences" in body


@pytest.mark.parametrize("status, message", [(429, "limit"), (401, "key refused"), (500, "HTTP 500")])
def test_gemini_errors_are_clear(status, message):
    with pytest.raises(ModelError, match=message):
        gemini_with(status, {"error": {"message": "boom"}}).reply("s", "q")


def test_gemini_without_a_key_says_where_to_put_it(monkeypatch, tmp_path):
    from finsight.config import get_gemini_api_key
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setattr("finsight.text_to_sql.models.get_gemini_api_key",
                        lambda: get_gemini_api_key(tmp_path / "none.env"))
    with pytest.raises(ModelError, match="aistudio.google.com"):
        GeminiModel("gemini-test", transport=httpx.MockTransport(lambda r: httpx.Response(200))).reply("s", "q")


def test_gemini_is_one_setting_too():
    assert get_model("gemini").name == "gemini:gemini-3.8-flash"
    assert get_model("gemini:gemini-3.6-flash").name == "gemini:gemini-3.6-flash"


def test_a_busy_gemini_server_is_tried_again():
    answers = iter([httpx.Response(503, json={"error": {"message": "busy"}}),
                    httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": "```sql\nSELECT 1\n```"}]}}]})])
    model = GeminiModel("gemini-test", api_key="k", transport=httpx.MockTransport(lambda r: next(answers)),
                        retry_waits=(0,))
    assert read_reply(model.reply("s", "q").text).sql == "SELECT 1"


def _limit_reply(quota: str, delay: str = "7s") -> httpx.Response:
    return httpx.Response(429, json={"error": {"code": 429, "details": [
        {"@type": "type.googleapis.com/google.rpc.QuotaFailure", "violations": [{"quotaId": quota}]},
        {"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": delay}]}})


def test_gemini_waits_out_a_per_minute_limit():
    calls, slept = [], []

    def handler(request):
        calls.append(1)
        if len(calls) == 1:
            return _limit_reply("GenerateRequestsPerMinutePerProjectPerModel-FreeTier")
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": "```sql\nSELECT 1\n```"}]}}]})

    model = GeminiModel("gemini-test", api_key="test-key", transport=httpx.MockTransport(handler),
                        retry_waits=(), sleep=slept.append)
    assert model.reply("system", "q").text.startswith("```sql")
    assert len(calls) == 2 and slept == [8.0]  # Google's 7 s plus 1


def test_gemini_stops_at_the_daily_limit():
    calls, slept = [], []

    def handler(request):
        calls.append(1)
        return _limit_reply("GenerateRequestsPerDayPerProjectPerModel-FreeTier")

    model = GeminiModel("gemini-test", api_key="test-key", transport=httpx.MockTransport(handler),
                        retry_waits=(), sleep=slept.append)
    with pytest.raises(ModelError, match="daily limit"):
        model.reply("system", "q")
    assert len(calls) == 1 and slept == []
