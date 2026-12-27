"""One question from start to finish: limits, the backup when the model fails, and the record that is kept."""
import json

import pytest

from policyqa import runs
from policyqa.graph import build_graph
from policyqa.index import PolicyIndex
from policyqa.llm import LLM, Call, LLMError
from policyqa.runs import QuestionTooLong, answer_question, recent_runs
from policyqa.schemas import Claim, Draft, PolicyDraft
from policyqa.steps import steps_graph
from tests.test_agent import Script
from tests.test_llm import MODEL, groq  # noqa: F401  (a fixture)
from tests.test_retrieval import FILLER, chunk

EYES = chunk("eyes", "4. Eye tests. We will pay for one eye test a year.", "4", "Eye tests")
INDEX = PolicyIndex([EYES, *FILLER])
QUESTION = "Will you pay for the eye test of my mother Lakshmi?"


class Meter:
    """Stands in for the model connection: what it was allowed, and what it used."""
    spec = "test:model"

    def __init__(self):
        self.allowed = None

    def allow(self, calls, seconds):
        self.allowed = (calls, seconds)

    def take_calls(self):
        return [Call("Draft", False, 900, 40, 7.0, 1.5), Call("Review", True)]


def script(**changes):
    claim = Claim(kind="benefit", chunk_id="eyes", quote="We will pay for one eye test a year", statement="One eye test a year is paid.")
    s = Script([Draft(policies=[PolicyDraft(policy="Demo", verdict="covered", summary="Yes.", claims=[claim])])], policies=[], query="eye test")
    for name, fn in changes.items():
        setattr(s, name, fn)
    return s


def broken(*args):
    raise LLMError("Gemini is having problems (503), and 5 tries failed. Question was: Lakshmi")


def ask(log, question=QUESTION, meter=None, **changes):
    return answer_question(build_graph(INDEX, script(**changes)), meter or Meter(), INDEX, question, log=log)


def test_a_run_is_recorded_without_the_question_or_the_answer(tmp_path):
    log = tmp_path / "runs.jsonl"
    done = ask(log)
    kept = json.loads(log.read_text())
    assert done.final["policies"][0]["verdict"] == "covered" and kept["run"] == done.run_id
    assert kept["outcome"] == "answered" and kept["verdicts"] == ["covered"] and kept["clauses"] == ["eyes"]
    assert kept["model"] == "test:model" and len(kept["code"]) == len(kept["prompts"]) == 12
    assert (kept["model_calls"], kept["saved_replies"], kept["tokens_in"], kept["tokens_out"], kept["waited"]) == (1, 1, 900, 40, 7.0)
    assert [s["step"] for s in kept["steps"]][:3] == ["understand", "plan", "retrieve"]
    text = log.read_text()
    assert "Lakshmi" not in text and "eye test" not in text and "Demo" not in text


def test_when_the_model_fails_the_matching_clauses_are_shown_and_never_called_an_answer(tmp_path):
    log = tmp_path / "runs.jsonl"
    done = ask(log, write=broken)
    assert done.final is None and "503" in done.error
    assert done.nearest[0]["id"] == "eyes" and len(done.nearest) <= runs.BACKUP_CLAUSES
    text = done.text()
    assert text.index("not an answer") < text.index("one eye test a year") and "PDF p.1" in text
    kept = json.loads(log.read_text())
    assert kept["outcome"] == "failed: LLMError" and "Lakshmi" not in log.read_text()


def test_a_question_that_is_too_long_never_reaches_the_model(tmp_path):
    s = script()
    with pytest.raises(QuestionTooLong, match="500"):
        answer_question(build_graph(INDEX, s), Meter(), INDEX, "x" * 501, log=tmp_path / "runs.jsonl")
    assert s.calls == [] and not (tmp_path / "runs.jsonl").exists()


def test_every_question_gets_a_fresh_allowance():
    meter = Meter()
    ask(None, meter=meter)
    assert meter.allowed == (runs.MAX_CALLS, runs.MAX_SECONDS)


def test_an_answer_is_still_given_if_the_record_cannot_be_written(tmp_path):
    (tmp_path / "file").write_text("")
    with pytest.warns(UserWarning, match="could not be recorded"):
        assert ask(tmp_path / "file" / "runs.jsonl").final["found"]


def test_recent_runs_are_listed_newest_first_and_a_damaged_line_is_skipped(tmp_path):
    log = tmp_path / "runs.jsonl"
    first, second = ask(log), ask(log)
    log.write_text(log.read_text() + '{"run": "cut o')
    assert [r["run"] for r in recent_runs(log, 5)] == [second.run_id, first.run_id] and recent_runs(tmp_path / "none", 5) == []


GOOD_REVIEW = {"supported": [], "summaries_ok": [], "reasons": []}


def test_the_model_is_not_called_again_once_the_allowance_is_used_up(groq):  # noqa: F811
    from policyqa.schemas import Review
    groq.replies = [groq.answers(GOOD_REVIEW)]
    llm = LLM(MODEL, sleep=lambda s: None)
    llm.allow(calls=2, seconds=60)
    llm.ask(Review, "s", "a"), llm.ask(Review, "s", "b")
    with pytest.raises(LLMError, match="2 model calls"):
        llm.ask(Review, "s", "c")
    assert len(groq.requests) == 2
    llm.allow(calls=2, seconds=60)
    llm.ask(Review, "s", "c")


def test_a_wait_longer_than_the_time_left_ends_the_question_at_once(groq):  # noqa: F811
    from policyqa.schemas import Review
    groq.replies = [groq.refuses(429, retry_after="60")]
    slept = []
    llm = LLM(MODEL, sleep=slept.append)
    llm.allow(calls=20, seconds=30)
    with pytest.raises(LLMError, match="30 seconds"):
        llm.ask(Review, "s", "a")
    assert slept == []


EDGES = [("__start__", "write"), ("write", "verify"), ("verify", "write"), ("verify", "finalize"), ("finalize", "__end__")]


def test_the_steps_graph_marks_only_the_steps_and_arrows_that_were_used():
    dot = steps_graph(EDGES, ["write", "verify"])
    line = {name: next(l for l in dot.splitlines() if l.strip().startswith(f'"{name}" [')) for name in ("write", "verify", "finalize")}
    assert "1. Write the answer" in line["write"] and "2. Check quotes" in line["verify"] and not any(c.isdigit() for c in line["finalize"].split("label=")[1].split(",")[0])
    used = [l for l in dot.splitlines() if "->" in l and "penwidth=2.5" in l]
    assert len(used) == 1 and '"write" -> "verify"' in used[0] and "__start__" not in dot


def test_a_step_that_ran_twice_shows_both_turns():
    assert "1, 3. Write the answer" in steps_graph(EDGES, ["write", "verify", "write"])


def test_every_step_of_the_real_agent_has_a_plain_name():
    from policyqa.steps import NAMES, edges_of
    for one in (False, True):
        steps = {s for e in edges_of(build_graph(INDEX, script(), one_search=one)) for s in e} - {"__start__", "__end__"}
        assert steps <= set(NAMES)


def test_a_fault_in_our_own_code_shows_clauses_too_and_no_internal_details(tmp_path):
    def bug(*args):
        raise KeyError("internal detail")
    done = ask(tmp_path / "runs.jsonl", write=bug)
    assert done.nearest and "internal detail" not in done.text()
    assert json.loads((tmp_path / "runs.jsonl").read_text())["outcome"] == "failed: KeyError"
    assert "internal detail" not in (tmp_path / "runs.jsonl").read_text()
