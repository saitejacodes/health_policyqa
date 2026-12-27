"""A right claim was refused for repeating the customer's own number, such as "10 lakh cover", and the rewrite lost it (locked question N08)."""
import pytest

from policyqa.graph import build_graph, run
from policyqa.index import PolicyIndex
from policyqa.schemas import Claim, Draft, PolicyDraft
from policyqa.verify import wrong_wait
from tests.test_agent import Script
from tests.test_retrieval import FILLER, chunk

QUESTION = "I have 10 lakh cover. How much is paid for a back injection?"
LIMIT = "Back injection for disc pain is paid up to Rs 40,000 in a policy year."
RULE = chunk("limit", LIMIT, "26", "Pain treatment")


def answer(statement, summary="Up to Rs 40,000 is paid.", question=QUESTION):
    claim = Claim(kind="benefit", chunk_id="limit", quote=LIMIT, statement=statement)
    draft = Draft(policies=[PolicyDraft(policy="Demo", verdict="covered with conditions", summary=summary, claims=[claim])])
    script = Script([draft], policies=[], query="back injection")
    return run(build_graph(PolicyIndex([RULE, *FILLER]), script), question)["final"], script


def test_a_claim_with_the_customers_own_number_is_kept_in_the_policys_words():
    final, script = answer("With 10 lakh cover, up to Rs 40,000 is paid.")
    assert script.calls.count("write") == 1
    assert final["citations"][0]["statement"] == f'in the policy\'s own words, "{LIMIT}"'
    assert final["policies"][0]["summary"] == "Up to Rs 40,000 is paid."


def test_the_customers_number_in_place_of_the_policys_is_still_refused():
    final, script = answer("Up to 10 lakh is paid.")
    assert "uses 10" in script.feedback[1] and not final["citations"]


def test_a_wrong_number_beside_a_right_one_never_reaches_the_reader():
    final, _ = answer("Up to Rs 40,000 is paid, and at most 10 times a year.")
    assert "10 times" not in final["text"]


def test_a_number_nobody_gave_is_still_refused():
    final, script = answer("With 10 lakh cover, up to Rs 40,000 is paid for 3 injections.")
    assert "3, which its quote does not contain" in script.feedback[1] and "3 injections" not in final["text"]


def test_a_claim_without_a_stray_number_keeps_its_plain_words():
    final, _ = answer("Up to Rs 40,000 is paid each policy year.")
    assert final["citations"][0]["statement"] == "Up to Rs 40,000 is paid each policy year."


def test_the_second_reader_judges_the_models_sentence_and_not_the_quote_that_replaces_it():
    seen = []
    class Listening(Script):
        def second_read(self, question, answers):
            seen.extend(c["statement"] for a in answers for c in a["claims"])
            return super().second_read(question, answers)
    said = "With 10 lakh cover, up to Rs 40,000 is paid."
    claim = Claim(kind="benefit", chunk_id="limit", quote=LIMIT, statement=said)
    script = Listening([Draft(policies=[PolicyDraft(policy="Demo", verdict="covered with conditions", summary="Up to Rs 40,000 is paid.", claims=[claim])])],
                       policies=[], query="back injection")
    run(build_graph(PolicyIndex([RULE, *FILLER]), script), QUESTION)
    assert seen == [said]


@pytest.mark.parametrize("said, wrong", [
    ("The wait for heart conditions is 80 days.", ["80"]), ("The waiting period is 80 days.", ["80"]), ("The wait for heart conditions is 90 days.", []),
    ("The wait under this policy is 80 days.", ["80"]), ("The wait ended before your stay of 80 days.", []),
    ("The wait for heart conditions is still running after 80 days.", []), ("The wait is long. Your stay was 80 days after the start.", [])])
def test_the_customers_days_are_never_given_as_the_wait(said, wrong):
    assert wrong_wait(said, "Heart conditions within 90 days are excluded.") == wrong
