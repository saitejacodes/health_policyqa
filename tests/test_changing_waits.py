"""A sentence that shortens or removes a wait must reach the customer. Leaving it out turns "it depends" into a wrong "no"."""
import pytest

from policyqa.backends import render_evidence
from policyqa.exceptions import policy_exceptions, wait_changes
from policyqa.graph import build_graph, run
from policyqa.index import PolicyIndex
from policyqa.schemas import Claim, Draft, Judgement, PolicyDraft
from policyqa.verify import holder_of
from tests.test_agent import Script, item
from tests.test_retrieval import FILLER, chunk

HEARING = chunk("hearing", "7. Hearing aids. We will pay for hearing aids up to the limit shown.", "7", "Hearing aids", "h")
SHORTER = chunk("shorter", "c. The wait applies from the first policy.\nd. Hearing aid Waiting Period will decrease by 1 year if a long term policy is\n"
                "chosen. e. This cover ends at 70 years of age.", "7", "Hearing aids", "h")
WAITS = chunk("waits", "Hearing aids | Plan 1: 24 months", "Table of Benefits", "Waiting periods")
OWN = chunk("own", "9. Repairs are excluded for 12 months. This waiting period stands deleted if the repair cover is bought.", "9", "Repairs")
INDEX = PolicyIndex([HEARING, SHORTER, WAITS, OWN, *FILLER])
CHANGE = "Hearing aid Waiting Period will decrease by 1 year if a long term policy is chosen."
CITED = Claim(kind="waiting period", chunk_id="waits", quote="Hearing aids | Plan 1: 24 months", statement="The wait is 24 months.")


def answer(claims, verdict="not covered", chosen=("hearing", "waits")):
    def judge(kinds, targets, evidence):
        return Judgement(reasoning="", items=[item("Demo", k, "found", chosen) for k in kinds])
    script = Script([Draft(policies=[PolicyDraft(policy="Demo", verdict=verdict, summary="No, not yet.", claims=claims)])],
                    judgements=[judge], policies=[], query="hearing aids")
    return run(build_graph(INDEX, script), "I bought it a year ago. Will they pay for hearing aids?")["final"], script


@pytest.mark.parametrize("text, found", [
    ("The waiting period shall be reduced to the extent of prior coverage.", True), ("Waiting periods are waived for newborns.", True),
    ("The waiting period of 24 months applies.", False), ("The premium will be reduced by 5%.", False)])
def test_only_sentences_that_change_a_wait_are_found(text, found):
    assert bool(wait_changes(text)) == found


def test_the_writer_is_pointed_to_the_sentence_that_changes_the_wait():
    _, script = answer([CITED])
    notes = {e["id"]: "changes a waiting period" in render_evidence([e]) for e in script.shown[0]}
    assert notes["shorter"] and not notes["hearing"] and not notes["waits"]


def test_a_forgotten_change_is_shown_beside_the_no():
    final, _ = answer([CITED])
    lines = final["text"].splitlines()
    assert lines[0].startswith("Not covered") and "Exception" in lines[1] and CHANGE in lines[1]


def test_a_change_the_writer_already_cited_is_not_repeated():
    given = Claim(kind="exception", chunk_id="shorter", quote="Hearing aid Waiting Period will decrease by 1 year", statement="It is a year shorter on a long policy.")
    final, _ = answer([CITED, given])
    assert final["text"].split("Sources:")[0].count("Exception") == 1


def test_a_clause_nobody_used_is_not_borrowed():
    assert not any("Repairs" in c["clause"] or "deleted" in c["quote"] for c in answer([CITED])[0]["citations"])


def test_this_waiting_period_only_speaks_for_its_own_clause():
    own = {"kind": "waiting period", "chunk_id": "own", "quote": "Repairs are excluded for 12 months", "statement": ""}
    assert [c["chunk_id"] for c in policy_exceptions(INDEX, [own])] == ["own"]
    assert not any(c["chunk_id"] == "own" for c in policy_exceptions(INDEX, [CITED.model_dump()], related=["own", "hearing"]))


# ---------------------------------------------------------------- the right words with the wrong id
def test_words_copied_right_with_the_wrong_id_are_moved_to_their_own_clause():
    final, script = answer([CITED.model_copy(update={"chunk_id": "hearing"})])
    assert "waits" in [c["chunk_id"] for c in final["citations"]] and len(script.feedback) == 1


@pytest.mark.parametrize("quote, policy, holder", [
    ("Hearing aids | Plan 1: 24 months", "Demo", "waits"),
    ("Hearing aids | Plan 1: 36 months", "Demo", "hearing"),  # on no page, so nothing moves and the check refuses it
    ("Hearing aids | Plan 1: 24 months", "Other", "hearing")])  # another policy's words are never borrowed
def test_a_quote_only_moves_to_a_clause_that_holds_it_word_for_word(quote, policy, holder):
    assert holder_of(quote, "hearing", policy, INDEX.by_id) == holder


def test_a_quote_found_in_two_clauses_is_not_moved():
    twice = {**INDEX.by_id, "copy": {**WAITS, "id": "copy"}}
    assert holder_of("Hearing aids | Plan 1: 24 months", "hearing", "Demo", twice) == "hearing"
