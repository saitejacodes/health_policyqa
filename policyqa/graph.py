"""The agent, as a LangGraph state machine.

  understand ─► plan ─► retrieve ─► judge ──(something unclear, max 3 rounds)──► retrieve
      │                                │
      │                                ├──(enough)──► write ─► verify ─► second_reader ─► finalize
      │                                │                ▲         │            │
      │                                │                └─────────┴────────────┘ one rewrite in total
      └──(unrelated, unknown policy)───┴──(nothing relevant)──► not_found

After verify, weigh_wait runs only if a clause can change the wait the answer relies on. The model reads the facts and code does the sums.

The model understands, judges, writes, reads those facts and reads the answer again. Ordinary code decides everything else.
"""
from __future__ import annotations

import operator
from dataclasses import dataclass
from typing import Annotated, Any, TypedDict

from langgraph.graph import END, START, StateGraph

from .backends import Backend
from .cover_time import both_waits, days_insured, months_insured, days_held, settled_by_time, skipped_waits, states_a_wait, wait_in_its_words, waits_still_running
from .dates import claims_too_long, days_between, says_too_long, with_days
from .exceptions import (between_two_waits, mentions_earlier_cover, missing_conditions, open_facts_about_the_wait, policy_exceptions, says_how_long_insured,
                         says_the_wait_is_over, turns_on_a_choice, wait_changes)
from .index import BENEFITS, CHECKLIST, PolicyIndex, checklist_searches
from .linked import clauses_behind_rows, lifting_clauses, linked_clauses
from .schemas import Claim, Judgement, OpenFact, WaitFacts, WaitReading
from .verdict import DEPENDS, KIND_FOR, allowed_verdict, asks_for_a_number, asks_only_an_amount, default_verdict, settled_by_the_amount, verdict_with_open_fact
from .verify import (customer_said, claim_problem, holder_of, in_own_words, norm, only_adds_the_customers_number, only_delays, quote_in_text,
                     unsupported_numbers, whole_row, with_lead_in, wrong_wait)
from .waits import misread, trusted, weigh, working

MAX_EVIDENCE_CHARS = 12_000  # for each policy asked about; about 3,000 tokens. Groq's free tier allows 8,000 a minute, so there ask about one policy
ADDED = "can change the answer"  # how an excerpt that code added, and nobody searched for, is marked
LINK_WEIGHT = 0.4  # puts a referred clause just behind the next search result, not ahead of it

LABELS = {"exception": "Exception", "condition": "Condition", "if yes": "If yes", "if no": "If no", "linked": "Also see"}
NOT_FOUND = "I couldn't find this in the policy."
SILENT = "The policy not mentioning it doesn't mean it is not covered. Please ask the insurer."


class State(TypedDict, total=False):
    question: str
    policy_filter: list[str]
    kind: str  # coverage, fact or unrelated
    targets: list[str]
    unknown: list[str]  # policies the user named that we don't have
    sub_queries: list[dict]
    pending: list[dict]  # searches to run next: {policy|None, facet, query}
    searched: list[str]  # what we looked for, in words the user can read
    tried: list[str]
    evidence: dict[str, dict]
    new: int
    round: int
    relevant: list[str]  # ids of the excerpts the judge pointed to
    unclear: dict[str, list[str]]  # policy -> checklist kinds still not settled
    draft: list[dict]  # one answer per policy; its claims are only the ones that passed so far
    failed: list[dict]  # claims whose citation didn't hold: {policy, kind, chunk_id}
    problems: list[str]
    waits: dict[str, dict[str, str]]  # policy -> {sentence that changes a wait this answer relies on: excerpt id}
    worked_out: list[str]  # policies whose wait was settled by the sums
    rewrites: int
    rewrite: bool
    final: dict
    trace: Annotated[list, operator.add]


def _t(node: str, msg: str, **detail: Any) -> dict:
    return {"node": node, "msg": msg, **detail}


def ranked_evidence(ev: dict[str, dict], max_chars: int = MAX_EVIDENCE_CHARS) -> list[dict]:
    """Best excerpts first, with the same space for every policy, however many are asked about. What code added comes on top of that."""
    out = []
    for policy in dict.fromkeys(e["policy"] for e in ev.values()):
        used = 0
        for e in sorted((e for e in ev.values() if e["policy"] == policy), key=lambda e: -e["score"]):
            added = e.get("via") == ADDED
            if added or used + len(e["text"]) <= max_chars:
                out.append(e)
                used += 0 if added else len(e["text"])
    return out


@dataclass
class Found:
    evidence: dict[str, dict]
    tried: list[str]
    searches: list[str]
    new: int
    followed: list[str]


def find_evidence(index: PolicyIndex, searches: list[dict], targets: list[str], evidence: dict[str, dict], k: int) -> Found:
    """Run each search in each policy, then follow "subject to clause 4.2" one hop. No model involved."""
    ev = dict(evidence)
    tried, log, fresh = [], [], []
    for item in searches:
        for pol in [item["policy"]] if item.get("policy") in targets else targets:
            tried.append(f"{item['query']} [{pol}]")
            hits = index.search(item["query"], k=item.get("k", k), policy=pol, label=item.get("label"), title=item.get("title"))
            log.append(f"\"{item['query']}\" in {pol}: " + (", ".join(f"p{c['page_start']} {c['clause']}" for c, _ in hits) or "nothing"))
            for rank, (c, _) in enumerate(hits):
                # score by rank within its own search: raw BM25 scores from different queries aren't comparable,
                # and a short follow-up query would otherwise be ranked out of the evidence it was sent to find
                score = 1 / (rank + 1)
                if c["id"] not in ev:
                    ev[c["id"]] = {**c, "score": score, "via": "search"}
                    fresh.append(c["id"])
                elif score > ev[c["id"]]["score"]:
                    ev[c["id"]] = {**ev[c["id"]], "score": score}
    linked: list[str] = []
    for cid in fresh:
        for c, why in index.follow_refs(ev[cid]):
            if c["id"] not in ev and len(linked) < 10:
                ev[c["id"]] = {**c, "score": ev[cid]["score"] * LINK_WEIGHT, "via": f"reference from {ev[cid]['clause']}"}
                linked.append(f"{ev[cid]['clause']} points to {why} (p{c['page_start']})")
    return Found(ev, tried, log, len(fresh), linked)


def required_kinds(question_kind: str) -> list[str]:
    return list(CHECKLIST) if question_kind == "coverage" else ["answer"]


def settle_checklist(judgement: Judgement, kinds: list[str], targets: list[str], index: PolicyIndex,
                     evidence: dict[str, dict]) -> tuple[dict[str, list[str]], list[str], list[dict]]:
    """What is still unclear per policy, which excerpts matter, and the searches the judge suggests.

    The model's word is not enough: an item it skipped, or called found without naming a real excerpt, stays unclear.
    """
    settled: dict[tuple[str, str], bool] = {}
    relevant, suggested = [], []
    for item in judgement.items:
        policy = index.resolve_policy(item.policy)
        if policy not in targets or item.kind not in kinds:
            continue
        cited = [i for i in item.chunk_ids if i in evidence and evidence[i]["policy"] == policy]
        relevant += cited
        ok = item.status == "absent" or (item.status == "found" and bool(cited))
        settled[policy, item.kind] = ok and settled.get((policy, item.kind), True)
        if not ok and item.query:
            suggested.append({"policy": policy, "facet": item.kind, "query": item.query})
    unclear = {t: [k for k in kinds if not settled.get((t, k))] for t in targets}
    return unclear, list(dict.fromkeys(relevant)), suggested


def with_linked_tables(index: PolicyIndex, chosen: list[str], evidence: dict[str, dict]) -> list[str]:
    """Add the benefits table to any chosen clause that says "as per the Policy Schedule". The clause alone has no number."""
    tables = [c["id"] for i in chosen for c, _ in index.follow_refs(evidence[i]) if c["label"] == BENEFITS and c["id"] in evidence]
    return list(dict.fromkeys(chosen + tables))


def with_missing_rules(index: PolicyIndex, question: str, targets: list[str], chosen: list[str],
                       evidence: dict[str, dict]) -> tuple[list[str], dict[str, dict]]:
    """Add clauses that can turn the answer round and that the writer would not see otherwise."""
    if not chosen:
        return chosen, evidence
    shown = {e["id"] for e in evidence_for_writer(chosen, evidence)}
    needed = lifting_clauses(index, chosen) + waits_still_running(index, targets, question)
    missing = {c["id"]: {**c, "score": 1, "via": ADDED} for c in needed if c["id"] not in shown}
    return [*chosen, *missing], {**evidence, **missing}


def chosen_by_judge(state: State) -> list[str]:
    """Without what code added. A sentence planted in such a clause must not reach the answer unless the model cites it and it is checked."""
    return [i for i in state["relevant"] if state["evidence"][i].get("via") != ADDED]


def evidence_for_writer(chosen: list[str], evidence: dict[str, dict]) -> list[dict]:
    """The judge's choice first, then the top result of each search, because the judge sometimes overlooks a clause that matters."""
    if not chosen:
        return ranked_evidence(evidence)
    first = {i: {**evidence[i], "score": evidence[i]["score"] + 1} for i in chosen}  # 1 is the best score a search can give
    return ranked_evidence(first | {i: e for i, e in evidence.items() if i not in first and e["score"] == 1})


def with_wait_notes(excerpts: list[dict]) -> list[dict]:
    """Point the writer to sentences that change a wait. They are easy to miss at the end of a long clause."""
    return [{**e, "changes": wait_changes(e["text"])} for e in excerpts]


def outcome_claims(fact: OpenFact, policy: str) -> tuple[str, list[dict]]:
    """What to check, and the two outcomes as claims, so that they go through the same checks as every other claim."""
    claims = []
    for kind, o in (("if yes", fact.if_yes), ("if no", fact.if_no)):
        claims.append({"kind": kind, "policy": policy, "chunk_id": o.chunk_id, "quote": o.quote, "condition": f"{fact.check} {kind.capitalize()}: ",
                       "statement": f"{o.verdict.capitalize()}. {o.statement}"})
    return fact.check, claims


def carried_failures(failed: list[dict], earlier: list[dict], draft: list[dict], index: PolicyIndex, related: list[str]) -> list[dict]:
    """A condition that failed its check and then vanished from the rewrite has not been resolved, so keep it.

    It is resolved if the rewrite checks that kind again, or if the customer will see the same passage anyway.
    """
    checked = {(a["policy"], c["kind"]) for a in draft for c in a["claims"]}
    now = {(f["policy"], f["kind"]) for f in failed}
    shown = [c for a in draft for c in a["claims"] + (policy_exceptions(index, a["claims"], related) if a["verdict"] == "not covered" else [])]
    return failed + [f for f in earlier if (f["policy"], f["kind"]) not in checked | now and not any(same_passage(f, c) for c in shown)]


def with_sentence(reading: WaitReading, changes: dict[str, str]) -> WaitFacts:
    """Add the sentence the model picked by number. With only one to pick from, the number doesn't matter."""
    numbered = list(changes.items())
    n = 1 if len(numbered) == 1 else reading.change_number
    sentence, chunk_id = numbered[n - 1] if 1 <= n <= len(numbered) else ("", "")
    return WaitFacts(**reading.model_dump(include=set(WaitReading.model_fields)), change_chunk_id=chunk_id, change_quote=sentence)


def misquoted(facts: WaitFacts, policy: str, evidence: dict[str, dict]) -> str | None:
    if not facts.change_chunk_id:
        return "change_number is not one of the numbered sentences"
    source = evidence.get(facts.wait_chunk_id)
    if not source or source["policy"] != policy or not quote_in_text(facts.wait_quote, source["text"]):
        return "wait_quote is not word for word in the excerpt wait_chunk_id names"
    return None


def weighed_answer(answer: dict, facts: WaitFacts, evidence: dict[str, dict], index: PolicyIndex) -> dict | None:
    """The answer with the verdict that the dates give, or None if the facts don't hold up."""
    if misquoted(facts, answer["policy"], evidence) or (result := weigh(facts)) is None:
        return None
    sources = [(facts.change_chunk_id, facts.change_quote), (facts.wait_chunk_id, facts.wait_quote)]
    claims = []
    for kind, case in zip(("if yes", "if no") if result.check else ("waiting period",), result.cases):
        (chunk_id, quote), (_, beside) = sources if case.rests_on_change else sources[::-1]
        e = index.by_id[chunk_id]
        condition = f"{result.check} {kind.capitalize()}: " if result.check else ""
        claims.append({"kind": kind, "policy": answer["policy"], "chunk_id": chunk_id, "quote": quote, "beside": "; ".join(x for x in (beside, working(facts)) if x), "condition": condition,
                       "statement": f"{case.verdict.capitalize()}. {case.statement}" if result.check else case.statement,
                       "clause": e["clause"], "heading": e["heading"], "text": e["text"]})
    kept = [c for c in answer["claims"] if c["kind"] not in ("if yes", "if no")]
    return {**answer, "may_be_paid": any(c.verdict != "not covered" for c in result.cases), "check": result.check, "verdict": DEPENDS if result.check else result.cases[0].verdict, "summary": result.summary, "claims": claims + kept}


def hollow(answer: dict) -> bool:
    """An "it depends" that does not say what it depends on: an outcome is missing, or both give the same reason."""
    if not answer.get("check"):
        return False
    reasons = {c["statement"].split(". ", 1)[-1] for c in answer["claims"] if c["kind"] in ("if yes", "if no")}
    return len(reasons) < 2


def kind_for_the_verdict(claim: Claim, source: dict | None) -> str:
    """A wait only delays cover. So neither the wait nor an exception to it makes something "excluded by default", whatever the model calls them."""
    if claim.kind == "exception" and wait_changes(claim.quote) or source and states_a_wait(claim.kind, claim.quote, source):
        return "waiting period"
    return "exception to a wait" if claim.kind == "exception" and source and only_delays(source) else claim.kind


def settled_by_dates(index: PolicyIndex, state: State, answer: dict, cited: list[dict]) -> dict | None:
    """The answer with the verdict that the customer's dates and the cited waits give, or None if they settle nothing."""
    question = state["question"]
    for clause in cited if not answer["check"] else []:
        found = both_waits(index, clause, question)
        if found and not any(claim_problem(c, state["evidence"], question) for c in found[1]):
            kept = [c for c in answer["claims"] if not states_a_wait(c["kind"], c["quote"], index.by_id[c["chunk_id"]])]
            return {**answer, "overruled": False, "both_waits": True, "check": found[0], "claims": found[1] + kept, "verdict": DEPENDS,
                    "summary": "It depends on which of the two printed waits is yours."}
    if settled := settled_by_time(index, question, answer, chosen_by_judge(state)):
        return {**answer, "overruled": False, "verdict": settled[0], "summary": settled[1]}
    return None


def same_passage(a: dict, b: dict) -> bool:
    one, two = norm(a["quote"]), norm(b["quote"])
    return a["chunk_id"] == b["chunk_id"] and bool(one) and (one in two or two in one)


def build_graph(index: PolicyIndex, backend: Backend, max_rounds: int = 3, k: int = 4, one_search: bool = False):
    """one_search=True builds the simple version we compare against: no planning, no judging, the same citation checks."""

    def understand(state: State):
        u = backend.understand(state["question"], index.policies)
        named = state.get("policy_filter") or u.policies_named
        targets, unknown = match_policies(index, named)
        kind = "fact" if u.kind == "coverage" and asks_for_a_number(state["question"]) else u.kind
        return {"kind": kind, "targets": targets, "unknown": unknown, "sub_queries": [s.model_dump() for s in u.sub_queries[:3]],
                **_empty_search(), "trace": [_t("understand", f"{kind} question about {', '.join(targets) or 'no loaded policy'}",
                                                problems=[f"not loaded: {n}" for n in unknown])]}

    def plan(state: State):
        question, extra = state["question"], [{"policy": None, **s} for s in state["sub_queries"]]
        # a plain fact usually sits in one clause, so one deep search beats the checklist's many shallow ones
        first = checklist_searches(question) if state["kind"] == "coverage" else [_question_search(question)]
        pending = first + extra
        return {"pending": pending, "trace": [_t("plan", f"{len(pending)} searches in {len(state['targets'])} policy(ies)",
                                                 queries=[f"{s['facet']}: {s['query']}" for s in pending])]}

    def plan_one_search(state: State):
        targets, unknown = match_policies(index, state.get("policy_filter") or [])
        return {"kind": "coverage", "targets": targets, "unknown": unknown, **_empty_search(),
                "pending": [_question_search(state["question"])], "trace": [_t("plan", "one search with the question as asked")]}

    def retrieve(state: State):
        f = find_evidence(index, state["pending"], state["targets"], state["evidence"], k)
        rnd = state["round"] + 1
        return {"evidence": f.evidence, "tried": state["tried"] + f.tried, "round": rnd, "new": f.new, "pending": [],
                "searched": list(dict.fromkeys(state["searched"] + [s["facet"] for s in state["pending"]])),
                "trace": [_t("retrieve", f"round {rnd}: {f.new} new excerpts, {len(f.followed)} followed from references",
                             searches=f.searches, followed=f.followed)]}

    def judge(state: State):
        kinds, targets, evidence = required_kinds(state["kind"]), state["targets"], state["evidence"]
        j = backend.judge(state["question"], kinds, targets, ranked_evidence(evidence), state["tried"])
        unclear, relevant, suggested = settle_checklist(j, kinds, targets, index, evidence)
        relevant, evidence = with_missing_rules(index, state["question"], targets, relevant, evidence)
        relevant = with_linked_tables(index, relevant, evidence)
        done = {t.lower() for t in state["tried"]}
        new = [s for s in suggested if f"{s['query']} [{s['policy']}]".lower() not in done]
        pending = new if state["round"] < max_rounds else []
        gaps = [f"{t}: {', '.join(ks)}" for t, ks in unclear.items() if ks]
        msg = "everything settled" if not gaps else ("something is unclear, searching again" if pending else "still unclear, and no new searches left")
        return {"unclear": unclear, "relevant": relevant, "evidence": evidence, "pending": pending,
                "trace": [_t("judge", msg, reasoning=j.reasoning, gaps=gaps + [f"next search: {s['query']}" for s in pending])]}

    def write(state: State):
        d = backend.write(with_days(state["question"]), state["targets"], with_wait_notes(evidence_for_writer(state["relevant"], state["evidence"])), "\n".join(state["problems"]) or None)
        draft: list[dict] = []
        for a in d.policies:
            policy = index.resolve_policy(a.policy)
            if policy in state["targets"] and policy not in [x["policy"] for x in draft]:
                described = a.exception_words if customer_said(a.exception_words, state["question"]) else ""
                kinds = [kind_for_the_verdict(c, state["evidence"].get(c.chunk_id)) for c in a.claims]
                verdict = default_verdict(a.verdict, kinds, bool(described), state["question"])
                check, outcomes = "", list[dict]()
                if a.depends_on:
                    fact = a.depends_on[0]
                    verdict = verdict_with_open_fact(verdict, fact.if_yes, fact.if_no, state["question"])
                    if verdict == DEPENDS and fact.if_yes.verdict != fact.if_no.verdict:
                        check, outcomes = outcome_claims(fact, policy)
                summary = a.summary
                if check and (settled := settled_by_the_amount(check, state["question"])):
                    amount, holds = settled
                    outcome = fact.if_yes if holds else fact.if_no
                    kind = KIND_FOR[outcome.verdict]
                    with_the_rest = default_verdict(outcome.verdict, [kind, *kinds], bool(described), state["question"])
                    says_no = "exclusion" in kinds or with_the_rest == "not covered"
                    if outcome.verdict == "not covered" or not says_no:  # when another cited clause says no, what to check stays
                        verdict, check, summary = with_the_rest, "", f"You said your cover is {amount}. {outcome.statement}"
                        outcomes = [{**outcome.model_dump(exclude={"verdict"}), "kind": kind, "policy": policy}]
                overruled = verdict == "not covered" and a.verdict.startswith("covered") and not a.depends_on
                draft.append({"policy": policy, "check": check, "overruled": overruled, "exception_words": described, "verdict": verdict, "summary": summary,
                              "claims": outcomes + [{**c.model_dump(), "policy": policy} for c in a.claims]})
        return {"draft": draft, "trace": [_t("write", f"draft with {sum(len(a['claims']) for a in draft)} cited claim(s)")]}

    def verify(state: State):
        draft: list[dict] = []
        failed: list[dict] = []
        problems: list[str] = []
        given = with_days(state["question"])  # the numbers an answer may use besides those it quotes
        for a in state["draft"]:
            good, cited, quoted = [], [], ""
            for c in a["claims"]:
                c = {**c, "chunk_id": holder_of(c["quote"], c["chunk_id"], c["policy"], state["evidence"])}
                reworded = False
                if (source := state["evidence"].get(c["chunk_id"])) and source["policy"] == c["policy"]:
                    c["quote"] = with_lead_in(c["quote"], c["statement"], source["text"])
                    cited.append(source)
                    # such a claim is shown in the policy's words, but the second reader still judges the sentence the model wrote
                    reworded = only_adds_the_customers_number(c, source["clause"], given)
                problem = claim_problem({**c, "statement": in_own_words(c["quote"])} if reworded else c, state["evidence"], given)
                if not problem and claims_too_long(c["statement"], state["question"]):
                    problem = f"the statement for '{c['chunk_id']}' says more time has passed than the dates in the question allow"
                if problem:
                    problems.append(problem)
                    failed.append(c)
                else:
                    e = state["evidence"][c["chunk_id"]]
                    quoted += f" {c['quote']}"
                    if not quote_in_text(c["quote"], e["text"]):  # it left out cells, so the reader gets the whole row
                        c["quote"] = whole_row(c["quote"], e["text"])
                    good.append({**c, "clause": e["clause"], "heading": e["heading"], "text": e["text"]} | ({"shown": in_own_words(c["quote"])} if reworded else {}))
            summary = a["summary"]
            if good and (stray := unsupported_numbers(summary, quoted, given) or wrong_wait(summary, quoted)):
                problems.append(f"the summary for {a['policy']} uses {', '.join(stray)}, which no checked quote contains")
                summary = ""
            verdict = a["verdict"]
            if good and says_too_long(summary, state["question"]):
                longest = max(n for *_, n in days_between(state["question"]))
                problems.append(f"the summary for {a['policy']} says more time has passed than the dates allow. They are at most {longest} days apart")
                verdict = summary = ""
            waits = next((w for source in cited if (w := between_two_waits(state["question"], source["text"]))), None)
            if good and (settled := settled_by_dates(index, state, {**a, "claims": good}, cited)):
                a, good, verdict, summary = settled, settled["claims"], settled["verdict"], settled["summary"]
                if not verdict:
                    problems.append(f"{a['policy']}: the wait is over for this customer, so give what is paid now and its limit, each as a claim of its own")
            if waits and not a["check"]:
                held, short, long = waits
                problems.append(f"{a['policy']}: the customer has been insured for {held} months, and the clause gives a wait of {short} months for some "
                                f"policies and {long} months for others. The question doesn't say which is theirs, so the verdict is \"{DEPENDS}\": put "
                                "what to check and both outcomes in depends_on, and quote the words for each wait")
                verdict = summary = ""
            if good and verdict == "covered" and not any(c["kind"] == "benefit" for c in good):
                problems.append(f"the verdict for {a['policy']} is covered, but no benefit claim cites a clause that pays for it")
                verdict = summary = ""
            if not (months_insured(state["question"]) or says_how_long_insured(state["question"]) or mentions_earlier_cover(state["question"])
                    or days_insured(state["question"], index.policies) is not None):
                if says_the_wait_is_over(summary) or any(says_the_wait_is_over(c["statement"]) for c in good):
                    problems.append(f"{a['policy']}: the customer has not said how long they have had this policy, so the wait can't be called over. "
                                    "How long they have had an illness does not count. Say when it will be covered instead")
                    good, verdict, summary = [c for c in good if not says_the_wait_is_over(c["statement"])], "", ""
            skipped = skipped_waits(index, a["policy"], state["question"], cited) if good and (verdict.startswith("covered") or verdict == DEPENDS) else []
            for wait in skipped:
                problems.append(f"{a['policy']}: the customer has had the policy for only {(days_held(state['question'], index.policies) or (0, 0))[1]:.0f} days, so this wait is still "
                                f"running: \"{wait_in_its_words(wait)}\" ({wait['id']}). If what they were treated for is an illness it lists, by this or any other name, the verdict is "
                                "\"not covered\". Either way, give this wait a claim of its own")
                verdict = summary = ""
            open_ended = good and verdict == DEPENDS and not a["check"] and not asks_only_an_amount(state["question"])
            is_paid = any(c["kind"] in ("benefit", "limit") for c in good)  # a limit on what is paid also says that it is paid
            if open_ended and state["rewrites"] and is_paid and not any(turns_on_a_choice(c["quote"]) for c in good):
                verdict = "covered with conditions"  # asked twice for a second outcome and none came, so only the amount is open
            elif open_ended:
                problems.append(f"the verdict for {a['policy']} is that it depends. If a fact the customer hasn't given decides whether it is paid, put "
                                "what to check and both outcomes in depends_on. If only the amount differs, or the question already gives the facts, "
                                "the verdict is \"covered with conditions\"")
            if good and a["overruled"] and not waits:
                problems.append(f"{a['policy']}: this is excluded by default, and the answer doesn't show that the exception applies to this customer. "
                                "If the question itself gives facts that meet the exception, keep your verdict and copy those words into "
                                "exception_words. Otherwise the verdict is \"not covered\": start the summary with that, and give the exception as a "
                                "claim of its own. Keep your other claims, such as a waiting period, either way")
            if good and hollow(a):
                problems.append(f"both outcomes for {a['policy']} give the same reason, so they do not show what the open fact changes")
            if good and (stray := unsupported_numbers(a["check"], " ".join(c["quote"] for c in good), given)):
                problems.append(f"what to check for {a['policy']} uses {', '.join(stray)}, which no checked quote contains")
            draft.append({**a, "claims": good, "verdict": verdict, "summary": summary, "skipped": [w["id"] for w in skipped]})
        worked_out = [a["policy"] for a in draft if a.get("both_waits")]
        # these outcomes come from the page itself, so what the model got wrong about that wait no longer matters
        still = [[f for f in fs if not (f["kind"] == "waiting period" and f["policy"] in worked_out)] for fs in (state["failed"], failed)]
        return {**after_check({**state, "failed": still[0]}, "verify", draft, still[1], problems), "worked_out": worked_out}

    def waits_to_weigh(state: State) -> dict[str, dict[str, str]]:
        found = {a["policy"]: open_facts_about_the_wait(state["question"], index, a["claims"], chosen_by_judge(state))
                 for a in state["draft"] if a["verdict"] != "not a coverage question"}
        return state["waits"] | {policy: changes for policy, changes in found.items() if changes}

    def read_wait(state: State, policy: str, changes: dict[str, str], excerpts: list[dict]) -> WaitFacts:
        """Ask once more, saying what was wrong, if a quote or number doesn't hold."""
        own = [e for e in excerpts if e["policy"] == policy]
        def ask(problem: str | None) -> WaitFacts:
            facts = with_sentence(backend.read_wait(state["question"], list(changes), own, problem), changes)
            return facts.model_copy(update={"wait_chunk_id": holder_of(facts.wait_quote, facts.wait_chunk_id, policy, state["evidence"])})
        facts = ask(None)
        if problem := misquoted(facts, policy, state["evidence"]) or misread(facts):
            facts = ask(problem)
        return trusted(facts, state["question"])

    def weigh_wait(state: State):
        draft, notes, problems = [], [], []
        waits = waits_to_weigh(state)
        excerpts = evidence_for_writer(state["relevant"], state["evidence"])
        for a in state["draft"]:
            if changes := waits.get(a["policy"]):
                facts = read_wait(state, a["policy"], changes, excerpts)
                worked_out = weighed_answer(a, facts, state["evidence"], index)
                if worked_out and worked_out["may_be_paid"] and not {"benefit", "limit"} & {c["kind"] for c in a["claims"]}:
                    problems.append(f"{a['policy']}: the wait may be over for this customer, so also give what is paid then and its limit, each as a claim "
                                    "of its own. Keep the claims about the wait")
                notes.append(f"{a['policy']}: {worked_out['verdict'] if worked_out else 'could not work it out, so the draft stands'}")
                a = worked_out or a
            draft.append(a)
        rewrite = bool(problems) and state["rewrites"] < 1
        # "waits" is kept, so a rewrite is weighed again even if it drops its claims about the wait
        return {"draft": draft, "problems": problems, "rewrite": rewrite, "rewrites": state["rewrites"] + rewrite, "waits": waits,
                "worked_out": state["worked_out"] + [a["policy"] for a in draft if "may_be_paid" in a],
                "trace": [_t("weigh_wait", "; ".join(notes) + (" -> asking what is paid after the wait" if rewrite else ""))]}

    def second_reader(state: State):
        answers = [a for a in state["draft"] if a["claims"]]
        if not answers:
            return {"rewrite": False, "trace": [_t("second_reader", "nothing to read")]}
        r = backend.second_read(with_days(state["question"]), answers)
        votes = iter(r.supported)
        failed, problems, draft = [], [], []
        for n, a in enumerate(answers):
            ok = [next(votes, False) for _ in a["claims"]]  # a missing reply counts as a no
            bad = [c for c, yes in zip(a["claims"], ok) if not yes]
            failed += bad
            problems += [f"second reader: \"{c['statement'][:120]}\" is not what the quote says" for c in bad]
            a = {**a, "claims": [{**c, "statement": c.get("shown", c["statement"])} for c, yes in zip(a["claims"], ok) if yes]}
            if r.summaries_ok[n:n + 1] != [True]:
                problems.append(f"second reader: the verdict or summary for {a['policy']} does not follow from the clauses")
                a |= {"summary": "", "verdict": ""}
            draft.append(a)
        problems += [f"reason: {x}" for x in r.reasons] if problems else []
        return after_check(state, "second_reader", draft, failed, problems)

    def after_check(state: State, node: str, draft: list[dict], failed: list[dict], problems: list[str]) -> dict:
        rewrite = bool(problems) and state["rewrites"] < 1
        msg = f"{sum(len(a['claims']) for a in draft)} claim(s) hold" + (f", {len(problems)} problem(s)" if problems else "")
        return {"draft": draft, "failed": carried_failures(failed, state["failed"], draft, index, chosen_by_judge(state)), "problems": problems, "rewrite": rewrite,
                "rewrites": state["rewrites"] + rewrite,
                "trace": [_t(node, msg + (" -> asking for a corrected answer" if rewrite else ""), problems=problems)]}

    def finalize(state: State):
        return {"final": compose(state, index)}

    def not_found(state: State):
        return {"final": compose_not_found(state, index), "trace": [_t("not_found", "stopping without an answer")]}

    def after_understand(state: State) -> str:
        return "plan" if state["targets"] and state["kind"] != "unrelated" else "not_found"

    def after_retrieve(state: State) -> str:
        # a later search that found nothing new can't change the judgement, so don't pay for another one
        return "judge" if state["round"] == 1 or state["new"] else after_judge(state)

    def after_judge(state: State) -> str:
        if state["pending"]:
            return "retrieve"
        return "write" if state["relevant"] else "not_found"

    g = StateGraph(State)
    g.add_node("retrieve", retrieve)
    if one_search:
        g.add_node("plan", plan_one_search)
        g.add_edge(START, "plan")
        g.add_conditional_edges("plan", lambda s: "retrieve" if s["targets"] else "not_found", ["retrieve", "not_found"])
        g.add_edge("retrieve", "write")
    else:
        g.add_node("understand", understand)
        g.add_node("plan", plan)
        g.add_node("judge", judge)
        g.add_edge(START, "understand")
        g.add_conditional_edges("understand", after_understand, ["plan", "not_found"])
        g.add_edge("plan", "retrieve")
        g.add_conditional_edges("retrieve", after_retrieve, ["judge", "write", "not_found"])
        g.add_conditional_edges("judge", after_judge, ["retrieve", "write", "not_found"])
    for name, fn in (("write", write), ("verify", verify), ("weigh_wait", weigh_wait), ("second_reader", second_reader), ("finalize", finalize), ("not_found", not_found)):
        g.add_node(name, fn)
    g.add_edge("write", "verify")
    g.add_conditional_edges("verify", lambda s: "write" if s["rewrite"] else "weigh_wait" if waits_to_weigh(s) else "second_reader",
                            ["write", "weigh_wait", "second_reader"])
    g.add_conditional_edges("weigh_wait", lambda s: "write" if s["rewrite"] else "second_reader", ["write", "second_reader"])
    g.add_conditional_edges("second_reader", lambda s: "write" if s["rewrite"] else "finalize", ["write", "finalize"])
    g.add_edge("finalize", END)
    g.add_edge("not_found", END)
    return g.compile()


def _question_search(question: str) -> dict:
    return {"policy": None, "facet": "question", "query": question, "k": 12}


def _empty_search() -> dict:
    return {"evidence": {}, "tried": [], "searched": [], "round": 0, "new": 0, "relevant": [], "unclear": {}, "failed": [], "waits": {}, "worked_out": [],
            "problems": [], "rewrites": 0, "rewrite": False}


def match_policies(index: PolicyIndex, named: list[str]) -> tuple[list[str], list[str]]:
    """(loaded policies to search, names we don't have). Naming none means all; an unknown name never does."""
    if not named:
        return index.policies, []
    matched = {n: index.resolve_policy(n) for n in named}
    return list(dict.fromkeys(p for p in matched.values() if p)), [n for n, p in matched.items() if not p]


def open_questions(policy: str, state: State, verdict: str, claims: list[dict], index: PolicyIndex) -> list[str]:
    """Checklist kinds worth telling the customer about. If it is permanently excluded, a wait, a limit or a benefit changes nothing."""
    unclear = [k for k in state["unclear"].get(policy, []) if not (k == "waiting period" and policy in state["worked_out"])]
    group = {kind: {index.by_id[c["chunk_id"]]["group"] for c in claims if (c["kind"] == "linked") == kind} for kind in (True, False)}
    if group[True] & group[False]:  # the answer shows the treatment on the list of the clause it cites, so the grader's doubt is settled
        unclear = [k for k in unclear if k not in ("waiting period", "exclusion")]
    if verdict == "not covered" and any(c["kind"] == "exclusion" for c in claims):
        return [k for k in unclear if k in ("exclusion", "definition")]
    return unclear


def unresolved_lines(policy: str, state: State, unclear: list[str]) -> list[str]:
    """What we couldn't confirm. Names the clause, but never repeats a statement that failed its check."""
    lines = []
    for f in state["failed"]:
        if f["policy"] == policy:
            e = state["evidence"].get(f["chunk_id"])
            where = f". Please read {e['clause']} on page {e['page_start']} yourself" if e and e["policy"] == policy else ""
            lines.append(f"{f['kind']}: my reading didn't match the policy text{where}")
    failed_kinds = {f["kind"] for f in state["failed"] if f["policy"] == policy}
    lines += [f"{kind}: I didn't find enough to be sure" for kind in unclear if kind not in failed_kinds]
    return list(dict.fromkeys(lines))


def _citation(claim: dict, e: dict) -> dict:
    pages = f"{e['page_start']}" if e["page_start"] == e["page_end"] else f"{e['page_start']}-{e['page_end']}"
    page = f"PDF p.{pages}"  # the number printed on the page can differ
    return {"policy": e["policy"], "kind": claim["kind"], "statement": claim["statement"], "quote": claim["quote"], "clause": e["clause"],
            "page": page, "page_start": e["page_start"], "page_end": e["page_end"], "source": e.get("source", ""),
            "clause_text": e["text"], "chunk_id": e["id"]}


def compose(state: State, index: PolicyIndex) -> dict:
    """Only checked claims reach the user. No checked claim -> no answer."""
    drafts = {a["policy"]: a for a in state["draft"]}
    answers = []
    for policy in state["targets"]:
        a = drafts.get(policy, {"verdict": "not found", "summary": "", "claims": []})
        claims = a["claims"]
        verdict = "not found"
        if claims:
            failed = [f["kind"] for f in state["failed"] if f["policy"] == policy]
            verdict = allowed_verdict(a["verdict"], failed, state["unclear"].get(policy, []))
        for wait in map(index.by_id.__getitem__, a.get("skipped", []) if claims else []):
            words = wait_in_its_words(wait)
            claims = [*claims, {"kind": "condition", "chunk_id": wait["id"], "quote": words, "statement": f"this wait is still running for you, {in_own_words(words)}"}]
        if hollow(a):
            verdict, claims = "", [c for c in claims if c["kind"] not in ("if yes", "if no")]
        if verdict == "not covered":
            claims = claims + policy_exceptions(index, claims, chosen_by_judge(state))
        if verdict.startswith("covered") or a.get("may_be_paid"):
            conditions = missing_conditions(index, claims + clauses_behind_rows(index, claims))
            claims = claims + conditions
            if verdict == "covered" and conditions:
                verdict = "covered with conditions"
        if verdict in ("covered", "covered with conditions", "not covered", DEPENDS):
            claims = claims + linked_clauses(index, state["question"], claims)
        # exceptions and conditions go right under the verdict, and linked lines go last
        claims = sorted(claims, key=lambda c: 2 if c["kind"] == "linked" else c["kind"] not in LABELS)
        cites = [_citation(c, index.by_id[c["chunk_id"]]) for c in claims]
        answers.append({"policy": policy, "verdict": verdict, "check": a.get("check", "") if verdict else "", "summary": a["summary"] if cites and verdict else "", "citations": cites,
                        "unresolved": unresolved_lines(policy, state, open_questions(policy, state, verdict, claims, index))})
    citations = [c for a in answers for c in a["citations"]]
    return {"found": bool(citations), "text": answer_text(answers, state["searched"], state["unknown"]), "policies": answers,
            "citations": citations, "silent": [a["policy"] for a in answers if not a["citations"]]}


def answer_text(answers: list[dict], searched: list[str], unknown: list[str]) -> str:
    lines, sources = [], []
    for a in answers:
        name = f"{a['policy']}: " if len(answers) > 1 else ""
        if a["citations"]:
            verdict = f"{a['verdict'].capitalize()}. " if a["verdict"] not in ("", "not a coverage question", "not found") else ""
            if opening := f"{name}{verdict}{a['summary']}".strip():
                lines.append(opening)
            if a["check"]:
                lines.append(f"- Check this: {a['check']}")
            for c in a["citations"]:
                sources.append(c)
                label = f"{LABELS[c['kind']]} ({c['clause'].split(' (')[0]}, {c['page']}): " if c["kind"] in LABELS else ""
                lines.append(f"- {label}{c['statement']} [{len(sources)}]")
        else:
            lines.append(f"{name}{NOT_FOUND} I searched for: {', '.join(searched)}. {SILENT}")
        if a["unresolved"]:
            lines += ["I couldn't confirm:"] + [f"- {u}" for u in a["unresolved"]]
        lines.append("")
    if sources:
        lines.append("Sources:")
    for n, c in enumerate(sources, 1):
        lines.append(f"[{n}] {c['policy']}, {c['page']}, {c['clause']}\n    \"{' '.join(c['quote'].split())}\"")
    if unknown:
        lines += ["", f"I don't have these policies, so they are not part of this answer: {', '.join(unknown)}."]
    return "\n".join(lines).strip()


def compose_not_found(state: State, index: PolicyIndex) -> dict:
    loaded = index.policies
    empty = {"found": False, "policies": [], "citations": [], "silent": state["targets"]}
    if state["kind"] == "unrelated":
        return {**empty, "text": f"{NOT_FOUND} I can only answer questions about these policies: {', '.join(loaded)}."}
    if not state["targets"]:
        return {**empty, "text": f"I don't have this policy: {', '.join(state['unknown'])}. Loaded: {', '.join(loaded)}."}
    return compose({**state, "draft": []}, index)


def run(graph, question: str, policies: list[str] | None = None, on_trace=None) -> dict:
    """Stream the graph so the trace prints live. Returns {final, trace, evidence}."""
    out: dict = {"trace": [], "evidence": {}}
    init: State = {"question": question, "policy_filter": policies or [], "trace": []}
    for update in graph.stream(init, stream_mode="updates", config={"recursion_limit": 40}):
        for _, delta in update.items():
            if not delta:
                continue
            for t in delta.get("trace", []):
                out["trace"].append(t)
                if on_trace:
                    on_trace(t)
            for key in ("evidence", "final", "targets"):
                if key in delta:
                    out[key] = delta[key]
    return out
