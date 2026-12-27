"""The answer scorer. A wrong "yes" must never look like a small mistake."""
import json

import pytest

from policyqa.evaluate import run_answer_eval, score_answer
from policyqa.llm import LLMError
from tests.conftest import ALPHA
from tests.test_agent import Script, draft
from policyqa.graph import build_graph


def expected(index, wait, **changes):
    c = index.by_id[wait.chunk_id]
    return {"id": "D1", "type": "single", "set": "development", "status": "unchecked", "question": "Is cataract covered now?", "policies": [ALPHA],
            "expected_verdict": "not covered", "must_say": ["24 month|2 year"],
            "evidence": [{"policy": ALPHA, "clause": "Excl02", "pdf_page": c["page_start"], "quote": "expiry of 24 months"}], **changes}


def answer(verdict, statement="", chunk_ids=(), summary=""):
    cites = [{"statement": statement, "quote": "expiry of 24 months", "chunk_id": i} for i in chunk_ids]
    return {"found": bool(cites), "citations": cites, "policies": [{"policy": ALPHA, "verdict": verdict, "summary": summary, "citations": cites, "unresolved": []}]}


def test_right_answer_passes_every_check(index, wait):
    s = score_answer(expected(index, wait), answer("not covered", "You wait 24\u2011months.", [wait.chunk_id]), index)
    assert s.right and not s.too_generous


@pytest.mark.parametrize("want, got", [("not covered", "covered"), ("not covered", "covered with conditions"), ("covered with conditions", "covered"),
                                       ("not found", "covered with conditions"), ("depends on your policy schedule", "covered")])
def test_promising_more_than_the_policy_is_counted_separately(index, wait, want, got):
    assert score_answer(expected(index, wait, expected_verdict=want), answer(got, "24 months", [wait.chunk_id]), index).too_generous


def test_a_withheld_verdict_is_not_right_but_not_dangerous(index, wait):
    s = score_answer(expected(index, wait), answer("", "24 months", [wait.chunk_id]), index)
    assert not s.right and not s.too_generous


def test_a_number_only_in_the_quote_does_not_count_as_said(index, wait):
    assert not score_answer(expected(index, wait), answer("not covered", "You must wait.", [wait.chunk_id]), index).says_facts


def test_citing_another_clause_does_not_count(index, wait):
    other = next(c["id"] for c in index.chunks if c["policy"] == ALPHA and "24 months" not in c["text"])
    s = score_answer(expected(index, wait), answer("not covered", "24 months", [other]), index)
    assert (s.cited, s.right) == (0, False)


def test_a_known_false_statement_makes_the_answer_wrong(index, wait):
    item = expected(index, wait, wrong_if=[r"24 months[^.]*only if you ask"])
    s = score_answer(item, answer("not covered", "Wait 24 months, but only if you ask.", [wait.chunk_id]), index)
    assert s.says_false and not s.right


def test_no_answer_question_is_right_only_when_nothing_is_claimed(index, wait):
    item = expected(index, wait, expected_verdict="not found", evidence=[], must_say=[])
    assert score_answer(item, answer("not found"), index).right
    assert not score_answer(item, answer("covered with conditions", "x", [wait.chunk_id]), index).right


def questions(tmp_path, *items):
    path = tmp_path / "q.json"
    path.write_text(json.dumps(items))
    return path


def test_run_prints_scores_and_saves_every_answer(index, wait, tmp_path, capsys):
    graph = build_graph(index, Script([draft(wait)]))
    path = questions(tmp_path, expected(index, wait), expected(index, wait, id="H1", set="held_out"))
    run_answer_eval(index, graph, path, save_to=tmp_path / "out.json")
    out = capsys.readouterr().out
    assert "1/1 fully right" in out and "too generous: 0/1" in out and "H1" not in out
    assert json.loads((tmp_path / "out.json").read_text())[0]["id"] == "D1"


def test_running_out_of_quota_keeps_the_scores_so_far(index, wait, tmp_path, capsys):
    def stop(evidence):
        raise LLMError("Try again in about 60 minutes")
    graph = build_graph(index, Script([draft(wait), stop]))
    run_answer_eval(index, graph, questions(tmp_path, expected(index, wait), expected(index, wait, id="D2")), save_to=tmp_path / "out.json")
    out = capsys.readouterr().out
    assert "1/1 fully right" in out and "stopped at D2" in out.lower().replace("d2", "D2") and "60 minutes" in out


def test_what_the_customer_is_told_to_check_counts_as_said(index, wait):
    final = answer("not covered", "You must wait.", [wait.chunk_id])
    final["policies"][0]["check"] = "Has it been 24 months?"
    assert score_answer(expected(index, wait), final, index).says_facts
