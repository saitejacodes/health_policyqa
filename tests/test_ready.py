"""The policies the page opens with: they were read in advance, so a visitor can ask at once."""
import json
import re
import shutil
from pathlib import Path

import pytest

pytest.importorskip("streamlit")
import streamlit

from policies.make_ready import make_ready
from policyqa.index import PolicyIndex
from policyqa.proof import render_proof
from tests.test_app import FILES, QUESTION, answered, page, shown  # noqa: F401  (page is a fixture)

READY = Path("policies/ready").resolve()
ALPHA, BETA = "Alpha Demo Health", "Beta Demo Care"


@pytest.fixture
def ready_alpha(page, tmp_path):  # noqa: F811
    """A page that opens with the fictional Alpha policy."""
    (tmp_path / "policies").mkdir()
    (tmp_path / "policies" / f"{ALPHA}.pdf").write_bytes(FILES[0][1])
    make_ready(tmp_path / "policies")
    streamlit.cache_resource.clear()
    yield page
    streamlit.cache_resource.clear()


def every_quote_is_a_picture(at):
    """The page falls back to plain quoted text ("> ...") when it can't highlight a quote on its PDF page."""
    return bool(at.get("image")) and not any(m.value.startswith(">") for m in at.markdown)


def test_a_ready_policy_can_be_asked_about_without_an_upload(ready_alpha):
    at = ready_alpha(files=[])
    assert f"{ALPHA}** (read cleanly)" in shown(at) and "to begin" not in shown(at)
    assert not at.text_input  # there is no uploaded name to correct
    at = at.chat_input[0].set_value(QUESTION).run()
    assert not at.exception and answered(at) == [ALPHA]
    assert at.get("graphviz_chart") and every_quote_is_a_picture(at)


def test_an_upload_joins_the_ready_policies_and_is_asked_first(ready_alpha):
    at = ready_alpha(files=FILES[1:])
    assert at.multiselect[0].options == [ALPHA, BETA] and at.multiselect[0].value == [BETA]
    assert answered(at.chat_input[0].set_value(QUESTION).run()) == [BETA]
    at = at.multiselect[0].set_value([ALPHA, BETA]).run().chat_input[0].set_value(QUESTION).run()
    assert not at.exception and answered(at) == [ALPHA, BETA] and every_quote_is_a_picture(at)


def test_an_upload_with_the_name_of_a_ready_policy_gets_its_own_name(ready_alpha):
    at = ready_alpha(files=FILES[:1])
    assert at.multiselect[0].options == [ALPHA, f"{ALPHA} 2"] and at.multiselect[0].value == [f"{ALPHA} 2"]


def test_an_upload_beside_the_ready_policies_stays_with_its_visitor(ready_alpha):
    ready_alpha(files=FILES[1:])
    assert BETA not in shown(ready_alpha(files=[])) and ready_alpha(files=[]).multiselect[0].options == [ALPHA]


def test_ready_files_do_not_say_whose_computer_made_them(tmp_path):
    shutil.copy2("tests/fixtures/Alpha Demo Health.pdf", tmp_path / "alpha.pdf")
    make_ready(tmp_path)
    assert {json.loads(line)["source"] for line in (tmp_path / "ready/chunks.jsonl").read_text().split("\n")} == {"alpha.pdf"}
    assert str(tmp_path) not in (tmp_path / "ready/chunks.jsonl").read_text() + (tmp_path / "ready/health.json").read_text()


def test_the_three_policies_in_the_repository_open_without_being_read_or_embedded_again(monkeypatch):
    monkeypatch.delenv("POLICYQA_EMBEDDINGS", raising=False)  # the vectors were saved with the usual setting

    class SavedOnly:
        def embed_documents(self, texts):
            raise AssertionError("the saved vectors don't fit the saved text. Run: python policies/make_ready.py")
    index = PolicyIndex.load(READY, SavedOnly())
    assert index.policies == ["Bajaj My Health Care", "ICICI Complete Health", "Star Health Assure"]
    assert index.vecs.shape[0] == len(index.chunks)
    assert {h["verdict"] for h in json.loads((READY / "health.json").read_text()).values()} == {"good"}


@pytest.mark.parametrize("pdf, words", [("bajaj.pdf", "Any dental treatment that comprises of cosmetic surgery"),
                                        ("icici.pdf", "unless necessitated by an Accident or required intra-operatively"),
                                        ("star.pdf", "Dental implants are not payable")])
def test_a_quote_from_each_ready_policy_is_highlighted_on_its_page(pdf, words):
    chunks = [json.loads(line) for line in (READY / "chunks.jsonl").read_text(encoding="utf-8").split("\n")]
    c = next(c for c in chunks if c["source"] == pdf and words in re.sub(r"\s+", " ", c["text"]))
    assert render_proof((READY / pdf).read_bytes(), c["page_start"], c["page_end"], words, c["text"])
