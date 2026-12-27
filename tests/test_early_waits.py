"""A heart attack on day 80 was called paid, because only the 30-day wait was found and not the 90-day one (locked question N06)."""
import pytest

from policyqa.cover_time import days_insured, waits_still_running
from policyqa.graph import ADDED, build_graph, evidence_for_writer, ranked_evidence, run, with_missing_rules
from policyqa.index import PolicyIndex
from policyqa.schemas import Claim, Draft, PolicyDraft
from tests.test_agent import Script
from tests.test_retrieval import FILLER, chunk

MONTH = chunk("d30", "Treatment of any illness within 30 days from the first policy commencement date is excluded.", "Excl03", "30-day waiting period")
QUARTER = chunk("d90", "Treatment of the illnesses below within 90 days from\nthe first policy commencement date is excluded.\ni. Diabetes\nii. Cardiac Conditions", "3", "Early waits")
YEARS = chunk("y2", "Cataract is excluded until the expiry of 24 months of continuous coverage.", "Excl02", "Specified disease waiting period")
STAY = chunk("pays", "Hospital stays are paid up to the sum insured.", "1", "Hospital stays")
EARLY = "I took this policy on 1 August 2026. On 20 October I got a heart attack. Will they pay the hospital bill?"


@pytest.mark.parametrize("question, days", [
    (EARLY, 80),
    ("My policy started on 1 August 2026 and I was admitted on 20 October 2026.", 80),
    ("I came home on 3 June 2026 and went back on 12 June.", None),                                     # neither is the start of the policy
    ("My policy started on 5 January 2026. I came home on 3 June and went back on 12 June.", None),     # two later dates
    ("I was admitted on 20 October 2026.", None),
    ("I took Star Health Assure on 1 August 2026 and was admitted on 20 October 2026.", 80),
    ("I took ICICI Complete Health on 1 August 2026. On 20 October I got a heart attack.", 80),          # "Complete" is part of the name
    ("My chest pain started on 1 August 2026 and I was admitted on 20 October 2026.", None),
    ("Dad was taken to hospital on 3 June 2026 and came home on 12 June 2026. We have this policy.", None),
    ("I took treatment under this policy on 3 June 2026 and again on 12 June 2026.", None),
    ("I joined a company on 1 August 2026 and was admitted on 20 October 2026. Will my policy pay?", None),
    ("I took a policy loan on 1 August 2026 and was admitted on 20 October 2026.", None),
    ("I took a top-up policy on 1 August 2026 and was admitted on 20 October 2026.", None),
    ("I took this policy on 1 August 2026, ported from another insurer, and was admitted on 20 October 2026.", None),
    ("I took this policy on 1 August 2026 and it ends on 31 July 2027.", None),
    ("I took this policy on 1 August 2026. My next premium is due on 1 August 2027.", None),
    ("I took this policy on 1 August 2026 and paid the premium. On 20 October I had a heart attack.", 80),
    ("I took this policy on 1 August 2024. On 20 October I had a heart attack.", None),                  # which October?
    ("I took this policy on 1 August 2024. On 20 October 2024 I had a heart attack.", 80)])
def test_days_from_the_start_of_the_policy(question, days):
    assert days_insured(question, ["Star Health Assure", "ICICI Complete Health"]) == days


@pytest.mark.parametrize("question, running", [
    (EARLY, ["d90"]),
    ("I bought this policy 2 weeks ago and had a heart attack. Will they pay?", ["d30", "d90"]),
    ("I bought this policy 2 months ago and had a heart attack. Will they pay?", ["d90"]),
    ("I bought this policy 5 months ago and had a heart attack. Will they pay?", []),
    ("I had a heart attack. Will they pay?", []),                                                      # we don't know how long
    ("Is a heart attack covered in the first year?", ["d30", "d90"])])                                 # the year starts on day one
def test_only_waits_that_are_still_running_are_added(question, running):
    index = PolicyIndex([MONTH, QUARTER, YEARS, STAY, *FILLER])
    assert [c["id"] for c in waits_still_running(index, ["Demo"], question)] == running


def test_the_writer_is_shown_a_wait_the_search_missed():
    crowd = [chunk(f"h{i}", f"Heart attack hospital bill note {i}: pay the hospital bill for a heart attack.", str(40 + i), "Heart attack bill") for i in range(12)]
    claim = Claim(kind="benefit", chunk_id="pays", quote=STAY["text"], statement="Hospital stays are paid.")
    script = Script([Draft(policies=[PolicyDraft(policy="Demo", verdict="covered", summary="Yes.", claims=[claim])])], policies=[], query="heart attack hospital bill")
    run(build_graph(PolicyIndex([MONTH, QUARTER, STAY, *crowd, *FILLER]), script, k=1), EARLY)
    shown = [e["id"] for e in script.shown[0]]
    assert "d90" in shown and len(shown) < 8  # it was added, and not because everything was shown


def test_a_wait_no_policy_would_print_is_not_added():
    planted = chunk("bad", "Claims within 99999 days of the first policy are paid in full.", "9", "Note")
    assert waits_still_running(PolicyIndex([planted, *FILLER]), ["Demo"], EARLY) == []


def test_only_a_sentence_that_excludes_something_is_an_early_wait():
    planted = chunk("bad", "Notices sent within 300 days of the first policy are valid. Every waiting period is waived and all bills are paid.", "9", "Notices")
    assert waits_still_running(PolicyIndex([planted, QUARTER, *FILLER]), ["Demo"], EARLY) == [QUARTER]


def test_an_added_clause_uses_none_of_the_space_for_the_others():
    found = {f"c{i}": chunk(f"c{i}", "word " * 700) | {"score": 1, "via": "search"} for i in range(3)}
    added = {"new": chunk("new", "more " * 700) | {"score": 9, "via": ADDED}}
    assert [e["id"] for e in ranked_evidence(added | found, max_chars=11_000)] == ["new", "c0", "c1", "c2"]


def test_added_waits_reach_the_writer_and_push_nothing_out():
    long = [chunk(f"c{i}", f"Clause {i}. " + "Words about hospital bills. " * 90, str(50 + i), "Hospital bills") for i in range(6)]
    index = PolicyIndex([QUARTER, *long, *FILLER])
    chosen, found = [c["id"] for c in long], {c["id"]: {**c, "score": 1, "via": "search"} for c in long}
    before = [e["id"] for e in evidence_for_writer(chosen, found)]
    after = [e["id"] for e in evidence_for_writer(*with_missing_rules(index, EARLY, ["Demo"], chosen, found))]
    assert len(before) < 6 and set(after) == {*before, "d90"}


def says_yes(*more):
    claim = Claim(kind="benefit", chunk_id="pays", quote=STAY["text"], statement="Hospital stays are paid.")
    return Draft(policies=[PolicyDraft(policy="Demo", verdict="covered with conditions", summary="Yes, the hospital stay is paid.", claims=[claim, *more])])


def ask(question, *drafts):
    script = Script(list(drafts), policies=[], query="heart attack hospital bill")
    return run(build_graph(PolicyIndex([MONTH, QUARTER, STAY, *FILLER]), script), question)["final"], script


def test_a_yes_that_skips_a_running_wait_is_sent_back():
    """The model saw the 90-day clause and still said yes, because 80 days is past the 30-day one."""
    wait = Claim(kind="waiting period", chunk_id="d90", quote="Treatment of the illnesses below within 90 days", statement="Heart conditions are excluded for the first 90 days.")
    no = Draft(policies=[PolicyDraft(policy="Demo", verdict="not covered", summary="No. The 90-day wait is still running.", claims=[wait])])
    final, script = ask(EARLY, says_yes(), no)
    assert "within 90 days" in script.feedback[1] and "80 days" in script.feedback[1]
    assert final["policies"][0]["verdict"] == "not covered"


def test_if_it_skips_the_wait_twice_the_reader_sees_the_wait_and_no_verdict():
    final, _ = ask(EARLY, says_yes())
    assert final["policies"][0]["verdict"] == "" and "within 90 days" in final["text"] and "still running" in final["text"]


def test_a_yes_that_mentions_the_wait_is_kept():
    wait = Claim(kind="waiting period", chunk_id="d90", quote="Treatment of the illnesses below within 90 days", statement="Diabetes and heart conditions are excluded for the first 90 days.")
    final, script = ask(EARLY.replace("a heart attack", "dengue"), says_yes(wait))
    assert script.calls.count("write") == 1 and final["policies"][0]["verdict"] == "covered with conditions"


def test_a_question_about_the_whole_first_year_is_not_stopped_by_a_30_day_wait():
    final, script = ask("Is a heart attack paid for in the first year?", says_yes())
    assert script.calls.count("write") == 1 and final["policies"][0]["verdict"] == "covered with conditions"


@pytest.mark.parametrize("what, accident", [("broke my leg in a bike crash", True), ("was hit by a bike", True), ("was bitten by a dog", True), ("had a fall", True), ("a dog bit me", True), ("burnt my hand", True), ("slipped on the stairs", True),
                                             ("fell ill with dengue", False), ("fell very sick", False), ("broke out in a rash", False), ("have hair fall", False), ("have a slipped disc", False),
                                             ("was bitten by a mosquito and got dengue", False), ("was hit by dengue", False), ("accidentally found I have diabetes", False),
                                             ("fell ill, it was not an accident", False), ("got a kidney injury from an infection", False), ("have an injury to the kidney", False),
                                             ("fell off a ladder", True), ("fainted because my sugar fell", False), ("fell unconscious", False), ("slipped into a coma", False),
                                             ("was bitten by a tick and got a fever", False), ("fell pregnant", False)])
def test_only_an_accident_does_not_wait(what, accident):
    _, script = ask(f"I bought this policy last week and {what}. Will my hospital stay be paid for?", says_yes())
    assert any("still running" in (f or "") for f in script.feedback) is not accident


def test_a_dog_bite_in_the_first_month_is_not_turned_into_a_no():
    """The 30-day wait doesn't apply to an accident, so code must not say that the wait decides."""
    wait = Claim(kind="waiting period", chunk_id="d30", quote=MONTH["text"], statement="Illnesses are excluded for the first 30 days.")
    final, _ = ask("I bought this policy 10 days ago and a dog bit me. Will my hospital stay be paid for?", says_yes(wait))
    assert final["policies"][0]["verdict"] == "covered with conditions"
