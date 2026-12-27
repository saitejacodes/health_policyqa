"""Ask one question from start to finish: limits, a backup when the model fails, and a record of what happened.

The record never holds the question, the answer or a policy name, because a question can describe someone's health.
"""
from __future__ import annotations

import hashlib
import json
import os
import time
import uuid
import warnings
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol

from .graph import run
from .index import PolicyIndex
from .llm import Call, LLMError

MAX_QUESTION = 500  # characters. The longest question in our test sets is under 200
MAX_CALLS = 30  # requests for one question, retries included. The most we have seen is 9
MAX_SECONDS = 180  # checked before each request, so one slow reply can run past it by up to llm.TIMEOUT
BACKUP_CLAUSES = 6
LOG = "runs.jsonl"  # inside the data folder, which git ignores
NOT_AN_ANSWER = "This is not an answer. The model could not finish, so these are only the clauses that best match your words:"


class QuestionTooLong(ValueError):
    pass


class Connection(Protocol):
    """The parts of llm.LLM that a run needs."""
    spec: str

    def allow(self, calls: int, seconds: float) -> None: ...
    def take_calls(self) -> list[Call]: ...


@dataclass
class Finished:
    run_id: str
    calls: list[Call]
    result: dict = field(default_factory=dict)
    error: str = ""
    nearest: list[dict] = field(default_factory=list)

    @property
    def final(self) -> dict | None:
        return self.result.get("final")

    def text(self) -> str:
        if self.final:
            return self.final["text"]
        clauses = [f"{c['policy']}, {c['clause']}, PDF p.{c['page_start']}\n  {' '.join(c['text'].split())[:400]}" for c in self.nearest]
        return "\n\n".join([self.error, *([NOT_AN_ANSWER, *clauses] if clauses else [])])


def answer_question(graph, llm: Connection, index: PolicyIndex, question: str, policies: list[str] | None = None,
                    on_trace: Callable[[dict], None] | None = None, log: Path | None = None) -> Finished:
    if len(question) > MAX_QUESTION:
        raise QuestionTooLong(f"Please keep the question under {MAX_QUESTION} characters. This one has {len(question)}")
    started, steps = time.monotonic(), []

    def note(step: dict) -> None:
        steps.append({"step": step["node"], "at": round(time.monotonic() - started, 2)})
        if on_trace:
            on_trace(step)

    llm.take_calls()  # drop anything left from an earlier question
    llm.allow(MAX_CALLS, MAX_SECONDS)
    result, error, outcome = {}, "", ""
    try:
        result = run(graph, question, policies, on_trace=note)
        outcome = "answered" if result["final"]["found"] else "not found"
    except Exception as e:  # whatever breaks, the reader gets the clauses and the record gets the reason
        if os.environ.get("POLICYQA_DEBUG"):
            raise
        outcome = f"failed: {type(e).__name__}"
        error = str(e) if isinstance(e, LLMError) else "Something went wrong inside the program. Try asking in another way"
    done = Finished(uuid.uuid4().hex[:12], llm.take_calls(), result, error, nearest_clauses(index, question, policies) if error else [])
    if log:
        _keep(log, _record(done, llm.spec, outcome, steps, time.monotonic() - started))
    return done


def nearest_clauses(index: PolicyIndex, question: str, policies: list[str] | None) -> list[dict]:
    """The best matches by keyword search alone, shared fairly between the policies."""
    names = [p for p in (index.resolve_policy(n) for n in policies) if p] if policies else index.policies
    found = [[c for c, _ in index.search(question, k=3, policy=p)] for p in names]
    return [hits[n] for n in range(3) for hits in found if n < len(hits)][:BACKUP_CLAUSES]


def _fingerprint(pattern: str) -> str:
    """Which version of our files gave this answer."""
    files = sorted(Path(__file__).parent.glob(pattern))
    return hashlib.sha256(b"".join(f.read_bytes() for f in files)).hexdigest()[:12]


def _record(done: Finished, model: str, outcome: str, steps: list[dict], seconds: float) -> dict:
    paid = [c for c in done.calls if not c.cached]
    final = done.final or {"policies": [], "citations": []}
    return {"run": done.run_id, "at": datetime.now(UTC).isoformat(timespec="seconds"), "outcome": outcome, "model": model,
            "code": _fingerprint("*.py"), "prompts": _fingerprint("prompts.py"), "seconds": round(seconds, 1), "steps": steps,
            "model_calls": len(paid), "saved_replies": len(done.calls) - len(paid), "tokens_in": sum(c.tokens_in for c in paid),
            "tokens_out": sum(c.tokens_out for c in paid), "waited": round(sum(c.waited for c in paid), 1),
            "verdicts": [a["verdict"] or "withheld" for a in final["policies"]], "clauses": [c["chunk_id"] for c in final["citations"]]}


def _keep(log: Path, record: dict) -> None:
    try:
        log.parent.mkdir(parents=True, exist_ok=True)
        with log.open("a", encoding="utf-8") as f:
            f.write(json.dumps(record) + "\n")
    except OSError as e:  # a full disk must not cost the reader their answer
        warnings.warn(f"This run could not be recorded: {e.strerror}", stacklevel=2)


def recent_runs(log: Path, count: int) -> list[dict]:
    """Newest first. A line cut short by a crash is skipped."""
    runs = []
    for line in reversed(log.read_text(encoding="utf-8").splitlines() if log.exists() else []):
        try:
            runs.append(json.loads(line))
        except json.JSONDecodeError:
            continue
        if len(runs) == count:
            break
    return runs
