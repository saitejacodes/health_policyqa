"""The rule for which verdict may be shown. It never lets an unproven condition hide behind a plain "Yes"."""
import pytest

from policyqa.verdict import allowed_verdict, default_verdict
from tests.test_agent import Script, agree, ask, draft


def test_nothing_wrong_keeps_the_verdict():
    assert allowed_verdict("covered", failed=[], unclear=[]) == "covered"


@pytest.mark.parametrize("kind", ["exclusion", "waiting period", "limit", "benefit"])
@pytest.mark.parametrize("verdict", ["covered", "not covered", "covered with conditions"])
def test_a_failed_citation_removes_any_verdict(verdict, kind):
    assert allowed_verdict(verdict, failed=[kind], unclear=[]) == ""


def test_an_unclear_item_removes_a_plain_covered():
    assert allowed_verdict("covered", failed=[], unclear=["limit"]) == ""


@pytest.mark.parametrize("verdict", ["not covered", "covered with conditions", "depends on your policy schedule"])
def test_an_unclear_item_leaves_the_more_careful_verdicts(verdict):
    assert allowed_verdict(verdict, failed=[], unclear=["limit"]) == verdict


def test_user_never_sees_yes_when_the_waiting_period_failed_its_check(index, wait, benefit):
    bad = wait.model_copy(update={"quote": "invented text that is not there"})
    f = ask(index, Script([draft(benefit, bad, verdict="covered", summary="Yes, it is covered.")]))["final"]
    assert f["policies"][0]["verdict"] == "" and "Yes, it is covered" not in f["text"]


def test_checked_answer_shows_its_verdict_and_summary(index, wait):
    f = ask(index, Script([draft(wait, verdict="not covered", summary="No, not in the first year.")]))["final"]
    assert f["text"].startswith("Not covered. No, not in the first year.")


# ---------------------------------------------------------------- excluded by default means "not covered"
@pytest.mark.parametrize("verdict", ["covered", "covered with conditions"])
def test_excluded_by_default_is_not_covered_even_with_an_exception(verdict):
    """Found in a real run: "covered with conditions" for dental implants, which are excluded unless there was an injury."""
    assert default_verdict(verdict, ["exclusion", "exception"], exception_described=False) == "not covered"


def test_the_customer_describing_the_exception_keeps_the_answer_for_that_case():
    assert default_verdict("covered with conditions", ["exclusion", "exception"], exception_described=True) == "covered with conditions"


@pytest.mark.parametrize("kinds", [["benefit", "exclusion"], ["benefit", "limit"], ["waiting period"], []])
def test_something_normally_covered_keeps_its_conditions(kinds):
    assert default_verdict("covered with conditions", kinds, exception_described=False) == "covered with conditions"


@pytest.mark.parametrize("verdict", ["not found", "depends on your policy schedule", "not a coverage question", "not covered"])
def test_other_verdicts_are_left_alone(verdict):
    assert default_verdict(verdict, ["exclusion"], exception_described=False) == verdict


def test_the_second_reader_checks_the_corrected_verdict(index, wait):
    seen = []
    excluded = wait.model_copy(update={"kind": "exclusion"})
    script = Script([draft(excluded, verdict="covered with conditions")], reviews=[lambda a: seen.append(a[0]["verdict"]) or agree(a)])
    assert ask(index, script)["final"]["policies"][0]["verdict"] == "not covered" and seen == ["not covered"]


# ---------------------------------------------------------------- a count or a deadline has no coverage verdict
@pytest.mark.parametrize("question", ["How many physiotherapy sessions can I book in a year?", "How soon must I send the bills?",
                                      "how long do I have to file a claim?"])
def test_a_question_about_a_number_gets_no_coverage_verdict(question):
    assert default_verdict("covered with conditions", ["benefit", "limit"], False, question) == "not a coverage question"


@pytest.mark.parametrize("question", ["How much will they pay for a hearing aid?", "Is physiotherapy covered, and how many sessions?",
                                      "Will they pay for physiotherapy?", "When will my treatment be covered?"])
def test_a_question_about_payment_keeps_its_verdict(question):
    assert default_verdict("covered with conditions", ["benefit", "limit"], False, question) == "covered with conditions"


def test_a_no_is_never_hidden_by_the_number_rule():
    assert default_verdict("not covered", ["exclusion"], False, "How many eye tests can I claim?") == "not covered"
