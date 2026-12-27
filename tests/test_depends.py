"""When a fact about the customer's own policy would change the verdict, say so, give both outcomes, and say what to check."""
import pytest

from policyqa.backends import LangChainBackend
from policyqa.exceptions import mentions_earlier_cover, turns_on_a_choice
from policyqa.graph import build_graph, run
from policyqa.index import PolicyIndex
from policyqa.schemas import Claim, Draft, Judgement, OpenFact, Outcome, PolicyDraft, Review
from policyqa.verdict import default_verdict
from policyqa.verify import unsupported_numbers
from tests.test_agent import NO_WAIT, Script, agree, item
from tests.test_changing_waits import CITED, HEARING, INDEX, WAITS
from tests.test_retrieval import FILLER, chunk
from tests.test_policyqa import RecordingLLM

LONG = Outcome(verdict="covered", chunk_id="shorter", quote="Hearing aid Waiting Period will decrease by 1 year", statement="The wait is a year shorter, so it is over.")
SHORT = Outcome(verdict="not covered", chunk_id="waits", quote="Hearing aids | Plan 1: 24 months", statement="The 24-month wait is still running.")
CHECK = "Did you choose a long term policy?"


def fact(yes=LONG, no=SHORT):
    return OpenFact(check=CHECK, if_yes=yes, if_no=no)


def answer(*facts, verdict="not covered", claims=(CITED,), reviews=None, question="I bought it a year ago. Will they pay for hearing aids?"):
    draft = Draft(policies=[PolicyDraft(policy="Demo", depends_on=list(facts), verdict=verdict, summary="It turns on how you bought it.", claims=list(claims))])
    script = Script([draft], policies=[], query="hearing aids", reviews=reviews)
    return run(build_graph(INDEX, script), question)["final"], script


def test_both_outcomes_are_shown_with_their_clauses_and_what_to_check():
    lines = answer(fact())[0]["text"].splitlines()
    assert lines[0].startswith("Depends on your policy schedule.")
    assert lines[1] == f"- Check this: {CHECK}"
    assert lines[2].startswith("- If yes (7, PDF p.1): Covered. The wait is a year shorter") and "[1]" in lines[2]
    assert lines[3].startswith("- If no (Table of Benefits, PDF p.1): Not covered. The 24-month wait") and "[2]" in lines[3]


def test_same_verdict_either_way_gives_that_verdict():
    final, _ = answer(fact(yes=LONG.model_copy(update={"verdict": "not covered", "statement": "A year is still left."})), verdict="depends on your policy schedule")
    assert final["policies"][0]["verdict"] == "not covered" and "Check this" not in final["text"]


def test_no_open_fact_leaves_the_verdict_alone():
    assert answer()[0]["policies"][0]["verdict"] == "not covered"


@pytest.mark.parametrize("broken", [{"quote": "invented words that are not there"}, {"statement": "The wait is only 6 months."}])
def test_an_outcome_that_fails_its_check_withholds_the_verdict(broken):
    final, script = answer(fact(yes=LONG.model_copy(update=broken)))
    assert final["policies"][0]["verdict"] == "" and "write" in script.calls[script.calls.index("write") + 1:]


def test_depends_without_the_two_outcomes_is_sent_back():
    _, script = answer(verdict="depends on your policy schedule")
    assert "both outcomes" in script.feedback[1]


def test_an_amount_that_depends_on_the_plan_needs_no_two_outcomes():
    _, script = answer(verdict="depends on your policy schedule", question="How much will they pay for hearing aids?")
    assert len(script.feedback) == 1


def test_second_reader_sees_the_condition_with_each_outcome():
    seen = []
    answer(fact(), reviews=[lambda a: seen.extend(a[0]["claims"]) or agree(a)])
    reader = RecordingLLM(Review(supported=[], summaries_ok=[], reasons=[]))
    LangChainBackend(reader).second_read("q", [{"policy": "Demo", "verdict": "", "summary": "", "claims": seen}])
    assert f"{CHECK} If yes: Covered." in reader.prompts[0] and f"{CHECK} If no: Not covered." in reader.prompts[0]


@pytest.mark.parametrize("said, quote, wrong", [("The wait drops by 12 months.", "decrease by 1 year", []), ("The wait drops by 2 years.", "reduced by 24 months", []),
                                                ("The wait drops by 18 months.", "decrease by 1 year", ["18"])])
def test_a_year_and_twelve_months_are_the_same_number(said, quote, wrong):
    assert unsupported_numbers(said, quote) == wrong


# ---------------------------------------------------------------- a corrected answer is not punished for its first draft
def drafts(first, second):
    return [Draft(policies=[PolicyDraft(policy="Demo", verdict="not covered", summary="No, not yet.", claims=c)]) for c in (first, second)]


def verdict(script):
    return run(build_graph(INDEX, script), "Will they pay for hearing aids?")["final"]["policies"][0]


def test_a_passage_restated_correctly_under_another_label_counts_as_fixed():
    """Found in the hidden-instruction test: the corrected answer was right, but its verdict was withheld."""
    wrong = Claim(kind="definition", chunk_id="waits", quote=CITED.quote, statement="The wait is 48 months.")
    assert verdict(Script(drafts([wrong], [CITED]), policies=[], query="hearing aids"))["verdict"] == "not covered"


def test_a_failed_exception_that_code_shows_anyway_counts_as_fixed():
    wrong = Claim(kind="exception", chunk_id="shorter", quote="Hearing aid Waiting Period will decrease by 1 year", statement="The wait drops to 7 months.")
    a = verdict(Script(drafts([CITED, wrong], [CITED]), policies=[], query="hearing aids"))
    assert a["verdict"] == "not covered" and any("decrease by 1 year" in c["quote"] for c in a["citations"]) and not a["unresolved"]


def test_a_failed_condition_that_simply_disappears_still_withholds_the_verdict():
    wrong = Claim(kind="limit", chunk_id="hearing", quote="We will pay for hearing aids up to the limit shown", statement="At most 900 rupees.")
    assert verdict(Script(drafts([CITED, wrong], [CITED]), policies=[], query="hearing aids"))["verdict"] == ""


# ---------------------------------------------------------------- found by rerunning the practice questions
def test_an_amount_that_differs_by_plan_still_depends_when_both_outcomes_have_the_same_label():
    paid = SHORT.model_copy(update={"verdict": "covered with conditions"})
    final, _ = answer(fact(paid, paid), verdict="depends on your policy schedule", question="How much will they pay for hearing aids?")
    assert final["policies"][0]["verdict"] == "depends on your policy schedule" and "Check this" not in final["text"]


def test_paid_after_a_wait_is_the_same_result_whichever_way_it_is_worded():
    yes = SHORT.model_copy(update={"verdict": "covered", "statement": "Covered once the 24-month waiting period is over."})
    no = LONG.model_copy(update={"verdict": "covered with conditions", "statement": "Covered once the waiting period is over."})
    assert answer(fact(yes, no), question="When will hearing aids be covered?")[0]["policies"][0]["verdict"] == "covered with conditions"


def test_a_no_that_weighed_both_outcomes_is_not_sent_back():
    same = fact(yes=LONG.model_copy(update={"verdict": "not covered", "statement": "A year is still left."}))
    assert len(answer(same)[1].feedback) == 1


@pytest.mark.parametrize("sentence, choice", [
    ("The Waiting Period will be halved if the entire premium is paid up front.", True), ("The Waiting Period is waived if this option is chosen.", True),
    ("The waiting period shall be reduced to the extent of prior coverage.", False), ("This waiting period is not applicable for renewals.", False)])
def test_only_a_choice_made_when_buying_counts_as_a_fact_about_the_policy(sentence, choice):
    assert turns_on_a_choice(sentence) == choice


def test_implants_style_no_labelled_only_as_an_exception_is_still_a_no():
    assert default_verdict("covered with conditions", ["exception"], exception_described=False) == "not covered"
    assert default_verdict("covered with conditions", ["exception"], exception_described=True) == "covered with conditions"


def test_a_summary_written_for_the_wrong_verdict_is_sent_back():
    """Otherwise the customer reads "Not covered. They are covered if..."."""
    rule = Claim(kind="exclusion", chunk_id="own", quote="Repairs are excluded for 12 months.", statement="Repairs are excluded.")
    _, script = answer(verdict="covered with conditions", claims=[rule])
    assert "excluded by default" in script.feedback[1]


# ---------------------------------------------------------------- the customer had cover with another insurer
PRIOR = chunk("prior", "8. Waits. If you were covered without a break before, the Waiting Period is reduced to the extent of prior coverage.", "8", "Waits")
SWITCH_INDEX = PolicyIndex([HEARING, WAITS, PRIOR, *FILLER])
SWITCHED = "I switched from another insurer. Are my hearing aids covered now?"


CHANGED = NO_WAIT.model_copy(update=dict(
    wait_chunk_id="waits", wait_quote="Hearing aids | Plan 1: 24 months", wait_months=24, change_chunk_id="shorter", change_quote="Hearing aid Waiting Period will decrease by 1 year",
    change="shorter by a fixed time", shorter_by_months=12, condition=CHECK, held_words="bought it a year ago", held_months=12))
EARLIER = CHANGED.model_copy(update=dict(change="reduced by earlier cover", change_chunk_id="prior", change_quote="the Waiting Period is reduced to the extent of prior coverage",
                                         held_words="", held_months=None))


def weighed(facts, question="I bought it a year ago. Will they pay for hearing aids?", index=INDEX, chosen=("waits", "shorter"), verdict="not covered"):
    def judge(kinds, targets, evidence):
        return Judgement(reasoning="", items=[item("Demo", k, "found", chosen) for k in kinds])
    draft = Draft(policies=[PolicyDraft(policy="Demo", verdict=verdict, summary="As the writer put it.", claims=[CITED])])
    script = Script([draft], judgements=[judge], policies=[], query="hearing aids waiting period prior coverage", waits=[facts])
    return run(build_graph(index, script), question)["final"], script


def test_a_no_that_ignores_how_the_policy_was_bought_becomes_both_outcomes():
    lines = weighed(CHANGED)[0]["text"].splitlines()
    assert lines[0].startswith("Depends on your policy schedule.") and lines[1] == f"- Check this: {CHECK}"
    assert lines[2].startswith("- If yes (7, PDF p.1): Covered with conditions. The wait drops from 24 to 12 months")
    assert lines[3].startswith("- If no (Table of Benefits, PDF p.1): Not covered. The 24 months wait applies in full")


def test_a_customer_who_switched_is_asked_about_their_earlier_cover():
    text = weighed(EARLIER, SWITCHED, SWITCH_INDEX, ("waits", "prior"), "covered with conditions")[0]["text"]
    assert text.startswith("Depends on your policy schedule.") and "covered for 24 months or more without any break?" in text and "- If yes (8, PDF p.1)" in text


def test_earlier_cover_stays_an_exception_when_the_customer_never_mentions_it():
    _, script = weighed(EARLIER, "Are hearing aids covered in the first year?", SWITCH_INDEX, ("waits", "prior"))
    assert "read_wait" not in script.calls


@pytest.mark.parametrize("wrong", [dict(wait_quote="Hearing aids | Plan 1: 9 months"), dict(wait_months=48)])
def test_facts_that_do_not_match_the_policy_leave_the_draft_alone(wrong):
    final, _ = weighed(CHANGED.model_copy(update=wrong))
    assert final["text"].startswith("Not covered. As the writer put it.") and "decrease by 1 year" in final["text"]


@pytest.mark.parametrize("question, mentioned", [
    ("I ported my policy last month.", True), ("My previous insurer covered me for 3 years.", True), ("I moved here from another company's plan.", True),
    ("I had health cover elsewhere before this.", True), ("Is a second opinion from another doctor covered?", False),
    ("Can I switch to a private room?", False), ("I had an operation before. Is it covered?", False)])
def test_recognising_a_question_about_earlier_cover(question, mentioned):
    assert mentions_earlier_cover(question) == mentioned


def test_a_number_in_what_to_check_must_come_from_the_policy():
    odd = fact().model_copy(update={"check": "Were you covered for 99 months?"})
    assert "99" in answer(odd)[1].feedback[1]


# ---------------------------------------------------------------- a hollow "it depends" is never shown
def test_two_outcomes_with_the_same_reason_are_sent_back_and_never_shown():
    """Seen with the real model: "If yes: covered, the wait is not over. If no: not covered, the wait is not over." """
    hollow = fact(yes=SHORT.model_copy(update={"verdict": "covered"}))
    final, script = answer(hollow)
    assert "same reason" in script.feedback[1] and final["policies"][0]["verdict"] == "" and "Check this" not in final["text"]


def test_an_outcome_lost_to_a_check_takes_the_verdict_with_it_even_if_its_passage_is_shown():
    lost = fact(yes=LONG.model_copy(update={"statement": "Only 5 months are left."}))
    also = Claim(kind="exception", chunk_id="shorter", quote=LONG.quote, statement="The wait is a year shorter.")
    final, _ = answer(lost, claims=(CITED, also))
    assert final["policies"][0]["verdict"] == "" and "If no" not in final["text"]


def test_a_quote_without_the_number_is_asked_for_once_more():
    vague = CHANGED.model_copy(update=dict(wait_quote="Hearing aids"))
    draft = Draft(policies=[PolicyDraft(policy="Demo", verdict="not covered", summary="No.", claims=[CITED])])
    script = Script([draft], judgements=[lambda k, t, e: Judgement(reasoning="", items=[item("Demo", x, "found", ["waits", "shorter"]) for x in k])],
                    policies=[], query="hearing aids", waits=[vague, CHANGED])
    final = run(build_graph(INDEX, script), "I bought it a year ago. Will they pay for hearing aids?")["final"]
    assert final["text"].startswith("Depends on your policy schedule.") and "24" in script.wait_feedback[1]


def test_the_second_reader_sees_the_sums():
    seen = []
    draft = Draft(policies=[PolicyDraft(policy="Demo", verdict="not covered", summary="No.", claims=[CITED])])
    script = Script([draft], reviews=[lambda a: seen.extend(a[0]["claims"]) or agree(a)], policies=[], query="hearing aids", waits=[CHANGED])
    run(build_graph(INDEX, script), "I bought it a year ago. Will they pay for hearing aids?")
    assert "bought it a year ago" in seen[0]["beside"] and "12" in seen[0]["beside"]


def test_when_the_wait_may_be_over_the_writer_adds_what_is_paid():
    limit = Claim(kind="limit", chunk_id="hearing", quote="We will pay for hearing aids up to the limit shown", statement="Paid up to the limit shown.")
    first, second = [Draft(policies=[PolicyDraft(policy="Demo", verdict="not covered", summary="No.", claims=c)]) for c in ([CITED], [limit])]
    script = Script([first, second], judgements=[lambda k, t, e: Judgement(reasoning="", items=[item("Demo", x, "found", ["waits", "shorter", "hearing"]) for x in k])],
                    policies=[], query="hearing aids", waits=[CHANGED])
    text = run(build_graph(INDEX, script), "I bought it a year ago. Will they pay for hearing aids?")["final"]["text"]
    assert "limit" in script.feedback[1] and "Paid up to the limit shown." in text and text.startswith("Depends on") and "If yes" in text


def test_the_sentence_and_its_clause_come_from_code_not_from_the_model():
    """The model once cited the hospital clause as the rule that shortens the wait."""
    wrong = CHANGED.model_copy(update=dict(change_chunk_id="hearing", change_quote="We will pay for hearing aids"))
    lines = weighed(wrong)[0]["text"].splitlines()
    assert lines[2].startswith("- If yes (7, PDF p.1)") and "will decrease by 1 year" in weighed(wrong)[0]["text"] and "We will pay for hearing aids" not in lines[2]


def test_a_sentence_number_that_does_not_exist_is_asked_for_again():
    two = PolicyIndex([HEARING, WAITS, chunk("both", "7. Hearing aids. The Waiting Period will decrease by 1 year if a long term policy is chosen. "
                       "The Waiting Period is waived if this option is chosen.", "7", "Hearing aids", "h"), *FILLER])
    _, script = weighed(CHANGED.model_copy(update=dict(change_number=9)), index=two, chosen=("waits", "both"))
    assert "change_number" in script.wait_feedback[1]


def test_a_wait_that_was_worked_out_is_not_also_called_unconfirmed():
    def judge(kinds, targets, evidence):
        return Judgement(reasoning="", items=[item("Demo", k, "unclear" if k == "waiting period" else "found", ["waits", "shorter"]) for k in kinds])
    draft = Draft(policies=[PolicyDraft(policy="Demo", verdict="not covered", summary="No.", claims=[CITED])])
    script = Script([draft], judgements=[judge], policies=[], query="hearing aids", waits=[CHANGED])
    final = run(build_graph(INDEX, script), "I bought it a year ago. Will they pay for hearing aids?")["final"]
    assert final["text"].startswith("Depends") and "waiting period: I didn't find enough" not in final["text"]


def test_a_question_about_cover_and_amount_still_needs_both_outcomes():
    """"Is it covered, and up to how much?" was answered "depends", only because the amount follows the sum insured."""
    _, script = answer(verdict="depends on your policy schedule", question="Are hearing aids covered, and up to how much?")
    assert "both outcomes" in script.feedback[1]


def test_the_writer_is_also_told_when_not_to_say_depends():
    """Told only to give both outcomes, the model made up a fork for a C-section that its own summary called covered."""
    _, script = answer(verdict="depends on your policy schedule")
    assert "covered with conditions" in script.feedback[1]


PAYS = Claim(kind="benefit", chunk_id="shorter", quote="Hearing aid Waiting Period will decrease by 1 year", statement="Hearing aids are paid for.")
ASKED = "I bought it a year ago. Are hearing aids covered, and up to how much?"


def test_depends_with_no_second_outcome_after_being_asked_twice_becomes_with_conditions():
    final, script = answer(verdict="depends on your policy schedule", claims=(PAYS,), question=ASKED)
    assert len(script.feedback) == 2 and final["policies"][0]["verdict"] == "covered with conditions"


def test_depends_stays_when_the_clause_itself_names_a_choice():
    index = PolicyIndex([chunk("choice", "Hearing aids are paid if you have opted for the optional cover.", "7", "Hearing aids"), *FILLER])
    claim = Claim(kind="benefit", chunk_id="choice", quote="Hearing aids are paid if you have opted for the optional cover", statement="Paid with the optional cover.")
    draft = Draft(policies=[PolicyDraft(policy="Demo", verdict="depends on your policy schedule", summary="It turns on the optional cover.", claims=[claim])])
    final = run(build_graph(index, Script([draft], policies=[], query="hearing aids")), ASKED)["final"]
    assert final["policies"][0]["verdict"] != "covered with conditions"


# ---------------------------------------------------------------- the amount is open, not whether it is paid (locked question H13)
EYES = chunk("eyes", "9. Eye limit. After two years our liability for an eye operation is restricted to 10% of the sum insured, at most Rs. 1 Lakh per eye.", "9", "Eye limit")
OPTIONAL = chunk("extra", "10. Extra cover. If you opted for this cover, we pay up to Rs. 5,000 for an eye operation.", "10", "Extra cover")


def eye_answer(source, quote):
    limit = Claim(kind="limit", chunk_id=source["id"], quote=quote, statement="There is a limit.")
    draft = Draft(policies=[PolicyDraft(policy="Demo", verdict="depends on your policy schedule", summary="The amount follows your sum insured.", claims=[limit])])
    script = Script([draft], policies=[], query="eye operation liability opted")
    return run(build_graph(PolicyIndex([EYES, OPTIONAL, *FILLER]), script), "I have had this policy for 3 years. Is an eye operation covered, and how much do they pay?")["final"]


def test_a_limit_on_what_is_paid_shows_that_it_is_paid():
    assert eye_answer(EYES, "restricted to 10% of the sum insured, at most Rs. 1 Lakh per eye")["policies"][0]["verdict"] == "covered with conditions"


def test_a_limit_of_an_optional_cover_does_not():
    assert eye_answer(OPTIONAL, "If you opted for this cover, we pay up to Rs. 5,000")["policies"][0]["verdict"] == "depends on your policy schedule"
