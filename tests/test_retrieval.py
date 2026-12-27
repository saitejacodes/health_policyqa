"""Finding evidence, without a model: checklist searches, references, the size limit and the scorer."""
import json

import pytest

from policyqa.evaluate import run_evidence_eval
from policyqa.graph import find_evidence, ranked_evidence, with_linked_tables
from policyqa.index import BENEFITS, PolicyIndex, best_place, checklist_searches


def chunk(id, text, label="", heading="", group=None, number=1, policy="Demo"):
    return dict(id=id, group=group or id, policy=policy, page_start=1, page_end=1, clause=label or heading, label=label,
                heading=heading, text=text, source="", number=number)


FILLER = [chunk(f"f{i}", f"Unrelated administrative wording number {i} about notices and addresses.", str(20 + i)) for i in range(6)]
RULE = chunk("rule", "Listed diseases are excluded until the waiting period shown in the Policy Schedule ends.", "Excl02", "Specified disease waiting period", "g")
MIDDLE = chunk("middle", "The waiting period is reduced by earlier cover under portability norms.", "Excl02", "Specified disease waiting period", "g")
LIST = chunk("list", "List of diseases: cataract, hernia, hydrocele.", "Excl02", "Specified disease waiting period", "g")
TABLE = chunk("table", "Specific illness | Plan 1: 24 months", BENEFITS, "Waiting periods", number=0)


def ids(chunks):
    return [c["id"] for c in chunks]


def evidence(index, searches, **limit):
    return ids(ranked_evidence(find_evidence(index, searches, ["Demo"], {}, k=4).evidence, **limit))


@pytest.mark.parametrize("typed", ["Excl02", "excl 02", "Excl-02", "Excl. 2", "EXCL2"])
def test_a_clause_code_is_found_however_it_is_typed(typed):
    codes = [chunk(f"e{n}", f"Code number {n} is about something else, item 02 and 2.", f"Excl{n:02d}") for n in (1, 3, 12, 15)]
    assert PolicyIndex([*codes, RULE, *FILLER]).search(f"What does {typed} say?", k=1)[0][0]["id"] == "rule"


def test_a_later_part_of_a_clause_brings_its_opening_rule_but_not_every_part():
    linked = ids(c for c, _ in PolicyIndex([RULE, MIDDLE, LIST, *FILLER]).follow_refs(LIST))
    assert "rule" in linked and "middle" not in linked


def test_a_long_annexure_is_not_pulled_in_whole():
    annexure = [chunk(f"a{i}", f"Procedure {i}", "Annexure I", "Day care list", "annex", number=0) for i in range(12)]
    source = chunk("day", "Day care procedures are listed in Annexure I.", "5", "Day care")
    assert len(PolicyIndex([source, *annexure]).follow_refs(source)) <= 2


def test_checklist_searches_reach_the_benefit_table_even_when_no_words_match():
    index = PolicyIndex([RULE, LIST, TABLE, *FILLER])
    assert "table" in evidence(index, checklist_searches("Can I get my cataract operated?"))


def test_a_direct_match_outranks_a_clause_that_is_only_referred_to():
    first = chunk("first", "Cataract surgery cataract surgery, subject to clause 9.", "1", "Cataract surgery")
    second = chunk("second", "Cataract limit per eye.", "2", "Cost sharing")
    referred = chunk("referred", "General conditions of the contract.", "9", "Conditions")
    index = PolicyIndex([first, second, referred, *FILLER])
    assert evidence(index, [{"policy": None, "facet": "x", "query": "cataract surgery"}]) == ["first", "second", "referred"]


def test_evidence_stays_inside_its_size_limit_and_keeps_the_best_first():
    ev = {f"c{i}": {**chunk(f"c{i}", "x" * 400), "score": 1 / (i + 1)} for i in range(10)}
    kept = ranked_evidence(ev, max_chars=1000)
    assert ids(kept) == ["c0", "c1"]


def test_each_policy_gets_the_same_space_however_many_are_asked():
    """Three policies used to share the space of one, so 41 of 83 expected quotes reached the model and not 61."""
    ev = {f"{p}{i}": {**chunk(f"{p}{i}", "x" * 400, policy=p), "score": s} for p, s in (("A", 1), ("B", 0.1)) for i in range(5)}
    assert [c["policy"] for c in ranked_evidence(ev, max_chars=850)] == ["A", "A", "B", "B"]


@pytest.fixture
def questions(tmp_path):
    def item(id, set, quote):
        return {"id": id, "type": "single", "set": set, "status": "unchecked", "question": "Is cataract covered?", "policies": ["Demo"],
                "evidence": [{"policy": "Demo", "clause": "Excl02", "pdf_page": 1, "quote": quote}]}
    path = tmp_path / "q.json"
    path.write_text(json.dumps([item("D1", "development", "cataract, hernia"), item("D2", "development", "no such words"),
                                item("H1", "held_out", "cataract, hernia")]))
    return path


def test_scorer_counts_expected_quotes_and_names_the_missing_ones(questions, capsys):
    run_evidence_eval(PolicyIndex([RULE, LIST, TABLE, *FILLER]), questions)
    out = capsys.readouterr().out
    assert "1/2" in out and "D2" in out


def test_scorer_leaves_the_held_out_set_alone_unless_asked(questions, capsys):
    index = PolicyIndex([RULE, LIST, TABLE, *FILLER])
    run_evidence_eval(index, questions)
    out = capsys.readouterr().out
    assert "1/1" not in out and "held-out questions left out. Add --held-out" in out
    run_evidence_eval(index, questions, held_out=True)
    assert "1/1" in capsys.readouterr().out


def test_table_quote_must_match_within_one_row(tmp_path, capsys):
    """'Maternity | 24 months' must not be counted because the two words sit in different rows."""
    table = chunk("t", "Specific illness | Plan 1: 24 months\nMaternity | Plan 1: NA", BENEFITS, "Waiting periods", number=0)
    path = tmp_path / "q.json"
    path.write_text(json.dumps([{"id": "D1", "type": "single", "set": "development", "status": "unchecked", "question": "maternity wait", "policies": ["Demo"],
                                 "evidence": [{"policy": "Demo", "clause": BENEFITS, "pdf_page": 1, "quote": "Maternity | 24 months"}]}]))
    run_evidence_eval(PolicyIndex([table, *FILLER]), path)
    assert "0/1" in capsys.readouterr().out


def test_writer_gets_the_table_a_chosen_clause_points_to():
    """Found in the first real run: the judge chose the clause that says "see the schedule" and left out the table with the months."""
    index = PolicyIndex([RULE, LIST, TABLE, *FILLER])
    found = find_evidence(index, checklist_searches("Is cataract covered?"), ["Demo"], {}, k=4).evidence
    assert set(with_linked_tables(index, ["rule"], found)) == {"rule", "table"}
    assert with_linked_tables(index, ["list"], found) == ["list"]


def test_basic_cover_and_the_first_30_days_are_always_looked_up():
    """Most questions name an illness, not the clauses that decide every claim, so searching their words misses both."""
    basic = chunk("basic", "We will pay medical expenses for in-patient hospitalisation due to illness or accidental injury.", "1", "In-patient Hospitalisation Treatment")
    first = chunk("first", "Treatment of any illness within 30 days from the first policy commencement date is excluded.", "Excl03", "30-day waiting period")
    index = PolicyIndex([basic, first, RULE, MIDDLE, LIST, TABLE, *FILLER])
    assert {"basic", "first"} <= set(evidence(index, checklist_searches("Is my hernia paid for?")))


@pytest.mark.parametrize("asked", ["refill", "refilled", "restore", "restoration", "recharge", "reinstated", "reset"])
def test_a_used_up_cover_that_is_paid_again_is_found_under_any_insurers_name_for_it(asked):
    reset = chunk("reset", "We will reset the sum insured once a year.", "7", "Reset Benefit")
    others = [chunk(f"o{i}", f"Heart treatment and arm surgery, note {i}: the amount used this year.", str(30 + i)) for i in range(6)]
    found = PolicyIndex([reset, *others, *FILLER]).search(f"I used up my cover on heart treatment this year. Can it be {asked} for arm surgery?", k=2)
    assert "reset" in ids(c for c, _ in found)


def test_restorative_dentistry_is_not_mistaken_for_a_restored_sum_insured():
    teeth = chunk("teeth", "Restorative dental services are excluded.", "9", "Teeth")
    reset = chunk("reset", "We will reset the sum insured once a year.", "7", "Reset Benefit")
    assert ids(c for c, _ in PolicyIndex([teeth, reset, *FILLER]).search("restorative dental work", k=1)) == ["teeth"]


def test_the_basic_cover_is_found_by_its_title_at_every_insurer():
    """ICICI's search for it returned "definition of Injury", and Star's returned "Rehabilitation"."""
    for title in ("In-patient Hospitalisation Treatment", "Inpatient Treatment", "In Patient Treatment"):
        cover = chunk("cover", "We will cover room rent and doctors' fees.", "1", title) | {"clause": f"Section C, clause 1 ({title})"}
        decoys = [chunk("injury", "Accidental injury and illness: hospitalisation medical expenses we will pay.", "definition of Injury", "Injury"),
                  chunk("care", "Inpatient care means in-patient hospitalisation for illness.", "22", "Inpatient Care") | {"clause": "Section B, clause 22 (Inpatient Care)"}]
        index = PolicyIndex([*decoys, cover, *FILLER])
        assert "cover" in evidence(index, [s for s in checklist_searches("Is dengue covered?") if s["facet"] == "basic cover"])


def test_a_policy_without_that_title_is_still_searched_for_its_basic_cover():
    index = PolicyIndex([chunk("cover", "We will pay medical expenses for illness or accidental injury in hospital.", "1", "Hospital Cover"), *FILLER])
    assert "cover" in evidence(index, [s for s in checklist_searches("Is dengue covered?") if s["facet"] == "basic cover"])


def test_search_by_meaning_is_on_unless_it_is_switched_off(monkeypatch):
    from policyqa import backends
    monkeypatch.setattr(backends, "LocalEmbeddings", lambda name: name)
    monkeypatch.delenv("POLICYQA_EMBEDDINGS")
    assert backends.get_embeddings() == "BAAI/bge-small-en-v1.5"
    monkeypatch.setenv("POLICYQA_EMBEDDINGS", "off")
    assert backends.get_embeddings() is None


def test_a_clause_that_one_search_puts_first_is_not_pushed_out_by_average_ones():
    """Adding up 1 / (60 + place) put "exact" last here, because the other search did not find it at all."""
    keyword, meaning = ["exact", "a", "b", "c", "d"], ["a", "b", "c", "d"]
    assert best_place([keyword, meaning]) == ["a", "exact", "b", "c", "d"]
    assert best_place([keyword]) == keyword
