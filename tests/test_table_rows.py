"""A right quote from a plan table was refused because it skipped the cell of another plan (locked question H09)."""
import pytest

from policyqa.graph import build_graph, run
from policyqa.index import PolicyIndex
from policyqa.schemas import Claim, Draft, PolicyDraft
from policyqa.verify import claim_problem, whole_row
from tests.test_agent import Script
from tests.test_retrieval import FILLER, chunk

ROW = "Scans before a stay | Plan 1: 30/60 | Plan 2: 60/90 | Plan 3: 60/90"
TABLE = chunk("t", f"Benefit | Plan 1 | Plan 2 | Plan 3\n{ROW}\nMaternity | NA | Rs 50,000 | after 24 months", "Table of Benefits", "Benefits")


def problem(quote, statement="Plan 2 pays for 60 days before.", **more):
    return claim_problem(dict(policy="Demo", chunk_id="t", quote=quote, statement=statement) | more, {"t": TABLE}, "I had scans 45 days before.")


@pytest.mark.parametrize("quote", ["Scans before a stay | Plan 2: 60/90", "Scans before a stay | Plan 2: 60/90 | Plan 3: 60/90",
                                   "scans before a stay |  Plan 3: 60/90"])
def test_cells_of_other_plans_may_be_left_out(quote):
    assert problem(quote, "It pays for 60 days before.") is None
    assert whole_row(quote, TABLE["text"]) == ROW  # and the reader sees the whole row


@pytest.mark.parametrize("quote", [
    "Scans before a stay | Plan 2: 30/60",                     # another plan's number
    "Scans before a stay | Plan 3: 60/90 | Plan 1: 30/60",     # not in the order of the page
    "Scans after a stay | Plan 2: 60/90",                      # another row name
    "Plan 1: 30/60 | Plan 3: 60/90",                           # no row name
    "Maternity | after 24 months"])                            # the cell doesn't say whose it is
def test_anything_else_is_still_refused(quote):
    assert "not found word for word" in problem(quote, "It is paid.")
    assert whole_row(quote, TABLE["text"]) is None


def test_the_number_of_a_plan_that_was_not_quoted_is_refused():
    assert "uses 30" in problem("Scans before a stay | Plan 2: 60/90", "It pays for 30 days before.")


def test_an_outcome_may_compare_with_the_customers_own_number():
    assert problem("Scans before a stay | Plan 2: 60/90", "Covered. It pays for 60 days, so 45 days before is paid.", kind="if no") is None


def answer(quote, statement, summary):
    claim = Claim(kind="benefit", chunk_id="t", quote=quote, statement=statement)
    draft = Draft(policies=[PolicyDraft(policy="Demo", verdict="covered with conditions", summary=summary, claims=[claim])])
    script = Script([draft], policies=[], query="scans before a stay")
    return run(build_graph(PolicyIndex([TABLE, *FILLER]), script), "I have Plan 2. Are scans before a stay paid for?")["final"], script


def test_the_reader_sees_the_whole_row():
    final, script = answer("Scans before a stay | Plan 2: 60/90", "Plan 2 pays for 60 days before.", "Plan 2 pays for 60 days before the stay.")
    assert final["citations"][0]["quote"] == ROW and script.calls.count("write") == 1


def test_the_summary_may_not_use_a_cell_that_was_not_quoted():
    final, script = answer("Scans before a stay | Plan 2: 60/90", "Plan 2 pays for 60 days before.", "Plan 2 pays for 30 days before the stay.")
    assert "uses 30" in script.feedback[1] and "30 days before the stay" not in final["text"]


def test_a_quote_that_is_already_on_the_page_stays_as_it_is():
    assert answer("Scans before a stay | Plan 1: 30/60", "Plan 1 pays for 30 days before.", "")[0]["citations"][0]["quote"] == "Scans before a stay | Plan 1: 30/60"
