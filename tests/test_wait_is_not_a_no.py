"""The regulator's codes Excl01 to Excl03 are waits at every insurer, even when the clause title doesn't say so."""
import pytest

from policyqa.verify import hides_a_wait
from tests.test_retrieval import chunk

EXISTING = chunk("e", "Expenses for a pre-existing disease shall be excluded until the expiry of 36 months.", "Excl01", "Pre-Existing Diseases")
COSMETIC = chunk("c", "Expenses for cosmetic surgery are excluded.", "Excl08", "Cosmetic surgery")


@pytest.mark.parametrize("statement, hides", [("Your old illness is excluded.", True), ("Your old illness is not covered.", True),
                                              ("Your old illness is excluded until 36 months have passed.", False), ("Your old illness has a wait.", False)])
def test_a_wait_without_a_time_is_refused(statement, hides):
    assert hides_a_wait(statement, EXISTING) == hides


def test_a_permanent_exclusion_may_be_called_excluded():
    assert not hides_a_wait("Cosmetic surgery is excluded.", COSMETIC)
