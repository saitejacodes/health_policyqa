"""A PDF can join or split words. Spacing may differ between a quote and its page. Nothing else may."""
import pytest

from policyqa.verify import quote_in_text

PAGE = ("The Annual Sum Insured includingLoyalty Bonus, Super Loyalty Bonus(if any) is insufficient. The wait is 24 months for pre- existing disease.\n"
        "The Reset Benefit will not be triggered for the first claim. Plan 2 4 days. We are unable to pay for hospi-\ntal parking or for a non-\nnetwork clinic.")


@pytest.mark.parametrize("quote", [
    "The Annual Sum Insured including Loyalty Bonus, Super Loyalty Bonus (if any) is insufficient",  # joined on the page
    "Annual Sum Insured includingLoyalty Bonus", "Loyalty Bonus, Super Loyalty Bonus", "24 months for pre-existing disease",
    "24  months   for pre- existing", "The Reset Benefit will\nnot be triggered", "pay for hospital parking", "a non-network clinic"])
def test_a_difference_in_spacing_alone_is_accepted(quote):
    assert quote_in_text(quote, PAGE)


@pytest.mark.parametrize("quote", [
    "The Reset Benefit will be triggered for the first claim",  # "not" dropped
    "The Reset Benefit willbe triggered", "The Reset Benefit may not be triggered", "The Reset Benefit will not be triggered for the last claim",
    "The wait is 36 months", "The wait is 2 4 months", "Plan 24 days", "Annual Sum Insured excluding Loyalty Bonus",
    "able to pay for hospital parking",  # the end of "unable"
    "4 months for pre-existing disease",  # the end of "24"
    "The wait is 24 month", "Annual Sum Insured includingLoyalty ... is insufficient"])
def test_a_changed_word_number_or_not_is_refused(quote):
    assert not quote_in_text(quote, PAGE)


def test_a_table_row_can_be_quoted_when_the_row_above_ends_in_a_number():
    """Star's co-payment row was refused, because "5,000" and "32" on the next line looked like one number."""
    table = "31 | Lump sum: at most Rs.5,000\n32 | Co-payment: 10% of each claim\n33 | Wellness: Available"
    assert quote_in_text("32 | Co-payment: 10% of each claim", table)
    assert not quote_in_text("2 | Co-payment: 10% of each claim", table)
