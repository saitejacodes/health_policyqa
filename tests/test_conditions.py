"""An answer that says something is paid must also give the conditions in the clauses it quotes."""
import pytest

from policyqa.exceptions import missing_conditions
from policyqa.graph import build_graph, run
from policyqa.index import PolicyIndex
from policyqa.schemas import Claim, Draft, PolicyDraft
from tests.test_agent import Script
from tests.test_retrieval import FILLER, chunk

STAY = chunk("stay", "1. Pet clinic stays. We will pay for treatment at a pet clinic because of an accident.\ni. Kennel charges as per the limit on your schedule.\n"
             "ii. Medicines used during the stay.", "1", "Pet clinic stays")
OLD = chunk("old", "2. Old illness. An old illness is excluded for 24 months.\nd) Cover after that is subject to the illness being declared when you applied.", "2", "Old illness")
PLAIN = chunk("plain", "3. Pet ambulance. We will pay for a pet ambulance.", "3", "Pet ambulance")
INDEX = PolicyIndex([STAY, OLD, PLAIN, *FILLER])
PAYS = Claim(kind="benefit", chunk_id="stay", quote="We will pay for treatment at a pet clinic because of an accident", statement="Accident treatment is paid.")
WAIT = Claim(kind="waiting period", chunk_id="old", quote="An old illness is excluded for 24 months", statement="The wait is 24 months.")
AMBULANCE = Claim(kind="benefit", chunk_id="plain", quote="We will pay for a pet ambulance", statement="A pet ambulance is paid.")


def answer(verdict, *claims):
    draft = Draft(policies=[PolicyDraft(policy="Demo", verdict=verdict, summary="Here is the answer.", claims=list(claims))])
    return run(build_graph(INDEX, Script([draft], policies=[], query="pet clinic")), "Will you pay for my pet?")["final"]


def test_a_plain_yes_with_a_limit_in_its_own_clause_becomes_conditional_and_shows_the_limit():
    final = answer("covered", PAYS)
    assert final["policies"][0]["verdict"] == "covered with conditions"
    assert "Condition (1, PDF p.1): in the policy's own words, \"Kennel charges as per the limit on your schedule.\"" in final["text"]


def test_a_forgotten_condition_for_payment_is_shown():
    final = answer("covered with conditions", WAIT)
    assert final["policies"][0]["verdict"] == "covered with conditions" and "subject to the illness being declared" in final["text"]


def test_a_plain_yes_with_nothing_attached_stays_a_plain_yes():
    final = answer("covered", AMBULANCE)
    assert final["policies"][0]["verdict"] == "covered" and "Condition" not in final["text"]


def test_a_conditional_yes_that_names_no_limit_shows_the_one_in_its_clause():
    """Otherwise "covered with conditions" does not say which conditions."""
    assert "Kennel charges as per the limit" in answer("covered with conditions", PAYS)["text"]


def test_a_no_is_not_given_conditions_for_payment():
    assert "Condition (" not in answer("not covered", WAIT)["text"]


def test_a_condition_the_answer_already_quotes_is_not_repeated():
    said = Claim(kind="limit", chunk_id="stay", quote="Kennel charges as per the limit on your schedule", statement="Kennel charges have a limit.")
    assert "policy's own words" not in answer("covered with conditions", PAYS, said)["text"]


@pytest.mark.parametrize("words, found", [
    ("Cover is subject to our approval.", True), ("We pay provided that you call us first.", True), ("Paid only if you stay 24 hours.", True),
    ("This link is subject to change.", False), ("Medicines used during the stay.", False), ("The wait applies even if the illness was declared.", False)])
def test_which_sentences_are_conditions(words, found):
    c = chunk("x", f"9. Thing. We will pay for the thing. {words}", "9", "Thing")
    claim = {"kind": "benefit", "chunk_id": "x", "quote": "We will pay for the thing", "statement": "The thing is paid for."}
    assert bool(missing_conditions(PolicyIndex([c, *FILLER]), [claim])) == found


CONDITIONAL = chunk("herbal", "6. Herbal care\nWe will pay for herbal care provided that \u2013\ni. The pet stays in a herbal clinic.\nii. A vet has advised it in writing.", "6", "Herbal care")


def herbal(quote):
    claim = dict(kind="benefit", chunk_id="herbal", quote=quote, statement="Herbal care is paid.")
    return [c["quote"] for c in missing_conditions(PolicyIndex([CONDITIONAL, *FILLER]), [claim])]


def test_a_condition_that_opens_a_list_is_shown_with_its_list_and_without_the_heading():
    shown = herbal("We will pay for herbal care")  # quoted only up to the point where the conditions start
    assert len(shown) == 1 and shown[0].startswith("We will pay") and "stays in a herbal clinic" in shown[0] and shown[0].endswith("advised it in writing.")


def test_a_condition_the_answer_already_quotes_in_full_is_not_repeated():
    assert herbal("We will pay for herbal care provided that \u2013 i. The pet stays in a herbal clinic.") == []


# ---------------------------------------------------------------- the room limit, printed inside the hospital clause by every insurer so far
ROOM = "Sum Insured in lakhs | 5 | 10\nRoom Rent Criteria | Up to 1% of Sum Insured per day | Any Room (Except suite)"
STAYS = "1. In-patient Treatment: We will cover hospital expenses up to the Sum Insured."


@pytest.mark.parametrize("line, shown", [
    (ROOM, "Sum Insured in lakhs | 5 | 10 Room Rent Criteria | Up to 1% of Sum Insured per day | Any Room (Except suite)"),
    ("i. Room and Boarding expenses as per the limit/category in your plan.", "Room and Boarding expenses as per the limit/category in your plan.")])
@pytest.mark.parametrize("said, added", [("Hospital expenses are paid up to the sum insured.", True), ("Paid, but the room rent has a limit.", False)])
def test_a_yes_to_a_hospital_stay_always_mentions_the_room_limit(line, shown, said, added):
    index = PolicyIndex([chunk("stay", f"{STAYS}\n{line}", "1", "In-patient Treatment"), *FILLER])
    claim = dict(kind="benefit", chunk_id="stay", quote="We will cover hospital expenses up to the Sum Insured", statement=said)
    assert (shown in [c["quote"] for c in missing_conditions(index, [claim])]) == added
