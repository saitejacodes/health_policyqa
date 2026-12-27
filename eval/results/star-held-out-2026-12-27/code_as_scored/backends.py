"""The model's four jobs in the graph: understand, judge, write and read again."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Protocol

from . import prompts
from .llm import LLM, LLMError
from .schemas import Draft, Judgement, Review, Understanding, WaitReading


class Backend(Protocol):
    def understand(self, question: str, policies: list[str]) -> Understanding: ...
    def judge(self, question: str, kinds: list[str], targets: list[str], evidence: list[dict], tried: list[str]) -> Judgement: ...
    def write(self, question: str, targets: list[str], evidence: list[dict], feedback: str | None) -> Draft: ...
    def read_wait(self, question: str, changes: list[str], evidence: list[dict], feedback: str | None) -> WaitReading: ...
    def second_read(self, question: str, answers: list[dict]) -> Review: ...


def place(e: dict) -> str:
    """Citation plus section title. A clause that only lists treatments is an exclusion because of the title above it."""
    return f"{e['clause']} | in: {e['heading'].split(' > ')[0]}"


def render_evidence(evidence: list[dict], limit_chars: int = 1500) -> str:
    return "\n\n".join(
        f"[chunk_id: {e['id']}] policy: {e['policy']} | pdf page {e['page_start']} | {place(e)}\n{e['text'][:limit_chars]}{_wait_note(e)}"
        for e in evidence)


def _wait_note(e: dict) -> str:
    if not e.get("changes"):
        return ""
    return (f"\n(Note: this excerpt changes a waiting period: \"{' '.join(e['changes'])}\" If your answer relies on that wait, work out "
            "the result with and without this for the time asked about. If it is about how this policy was bought or an option in it, use depends_on. "
            "Otherwise cite it as an exception.)")


class LangChainBackend:
    def __init__(self, llm: LLM):
        self.llm = llm

    def understand(self, question, policies):
        return self.llm.ask(Understanding, prompts.UNDERSTAND, "Loaded policies:\n- " + "\n- ".join(policies) + f"\n\nQuestion: {question}")

    def judge(self, question, kinds, targets, evidence, tried):
        user = (f"Question: {question}\nPolicies: {', '.join(targets)}\nKinds to judge for each policy: {', '.join(kinds)}\n"
                "Searches already tried:\n- " + "\n- ".join(tried) + f"\n\nExcerpts:\n{render_evidence(evidence)}")
        return self.llm.ask(Judgement, prompts.JUDGE, user)

    def write(self, question, targets, evidence, feedback):
        user = (f"Question: {question}\nTarget policies: {', '.join(targets)}\n\n"
                f"Excerpts:\n{render_evidence(evidence)}")
        if feedback:
            user += f"\n\nYour previous answer had these problems. Fix them, and keep every condition that applies:\n{feedback}"
        return self.llm.ask(Draft, prompts.WRITE, user)

    def read_wait(self, question, changes, evidence, feedback):
        user = (f"Question: {question}\n\nSentences that change a wait:\n" + "\n".join(f"{n}. {c}" for n, c in enumerate(changes, 1))
                + f"\n\nExcerpts:\n{render_evidence(evidence)}")
        if feedback:
            user += f"\n\nYour previous reading had this problem. Fix it:\n{feedback}"
        return self.llm.ask(WaitReading, prompts.READ_WAIT, user)

    def second_read(self, question, answers):
        # the clause text once per clause: a quoted list item means little without the rule above the list
        clauses = {c["chunk_id"]: f"[{place(c)}]\n{c['text'][:1500]}" for a in answers for c in a["claims"]}
        parts, n = ["Clauses the quotes come from:\n" + "\n\n".join(clauses.values())], 0
        for a in answers:
            verdict = "(none needed: the question asks for a number or a step)" if a["verdict"] == "not a coverage question" else a["verdict"]
            parts.append(f"Policy: {a['policy']}\nverdict: {verdict or '(none)'}\nsummary: {a['summary'] or '(none)'}")
            if a.get("exception_words"):
                parts.append(f"The customer's words that are said to meet the exception: \"{a['exception_words']}\"")
            for c in a["claims"]:
                n += 1
                beside = f"\nread with: {c['beside']}" if c.get("beside") else ""
                parts.append(f"Claim {n}\nclause: {c['clause']}\nquote: {c['quote']}{beside}\nstatement: {c.get('condition', '')}{c['statement']}")
        return self.llm.ask(Review, prompts.SECOND_READ, f"Question: {question or '(none)'}\n\n" + "\n\n".join(parts))


def get_backend(spec: str | None = None, cache_dir: Path | None = None) -> LangChainBackend:
    spec = spec or os.environ.get("POLICYQA_MODEL", "")
    if not spec:
        raise LLMError("No model is set. Copy .env.example to .env and fill in POLICYQA_MODEL and your key. "
                       "'search' and 'eval --retrieval-only' work without one")
    return LangChainBackend(LLM(spec, cache_dir))


class LocalEmbeddings:
    """An open-source embedding model that runs on this machine, so the policy text isn't sent anywhere."""

    def __init__(self, name: str):
        try:
            from fastembed import TextEmbedding
        except ImportError:
            raise SystemExit("Search by meaning needs one more package. Run: pip install -r requirements.txt") from None
        try:
            self.model = TextEmbedding(name)
        except Exception as e:  # the library raises many kinds of error when it can't download the model
            raise SystemExit(f"The search model {name} could not be loaded. Connect to the internet for its first download, "
                             "or set POLICYQA_EMBEDDINGS=off to search by keyword only") from e

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [v.tolist() for v in self.model.embed(texts)]

    def embed_query(self, text: str) -> list[float]:
        return next(iter(self.model.query_embed(text))).tolist()


def get_embeddings():
    """Keyword and meaning together found more on three insurers than keyword alone: see docs/RESEARCH.md."""
    spec = os.environ.get("POLICYQA_EMBEDDINGS") or "local:BAAI/bge-small-en-v1.5"
    if spec == "off":
        return None
    if spec.startswith("local:"):
        return LocalEmbeddings(spec.removeprefix("local:"))
    from langchain.embeddings import init_embeddings
    return init_embeddings(spec)
