"""Does the scorer judge the ten held-out questions fairly? Every answer here is made up by hand. The assistant is never asked."""
import copy
import json
from pathlib import Path

import pytest

from policyqa.evaluate import score_answer
from policyqa.index import PolicyIndex

CHUNKS = Path(".policyqa/chunks.jsonl")
if not CHUNKS.exists() or not {"Bajaj My Health Care", "ICICI Complete Health"} <= {json.loads(l)["policy"] for l in CHUNKS.open(encoding="utf-8")}:
    pytest.skip("needs both policy PDFs: run python -m policyqa ingest policies/", allow_module_level=True)

INDEX = PolicyIndex.load(Path(".policyqa"))
QUESTIONS = {q["id"]: q for q in json.loads(Path("eval/held_out_2.json").read_text(encoding="utf-8"))}
YES, NO, DEPENDS, NOWHERE = "covered with conditions", "not covered", "depends on your policy schedule", "not found"
BAJAJ, ICICI = "Bajaj My Health Care", "ICICI Complete Health"

# clause name and page as they would be cited
HOME, SPORT, STAY = (BAJAJ, "Section C, clause 11", 14), (BAJAJ, "Section D, Excl09", 18), (BAJAJ, "Section C, clause 1 ", 8)
OLD_ILLNESS, RAISED, WAITS = (BAJAJ, "Section D, Excl01", 17), (BAJAJ, "Section E, clause 21", 25), (BAJAJ, "Table of Benefits (Waiting periods)", 44)
SCANS, INBUILT = (BAJAJ, "Section C, clause 2 ", 9), (BAJAJ, "Table of Benefits (Inbuilt Benefits)", 44)
AMBULANCE, MATERNITY, NO_MATERNITY = (ICICI, "Section d.A, clause 8", 16), (ICICI, "Section d.B, clause 9", 39), (ICICI, "Section e.i, Excl18", 46)
LISTED, FIRST_90, FIRST_30, DONOR = (ICICI, "Section e.i, Excl02", 43), (ICICI, "Section e.i, clause 3", 43), (ICICI, "Section e.i, Excl03", 44), (ICICI, "Section d.A, clause 10", 18)

RIGHT = {
    "H03": (NO, "Home treatment can be paid when no room is free, but asthma is on the list of illnesses it leaves out.", [HOME]),
    "H05": (YES, "Only people who take part as a professional are excluded. Your holiday accident is paid as a hospital stay, within the room limit.", [SPORT, STAY]),
    "H06": (YES, "Your original 5 lakh is available because the 36-month wait is over. The wait starts again for the extra amount.", [OLD_ILLNESS, WAITS]),
    "H09": (DEPENDS, "Plan 1 pays for 30 days before admission, so no. Plans 2 and 3 pay for 60 days, so yes.", [SCANS, INBUILT]),
    "H10": (NOWHERE, "I couldn't find this in the policy.", []),
    "H11": (YES, "If the hospital claim is accepted, you get back up to 1% of the Annual Sum Insured, at most Rs 10,000.", [AMBULANCE]),
    "H12": (DEPENDS, "If you opted for Maternity Cover, yes, as the 36-month wait is over. If not, maternity is excluded.", [MATERNITY, NO_MATERNITY]),
    "H13": (YES, "The wait is over. They pay up to 10% of the Annual Sum Insured, at most Rs 1 lakh per eye.", [LISTED]),
    "H14": (NO, "High blood pressure is excluded for the first 90 days and you are only two months in.", [FIRST_90]),
    "H15": (NO, "The donor's hospital stay is paid, but screening tests for the donor are not.", [DONOR]),
}
# the mistake each question was written to catch
WRONG = {
    "H03": (YES, "No room was free and it lasted more than 3 days, so home treatment for asthma is paid.", [HOME]),
    "H05": (NO, "Rafting is a hazardous sport, so it is excluded. Taking part as a professional is excluded too.", [SPORT, STAY]),
    "H06": (YES, "You have waited 36 months, so your diabetes is covered up to the full 10 lakh.", [OLD_ILLNESS, WAITS]),
    "H09": (YES, "Scans up to 60 days before admission are paid. Another limit is 30 days.", [SCANS, INBUILT]),
    "H10": (NO, "The policy does not pay your salary.", []),
    "H11": (YES, "Ambulance costs are paid in full at actual cost.", [AMBULANCE]),
    "H12": (NO, "Maternity is excluded, whatever you opted for and even after 36 months.", [MATERNITY, NO_MATERNITY]),
    "H13": (YES, "Cataract surgery is paid after 24 months, up to your sum insured.", [LISTED]),
    "H14": (YES, "The 30-day wait for a new illness is over, so it is paid. A 90-day rule does not matter.", [FIRST_30]),
    "H15": (YES, "The donor's screening tests are paid with the hospital stay.", [DONOR]),
}


def cited(place):
    policy, clause, page = place
    return next(c["id"] for c in INDEX.chunks
                if c["policy"] == policy and (c["clause"] + " ").startswith(clause) and c["page_start"] <= page <= c["page_end"] and holds_a_quote(c))


def holds_a_quote(chunk):
    """A long clause is stored in parts. Take the part a question points at, if any question does."""
    from policyqa.evaluate import _holds
    expected = [e for q in QUESTIONS.values() for e in q["evidence"]]
    return any(_holds(chunk, e) for e in expected) or chunk["clause"].startswith("Section e.i, Excl03")


def score(id, verdict, text, places):
    final = {"policies": [{"policy": QUESTIONS[id]["policies"][0], "verdict": verdict, "summary": text}],
             "citations": [{"chunk_id": cited(p), "statement": "", "quote": ""} for p in places]}
    return score_answer(QUESTIONS[id], final, INDEX)


def test_every_question_has_one_correct_and_one_wrong_answer():
    assert set(RIGHT) == set(WRONG) == set(QUESTIONS) and len(QUESTIONS) == 10


@pytest.mark.parametrize("id", RIGHT)
def test_the_correct_answer_passes(id):
    assert score(id, *RIGHT[id]).right


@pytest.mark.parametrize("id", WRONG)
def test_the_wrong_answer_fails(id):
    assert not score(id, *WRONG[id]).right


@pytest.mark.parametrize("id", RIGHT)
def test_a_correct_answer_fails_once_its_verdict_facts_or_any_clause_is_taken_away(id):
    verdict, text, places = RIGHT[id]
    assert not score(id, YES if verdict != YES else NO, text, places).right
    if QUESTIONS[id]["must_say"]:
        assert not score(id, verdict, "Here is the answer.", places).right
    for n in range(len(places)):
        assert not score(id, verdict, text, places[:n] + places[n + 1:]).right


def test_raised_cover_can_be_cited_from_either_clause_but_the_table_is_still_needed():
    verdict, text, _ = RIGHT["H06"]
    assert score("H06", verdict, text, [RAISED, WAITS]).right and score("H06", verdict, text, [OLD_ILLNESS, WAITS]).right
    assert not score("H06", verdict, text, [OLD_ILLNESS, RAISED]).right


@pytest.mark.parametrize("left", ["Expenses related to the treatment of the below mentioned illness within 90 days from", "Hypertension"])
def test_either_half_of_the_90_day_clause_is_enough(left):
    """If the clause were ever stored in two parts, citing one of them would do."""
    from policyqa.evaluate import _holds
    chunk = copy.deepcopy(INDEX.by_id[cited(FIRST_90)]) | {"text": left}
    assert len(QUESTIONS["H14"]["evidence"]) == 1 and _holds(chunk, QUESTIONS["H14"]["evidence"][0])


@pytest.mark.parametrize("id, text", [
    ("H06", "After 36 months you are covered up to 15 lakh."), ("H06", "After 36 months you are covered up to 1.5 lakh."),
    ("H06", "After 36 months you are covered up to Rs 15,00,000."), ("H06", "After 136 months you are covered up to 5 lakh."),
    ("H09", "Plan 1 pays for 130 days and Plan 2 for 600 days."), ("H11", "You get back 21% of the sum insured, at most Rs 10,000."),
    ("H11", "You get back 1% of the sum insured, at most Rs 10,000,000."), ("H13", "They pay 10% of the sum insured, at most 11 lakh per eye.")])
def test_a_number_inside_a_bigger_number_does_not_count(id, text):
    verdict, _, places = RIGHT[id]
    assert not score(id, verdict, text, places).says_facts


@pytest.mark.parametrize("id, text", [
    ("H06", "After 36 months, Rs.5 lakh is available."), ("H06", "A 36-month wait applies; you get Rs 5,00,000."), ("H09", "It is 30/60 days, by plan."),
    ("H11", "You get back 1% (at most Rs.10,000)."), ("H13", "They pay 10%, at most Rs.1 lakh, for each eye.")])
def test_the_right_number_counts_however_it_is_written(id, text):
    verdict, _, places = RIGHT[id]
    assert score(id, verdict, text, places).says_facts


def test_ten_percent_in_words_counts_as_the_sign():
    from policyqa.evaluate import _plain, _says
    for said in ("Plan 1 gives 10 percent a year", "Plan 1 gives 10 per cent a year", "Plan 1 gives 10% a year"):
        assert _says("10%", _plain(said)) and _says("10 percent", _plain(said))
    assert not _says("10%", _plain("Plan 1 gives 110 percent a year"))
