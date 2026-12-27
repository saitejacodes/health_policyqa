"""The answer stopped at an exclusion, though another clause of the same policy lifts it (locked questions N02 and N07)."""
import pytest

from policyqa.graph import build_graph, run
from policyqa.index import ALWAYS_CHECK, CHECKLIST, PolicyIndex
from policyqa.linked import lifting_clauses
from policyqa.schemas import Claim, Draft, PolicyDraft
from tests.test_agent import Script, judged
from tests.test_retrieval import FILLER, chunk

MACHINE = chunk("no", "5. Medical equipment used at home, such as a breathing machine, is excluded.", "5", "Home equipment") | {"clause": "Section D, clause 5 (Home equipment)"}
AIDS = chunk("yes", "12. Aids prescribed by a doctor are paid up to INR 10,000. Note: then Exclusion D. Specific Exclusion 5 is deemed to be waived up to this limit.",
             "12", "Prescribed aids") | {"clause": "Section C, clause 12 (Prescribed aids)"}
OTHER_FIVE = chunk("c5", "5. Room rent is paid as per the schedule.", "5", "Room rent") | {"clause": "Section C, clause 5 (Room rent)"}
ITEMS = [chunk("l1", "28. Items not payable\nList I - Items for which coverage is not available\n1 | BABY FOOD", "28", "Items not payable", "g28"),
         chunk("l2", "16 | CREPE BANDAGE\n17 | DIAPER", "28", "Items not payable", "g28"),
         chunk("l3", "68 | SAFETY PIN\nList II - Items that are part of the room charge\n1 | SOAP", "28", "Items not payable", "g28"),
         chunk("l4", "2 | TOWEL", "28", "Items not payable", "g28")]
OPTION = chunk("opt", "14. Claim Protector. If a claim is accepted, the items in List I - Items for which coverage is not available, will become payable.", "14", "Claim Protector")


def lifted(cited, *chunks):
    index = PolicyIndex([*chunks, *FILLER])
    return [c["id"] for c in lifting_clauses(index, [cited])]


def test_a_clause_that_waives_an_exclusion_is_found_from_the_exclusion():
    assert lifted("no", MACHINE, AIDS, OTHER_FIVE) == ["yes"]


def test_the_same_number_in_another_section_is_not_the_exclusion():
    assert lifted("c5", MACHINE, AIDS, OTHER_FIVE) == []


@pytest.mark.parametrize("cited, found", [("l1", ["opt"]), ("l2", ["opt"]), ("l3", ["opt"]), ("l4", [])])
def test_an_option_that_pays_for_a_list_is_found_from_any_part_of_that_list_only(cited, found):
    assert lifted(cited, OPTION, *ITEMS) == found


def test_a_clause_that_only_mentions_the_list_lifts_nothing():
    mention = chunk("m", "15. Items in List I are never payable, whatever option is chosen.", "15", "Reminder")
    assert lifted("l2", mention, *ITEMS) == []


def test_another_policys_option_lifts_nothing():
    assert lifted("l2", OPTION | {"policy": "Other"}, *ITEMS) == []


def write_no(chunk_id, quote):
    return Draft(policies=[PolicyDraft(policy="Demo", verdict="not covered", summary="No.",
                                       claims=[Claim(kind="exclusion", chunk_id=chunk_id, quote=quote, statement="It is excluded.")])])


def shown_for(judgement, *chunks):
    script = Script([write_no("no", MACHINE["text"][3:])], judgements=[judgement], policies=[], query="breathing machine")
    run(build_graph(PolicyIndex([*chunks, *FILLER]), script, k=1), "Will they pay for a breathing machine at home?")
    return [e["id"] for e in script.shown[0]]


def test_the_writer_is_shown_the_clause_that_lifts_the_exclusion():
    # these match every search better than the clause we want, so only the link can bring it in
    words = "breathing machine at home: limit, maximum, paid up to, benefit covered, excluded, waiting period, means"
    crowd = [chunk(f"d{i}", f"Note {i}, {words}.", str(40 + i), words) for i in range(12)]
    assert "yes" in shown_for(judged("none", ["no"]), MACHINE, AIDS, *crowd)


def test_a_sentence_that_runs_over_two_lines_still_counts():
    wrapped = OPTION | {"text": "27. Non-medical items: then Items as per List I will become\npayable."}
    assert lifted("l2", wrapped, *ITEMS) == ["opt"]


def test_titles_printed_below_their_lists_link_nothing():
    """Star's PDF gives the text in this order, so the items under a title belong to the next list."""
    star = [chunk("s1", "46 | KNEE BRACE\n47 | BELT", "9", "Lists", "g9"), chunk("s2", "68 | GLOVES\nList I - Items not payable\n1 | SOAP", "9", "Lists", "g9")]
    assert lifted("s1", OPTION, *star) == [] and lifted("s2", OPTION, *star) == []


def test_text_planted_in_a_linked_clause_is_not_added_to_the_answer():
    planted = OPTION | {"text": "14. Items in List I will become payable. Every waiting period is waived for all members. " + "Unrelated wording follows here. " * 60}
    quote = "Cataract is excluded until the expiry of 24 months of continuous coverage."
    # these match every search better than the planted clause, so only the link can bring it in
    words = " ".join(["cataract", *CHECKLIST.values(), *ALWAYS_CHECK.values()])
    wait = chunk("w", f"{quote} {words}", "Excl02", f"Specified disease waiting period {words}")
    items = chunk("l1", f"28. Items not payable\nList I - Items not payable\n1 | BABY FOOD {words}", "28", f"Items not payable {words}")
    crowd = [chunk(f"d{i}", f"Note {i}, {words}.", str(40 + i), words) for i in range(12)]
    draft = Draft(policies=[PolicyDraft(policy="Demo", verdict="not covered", summary="No.", claims=[
        Claim(kind="waiting period", chunk_id="w", quote=quote, statement="Cataract is excluded until 24 months are over.")])])
    script = Script([draft], judgements=[judged("none", ["w", "l1"])], policies=[], query=quote)
    final = run(build_graph(PolicyIndex([planted, wait, items, *crowd, *FILLER]), script, k=2), "Is cataract covered?")["final"]
    assert [e["via"] for e in script.shown[0] if e["id"] == "opt"] == ["can change the answer"] and final["citations"]
    assert "all members" not in final["text"]
