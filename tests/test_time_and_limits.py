"""Three real mistakes: a limit quoted but not told, a wait labelled as an exception, and an illness's age taken for the policy's."""
import pytest

from policyqa.exceptions import between_two_waits, missing_conditions, open_facts_about_the_wait, says_how_long_insured, says_the_wait_is_over
from policyqa.graph import build_graph, run
from policyqa.index import PolicyIndex
from policyqa.schemas import Claim, Draft, Judgement, PolicyDraft
from policyqa.verify import claim_problem, with_lead_in
from tests.test_agent import Script, item
from tests.test_retrieval import FILLER, chunk

PAYS = chunk("pays", "1. Hospital care. We will pay for hospital care. Room expenses as per the limit specified on the Policy Schedule.", "1", "Hospital care")
WAITS = chunk("waits", "Old illness | Plan 1: 36 months", "Table of Benefits", "Waiting periods")
PRIOR = chunk("prior", "8. Waits. If you were covered without a break before, the Waiting Period is reduced to the extent of prior coverage.", "8", "Waits")
INDEX = PolicyIndex([PAYS, WAITS, PRIOR, *FILLER])
WHOLE = "We will pay for hospital care. Room expenses as per the limit specified on the Policy Schedule."


def paid(statement):
    return dict(kind="benefit", chunk_id="pays", quote=WHOLE, statement=statement)


# ---------------------------------------------------------------- B11
def test_a_limit_that_is_quoted_but_not_told_is_still_shown():
    assert ["limit" in c["quote"] for c in missing_conditions(INDEX, [paid("Hospital care is paid for.")])] == [True]


@pytest.mark.parametrize("told", ["Hospital care is paid for, within the room limit.", "Hospital care is paid for, up to the amount in your schedule."])
def test_a_limit_the_answer_already_tells_is_not_repeated(told):
    assert missing_conditions(INDEX, [paid(told)]) == []


# ---------------------------------------------------------------- B24
def test_a_wait_sentence_labelled_as_an_exception_still_reaches_the_sum():
    claim = dict(kind="exception", chunk_id="prior", quote="the Waiting Period is reduced to the extent of prior coverage", statement="It is shorter.")
    assert list(open_facts_about_the_wait("I switched from another insurer. Must I wait?", INDEX, [claim], ["waits", "prior"]).values()) == ["prior"]


def test_an_exception_that_is_not_about_a_wait_starts_no_sum():
    claim = dict(kind="exception", chunk_id="pays", quote="We will pay for hospital care.", statement="It is paid.")
    assert open_facts_about_the_wait("I switched from another insurer. Am I covered?", INDEX, [claim], ["waits", "prior"]) == {}


# ---------------------------------------------------------------- B10
@pytest.mark.parametrize("question, given", [
    ("I have had sugar for 5 years. When will it be covered?", False), ("My knee has hurt since 2019. Is it covered?", False),
    ("I have had this policy for 4 years. Is my sugar covered?", True), ("I bought it 3 years ago. Is my sugar covered?", True),
    ("My cover started two years back. Is sugar covered?", True), ("I have been insured with you for 40 months. Is sugar covered?", True),
    ("I have had sugar for 5 years. Does this policy cover it?", False), ("I took Plan 3 a year and a half back. Is it covered?", True)])
def test_only_time_with_the_policy_counts(question, given):
    assert says_how_long_insured(question) == given


@pytest.mark.parametrize("summary, over", [
    ("Your treatment is covered now because the 36 months have already passed.", True), ("The waiting period is over.", True),
    ("You have completed the waiting period.", True), ("It is covered once you have completed 36 months.", False), ("It is covered after the 36 months wait is over.", False),
    ("It is covered after 36 months.", False)])
def test_saying_the_wait_is_over_is_told_apart_from_saying_when_it_ends(summary, over):
    assert says_the_wait_is_over(summary) == over


OVER, AFTER = "It is covered now because the 36 months wait has already passed.", "It is covered after a wait of 36 months."
LENGTH = Claim(kind="waiting period", chunk_id="waits", quote="Old illness | Plan 1: 36 months", statement="The wait is 36 months.")


def answer(*summaries, question="I have had sugar for 5 years. When will it be covered?"):
    drafts = [Draft(policies=[PolicyDraft(policy="Demo", verdict="covered with conditions", summary=s, claims=[LENGTH])]) for s in summaries]

    def judge(kinds, targets, evidence):
        return Judgement(reasoning="", items=[item("Demo", k, "found", ("waits",)) for k in kinds])
    script = Script(drafts, judgements=[judge], policies=[], query="old illness")
    return run(build_graph(INDEX, script), question)["final"], script


def test_the_age_of_an_illness_never_ends_a_wait():
    """Found in a real run (B10): 5 years of diabetes was read as 5 years with the policy."""
    final, script = answer(OVER, AFTER)
    assert "already passed" not in final["text"] and "after a wait of 36 months" in final["text"]
    assert "how long they have had this policy" in script.feedback[1]


def test_if_the_rewrite_repeats_it_the_customer_never_sees_it():
    final, _ = answer(OVER, OVER)
    assert "already passed" not in final["text"] and final["policies"][0]["verdict"] == "" and "36 months" in final["text"]


def test_a_customer_who_gave_the_time_is_told_the_wait_is_over():
    final, script = answer(OVER, question="I have had this policy for 4 years. Is my sugar covered?")
    assert "already passed" in final["text"] and script.calls.count("write") == 1


def test_a_sentence_that_shortens_a_wait_does_not_make_something_excluded_by_default():
    """Found in a real run (B10): "covered after 36 months" was turned into "not covered"."""
    shorter = Claim(kind="exception", chunk_id="prior", quote="the Waiting Period is reduced to the extent of prior coverage", statement="Earlier cover shortens the wait.")
    draft = Draft(policies=[PolicyDraft(policy="Demo", verdict="covered with conditions", summary=AFTER, claims=[LENGTH, shorter])])
    script = Script([draft], policies=[], query="old illness waiting period prior coverage")
    final = run(build_graph(INDEX, script), "I have had sugar for 5 years. When will it be covered?")["final"]
    assert final["policies"][0]["verdict"] == "covered with conditions" and script.calls.count("write") == 1


@pytest.mark.parametrize("question, given", [
    ("I am buying this policy for the first time. If I am admitted for dengue six months later, will they pay?", True),
    ("We bought it for my father. He needed an operation 2 years later", True),
    ("I got diabetes. My sugar went up 5 years later. Is it covered by the policy?", False)])
def test_a_time_counted_from_buying_the_policy_is_understood(question, given):
    assert says_how_long_insured(question) == given


@pytest.mark.parametrize("question, given", [
    ("I told them about my high blood pressure when I joined 33 months ago, with no break since. Is it covered now?", True),
    ("We enrolled two years ago. Is my sugar covered?", True), ("My blood pressure started 33 months ago. Is it covered?", False)])
def test_joining_counts_as_time_with_the_policy(question, given):
    assert says_how_long_insured(question) == given


# ---------------------------------------------------------------- one clause, two waits
TWO_WAITS = ("1. Old illness. For a 3 year term it is excluded until the expiry of 30 months of cover.\n"
             "For a 1 year term it is excluded until the expiry of 36 months of cover.")
BETWEEN = "I joined 33 months ago with no break. Is my old illness covered now?"


@pytest.mark.parametrize("question, found", [
    (BETWEEN, (33, 30, 36)), ("I joined 3 years ago. Is my old illness covered?", None), ("I bought it 20 months ago. Is it covered?", None),
    ("I bought a 1-year policy 33 months ago and renewed it. Is my old illness covered?", None),  # the question gives the term
    ("I have had this illness for 33 months. Is it covered?", None)])
def test_a_customer_between_two_waits_is_noticed(question, found):
    assert between_two_waits(question, TWO_WAITS) == found


def test_between_two_waits_a_plain_yes_is_sent_back_and_never_shown():
    index = PolicyIndex([chunk("two", TWO_WAITS, "1", "Old illness"), chunk("pays", "2. Hospital. We will pay for hospital care of an illness.", "2", "Hospital"), *FILLER])
    claims = [Claim(kind="benefit", chunk_id="pays", quote="We will pay for hospital care of an illness", statement="Hospital care is paid."),
              Claim(kind="exception", chunk_id="two", quote="excluded until the expiry of 30 months of cover", statement="The 30 months apply to a 3 year term.")]
    script = Script([Draft(policies=[PolicyDraft(policy="Demo", verdict="covered", summary="It is paid.", claims=claims)])], policies=[], query="old illness")
    final = run(build_graph(index, script), BETWEEN)["final"]
    assert "30 months" in script.feedback[1] and "36" in script.feedback[1] and final["policies"][0]["verdict"] == ""


# ---------------------------------------------------------------- numbers that are right but sit outside the quote
LEAD = "1. Old illness. For a 1 year term: An old illness is excluded until the expiry of 36 months.\nB. For a 3 year term:\nAn old illness is excluded until the expiry of 30 months."
THIRTY = "An old illness is excluded until the expiry of 30 months"


@pytest.mark.parametrize("statement, quote", [
    ("With a 3 year term the wait is 30 months.", f"For a 3 year term: {THIRTY}"),  # the words that say who it is for are shown too
    ("With a 3 year term the 30 months are over after your 33 months.", f"For a 3 year term: {THIRTY}"),
    ("The wait is 30 months.", THIRTY), ("With a 5 year term the wait is 30 months.", THIRTY), ("With a 1 year term the wait is 30 months.", THIRTY)])
def test_a_quote_is_widened_only_to_the_words_that_lead_into_it(statement, quote):
    assert with_lead_in(THIRTY, statement, LEAD) == quote


@pytest.mark.parametrize("kind, statement, fine", [
    ("if yes", "Covered. The 30 months wait is over after your 33 months.", True), ("if yes", "Covered. The wait is 33 months.", False),
    ("if yes", "Covered. The 30 months wait is over after 34 months.", False), ("waiting period", "The 30 months wait is over after your 33 months.", False)])
def test_only_an_outcome_may_set_the_customers_own_number_beside_the_policys(kind, statement, fine):
    claim = {"kind": kind, "policy": "Demo", "chunk_id": "two", "quote": THIRTY, "statement": statement}
    evidence = {"two": {"policy": "Demo", "label": "1", "clause": "1", "text": LEAD}}
    assert (claim_problem(claim, evidence, BETWEEN) is None) == fine
