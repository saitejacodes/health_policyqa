"""Shared by the test files: two fictional policies and claims that cite them correctly."""
import functools
from datetime import date
from pathlib import Path

import pytest

from policyqa.index import PolicyIndex
from policyqa.ingest import ingest_dir, read_lines
from policyqa.schemas import Claim
from tests.make_fixtures import main as make_fixtures

ALPHA, BETA = "Alpha Demo Health", "Beta Demo Care"


@pytest.fixture(autouse=True)
def keyword_search_only(monkeypatch):
    """Tests run offline, so they never download the search model."""
    monkeypatch.setenv("POLICYQA_EMBEDDINGS", "off")


@pytest.fixture(autouse=True)
def the_same_day(monkeypatch):
    """A date without a year is read with today's date in mind, so the tests must not change as time passes."""
    monkeypatch.setattr("policyqa.dates.today", lambda: date(2026, 12, 27))


@pytest.fixture(scope="session")
def index(tmp_path_factory):
    d = tmp_path_factory.mktemp("p")
    make_fixtures(d)
    ingest_dir(d, d / "data")
    return PolicyIndex.load(d / "data")


def clause(index, policy, label, section=""):
    return next(c for c in index.chunks if c["policy"] == policy and c["label"] == label and section in c["clause"])


@pytest.fixture
def wait(index):
    return Claim(kind="waiting period", chunk_id=clause(index, ALPHA, "Excl02")["id"],
                 quote="expiry of 24 months of continuous coverage", statement="Not until 24 months have passed.")


@pytest.fixture
def benefit(index):
    c = next(c for c, _ in index.search("cataract benefit covered", k=4, policy=ALPHA) if c["label"] != "Excl02")
    quote = " ".join(c["text"].split())[:60]
    return Claim(kind="benefit", chunk_id=c["id"], quote=quote, statement="Hospital treatment is paid for.")


@functools.lru_cache(1)
def bajaj_lines():
    """The real policy is slow to read, so the tests that need it share one reading."""
    return read_lines(Path("policies/bajaj.pdf"))
