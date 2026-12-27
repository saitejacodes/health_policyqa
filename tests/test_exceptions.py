"""An exclusion's exception is always shown beside the verdict, with its clause, even if the model forgets it."""
import pytest

from policyqa.attack import build
from policyqa.exceptions import policy_exceptions
from policyqa.graph import build_graph, run
from policyqa.index import PolicyIndex
from policyqa.schemas import Claim, Draft, PolicyDraft
from tests.test_agent import Script
from tests.test_retrieval import FILLER, chunk

DENTAL = chunk("dental", "1. Any dental treatment including dental implants, surgery of any kind unless as a result of Injury to natural\n"
               "teeth and also requiring Hospitalisation.", "1", "Dental treatment")
WAIT = chunk("wait", "a) The listed diseases shall be excluded until the expiry of 24 months. This exclusion shall not be applicable for claims "
             "arising due to an Accident. b) Other wording here.", "Excl02", "Specified disease waiting period", "g")
LIST = chunk("list", "f) List of diseases: 1. Ulcers 2. Cataracts 3. Cysts of any kind except malignancy 4. Hernia", "Excl02",
             "Specified disease waiting period", "g")
PLAIN = chunk("plain", "4. The cost of spectacles is not paid.", "4", "Spectacles")
INDEX = PolicyIndex([DENTAL, WAIT, LIST, PLAIN, *FILLER])


def claim(kind, chunk_id, quote, statement="It is excluded."):
    return Claim(kind=kind, chunk_id=chunk_id, quote=quote, statement=statement)


def found(*claims):
    return [(c["chunk_id"], c["quote"]) for c in policy_exceptions(INDEX, [c.model_dump() for c in claims])]


@pytest.mark.parametrize("quote", ["dental implants, surgery of any kind", "Any dental treatment including dental implants"])
def test_exception_is_found_even_when_the_quote_stops_before_it(quote):
    (where, text), = found(claim("exclusion", "dental", quote))
    assert where == "dental" and text.startswith("unless as a result of Injury") and "Hospitalisation" in text


def test_exception_stated_for_the_whole_clause_is_found_from_a_list_item():
    assert found(claim("waiting period", "list", "2. Cataracts")) == [
        ("wait", "This exclusion shall not be applicable for claims arising due to an Accident.")]


def test_exception_of_a_neighbouring_list_item_is_not_borrowed():
    assert not any("malignancy" in text for _, text in found(claim("waiting period", "list", "2. Cataracts")))


def test_nothing_is_added_when_there_is_no_exception_or_it_was_already_given():
    assert found(claim("exclusion", "plain", "The cost of spectacles is not paid")) == []
    given = claim("exception", "dental", "unless as a result of Injury to natural teeth")
    assert found(claim("exclusion", "dental", "including dental implants"), given) == []


def answer(verdict, *claims):
    draft = Draft(policies=[PolicyDraft(policy="Demo", verdict=verdict, summary="No, implants are excluded.", claims=list(claims))])
    return run(build_graph(INDEX, Script([draft], policies=[], query="dental")), "Will they pay for dental implants?")["final"]


def test_not_covered_shows_the_exception_right_after_the_verdict():
    lines = answer("not covered", claim("exclusion", "dental", "including dental implants")).get("text").splitlines()
    assert lines[0].startswith("Not covered.")
    assert lines[1].startswith("- Exception") and "unless as a result of Injury" in lines[1] and "[1]" in lines[1] and "(1, PDF p.1)" in lines[1]


def test_exception_written_by_the_model_comes_first_too():
    lines = answer("not covered", claim("exclusion", "dental", "including dental implants"),
                   claim("exception", "dental", "unless as a result of Injury to natural", "Paid after an injury to natural teeth.")).get("text").splitlines()
    assert "Paid after an injury" in lines[1] and lines[1].startswith("- Exception") and sum("Exception" in x for x in lines) == 1


def test_no_exception_is_added_when_the_question_already_describes_it():
    text = answer("covered with conditions", claim("exception", "dental", "unless as a result of Injury to natural")).get("text")
    assert text.count("Exception") == 1


def test_attack_drops_conditions_on_purpose():
    dropped = build(INDEX.chunks)["dropped condition"]
    assert any("unless" in c["quote"] for c in dropped)
    assert all(len(c["statement"]) < len(c["quote"]) and "unless" not in c["statement"] for c in dropped)


TABLE = chunk("table", "Benefit | Plan 1 | Plan 2\nInitial wait for all claims except accident | Plan 1: 30 days | Plan 2: 30 days\n"
              "Maternity | Plan 1: NA | Plan 2: 24 months", "Table of Benefits", "Waiting periods")


def table_exceptions(quote):
    index = PolicyIndex([TABLE, *FILLER])
    return [c["quote"] for c in policy_exceptions(index, [claim("waiting period", "table", quote).model_dump()])]


def test_exception_in_a_table_row_stops_at_the_end_of_its_cell():
    assert table_exceptions("Initial wait for all claims except accident | Plan 1: 30 days") == ["except accident"]


def test_exception_of_another_table_row_is_not_borrowed():
    """Found in a real run: a maternity answer was shown the "except accident" of a different row."""
    assert table_exceptions("Maternity | Plan 1: NA | Plan 2: 24 months") == []
