"""Days between two dates in a question. The model said 80 days was "more than 90" (N06), and its right "9 days" was refused (N03)."""
import pytest

from policyqa.dates import days_between, says_too_long, with_days
from policyqa.graph import build_graph, run
from policyqa.index import PolicyIndex
from policyqa.schemas import Claim, Draft, PolicyDraft
from tests.test_agent import Script
from tests.test_retrieval import FILLER, chunk


@pytest.mark.parametrize("question, days", [
    ("I took it on 1 August 2026. On 20 October I got a heart attack.", [80]),
    ("I bought it on 1st Aug 2026 and was admitted on 20th Oct 2026.", [80]),
    ("Bought August 1, 2026, admitted October 20, 2026.", [80]),
    ("It started on 5 January 2026. I came home on 3 June, but on 12 June I was admitted again.", [149, 158, 9]),
    ("I came home on 3 June and went back on 12 June.", [9]),                     # no year needed
    ("Bought on 20 December 2025, admitted on 5 January 2026.", [16]),
])
def test_days_between_the_dates(question, days):
    assert [d for _, _, d in days_between(question)] == days


@pytest.mark.parametrize("question", [
    "I bought it 3 months ago.", "I was admitted on 3 June.",                      # fewer than two dates
    "Bought on 20 December 2025, admitted on 5 January.",                          # the second year is a guess
    "Admitted on 20 October. I took the policy on 1 August.",                      # not in order, so the year may differ
    "I came home on 3 February and went back on 12 March.",                        # leap year or not
    "Bought on 31 June 2026, admitted on 5 July 2026.",                            # no such day
    "Stays on 1 May, 3 June, 9 July and 2 August 2026.",                           # too many to say which matter
    "I may 5 or 6 times a year march 10 km.",
    "I bought it on 1 August 2023 and renewed it every year. On 20 October I was admitted.",      # which October?
    "I took it on 1 August 2024. On 20 October I had a heart attack.",             # today is December 2026, so it can be any of three
    "I bought it on 1 August last year. On 20 October this year I was admitted.",
    "I took it on 5 March 2024. Two years later on 10 April I was admitted.",
    "Bought on 1 Aug '25, admitted on 20 Oct '26.", "Bought on 1 Aug 2025, admitted on 20 Oct 26.",  # a year it can't read
    "Born 4 July 1960, joined 1 August 2026.",
    "Taken 01/08/2025, admitted 3 June 2026, discharged 12 June 2026.",                            # a date it can't read
    "Bought in Aug 2025, admitted 3 June 2026, discharged 12 June 2026.",
    "Policy 12 MAR 4567, admitted on 3 June 2026.", "On 1 March 2026 they said 2 may need surgery."])
def test_when_unsure_it_says_nothing(question):
    assert days_between(question) == [] and with_days(question) == question


def test_the_days_are_added_below_the_question():
    noted = with_days("I took it on 1 August 2026. On 20 October I was admitted.")
    assert noted.startswith("I took it on 1 August 2026.") and "1 August 2026 to 20 October is 80 days" in noted


HELD = "I took it on 1 August 2026. On 20 October I had a heart attack. Will they pay?"


@pytest.mark.parametrize("text, wrong", [
    ("It happened more than 90 days after the start.", True),
    ("It happened more than 30 days after the start.", False),
    ("It happened over 3 months after the start.", True),
    ("It is paid only if it happens more than 90 days after the start.", False),   # a condition, not a claim about this customer
    ("It happened less than 90 days after the start.", False),
    ("No. It was not more than 90 days after the start.", False),
    ("It is paid once more than 90 days have passed.", False),
    ("When it happened, more than 90 days had passed.", True),
    ("It happened more than three months after the start.", True),
    ("It happened more than 1 year after the start.", True),
    ("It came more than 90 days after the start, so this wait does not apply.", True),
    ("The 90-day wait does not apply, because the heart attack came more than 90 days after the start.", True),
    ("The wait does not matter since it happened more than 90 days after the start.", True),
    ("It is paid only if you are insured and more than 90 days have passed.", False),
    ("Not covered, since the wait is more than 90 days.", False),                  # the length of the wait
    ("Covered so long as more than 90 days have passed.", False),
    ("The heart attack came after 90 days.", True),
    ("Heart attacks are covered after 90 days.", False),                           # the rule, not what happened
    ("You have to wait more than 90 days.", False),
    ("More than 90 days must pass first.", False)])
def test_a_time_longer_than_any_in_the_question_is_caught(text, wrong):
    assert says_too_long(text, HELD) is wrong


def test_nothing_is_caught_without_two_dates():
    assert not says_too_long("It happened more than 90 days after the start.", "I took it a year ago.")


def test_another_time_in_the_question_may_be_the_one_that_is_meant():
    asked = "I bought it 5 years ago. I was admitted on 3 June 2026 and came home on 5 June 2026."
    assert not says_too_long("You have been insured for more than 24 months.", asked)


WAIT = "Heart conditions are excluded within 90 days of the start of the policy."


def answer(summary, verdict="not covered", said="Heart conditions are excluded within 90 days of the start.", asked=HELD):
    claim = Claim(kind="waiting period", chunk_id="wait", quote=WAIT, statement=said)
    draft = Draft(policies=[PolicyDraft(policy="Demo", verdict=verdict, summary=summary, claims=[claim])])
    script = Script([draft], policies=[], query="heart")
    return run(build_graph(PolicyIndex([chunk("wait", WAIT, "3", "Early waits"), *FILLER]), script), asked)["final"], script


def test_the_answer_may_use_the_days_code_worked_out():
    final, script = answer("No. It happened after 80 days and the wait is 90 days.")
    assert "after 80 days" in final["text"] and script.calls.count("write") == 1


def test_a_summary_that_gets_the_days_wrong_is_sent_back_and_never_shown():
    final, script = answer("Yes. It happened more than 90 days after the start.", "covered with conditions")
    assert "80 days" in script.feedback[1] and "more than 90 days" not in final["text"]
    assert final["policies"][0]["verdict"] == ""


def test_a_claim_that_gets_the_days_wrong_is_never_shown():
    final, _ = answer("Yes, they will pay.", "covered with conditions", "The heart attack came more than 90 days after the start.")
    assert "came more than 90 days" not in final["text"]


def test_a_summary_may_not_use_the_counted_days_as_the_wait():
    final, script = answer("No. The wait is 80 days.")
    assert "80" in script.feedback[1] and "wait is 80 days" not in final["text"]


def test_two_dates_do_not_say_how_long_the_customer_has_been_insured():
    stay = "I was admitted on 3 June 2026 and discharged on 5 June 2026. Will they pay?"
    final, script = answer("Yes. Your wait is over.", "covered with conditions", asked=stay)
    assert "has not said how long" in script.feedback[1] and "wait is over" not in final["text"]


def test_the_model_is_given_the_days():
    seen = []
    class Listening(Script):
        def write(self, question, *rest):
            seen.append(question)
            return super().write(question, *rest)
        def second_read(self, question, answers):
            seen.append(question)
            return super().second_read(question, answers)
    claim = Claim(kind="waiting period", chunk_id="wait", quote=WAIT, statement="Heart conditions are excluded within 90 days of the start.")
    script = Listening([Draft(policies=[PolicyDraft(policy="Demo", verdict="not covered", summary="No.", claims=[claim])])], policies=[], query="heart")
    run(build_graph(PolicyIndex([chunk("wait", WAIT, "3", "Early waits"), *FILLER]), script), HELD)
    assert len(seen) == 2 and all("is 80 days" in q for q in seen)
