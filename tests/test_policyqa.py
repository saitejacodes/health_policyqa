"""Offline tests. The LLM is scripted, so these prove the machinery, not the model's judgement."""
import json
from pathlib import Path

import pymupdf
import pytest

from policyqa.backends import LangChainBackend
from policyqa.index import PolicyIndex
from policyqa.ingest import Line, chunk_policy, read_lines
from policyqa.attack import run_attack
from policyqa.proof import locate, render_proof
from policyqa.schemas import Draft
from policyqa.verify import claim_problem, quote_in_text, unsupported_numbers, verify_claims
from tests.conftest import ALPHA, BETA, clause

def lines(*texts):
    return [Line(1, 50, 100 + 12 * n, t) for n, t in enumerate(texts)]


# ---------------------------------------------------------------- parsing
def test_list_items_stay_with_their_waiting_period(index):
    for pol in (ALPHA, BETA):
        c = clause(index, pol, "Excl02")
        assert "Cataract" in c["text"] and "expiry" in c["text"]


def test_clause_after_nested_list_is_not_swallowed(index):
    assert "30 days" in clause(index, ALPHA, "Excl03")["text"]
    assert "30 days" in clause(index, BETA, "Excl03")["text"]


def test_pages_and_sections(index):
    c = clause(index, ALPHA, "Excl02")
    assert c["page_start"] == 3 and c["clause"].startswith("Section C, Excl02")


def test_same_number_in_two_sections_gives_two_citations(index):
    ones = {c["clause"] for c in index.chunks if c["policy"] == BETA and c["label"] == "1"}
    assert len(ones) == 3


def test_dotted_clauses_and_amounts():
    page = lines("4.2 Specific Waiting Period", "Excluded for 24 months:", "1. Cataract", "2. Hernia", "2.5 lakh is the cap.",
              "4.3 Next Clause", "Other text goes here.")
    ch = chunk_policy("P", page)
    assert [c.label for c in ch] == ["4.2", "4.3"]
    assert "Hernia" in ch[0].text and "2.5 lakh" in ch[0].text


def test_statute_reference_is_not_a_heading():
    ch = chunk_policy("P", lines("1. Fraud", "This is governed by", "Section 45 of the Insurance Act as amended."))
    assert len(ch) == 1


def test_long_clause_parts_find_each_other():
    body = ["1. Waiting period Code- Excl 02", "Excluded for 24 months of continuous coverage."] + ["filler words here " * 5] * 25 + ["Cataract"]
    ch = [c.__dict__ for c in chunk_policy("P", lines(*body))]
    assert len(ch) > 1
    linked = PolicyIndex(ch).follow_refs(ch[-1])
    assert any("24 months" in c["text"] for c, _ in linked)


def test_policy_names_with_same_prefix_do_not_collide():
    page = lines("1. Clause one", "Some body text here.")
    a, b = chunk_policy("Very Long Insurance Policy Name Gold", page), chunk_policy("Very Long Insurance Policy Name Silver", page)
    assert a[0].id != b[0].id


def test_scanned_pdf_is_reported(tmp_path):
    d = pymupdf.open(); d.new_page(); d.save(tmp_path / "scan.pdf")
    with pytest.raises(ValueError, match="selectable"):
        read_lines(tmp_path / "scan.pdf")


# ---------------------------------------------------------------- verification
def test_quote_matching():
    assert quote_in_text("until the expiry of 24 months", "until the\nexpiry  of 24 months of")
    assert not quote_in_text("until the expiry of 12 months", "until the expiry of 24 months")


def test_a_quote_cannot_skip_words():
    """"..." could hide the word that changes the meaning."""
    assert not quote_in_text("cataract surgery is ... covered under this policy", "cataract surgery is not covered under this policy")


def test_numbers_must_come_from_the_quote():
    assert unsupported_numbers("You wait 48 months.", "expiry of 24 months") == ["48"]
    assert unsupported_numbers("You wait 2 years.", "expiry of 24 months") == []
    assert unsupported_numbers("Up to Rs 40000", "up to Rs. 40,000 per eye") == []


def test_claim_on_wrong_policy_rejected(index):
    c = clause(index, ALPHA, "Excl02")
    good, bad = verify_claims([dict(policy=BETA, chunk_id=c["id"], quote="expiry of 24 months", statement="x")], {c["id"]: c})
    assert not good and "belongs to" in bad[0]


WAITING = dict(id="w", policy=ALPHA, label="Excl02", clause="Section D, Excl02 (Specified disease Waiting Period)", heading="Section D EXCLUSIONS > Waiting Period",
               text="Listed treatments are excluded until 24 months pass. 31. Correction of eye sight with refractive error of 7.5 or more")


@pytest.mark.parametrize("statement, ok", [
    ("The policy excludes eye surgery when the refractive error is 7.5 or more.", False),
    ("Eye surgery is not covered unless the error is 7.5 or more.", False),
    ("Eye surgery for an error of 7.5 or more is excluded until the waiting period ends.", True),
    ("Eye surgery for an error of 7.5 or more is not covered in the first two years.", True),
    ("Eye surgery for an error of 7.5 or more is on the list.", True)])
def test_a_wait_must_not_be_stated_as_a_permanent_exclusion(statement, ok):
    """Found in a real run: a clause that only delays cover was reported as never covered."""
    claim = dict(policy=ALPHA, chunk_id="w", quote="Correction of eye sight with refractive error of 7.5 or more", statement=statement)
    problem = claim_problem(claim, {"w": WAITING})
    assert (problem is None) == ok and (ok or "waiting period" in problem)


def test_a_permanent_exclusion_can_be_stated_plainly():
    clause_ = {**WAITING, "label": "Excl15", "clause": "Section D, Excl15 (Refractive Error)", "heading": "Section D EXCLUSIONS > Refractive Error"}
    claim = dict(policy=ALPHA, chunk_id="w", quote="Correction of eye sight with refractive error of 7.5 or more", statement="Eye surgery is excluded.")
    assert claim_problem(claim, {"w": clause_}) is None


# ---------------------------------------------------------------- finding and proving
def test_reference_to_annexure_is_followed(index):
    source = next(c for c, _ in index.search("day care procedures payment", k=1, policy=ALPHA))
    assert any("40,000" in c["text"] for c, _ in index.follow_refs(source))


def test_attacks_code_can_stop_are_all_stopped(index):
    res = run_attack(index)
    assert res["correct"][0] == 0 and res["correct"][1] > 20
    for kind in ("wrong number", "altered quote", "wrong policy", "wrong clause"):
        assert res[kind][0] == res[kind][1] > 5, kind


def test_proof_finds_the_right_page_and_draws_on_it(index):
    c = clause(index, ALPHA, "Excl02")
    pdf = open(c["source"], "rb").read()
    png, page = render_proof(pdf, 1, 5, "expiry of 24 months of continuous coverage")
    assert page == 3
    pix = pymupdf.Pixmap(png)
    assert any(pix.pixel(x, y)[2] < 120 and pix.pixel(x, y)[0] > 200 for x in range(0, pix.width, 4) for y in range(0, pix.height, 2))
    assert render_proof(pdf, 1, 5, "zebra quantum banana sandwich") is None


def test_repeated_sentence_is_highlighted_in_the_cited_clause(index):
    """Excl01 and Excl02 share a sentence in Beta. The highlight must follow the citation."""
    quote = "excluded until the expiry of the number of months opted by you, as specified"
    a, b = clause(index, BETA, "Excl01"), clause(index, BETA, "Excl02")
    with pymupdf.open(a["source"]) as doc:
        y1 = locate(doc, 3, 3, quote, a["text"])[1][0].y0
        y2 = locate(doc, 3, 3, quote, b["text"])[1][0].y0
        assert y2 - y1 > 20  # Excl02 sits lower on the page
        assert locate(doc, 3, 3, quote)[1][0].y0 == y1  # without the clause text it would land on Excl01


# ---------------------------------------------------------------- LangChain adapter
class RecordingLLM:
    def __init__(self, reply):
        self.reply, self.prompts = reply, []

    def ask(self, schema, system, user):
        self.prompts.append(user)
        return self.reply


def test_model_is_shown_the_chunk_ids_it_must_cite(index):
    llm = RecordingLLM(Draft(policies=[]))
    c = clause(index, ALPHA, "Excl02")
    LangChainBackend(llm).write("q", [ALPHA], [c], None)
    assert c["id"] in llm.prompts[0]


def test_model_is_shown_the_section_title(index):
    """Found in a real run: a clause listing dental implants is only an exclusion because its section is called "Exclusions"."""
    c = clause(index, ALPHA, "Excl02")
    title = c["heading"].split(" > ")[0]
    assert "xclusion" in title.lower() or "wait" in title.lower()
    writer, reader = RecordingLLM(Draft(policies=[])), RecordingLLM(None)
    LangChainBackend(writer).write("q", [ALPHA], [c], None)
    claim = {**c, "chunk_id": c["id"], "quote": "x", "statement": "y"}
    LangChainBackend(reader).second_read("q", [{"policy": ALPHA, "verdict": "", "summary": "", "claims": [claim]}])
    assert title in writer.prompts[0] and title in reader.prompts[0]


def test_eval_files_are_valid():
    for f in ("demo_questions", "real_policies"):
        for item in json.loads(Path(f"eval/{f}.json").read_text(encoding="utf-8")):
            assert item["expect"] in ("answer", "abstain")
