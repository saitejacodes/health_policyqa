"""The customer said "my cover is 5 lakh" and the answer still asked whether it is above 10 lakh (question B15)."""
import pytest

from policyqa.graph import build_graph, run
from policyqa.index import PolicyIndex
from policyqa.schemas import Claim, Draft, OpenFact, Outcome, PolicyDraft
from policyqa.verdict import settled_by_the_amount
from tests.test_agent import Script
from tests.test_retrieval import FILLER, chunk

ASKS = "Does your schedule show a sum insured above 10 Lac?"
SUITE = "My cover is 5 lakh and I want a suite in the hospital. Will they pay the full bill?"


@pytest.mark.parametrize("question, check, settled", [
    (SUITE, ASKS, ("5 lakh", False)),
    ("I have 5 lakh cover. Is a suite paid?", ASKS, ("5 lakh", False)),
    ("My sum insured is Rs 7.5 lakhs. Is a suite paid?", "Is your sum insured up to 10 Lac?", ("7.5 lakhs", True)),
    ("I have a 1 crore policy. Is a suite paid?", ASKS, ("1 crore", True)),
    ("I have 10 lakh cover. Is a suite paid?", ASKS, ("10 lakh", False)),                                # 10 is not above 10
    ("I have 10 lakh cover. Is a suite paid?", "Is your sum insured at least 10 Lac?", ("10 lakh", True)),
    ("I have 10 lakh cover. Is a suite paid?", "Is your sum insured below 10 Lac?", ("10 lakh", False)),
    (SUITE, "Does your schedule show Plan 1?", None),                                                    # another fact, still open
    (SUITE, "Does your schedule show Plan 2 with more than 3 Lac?", None),                               # the plan is still open
    (SUITE, "Did you choose the optional cover above 3 Lac?", None),
    (SUITE, "What is your sum insured, 5 Lac or 10 Lac?", None),
    ("Is a suite paid?", ASKS, None),
    ("Six months ago I raised my cover from 5 lakh to 10 lakh. Is a suite paid?", ASKS, None),           # two amounts
    ("The bill is 5 lakh. Is a suite covered?", ASKS, None),                                             # not the cover
    ("My hospital bill is 12 lakh and my policy covers me. Is a suite paid?", ASKS, None),
    ("I have a 25 lakh loan and this policy. Is a suite paid?", ASKS, None),
    ("I don't have 25 lakh cover. Is a suite paid?", ASKS, None),
    ("Do I have 25 lakh cover?", ASKS, None),
    ("I have 5 to 20 lakh cover. Is a suite paid?", ASKS, None),
    ("My cover is 12 lakh or less. Is a suite paid?", ASKS, None),
    ("My employer gives me a policy too. I have 25 lakh cover. Is a suite paid?", ASKS, None),           # which of the two?
    ("I have 1.2.3 lakh cover. Is a suite paid?", ASKS, None),
    ("I have 25 lakh cover, but my mother has only 5. Will a suite be paid for her?", ASKS, None),
    ("I have a 1 crore policy. I also bought Star. Is a suite paid?", ASKS, None),
    ("I thought I have 25 lakh cover. Is a suite paid?", ASKS, None),
    ("My cover is 25 lakh. It was reduced after a claim. Is a suite paid?", ASKS, None),
    ("My policy is 25 lakh. It lapsed. Is a suite paid?", ASKS, None),
    ("I have a 1 crore policy, a term plan. Is a suite paid?", ASKS, None),
    ("My cover is 12 lakh short of what I need. Is a suite paid?", ASKS, None),
    ("My policy is 12 lakh premium. Is a suite paid?", ASKS, None),
    ("I have 12 lakh insurance on my car. Is a suite paid?", ASKS, None),
    ("I have a 12 lakh plan at Star and this one. Is a suite paid?", ASKS, None),
    ("My cover is 12 lakh from next month. Is a suite paid?", ASKS, None),
    ("My cover is 12 lakhs? I am not sure. Is a suite paid?", ASKS, None),
    ("If I have 12 lakh cover instead of this, is a suite paid?", ASKS, None),
    ("I have a policy of 12 lakh, is a suite paid?", ASKS, ("12 lakh", True)),
    ("I have 5 lakh cover. Is a suite paid?", "Is your sum insured not more than 10 Lac?", ("5 lakh", True)),
    ("I have 15 lakh cover. Is a suite paid?", "Is your sum insured not less than 10 Lac?", ("15 lakh", True)),
    ("I have 15 lakh cover. Is a suite paid?", "Is your sum insured above 10 Lac, and is the hospital in our network?", None),
    ("I have 15 lakh cover. Is a suite paid?", "Is your sum insured more than 10 Lac after your earlier claims?", None),
    ("I have 15 lakh cover. Is a suite paid?", "Does your Sum Insured exceed 10 Lac?", ("15 lakh", True)),
    ("I have 15 lakh cover. Is a suite paid?", "Does your schedule show a plan above 10 Lac?", ("15 lakh", True))])
def test_when_the_question_already_answers_what_to_check(question, check, settled):
    assert settled_by_the_amount(check, question) == settled


LOW, HIGH = "Up to 10 Lac: Single Pvt Room, any room except suite", "Above 10 Lac: any room at actuals"
ROW = chunk("row", f"{LOW}. {HIGH}.", "1", "Room limits")
ROOM = chunk("def", "23. Single Private room: Single Private Room means a room for one person with a washroom, and it excludes a suite.", "23", "Single Private room") | {"clause": "Section B, clause 23 (Single Private room)"}
TWIN = chunk("twin", "24. Twin Sharing room: Twin Sharing Room means a room for two people.", "24", "Twin Sharing room") | {"clause": "Section B, clause 24 (Twin Sharing room)"}

EXCLUDED = chunk("ex", "Private nursing charges are excluded.", "7", "Nursing")
WAIT = chunk("wait", "Listed treatments are excluded until the expiry of 24 months of continuous coverage.", "Excl02", "Specified disease waiting period")


def depends():
    fact = OpenFact(check=ASKS, if_yes=Outcome(verdict="covered", chunk_id="row", quote=HIGH, statement="Any room is paid."),
                    if_no=Outcome(verdict="covered with conditions", chunk_id="row", quote=LOW, statement="A suite is not allowed."))
    return PolicyDraft(policy="Demo", verdict="depends on your policy schedule", summary="It depends on your sum insured.", depends_on=[fact], claims=[])


def limited():
    claims = [Claim(kind="limit", chunk_id="row", quote=LOW, statement="Up to 10 Lac, any room except a suite is allowed.")]
    return PolicyDraft(policy="Demo", verdict="covered with conditions", summary="No, not in full. A suite is above your room limit.", claims=claims)


def ask(*drafts, question=SUITE):
    script = Script([Draft(policies=[d]) for d in drafts], policies=[], query="suite room")
    return run(build_graph(PolicyIndex([ROW, ROOM, TWIN, WAIT, EXCLUDED, *FILLER]), script), question)["final"], script


def test_the_outcome_for_the_customers_amount_is_the_answer():
    final, script = ask(depends())
    answer = final["policies"][0]
    assert script.calls.count("write") == 1 and answer["verdict"] == "covered with conditions" and "Check this" not in final["text"]
    assert answer["summary"] == "You said your cover is 5 lakh. A suite is not allowed." and "Any room is paid" not in final["text"]


def test_a_wait_in_the_same_answer_still_makes_it_a_yes_with_conditions():
    draft = depends()
    draft.claims = [Claim(kind="waiting period", chunk_id="wait", quote=WAIT["text"], statement="Listed treatments have a wait of 24 months.")]
    final, _ = ask(draft, question="I have 25 lakh cover. Is a suite paid?")
    assert final["policies"][0]["verdict"] == "covered with conditions"


@pytest.mark.parametrize("yes", ["covered", "covered with conditions"])
def test_the_amount_does_not_decide_when_an_exclusion_is_cited_too(yes):
    """The outcome says it is paid and the exclusion says it isn't. Code can't tell which one wins, so what to check stays."""
    draft = depends()
    draft.depends_on[0].if_yes.verdict, draft.depends_on[0].if_no.verdict = yes, "not covered"
    draft.claims = [Claim(kind="exclusion", chunk_id="ex", quote=EXCLUDED["text"], statement="Private nursing is excluded.")]
    final, _ = ask(draft, question="I have 25 lakh cover. Is a suite paid?")
    assert "You said your cover is" not in final["text"]


def test_the_chosen_outcome_is_still_checked():
    draft = depends()
    draft.depends_on[0].if_no.quote = "Up to 10 Lac: any room you like"
    final, _ = ask(draft)
    assert "suite is not allowed" not in final["text"]


def test_the_meaning_of_a_term_in_the_limit_is_shown_if_it_names_what_the_customer_asked_about():
    final, _ = ask(limited())
    shown = [c["chunk_id"] for c in final["citations"] if c["kind"] == "linked"]
    assert shown == ["def"]
