"""When the customer describes the exception to an exclusion, the answer is for that case. Their own words are the proof."""
import pytest

from policyqa.graph import build_graph, run
from policyqa.index import PolicyIndex
from policyqa.schemas import Claim, Draft, Judgement, PolicyDraft
from tests.test_agent import Script, agree, item
from tests.test_retrieval import FILLER, chunk

SKIN = chunk("skin", "3. Skin surgery. Expenses for skin surgery that does not fulfil the condition below are excluded: the patch is wider than 10 cm.", "3", "Skin surgery")
WAIT = chunk("wait", "Skin surgery | Plan 1: 24 months", "Table of Benefits", "Waiting periods")
INDEX = PolicyIndex([SKIN, WAIT, *FILLER])
QUESTION = "The patch on my arm is 12 cm wide. Will skin surgery be paid for?"
PAID_IF = Claim(kind="exception", chunk_id="skin", quote="the patch is wider than 10 cm", statement="It is paid for if the patch is wider than 10 cm.")
AFTER = Claim(kind="waiting period", chunk_id="wait", quote="Skin surgery | Plan 1: 24 months", statement="The wait is 24 months.")
RULE = Claim(kind="exclusion", chunk_id="skin", quote="Expenses for skin surgery that does not fulfil the condition below are excluded", statement="It is excluded otherwise.")


def written(words="", verdict="covered with conditions", claims=(PAID_IF, AFTER)):
    return Draft(policies=[PolicyDraft(policy="Demo", verdict=verdict, summary="Yes, after the wait.", claims=list(claims), exception_words=words)])


def answer(*drafts, question=QUESTION, reviews=None):
    def judge(kinds, targets, evidence):
        return Judgement(reasoning="", items=[item("Demo", k, "found", ("skin", "wait")) for k in kinds])
    script = Script(list(drafts), judgements=[judge], policies=[], query="skin surgery", reviews=reviews)
    return run(build_graph(INDEX, script), question)["final"], script


def test_forgetting_to_quote_the_customer_does_not_turn_a_right_answer_into_a_no():
    """Found in a real run (B12): the draft was right, but the check ordered "not covered" and the rewrite obeyed."""
    final, script = answer(written(), written("12 cm wide"))
    assert final["policies"][0]["verdict"] == "covered with conditions" and "24 months" in final["text"]
    assert "the verdict is \"not covered\"" not in script.feedback[1].split("Otherwise")[0]


def test_the_writer_is_asked_whether_the_customer_described_it_and_told_to_keep_the_rest():
    _, script = answer(written(), written("12 cm wide"))
    assert "exception_words" in script.feedback[1] and "Keep your other claims" in script.feedback[1]


def test_quoting_the_customer_the_first_time_needs_no_rewrite():
    final, script = answer(written("12 cm wide"))
    assert final["policies"][0]["verdict"] == "covered with conditions" and script.calls.count("write") == 1


@pytest.mark.parametrize("words", ["", "my patch is 15 cm wide", "  "])
def test_words_the_customer_never_said_do_not_count(words):
    assert answer(written(words))[0]["policies"][0]["verdict"] == "not covered"


def test_a_question_that_describes_no_exception_is_still_a_no():
    no = written(verdict="not covered", claims=(RULE, PAID_IF))
    assert answer(written(), no, question="Is skin surgery covered?")[0]["policies"][0]["verdict"] == "not covered"


def test_the_second_reader_sees_the_words_the_answer_rests_on():
    seen = []
    answer(written("12 cm wide"), reviews=[lambda a: seen.append(a[0]["exception_words"]) or agree(a)])
    assert seen == ["12 cm wide"]
