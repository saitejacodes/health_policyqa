"""Gemini reports limits and bad keys differently from Groq. Tested through the real Google package against a stand-in server."""
import json

import pytest

from policyqa.llm import LLM, LLMError
from policyqa.schemas import Judgement
from tests.test_llm import GOOD, StandIn

pytest.importorskip("langchain_google_genai")
MODEL = "google_genai:gemini-3.8-flash"


def says(content, tokens=(900, 40)):
    return (200, {}, {"candidates": [{"content": {"role": "model", "parts": [{"text": json.dumps(content)}]}, "finishReason": "STOP"}],
                      "usageMetadata": {"promptTokenCount": tokens[0], "candidatesTokenCount": tokens[1], "totalTokenCount": sum(tokens)}})


def refuses(code, status, message="no", *details):
    return (code, {}, {"error": {"code": code, "message": message, "status": status, "details": list(details)}})


def limit(per, delay="7s"):
    return refuses(429, "RESOURCE_EXHAUSTED", "quota", {"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": delay},
                   {"@type": "type.googleapis.com/google.rpc.QuotaFailure", "violations": [{"quotaId": f"GenerateRequestsPer{per}PerProjectPerModel-FreeTier"}]})


@pytest.fixture
def gemini(monkeypatch):
    server = StandIn()
    monkeypatch.setenv("GOOGLE_API_KEY", "test-key-not-real")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setenv("GOOGLE_GEMINI_BASE_URL", f"http://127.0.0.1:{server.server.server_port}")
    yield server
    server.server.shutdown()
    server.server.server_close()


def ask(tmp_path, waits):
    llm = LLM(MODEL, cache_dir=tmp_path, sleep=waits.append)
    return llm.ask(Judgement, "system", "user"), llm


def test_reply_becomes_a_typed_object_with_its_token_count(gemini, tmp_path):
    gemini.replies = [says(GOOD)]
    answer, llm = ask(tmp_path, [])
    call, = llm.take_calls()
    assert answer.reasoning == "no limit found" and (call.tokens_in, call.tokens_out) == (900, 40)


def test_a_per_minute_limit_waits_the_time_gemini_gives(gemini, tmp_path):
    waits: list[float] = []
    gemini.replies = [limit("Minute", "7.5s"), says(GOOD)]
    ask(tmp_path, waits)
    assert waits == [7.5] and len(gemini.requests) == 2


def test_a_used_up_daily_limit_stops_at_once_even_if_the_suggested_wait_is_short(gemini, tmp_path):
    waits: list[float] = []
    gemini.replies = [limit("Day", "7s")]
    with pytest.raises(LLMError, match="daily limit"):
        ask(tmp_path, waits)
    assert waits == [] and len(gemini.requests) == 1


@pytest.mark.parametrize("reply", [
    refuses(400, "INVALID_ARGUMENT", "API key not valid. Please pass a valid API key.", {"reason": "API_KEY_INVALID"}),
    refuses(403, "PERMISSION_DENIED")])
def test_rejected_key_names_the_setting_and_never_shows_the_key(gemini, tmp_path, reply):
    gemini.replies = [reply]
    with pytest.raises(LLMError) as error:
        ask(tmp_path, [])
    assert "GOOGLE_API_KEY" in str(error.value) and "Gemini" in str(error.value) and "test-key" not in str(error.value)


def test_unknown_model_and_server_trouble_are_explained(gemini, tmp_path):
    gemini.replies = [refuses(404, "NOT_FOUND")]
    with pytest.raises(LLMError, match="no model called gemini-3.8-flash"):
        ask(tmp_path, [])
    gemini.replies = [refuses(503, "UNAVAILABLE"), says(GOOD)]
    assert ask(tmp_path, [])[0].reasoning == "no limit found"


def test_no_connection_is_explained(monkeypatch, tmp_path):
    monkeypatch.setenv("GOOGLE_API_KEY", "test-key-not-real")
    monkeypatch.setenv("GOOGLE_GEMINI_BASE_URL", "http://127.0.0.1:9")
    with pytest.raises(LLMError, match="internet connection"):
        ask(tmp_path, [])


def test_missing_package_says_what_to_install(monkeypatch, tmp_path):
    monkeypatch.setenv("GOOGLE_API_KEY", "test-key-not-real")

    def not_installed(*args, **kwargs):
        raise ImportError("no module")

    monkeypatch.setattr("policyqa.llm.init_chat_model", not_installed)
    with pytest.raises(LLMError, match="pip install langchain-google-genai"):
        ask(tmp_path, [])
