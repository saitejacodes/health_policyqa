"""The web page, driven the way a visitor would use it, with a scripted model."""
import json
from pathlib import Path

import pymupdf
import pytest

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest

from policyqa.llm import LLMError
from policyqa.schemas import Claim, Draft, PolicyDraft, Understanding
from tests.test_agent import Script
from tests.test_runs import Meter

APP = str(Path("app.py").resolve())
FILES = [(f"{n}.pdf", Path(f"tests/fixtures/{n}.pdf").read_bytes(), "application/pdf") for n in ("Alpha Demo Health", "Beta Demo Care")]


def answer(evidence):
    """Each policy's cataract wait, quoted from what the page's own search found."""
    drafts = []
    for policy in dict.fromkeys(e["policy"] for e in evidence):
        e = next(e for e in evidence if e["policy"] == policy)
        drafts.append(PolicyDraft(policy=policy, verdict="not covered", summary="Not in the first year.", claims=[
            Claim(kind="waiting period", chunk_id=e["id"], quote=" ".join(e["text"].split()[:8]), statement="There is a waiting period.")]))
    return Draft(policies=drafts)


def broken(*args):
    raise LLMError("Gemini's daily limit was reached. Try again tomorrow")


@pytest.fixture
def page(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)

    def start(files=FILES, **changes):
        def backend(*args, **kwargs):
            script = Script([answer], policies=[], query="cataract waiting period")
            script.llm = Meter()
            for name, fn in changes.items():
                setattr(script, name, fn)
            return script
        monkeypatch.setattr("policyqa.backends.get_backend", backend)
        at = AppTest.from_file(APP, default_timeout=60).run()
        return at.file_uploader[0].set_value(files).run() if files else at
    return start


def shown(at):
    parts = [*at.markdown, *at.caption, *at.error, *at.warning, *at.info]
    return "\n".join(str(p.value) for p in parts).replace("\\", "")


def test_an_answer_shows_both_policies_the_steps_and_the_cost(page, tmp_path):
    at = page().chat_input[0].set_value("Is cataract covered in the first year?").run()
    text = shown(at)
    assert not at.exception and "Alpha Demo Health" in text and "Beta Demo Care" in text
    assert text.count("There is a waiting period.") == 2 and "Second reader" in text and "1 model calls" in text
    (graph,) = at.get("graphviz_chart")
    assert "Final answer" in graph.proto.spec and ". Final answer" in graph.proto.spec and "Say it wasn't found" in graph.proto.spec
    kept = json.loads((tmp_path / ".policyqa/runs.jsonl").read_text())
    assert kept["outcome"] == "answered" and "cataract" not in json.dumps(kept).lower()


def test_when_the_model_is_down_the_page_shows_clauses_and_no_verdict(page):
    at = page(write=broken).chat_input[0].set_value("Is cataract covered?").run()
    text = shown(at)
    assert not at.exception and "daily limit" in text and "This is not an answer" in text and "Verdict" not in text


def test_a_long_question_is_refused_and_a_fault_shows_no_internal_details(page):
    at = page().chat_input[0].set_value("x" * 501).run()
    assert "under 500 characters" in shown(at) and not at.exception

    def bug(*args):
        raise KeyError("secret detail")
    at = page(judge=bug).chat_input[0].set_value("Is cataract covered?").run()
    assert "secret detail" not in shown(at) and not at.exception and "This is not an answer" in shown(at)


def test_one_visit_has_a_question_limit_and_the_next_visit_starts_fresh(page):
    at = page()
    at.session_state["asked"] = 30
    at = at.chat_input[0].set_value("Is cataract covered?").run()
    assert "which is the limit" in shown(at) and "Verdict" not in shown(at)
    assert "Verdict" in shown(page().chat_input[0].set_value("Is cataract covered?").run())


def test_one_visitor_never_sees_another_visitors_policy(page):
    first = page(files=FILES[:1])
    second = page(files=FILES[1:])
    assert "Alpha Demo Health" in shown(first) and "Beta" not in shown(first)
    assert "Beta Demo Care" in shown(second) and "Alpha" not in shown(second)


def test_a_file_that_is_not_a_pdf_is_explained(page):
    at = page(files=[("fake.pdf", b"<html>blocked</html>", "application/pdf")])
    assert not at.exception and "fake" in shown(at) and not at.chat_input


def test_a_badly_read_policy_is_pointed_out_at_upload_and_beside_its_answer(page, monkeypatch):
    from policyqa.health import Health
    real = __import__("policyqa.uploads", fromlist=["read_uploads"]).read_uploads

    def one_bad(*args):
        index, notes, health = real(*args)
        return index, notes, {**health, "Alpha Demo Health": Health("unreadable", ["Only 1 of the 18 exclusion codes became a clause"]),
                              "Beta Demo Care": Health("good", [])}
    monkeypatch.setattr("policyqa.uploads.read_uploads", one_bad)
    __import__("streamlit").cache_resource.clear()  # an earlier test uploaded the same files
    at = page()
    assert "Alpha Demo Health" in shown(at) and "couldn't read this PDF properly" in shown(at) and "Only 1 of the 18" in shown(at)
    at = at.chat_input[0].set_value("Is cataract covered in the first year?").run()
    assert shown(at).count("may be wrong or incomplete") == 2  # once at the top, once on that policy's card, none on the good one


QUESTION = "Is cataract covered in the first year?"


def answered(at):
    """The policies that got a card of their own."""
    return [m.value.strip("*") for m in at.markdown if m.value.startswith("**") and m.value.endswith("**")]


def rename(at, *names):
    for box, name in zip(at.text_input, names, strict=True):
        box.set_value(name)
    return next(b for b in at.button if b.label == "Use these names").click().run()


def test_every_policy_is_chosen_at_the_start_and_only_the_chosen_ones_are_asked_about(page):
    at = page()
    assert at.multiselect[0].value == ["Alpha Demo Health", "Beta Demo Care"]
    at = at.multiselect[0].set_value(["Beta Demo Care"]).run()
    assert answered(at.chat_input[0].set_value(QUESTION).run()) == ["Beta Demo Care"]


def test_with_every_policy_chosen_a_question_can_still_name_just_one(page):
    def names_alpha(*args):
        return Understanding(kind="coverage", policies_named=["Alpha Demo Health"], sub_queries=[])
    assert answered(page(understand=names_alpha).chat_input[0].set_value(QUESTION).run()) == ["Alpha Demo Health"]


def test_with_no_policy_chosen_the_page_says_what_to_do_and_takes_no_question(page):
    at = page().multiselect[0].set_value([]).run()
    assert "Choose at least one policy" in shown(at) and not at.exception
    assert not at.chat_input and not any("cataract" in b.label for b in at.button)


def test_a_corrected_name_is_used_in_the_answer_and_in_what_it_cites(page):
    cited = []

    def write(question, targets, evidence, feedback):
        cited.extend(e["policy"] for e in evidence)
        return answer(evidence)
    at = page(write=write)
    assert [box.value for box in at.text_input] == ["Alpha Demo Health", "Beta Demo Care"]
    at = rename(at, "Alpha Care Plus", "Beta Demo Care")
    assert at.multiselect[0].value == ["Alpha Care Plus", "Beta Demo Care"]
    at = at.chat_input[0].set_value(QUESTION).run()
    assert answered(at) == ["Alpha Care Plus", "Beta Demo Care"] and set(cited) == {"Alpha Care Plus", "Beta Demo Care"}
    assert not at.exception and not any("Alpha Demo Health" in str(m.value) for m in at.markdown)


def test_a_corrected_name_stays_with_its_visitor_and_an_empty_one_goes_back_to_the_files(page):
    at = rename(page(), "Mine", "Beta Demo Care")
    assert at.multiselect[0].value == ["Beta Demo Care", "Mine"]
    assert page().multiselect[0].value == ["Alpha Demo Health", "Beta Demo Care"]
    assert rename(at, "", "Beta Demo Care").multiselect[0].value == ["Alpha Demo Health", "Beta Demo Care"]


def test_a_pdf_that_is_not_a_health_policy_loads_with_a_warning_not_to_trust_it(page):
    doc = pymupdf.open()
    doc.new_page().insert_text((50, 60), ["Electricity bill for October", *[f"Meter reading {n}: 4{n} units used, Rs 3{n}0 to pay" for n in range(20)]])
    at = page(files=[("Electricity bill.pdf", doc.tobytes(), "application/pdf")])
    (warning,) = at.error
    assert "Electricity bill" in warning.value and "Is this a policy wording?" in warning.value and "Don't trust answers from it" in warning.value
    assert at.chat_input and not at.exception


def test_the_page_says_that_each_question_stands_alone(page):
    assert "Each question stands alone, so ask it in full." in shown(page())
