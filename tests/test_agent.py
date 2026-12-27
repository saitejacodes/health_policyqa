"""The agent's decisions, with a scripted model. These prove the rules in code, not the model's judgement."""
from policyqa.graph import NOT_FOUND, build_graph, run
from policyqa.index import CHECKLIST
from policyqa.schemas import ChecklistItem, Draft, Judgement, PolicyDraft, Review, SubQuery, Understanding, WaitFacts
from tests.conftest import ALPHA, BETA


NO_WAIT = WaitFacts(wait_chunk_id="", wait_quote="", wait_months=0, change_number=1, change_chunk_id="", change_quote="", change="removed", shorter_by_months=0,
                    condition="", condition_met="not said", held_words="", held_months=None, earlier_words="", earlier_months=None, gap="not said")


class Script:
    """Plays the model. Each step replays its list and repeats the last entry; a function is called with the excerpts."""

    def __init__(self, drafts, judgements=None, reviews=None, policies=(ALPHA,), kind="coverage", query="cataract", waits=None):
        self.understanding = Understanding(kind=kind, policies_named=list(policies), sub_queries=[SubQuery(facet="main", query=query)])
        self.drafts, self.judgements, self.reviews = drafts, judgements or [all_found], reviews or [agree]
        self.waits, self.wait_feedback = waits or [NO_WAIT], []
        self.shown, self.feedback, self.calls = [], [], []

    def _next(self, step, replies, *args):
        self.calls.append(step)
        reply = replies.pop(0) if len(replies) > 1 else replies[0]
        return reply(*args) if callable(reply) else reply

    def understand(self, question, policies):
        return self._next("understand", [self.understanding])

    def judge(self, question, kinds, targets, evidence, tried):
        return self._next("judge", self.judgements, kinds, targets, evidence)

    def write(self, question, targets, evidence, feedback):
        self.shown.append(evidence)
        self.feedback.append(feedback)
        return self._next("write", self.drafts, evidence)

    def read_wait(self, question, changes, evidence, feedback):
        self.wait_feedback.append(feedback)
        return self._next("read_wait", self.waits, changes, evidence)

    def second_read(self, question, answers):
        return self._next("second_read", self.reviews, answers)


def item(policy, kind, status="absent", ids=(), query=""):
    return ChecklistItem(policy=policy, kind=kind, status=status, chunk_ids=list(ids), missing="", query=query)


def all_found(kinds, targets, evidence):
    return Judgement(reasoning="", items=[item(t, k, "found", [e["id"] for e in evidence if e["policy"] == t]) for t in targets for k in kinds])


def judged(unclear, ids=None, query=""):
    """Everything is settled except one kind."""
    def reply(kinds, targets, evidence):
        return Judgement(reasoning="", items=[
            item(t, k, "unclear", [], query) if k == unclear else item(t, k, "found", ids or [e["id"] for e in evidence if e["policy"] == t])
            for t in targets for k in kinds])
    return reply


def agree(answers):
    return Review(supported=[True] * sum(len(a["claims"]) for a in answers), summaries_ok=[True] * len(answers), reasons=[])


def draft(*claims, verdict="not covered", summary="", policy=ALPHA):
    return Draft(policies=[PolicyDraft(policy=policy, verdict=verdict, summary=summary, claims=list(claims))])


def ask(index, script, question="Is cataract covered in the first year?", **options):
    return run(build_graph(index, script, **options), question)


NOT_LISTED = "Is a nose operation covered in the first year?"  # no list names it, so code can't settle a doubt about it


def searches(result):
    return sum(t["node"] == "retrieve" for t in result["trace"])


# ---------------------------------------------------------------- finding the evidence
def test_coverage_question_is_judged_on_every_checklist_item(index, wait):
    seen = []
    ask(index, Script([draft(wait)], judgements=[lambda kinds, t, e: seen.extend(kinds) or all_found(kinds, t, e)]))
    assert seen == list(CHECKLIST)


def test_first_search_covers_the_checklist_and_the_models_own_wording(index, wait):
    r = ask(index, Script([draft(wait)], query="lens opacity"))
    done = " ".join(next(t for t in r["trace"] if t["node"] == "retrieve")["searches"])
    assert "waiting period" in done and "exclusion" in done and "lens opacity" in done


def test_unclear_item_starts_another_search_that_reaches_the_writer(index):
    s = Script([draft(verdict="not found")], judgements=[judged("limit", query="co-payment aged 61"), all_found], policies=[BETA], query="robotic surgery")
    r = ask(index, s, "Is robotic surgery covered?")
    assert searches(r) == 2 and any("20%" in e["text"] for e in s.shown[0])


def test_searching_stops_after_three_rounds(index, wait):
    def always_wants_more(kinds, targets, evidence):
        seen = {e["id"] for e in evidence}
        unseen = next(c for c in index.chunks if c["policy"] == ALPHA and c["id"] not in seen)
        return judged("limit", query=" ".join(unseen["text"].split()[:12]))(kinds, targets, evidence)
    assert searches(ask(index, Script([draft(wait)], judgements=[always_wants_more]), k=1)) == 3


def test_a_repeated_search_is_not_run_again(index, wait):
    s = Script([draft(wait)], judgements=[judged("limit", query="cataract")], query="cataract")
    assert searches(ask(index, s)) == 1


def test_a_search_that_finds_nothing_new_is_not_judged_again(index, wait):
    s = Script([draft(wait)], judgements=[judged("limit", query="zebra quantum banana")])
    r = ask(index, s)
    assert searches(r) == 2 and s.calls.count("judge") == 1


# ---------------------------------------------------------------- saying what is missing
def test_item_that_stays_unclear_is_stated(index, wait):
    r = ask(index, Script([draft(wait)], judgements=[judged("limit")]))
    assert "couldn't confirm" in r["final"]["text"] and "limit" in r["final"]["policies"][0]["unresolved"][0]


def test_item_the_judge_forgot_counts_as_unclear(index, wait):
    only_benefit = Judgement(reasoning="", items=[item(ALPHA, "benefit", "found", [wait.chunk_id])])
    unresolved = " ".join(ask(index, Script([draft(wait)], judgements=[only_benefit]), NOT_LISTED)["final"]["policies"][0]["unresolved"])
    assert "exclusion" in unresolved and "waiting period" in unresolved


def test_found_without_naming_a_clause_counts_as_unclear(index, wait):
    def careless(kinds, targets, evidence):
        return Judgement(reasoning="", items=[item(ALPHA, k, "found", [] if k == "exclusion" else [wait.chunk_id]) for k in kinds])
    assert "exclusion" in ask(index, Script([draft(wait)], judgements=[careless]), NOT_LISTED)["final"]["policies"][0]["unresolved"][0]


def test_silent_policy_says_what_was_searched_and_that_silence_is_not_a_no(index):
    nothing = lambda kinds, targets, evidence: Judgement(reasoning="", items=[item(t, k) for t in targets for k in kinds])  # noqa: E731
    s = Script([draft()], judgements=[nothing])
    f = ask(index, s)["final"]
    assert f["text"].startswith(NOT_FOUND) and "waiting period" in f["text"] and "doesn't mean" in f["text"]
    assert not f["found"] and "write" not in s.calls


def test_unknown_policy_is_refused_and_loaded_ones_are_listed(index):
    s = Script([draft()], policies=["Star Comprehensive"])
    f = ask(index, s)["final"]
    assert "I don't have" in f["text"] and "Star Comprehensive" in f["text"] and ALPHA in f["text"] and BETA in f["text"]
    assert not f["found"] and s.calls == ["understand"]


def test_mistyped_policy_option_does_not_search_everything(index):
    f = run(build_graph(index, Script([draft()], policies=[])), "Is cataract covered?", ["Alhpa"])["final"]
    assert "I don't have" in f["text"] and "Alhpa" in f["text"]


def test_known_policy_is_answered_and_the_unknown_one_named(index, wait):
    f = ask(index, Script([draft(wait)], policies=[ALPHA, "Star Comprehensive"]))["final"]
    assert f["found"] and "I don't have" in f["text"] and BETA not in [p["policy"] for p in f["policies"]]


def test_unrelated_question_stops_before_searching(index):
    r = ask(index, Script([draft()], kind="unrelated", policies=[]), "Who won the cricket?")
    assert r["final"]["text"].startswith(NOT_FOUND) and searches(r) == 0


# ---------------------------------------------------------------- checking the answer
def test_answer_names_policy_page_and_clause(index, wait):
    text = ask(index, Script([draft(wait)]))["final"]["text"]
    assert ALPHA in text and "PDF p.3" in text and "Excl02" in text


def test_bad_quote_is_sent_back_once_then_fixed(index, wait):
    bad = wait.model_copy(update={"quote": "invented text that is not there"})
    s = Script([draft(bad), draft(wait)])
    assert ask(index, s)["final"]["found"] and "not found word for word" in s.feedback[1]


def test_answer_that_cannot_be_fixed_becomes_not_found(index, wait):
    s = Script([draft(wait.model_copy(update={"statement": "You wait 48 months."}), summary="Wait 48 months.")])
    f = ask(index, s)["final"]
    assert f["text"].startswith(NOT_FOUND) and "48" not in f["text"] and s.calls.count("write") == 2


def test_unverified_clause_is_named_without_repeating_the_claim(index, wait, benefit):
    bad = wait.model_copy(update={"statement": "You wait 48 months."})
    f = ask(index, Script([draft(benefit, bad, verdict="covered", summary="Yes.")]))["final"]
    gap = " ".join(f["policies"][0]["unresolved"])
    assert f["found"]
    assert "waiting period" in gap and "Excl02" in gap and "48" not in f["text"]


def test_dropping_a_failed_condition_on_the_retry_does_not_hide_it(index, wait, benefit):
    bad = wait.model_copy(update={"quote": "invented text that is not there"})
    s = Script([draft(benefit, bad, verdict="covered"), draft(benefit, verdict="covered")])
    f = ask(index, s)["final"]
    assert f["found"] and "waiting period" in " ".join(f["policies"][0]["unresolved"])


def test_wrong_number_in_the_summary_is_removed(index, wait):
    f = ask(index, Script([draft(wait, summary="You wait 48 months.")]))["final"]
    assert f["found"] and "48" not in f["text"]


def test_second_reader_can_send_an_answer_back(index, wait):
    no = Review(supported=[False], summaries_ok=[False], reasons=["reverses the exclusion"])
    s = Script([draft(wait.model_copy(update={"statement": "Covered from day one."})), draft(wait)], reviews=[no, agree])
    f = ask(index, s)["final"]
    assert "reverses the exclusion" in s.feedback[1] and "day one" not in f["text"] and f["found"]


def test_second_reader_objecting_twice_means_not_found(index, wait):
    no = Review(supported=[False], summaries_ok=[False], reasons=[])
    assert ask(index, Script([draft(wait, summary="Yes.")], reviews=[no]))["final"]["text"].startswith(NOT_FOUND)


def test_second_reader_sees_the_clause_around_the_quote(index, wait):
    """Found in a real run: "2. Cataracts" alone doesn't show that it is a waiting period list, so a true claim was rejected."""
    seen = []
    ask(index, Script([draft(wait)], reviews=[lambda answers: seen.extend(answers[0]["claims"]) or agree(answers)]))
    assert "Cataract" in seen[0]["text"] and "Excl02" in seen[0]["clause"]


def test_missing_reply_from_the_second_reader_counts_as_no(index, wait):
    short = Review(supported=[], summaries_ok=[], reasons=[])
    assert not ask(index, Script([draft(wait)], reviews=[short]))["final"]["found"]


def test_at_most_one_rewrite_whichever_check_fails(index, wait):
    bad = wait.model_copy(update={"quote": "invented text that is not there"})
    no = Review(supported=[False], summaries_ok=[False], reasons=[])
    s = Script([draft(bad), draft(wait)], reviews=[no])
    ask(index, s)
    assert s.calls.count("write") == 2


def test_each_policy_gets_its_own_answer(index, wait):
    both = Draft(policies=[*draft(wait).policies, PolicyDraft(policy=BETA, verdict="not found", summary="", claims=[])])
    f = ask(index, Script([both], policies=[]))["final"]
    assert [p["policy"] for p in f["policies"]] == [ALPHA, BETA]
    assert f"{BETA}: {NOT_FOUND}" in f["text"] and f["silent"] == [BETA]


def test_policy_the_writer_left_out_is_reported_silent(index, wait):
    assert ask(index, Script([draft(wait)], policies=[]))["final"]["silent"] == [BETA]


# ---------------------------------------------------------------- the simple version we compare with
def test_one_search_version_skips_planning_and_judging_but_keeps_the_checks(index, wait):
    s = Script([draft(wait)])
    r = ask(index, s, one_search=True)
    assert s.calls == ["write", "second_read"] and searches(r) == 1 and r["final"]["found"]


def test_gaps_that_cannot_change_a_permanent_exclusion_are_not_listed(index, wait):
    """Found in a real run: "dental implants are not covered" came with a needless "couldn't confirm the waiting period"."""
    excluded = wait.model_copy(update={"kind": "exclusion"})
    unresolved = ask(index, Script([draft(excluded)], judgements=[judged("waiting period")]))["final"]["policies"][0]["unresolved"]
    assert unresolved == []


def test_a_gap_in_the_exclusion_itself_is_still_listed(index, wait):
    excluded = wait.model_copy(update={"kind": "exclusion"})
    unresolved = ask(index, Script([draft(excluded)], judgements=[judged("exclusion")]), NOT_LISTED)["final"]["policies"][0]["unresolved"]
    assert "exclusion" in " ".join(unresolved)


# ---------------------------------------------------------------- lessons from scoring all 18 development questions
def test_a_question_about_a_number_is_judged_as_a_plain_fact(index, wait):
    """The checklist has no place for a deadline, so the judge marked every kind absent although it had seen the clause."""
    seen = []
    script = Script([draft(wait)], judgements=[lambda kinds, t, e: seen.extend(kinds) or all_found(kinds, t, e)])
    ask(index, script, question="How soon must I tell you about a hospital stay?")
    assert seen == ["answer"]


def test_writer_also_gets_the_top_result_of_each_search_after_the_judges_choice(index, wait):
    script = Script([draft(wait)], judgements=[lambda kinds, t, e: Judgement(reasoning="", items=[item(ALPHA, k, "found", [wait.chunk_id]) for k in kinds])])
    ask(index, script)
    shown = [e["id"] for e in script.shown[0]]
    assert shown[0] == wait.chunk_id and len(shown) > 1


def test_covered_without_a_clause_that_pays_is_sent_back_then_withheld(index, wait):
    exception = wait.model_copy(update={"kind": "exception"})
    script = Script([draft(exception, verdict="covered", summary="Yes, it is covered.")])
    answer = ask(index, script)["final"]
    assert "pays" in script.feedback[1] and answer["policies"][0]["verdict"] == "" and "Yes" not in answer["text"]


def test_covered_with_a_clause_that_pays_is_kept(index, benefit):
    """Its clause has an amount limit the claim doesn't tell, so the yes becomes conditional instead of being withheld."""
    final = ask(index, Script([draft(benefit, verdict="covered", summary="Yes.")]))["final"]
    assert final["policies"][0]["verdict"] == "covered with conditions" and "up to Rs. " in final["text"]
