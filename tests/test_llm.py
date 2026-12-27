"""The model connection, tested through the real Groq package against a stand-in server on this machine."""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

from policyqa import cli
from policyqa.index import CHECKLIST, PolicyIndex
from policyqa.ingest import ingest_dir
from policyqa.llm import LLM, LLMError
from policyqa.schemas import Draft, Judgement

MODEL = "groq:openai/gpt-oss-120b"
GOOD = {"reasoning": "no limit found", "items": [
    {"policy": "Alpha", "kind": "limit", "status": "unclear", "chunk_ids": [], "missing": "limit", "query": "cataract limit"}]}


class StandIn:
    """Replies in order from a list of (status, headers, body). The last reply repeats."""

    def __init__(self):
        self.replies, self.requests = [], []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                outer.requests.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
                status, headers, body = outer.replies.pop(0) if len(outer.replies) > 1 else outer.replies[0]
                data = json.dumps(body).encode()
                self.send_response(status)
                for name, value in {"Content-Type": "application/json", "Content-Length": str(len(data)), **headers}.items():
                    self.send_header(name, value)
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *args):
                pass

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, args=(0.01,), daemon=True).start()

    def answers(self, content, tokens=(900, 40)):
        text = content if isinstance(content, str) else json.dumps(content)
        return (200, {}, {"id": "x", "object": "chat.completion", "created": 1, "model": "m",
                          "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": text}}],
                          "usage": {"prompt_tokens": tokens[0], "completion_tokens": tokens[1], "total_tokens": sum(tokens)}})

    @staticmethod
    def refuses(status, message="no", **headers):
        return (status, {k.replace("_", "-"): v for k, v in headers.items()}, {"error": {"message": message, "type": "t"}})


@pytest.fixture
def groq(monkeypatch):
    stand_in = StandIn()
    monkeypatch.setenv("GROQ_API_KEY", "test-key-not-real")
    monkeypatch.setenv("GROQ_API_BASE", f"http://127.0.0.1:{stand_in.server.server_port}")
    yield stand_in
    stand_in.server.shutdown()
    stand_in.server.server_close()


@pytest.fixture
def waits():
    return []


@pytest.fixture
def llm(tmp_path, waits):
    return LLM(MODEL, cache_dir=tmp_path, sleep=waits.append)


def test_reply_becomes_a_typed_object(groq, llm):
    groq.replies = [groq.answers(GOOD)]
    grade = llm.ask(Judgement, "system", "user")
    assert isinstance(grade, Judgement) and grade.items[0].query == "cataract limit"


def test_groq_is_asked_for_strict_json_with_every_field_required(groq, llm):
    groq.replies = [groq.answers(GOOD)]
    llm.ask(Judgement, "system", "user")
    sent = groq.requests[0]["response_format"]["json_schema"]
    item = sent["schema"]["$defs"]["ChecklistItem"] if "$defs" in sent["schema"] else sent["schema"]["properties"]["items"]["items"]
    assert sent["strict"] is True
    for part in (sent["schema"], item):
        assert part["additionalProperties"] is False and set(part["required"]) == set(part["properties"])


def test_the_same_question_is_not_paid_for_twice(groq, llm, tmp_path):
    groq.replies = [groq.answers(GOOD)]
    first = llm.ask(Judgement, "system", "user")
    again = LLM(MODEL, cache_dir=tmp_path).ask(Judgement, "system", "user")
    assert again == first and len(groq.requests) == 1


def test_a_changed_prompt_or_model_is_asked_again(groq, llm, tmp_path):
    groq.replies = [groq.answers(GOOD)]
    llm.ask(Judgement, "system", "user")
    llm.ask(Judgement, "system", "another question")
    LLM("groq:openai/gpt-oss-20b", cache_dir=tmp_path).ask(Judgement, "system", "user")
    assert len(groq.requests) == 3


def test_the_cache_can_be_turned_off(groq):
    groq.replies = [groq.answers(GOOD)]
    llm = LLM(MODEL, cache_dir=None)
    llm.ask(Judgement, "system", "user")
    llm.ask(Judgement, "system", "user")
    assert len(groq.requests) == 2


def test_rate_limit_waits_the_time_groq_gives_then_retries(groq, llm, waits):
    groq.replies = [groq.refuses(429, retry_after="7"), groq.answers(GOOD)]
    assert llm.ask(Judgement, "system", "user").reasoning == "no limit found"
    assert waits == [7.0] and len(groq.requests) == 2


def test_rate_limit_gives_up_after_a_few_tries_with_a_clear_message(groq, llm, waits):
    groq.replies = [groq.refuses(429, retry_after="7")]
    with pytest.raises(LLMError, match="rate limit"):
        llm.ask(Judgement, "system", "user")
    assert len(groq.requests) == 5 and len(waits) == 4


def test_a_used_up_daily_limit_stops_at_once_and_says_when_to_return(groq, llm, waits):
    groq.replies = [groq.refuses(429, retry_after="3600")]
    with pytest.raises(LLMError, match="60 minutes"):
        llm.ask(Judgement, "system", "user")
    assert waits == []


def test_rejected_key_says_what_to_fix_and_never_shows_the_key(groq, llm):
    groq.replies = [groq.refuses(401, "Invalid API Key")]
    with pytest.raises(LLMError) as error:
        llm.ask(Judgement, "system", "user")
    assert "GROQ_API_KEY" in str(error.value) and "test-key" not in str(error.value)


def test_missing_key_is_reported_before_any_request(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    with pytest.raises(LLMError, match="GROQ_API_KEY.*[.]env"):
        LLM(MODEL)


def test_oversized_request_is_explained(groq, llm):
    groq.replies = [groq.refuses(413, "Request too large")]
    with pytest.raises(LLMError, match="too large"):
        llm.ask(Judgement, "system", "user")


def test_no_connection_is_explained(monkeypatch, tmp_path):
    monkeypatch.setenv("GROQ_API_KEY", "test-key-not-real")
    monkeypatch.setenv("GROQ_API_BASE", "http://127.0.0.1:9")
    with pytest.raises(LLMError, match="internet connection"):
        LLM(MODEL, cache_dir=tmp_path, sleep=lambda s: None).ask(Judgement, "system", "user")


def test_an_unreadable_reply_is_asked_once_more_and_never_cached(groq, llm, tmp_path):
    groq.replies = [groq.answers("not json"), groq.answers({"policies": []})]
    assert llm.ask(Draft, "system", "user").policies == []
    groq.replies = [groq.answers("not json")]
    with pytest.raises(LLMError, match="Draft"):
        llm.ask(Draft, "system", "something else")
    assert len(list(tmp_path.glob("*.json"))) == 1


def test_tokens_and_waits_are_recorded_per_call(groq, llm):
    groq.replies = [groq.refuses(429, retry_after="7"), groq.answers(GOOD, tokens=(900, 40))]
    llm.ask(Judgement, "system", "user")
    llm.ask(Judgement, "system", "user")
    paid, cached = llm.take_calls()
    assert (paid.step, paid.tokens_in, paid.tokens_out, paid.waited, paid.cached) == ("Judgement", 900, 40, 7.0, False)
    assert cached.cached and cached.tokens_in == 0
    assert llm.take_calls() == []


# ---------------------------------------------------------------- the command line, end to end
@pytest.fixture
def project(tmp_path, monkeypatch, groq):
    """A folder with the demo policies read and the key in .env, as a user would have it."""
    fixtures = Path("tests/fixtures").resolve()
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(cli, "DATA", tmp_path / "data")
    for name in ("GROQ_API_KEY", "POLICYQA_MODEL"):
        monkeypatch.setenv(name, "")  # so monkeypatch restores whatever .env sets
        monkeypatch.delenv(name)
    (tmp_path / ".env").write_text(f"GROQ_API_KEY=test-key-not-real\nPOLICYQA_MODEL={MODEL}\n")
    ingest_dir(fixtures, tmp_path / "data")
    chunk = next(c for c in PolicyIndex.load(tmp_path / "data").chunks if c["label"] == "Excl02" and c["policy"].startswith("Alpha"))
    groq.replies = [groq.answers(a) for a in (
        {"kind": "coverage", "policies_named": [chunk["policy"]], "sub_queries": [{"facet": "waiting period", "query": "cataract waiting period"}]},
        {"reasoning": "found", "items": [{"policy": chunk["policy"], "kind": k, "status": "found", "chunk_ids": [chunk["id"]], "missing": "", "query": ""}
                                         for k in CHECKLIST]},
        {"policies": [{"policy": chunk["policy"], "verdict": "not covered", "summary": "No, not in the first year.", "claims": [
            {"kind": "waiting period", "chunk_id": chunk["id"], "quote": "expiry of 24 months", "statement": "There is a 24 month wait."}]}]},
        {"supported": [True], "summaries_ok": [True], "reasons": []})]
    return tmp_path


def command(monkeypatch, *args):
    monkeypatch.setattr("sys.argv", ["policyqa", *args])
    cli.main()


def test_ask_reads_the_key_from_dotenv_answers_and_shows_what_it_cost(project, monkeypatch, capsys):
    command(monkeypatch, "ask", "Is cataract covered in the first year?")
    out = capsys.readouterr().out
    assert "There is a 24 month wait." in out and "Excl02" in out
    assert "4 model calls, 3,760 tokens" in out


def test_asking_again_costs_nothing(project, monkeypatch, capsys, groq):
    for _ in range(2):
        command(monkeypatch, "ask", "Is cataract covered in the first year?")
    assert "0 model calls, 0 tokens, 4 answers reused" in capsys.readouterr().out
    assert len(groq.requests) == 4


def test_no_cache_asks_the_model_again(project, monkeypatch, groq):
    replies = list(groq.replies)
    for _ in range(2):
        groq.replies = list(replies)
        command(monkeypatch, "ask", "Is cataract covered in the first year?", "--no-cache")
    assert len(groq.requests) == 8


def test_chat_survives_a_failed_question(project, monkeypatch, capsys, groq):
    groq.replies = [groq.refuses(429, retry_after="3600")]
    typed = iter(["Is cataract covered?", "quit"])
    monkeypatch.setattr("builtins.input", lambda _: next(typed))
    command(monkeypatch, "chat")
    assert "Try again in about 60 minutes" in capsys.readouterr().out


def test_eval_limit_scores_only_the_first_questions(project, monkeypatch, capsys):
    path = project / "q.json"
    path.write_text(json.dumps([{"q": "Is cataract covered in the first year?", "expect": "answer", "must_say": ["24"]}] * 3))
    with pytest.raises(SystemExit) as done:
        command(monkeypatch, "eval", str(path), "--limit", "1")
    assert done.value.code == 0 and "1/1 questions fully right" in capsys.readouterr().out
