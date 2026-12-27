"""Verdicts that turn only on time: how long the customer has been insured against how long the wait is. Expected results were worked out by hand."""
import pytest

from policyqa.cover_time import both_waits, months_insured, settled_by_time
from policyqa.graph import build_graph, run
from policyqa.index import PolicyIndex
from policyqa.schemas import Claim, Draft, PolicyDraft
from policyqa.verdict import DEPENDS
from tests.test_agent import Script
from tests.test_retrieval import FILLER, chunk

NO, YES = "not covered", "covered with conditions"
PAYS = chunk("pays", "1. Hospital care. We will pay for hospital care of an illness or injury.", "1", "Hospital care")
LISTED = chunk("listed", "Expenses for the listed conditions shall be excluded until the expiry of 24 months of cover.\nList: cataract, hernia, hydrocele.", "Excl02", "Specified disease waiting period")
EXISTING = chunk("existing", "Expenses for a pre-existing disease shall be excluded until the expiry of 36 months of cover.", "Excl01", "Pre-Existing Diseases")
FIRST = chunk("first", "Expenses for any illness within 30 days from the first policy commencement date shall be excluded.", "Excl03", "30-day waiting period")
COSMETIC = chunk("cosmetic", "Expenses for cosmetic surgery are excluded.", "Excl08", "Cosmetic surgery")
INDEX = PolicyIndex([PAYS, LISTED, EXISTING, FIRST, COSMETIC, *FILLER])


def cite(source, kind="waiting period"):
    return dict(kind=kind, chunk_id=source["id"], quote=source["text"].splitlines()[0], statement="See the clause.")


def verdict(question, *sources, wrote=YES):
    answer = dict(verdict=wrote, exception_words="", claims=[cite(PAYS, "benefit"), *(s if isinstance(s, dict) and "quote" in s else cite(s) for s in sources)])
    settled = settled_by_time(INDEX, question, answer, [])
    return settled[0] if settled else None


@pytest.mark.parametrize("question, months", [
    ("I bought this policy 5 months ago. Is cataract covered?", 5), ("We took the plan two years back. Is it paid?", 24), ("My policy is 7 months old. Is it paid?", 7),
    ("I have had this policy for a year and a half. Is it paid?", 18), ("9 months after buying the policy, can I have it paid?", 9), ("I bought it yesterday. Is it paid?", 0),
    ("I am buying it now. If I fall ill six months later, is it paid?", 6), ("I have been insured with you for 40 months. Is it paid?", 40)])
def test_time_with_the_policy_is_read(question, months):
    assert months_insured(question) == (months, months)


@pytest.mark.parametrize("question", [
    "I have had sugar for 5 years. Is it covered?", "My mother is 62 years old. Is it covered?", "I renewed the policy 2 months ago. Is it covered?",
    "I bought it a year ago. Can I have the operation a year from now?", "My policy has 4 months left. Is it covered?", "I moved from another insurer 5 months ago. Is it covered?",
    "My wife was added 2 months ago and my policy is 5 years old. Is hers covered?", "I bought a 2-year policy. Is it covered?", "Is it covered?"])
def test_any_other_time_is_not_taken_for_it(question):
    assert months_insured(question) is None


@pytest.mark.parametrize("question, source, wrote, right", [
    ("I bought this policy 5 months ago. Is cataract surgery covered?", LISTED, YES, NO), ("I bought this policy 5 months ago. Is cataract surgery covered?", LISTED, DEPENDS, NO),
    ("I bought this policy 30 months ago. Is cataract surgery covered?", LISTED, NO, YES), ("Is cataract surgery covered in the first year?", LISTED, YES, NO),
    ("Is cataract surgery covered?", LISTED, NO, YES), ("Is cataract surgery covered?", LISTED, DEPENDS, YES),
    ("I bought it 10 days ago and have a high fever. Is it covered?", FIRST, YES, NO), ("I bought it 24 months ago. Is a hernia operation covered?", LISTED, NO, YES),
    ("I joined 20 months ago and told you about my old asthma. Is it covered?", EXISTING, YES, NO)])
def test_the_sum_settles_the_verdict(question, source, wrote, right):
    assert verdict(question, source, wrote=wrote) == right


@pytest.mark.parametrize("question, source", [
    ("I joined 5 months ago. Is a hospital stay for dengue covered?", EXISTING),          # dengue is new, so the wait for old illnesses is a side note
    ("I joined 5 months ago. Is a hospital stay for dengue covered?", LISTED),            # and it is not on the list
    ("I bought this policy 5 months ago and hurt my eye in an accident. Is the cataract it caused covered?", LISTED),
    ("I bought this policy 5 months ago. How much do you pay for cataract surgery?", LISTED)])
def test_a_wait_that_may_not_apply_settles_nothing(question, source):
    assert verdict(question, source) is None


def test_two_waits_that_point_different_ways_settle_nothing():
    assert verdict("I joined 5 months ago and have a fever. Is it covered?", FIRST, EXISTING, wrote=YES) is None


def test_a_permanent_exclusion_is_never_turned_into_a_yes():
    assert verdict("Is cosmetic cataract surgery covered?", LISTED, cite(COSMETIC, "exclusion"), wrote=NO) is None


def test_a_no_without_a_date_becomes_a_yes_only_if_a_clause_pays():
    """The model may know a better reason for its "no" than the wait it cites, such as glasses, which only share a word with the list."""
    answer = dict(verdict=NO, exception_words="", claims=[cite(LISTED)])
    assert settled_by_time(INDEX, "Is cataract surgery covered?", answer, []) is None
    assert verdict("Are glasses covered?", LISTED, wrote=NO) is None


def test_a_wait_labelled_as_an_exception_still_counts():
    assert verdict("I bought this policy 5 months ago. Is cataract surgery covered?", cite(LISTED, "exception"), wrote=YES) == NO


def test_over_without_a_paying_clause_shows_no_verdict():
    answer = dict(verdict=NO, exception_words="", claims=[cite(LISTED)])
    assert settled_by_time(INDEX, "I bought this policy 30 months ago. Is cataract surgery covered?", answer, [])[0] == ""


# ---------------------------------------------------------------- in the whole agent
def ask(question, *claims, wrote, index=INDEX, query="cataract hospital care old illness wait"):
    draft = Draft(policies=[PolicyDraft(policy="Demo", verdict=wrote, summary="It is as I say.", claims=list(claims))])
    script = Script([draft], policies=[], query=query)
    return run(build_graph(index, script), question)["final"], script


HOSPITAL = Claim(kind="benefit", chunk_id="pays", quote="We will pay for hospital care of an illness or injury.", statement="Hospital care is paid.")
WAIT = Claim(kind="waiting period", chunk_id="listed", quote="excluded until the expiry of 24 months of cover", statement="There is a wait of 24 months.")


def test_the_customer_reads_the_sum_and_not_the_models_wrong_summary():
    final, script = ask("I bought this policy 5 months ago. Is cataract surgery covered?", HOSPITAL, WAIT, wrote=YES)
    assert final["text"].startswith("Not covered. You have had the policy for about 5 months and the wait is 24 months, so it is still running.")
    assert script.calls.count("write") == 1


def test_the_exception_to_a_wait_is_not_an_exclusion():
    """A broken leg in the first week: "except accidents" made the answer "excluded by default"."""
    first = chunk("first", FIRST["text"][:-1] + ", except claims arising due to an accident.", "Excl03", "30-day waiting period")
    claim = Claim(kind="exception", chunk_id="first", quote="except claims arising due to an accident", statement="Accidents have no wait.")
    final, script = ask("I bought the policy last week and broke my leg in a crash. Will you pay?", claim, wrote=YES, index=PolicyIndex([PAYS, first, *FILLER]), query="accident illness")
    assert final["policies"][0]["verdict"] == YES and script.calls.count("write") == 1


def test_a_right_answer_keeps_its_own_summary():
    assert "It is as I say." in ask("I bought this policy 5 months ago. Is cataract surgery covered?", HOSPITAL, WAIT, wrote=NO)[0]["text"]


def test_a_wait_labelled_as_an_exclusion_is_not_excluded_for_good():
    only_delays = WAIT.model_copy(update={"kind": "exclusion"})
    final, script = ask("Is cataract surgery covered?", only_delays, wrote=YES)
    assert final["policies"][0]["verdict"] == YES and script.calls.count("write") == 1


TWO = chunk("two", "1. Old illness. For a policy term of 3 years: an old illness is excluded until the expiry of 30 months of cover. "
            "For other policies: an old illness is excluded until the expiry of 36 months of cover.", "Excl01", "Pre-Existing Diseases")


@pytest.mark.parametrize("months, right", [(33, DEPENDS), (20, NO), (40, YES)])
def test_a_clause_with_two_waits_gives_both_outcomes_only_between_them(months, right):
    claim = Claim(kind="waiting period", chunk_id="two", quote="an old illness is excluded until the expiry of 36 months of cover", statement="There is a wait of 36 months.")
    final, script = ask(f"I joined {months} months ago with no break. Is my old illness covered now?", HOSPITAL, claim, wrote=YES, index=PolicyIndex([PAYS, TWO, *FILLER]))
    answer = final["policies"][0]
    assert answer["verdict"] == right and script.calls.count("write") == 1
    if right == DEPENDS:
        assert "policy term of 3 years" in answer["check"] and [c["kind"] for c in answer["citations"][:2]] == ["if yes", "if no"]
        assert "30 months" in answer["citations"][0]["statement"] and "36 months" in answer["citations"][1]["statement"]


def test_each_of_the_two_outcomes_is_introduced_by_its_own_words():
    """In a real run the second reader refused the longer wait, because it was shown with the words that belong to the shorter one."""
    _, (yes, no) = both_waits(PolicyIndex([TWO, *FILLER]), TWO, "I joined 33 months ago. Is my old illness covered now?")
    assert "policy term of 3 years" in yes["condition"] and "other policies" in no["condition"] and "3 years" not in no["condition"]


def test_two_printed_waits_for_old_illnesses_say_nothing_about_a_new_one():
    claim = Claim(kind="waiting period", chunk_id="two", quote="an old illness is excluded until the expiry of 36 months of cover", statement="Old illnesses wait 36 months.")
    final, _ = ask("I joined 33 months ago with no break. Is a hospital stay for dengue covered?", HOSPITAL, claim, wrote=YES, index=PolicyIndex([PAYS, TWO, *FILLER]))
    assert final["policies"][0]["verdict"] != DEPENDS


@pytest.mark.parametrize("wrote", ["not a coverage question", "not found"])
def test_a_question_about_the_wait_itself_gets_no_verdict(wrote):
    assert verdict("What is the wait for cataract surgery?", LISTED, wrote=wrote) is None
    assert verdict("I bought this policy 5 months ago. What is the wait for cataract surgery?", LISTED, wrote=wrote) is None
