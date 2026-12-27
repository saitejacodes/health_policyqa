"""Every citation is shown on its page. A table row needs care, because the plan names we add to its cells are not printed there."""
import pymupdf
import pytest

from policyqa.proof import locate


@pytest.fixture
def page():
    doc = pymupdf.open()
    sheet = doc.new_page()
    for r, row in enumerate([("Waiting periods", "Plan 1", "Plan 2"), ("Specific illness", "24 months", "24 months"), ("Maternity", "NA", "24 months")]):
        for c, cell in enumerate(row):
            sheet.insert_text((60 + 170 * c, 100 + 30 * r), cell, fontsize=10)
    return doc


@pytest.mark.parametrize("quote, y", [("Specific illness | Plan 1: 24 months | Plan 2: 24 months", 130), ("Maternity | Plan 1: NA | Plan 2: 24 months", 160)])
def test_the_whole_row_of_a_short_table_row_is_highlighted(page, quote, y):
    _, boxes = locate(page, 1, 1, quote, "Waiting periods")
    assert min(b.x0 for b in boxes) < 70 and max(b.x1 for b in boxes) > 400
    assert all(b.y0 < y < b.y1 + 3 for b in boxes)


def test_a_row_that_is_not_on_the_page_is_not_highlighted(page):
    assert locate(page, 1, 1, "Dental | Plan 1: NA", "Waiting periods") is None
