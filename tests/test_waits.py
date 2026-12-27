"""The sums behind "is my wait over?". Expected results were worked out by hand."""
import pytest

from policyqa.schemas import WaitFacts
from policyqa.waits import trusted, weigh

CHOICE = dict(wait_chunk_id="w", wait_quote="Hearing aids | 24 months", wait_months=24, change_number=1, change_chunk_id="c", change_quote="will decrease by 1 year if a long term policy is chosen",
              change="shorter by a fixed time", shorter_by_months=12, condition="Did you choose a long term policy?", condition_met="not said",
              held_words="", held_months=None, earlier_words="", earlier_months=None, gap="not said")
EARLIER = CHOICE | dict(change="reduced by earlier cover", shorter_by_months=0, change_quote="reduced to the extent of prior coverage", wait_months=36, wait_quote="Old illness | 36 months")


def result(base, **said):
    w = weigh(WaitFacts(**base | said))
    return w and ("depends" if w.check else w.cases[0].verdict)


@pytest.mark.parametrize("said, expected", [
    (dict(held_months=12), "depends"), (dict(held_months=14), "depends"),
    (dict(held_months=3), "not covered"),                              # 3 is under both 24 and 12
    (dict(held_months=30), "covered with conditions"),                 # 30 is over both
    (dict(held_months=14, condition_met="yes"), "covered with conditions"), (dict(held_months=14, condition_met="no"), "not covered"),
    (dict(held_months=11, condition_met="yes"), "not covered"),
    (dict(), None)])                                                    # no date given, nothing to compare
def test_a_choice_made_when_buying(said, expected):
    assert result(CHOICE, **said) == expected


def test_a_wait_that_a_choice_removes():
    assert result(CHOICE, change="removed", held_months=1) == "depends"
    assert result(CHOICE, change="removed", held_months=1, condition_met="yes") == "covered with conditions"


@pytest.mark.parametrize("said, expected", [
    (dict(), "depends"), (dict(gap="no break"), "depends"),
    (dict(earlier_months=48, gap="no break", held_months=1), "covered with conditions"), (dict(earlier_months=48), "depends"),
    (dict(earlier_months=12, gap="no break", held_months=1), "not covered"), (dict(earlier_months=12), "not covered"),
    (dict(earlier_months=60, gap="break", held_months=1), "not covered"),
    (dict(earlier_months=35, gap="no break", held_months=1), "covered with conditions"),  # exactly 36
    (dict(gap="break", held_months=40), "covered with conditions")])
def test_earlier_cover(said, expected):
    assert result(EARLIER, **said) == expected


@pytest.mark.parametrize("wrong", [dict(wait_months=48), dict(shorter_by_months=6), dict(wait_months=0)])
def test_a_number_that_is_not_in_the_quote_is_refused(wrong):
    assert result(CHOICE, held_months=14, **wrong) is None


def test_what_the_customer_said_must_be_in_the_question():
    f = WaitFacts(**EARLIER | dict(held_words="bought last month", held_months=1, earlier_words="4 years", earlier_months=48))
    kept = trusted(f, "I switched after 4 years. Am I covered?")
    assert kept.earlier_months == 48 and kept.held_months is None
