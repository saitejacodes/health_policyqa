"""The one place that talks to a language model: cache, rate-limit waits, token counts and readable errors.

Any LangChain provider works: set POLICYQA_MODEL="provider:model". Nothing outside this file knows which one is used.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, TypeVar

from langchain.chat_models import init_chat_model
from pydantic import BaseModel, ValidationError

KEYS = {"groq": "GROQ_API_KEY", "openai": "OPENAI_API_KEY", "anthropic": "ANTHROPIC_API_KEY", "google_genai": "GOOGLE_API_KEY"}
NAMES = {"openai": "OpenAI", "google_genai": "Gemini"}
PACKAGES = {"google_genai": "langchain-google-genai==4.6.1", "openai": "langchain-openai", "anthropic": "langchain-anthropic"}
STRICT_PROVIDERS = {"groq", "openai"}  # these can force the reply to match our schema exactly
MAX_TRIES = 5
MAX_WAIT = 90  # seconds. Per-minute limits clear within this; a longer wait means the daily limit is used up
TIMEOUT = 60  # seconds for one reply
SETTINGS: dict[str, Any] = {"temperature": 0}  # the same question should give the same answer

T = TypeVar("T", bound=BaseModel)


class LLMError(RuntimeError):
    """The model could not answer. The message says what to do next."""


@dataclass
class Call:
    step: str
    cached: bool
    tokens_in: int = 0
    tokens_out: int = 0
    waited: float = 0.0
    seconds: float = 0.0


@dataclass
class Refusal:
    """What went wrong, in one shape for every provider."""
    status: int | None = None
    retry_after: float | None = None  # seconds
    day_used_up: bool = False
    bad_key: bool = False
    offline: bool = False


@dataclass
class Allowance:
    """What one question may use, so that a slow or failing model can't keep it running."""
    calls: int
    seconds: float
    sent: int = 0
    started: float = field(default_factory=time.monotonic)

    def take(self, wait: float = 0.0) -> None:
        """Count one request that would be sent after this wait, or stop here."""
        if self.sent >= self.calls:
            raise LLMError(f"This question used its limit of {self.calls} model calls. Try a shorter question about one policy")
        if time.monotonic() - self.started + wait > self.seconds:
            raise LLMError(f"This question reached its limit of {self.seconds:.0f} seconds. The model is slow or busy, so try again in a few minutes")
        self.sent += 1


def read_refusal(error: BaseException) -> Refusal:
    """Providers wrap their errors differently, so look through the chain of causes for the status and the wait."""
    found = Refusal()
    cause: BaseException | None = error
    while cause is not None:
        status = getattr(cause, "status_code", None) or getattr(cause, "code", None)
        if isinstance(status, int):
            found.status = found.status or status
        headers = getattr(getattr(cause, "response", None), "headers", None) or {}
        if found.retry_after is None:
            found.retry_after = _seconds(headers.get("retry-after"))
        details = str(getattr(cause, "details", "") or "")  # only Google puts the reasons here
        if found.retry_after is None and (delay := re.search(r"'retryDelay': '([\d.]+)s'", details)):
            found.retry_after = float(delay.group(1))
        found.day_used_up |= bool(re.search(r"'quotaId': '\w*PerDay", details))
        found.bad_key |= "API_KEY_INVALID" in details
        found.offline |= any(c.__name__ in ("TransportError", "ConnectionError") for c in type(cause).__mro__)
        cause = cause.__cause__
    found.bad_key |= found.status in (401, 403)
    return found


def _seconds(value: str | None) -> float | None:
    return float(value) if value and value.replace(".", "", 1).isdigit() else None


def strict_schema(model: type[BaseModel]) -> dict[str, Any]:
    """The JSON schema with every field required and no extras allowed, which strict mode insists on."""

    def tighten(node: Any) -> Any:
        if isinstance(node, list):
            return [tighten(n) for n in node]
        if not isinstance(node, dict):
            return node
        out = {k: tighten(v) for k, v in node.items() if k != "default"}
        if "properties" in out:
            out |= {"required": list(out["properties"]), "additionalProperties": False}
        return out

    return tighten(model.model_json_schema())


class LLM:
    def __init__(self, spec: str, cache_dir: Path | None = None, sleep: Callable[[float], None] = time.sleep):
        self.spec, self.cache_dir, self.sleep = spec, cache_dir, sleep
        self.provider = spec.partition(":")[0]
        self.calls: list[Call] = []
        self.allowance: Allowance | None = None  # none for scoring runs, which are long on purpose
        key = KEYS.get(self.provider)
        if key and not os.environ.get(key):
            raise LLMError(f"{key} is not set. Copy .env.example to .env and put your key in the .env file")
        # we do the retries, so that waits are counted and limits are explained
        try:
            self.model = init_chat_model(spec, timeout=TIMEOUT, max_retries=0, **SETTINGS)
        except ImportError as e:
            package = PACKAGES.get(self.provider, f"langchain-{self.provider}")
            raise LLMError(f"{self.provider} needs one more package. Run: pip install {package}") from e

    def ask(self, schema: type[T], system: str, user: str) -> T:
        shape = strict_schema(schema)
        saved = self._saved_reply(shape, system, user)
        if saved and saved.exists():
            self.calls.append(Call(schema.__name__, cached=True))
            return schema.model_validate_json(saved.read_text(encoding="utf-8"))
        for _ in range(2):  # a model can return something unreadable once
            reply = self._send(schema.__name__, shape, system, user)
            try:
                answer = schema.model_validate(reply)
            except ValidationError:
                continue
            if saved:
                saved.parent.mkdir(parents=True, exist_ok=True)
                partial = saved.with_suffix(".part")  # so an interrupted run can't leave half a reply behind
                partial.write_text(answer.model_dump_json(), encoding="utf-8")
                partial.replace(saved)
            return answer
        raise LLMError(f"The model returned no valid {schema.__name__}. Try again, or use a model that supports structured output")

    def allow(self, calls: int, seconds: float) -> None:
        """Start a fresh allowance. Saved replies don't count towards it."""
        self.allowance = Allowance(calls, seconds)

    def take_calls(self) -> list[Call]:
        """The calls made since this was last asked."""
        calls, self.calls = self.calls, []
        return calls

    def _saved_reply(self, shape: dict, system: str, user: str) -> Path | None:
        if self.cache_dir is None:
            return None
        key = json.dumps([self.spec, SETTINGS, shape, system, user], sort_keys=True)
        return self.cache_dir / f"{hashlib.sha256(key.encode()).hexdigest()}.json"

    def _send(self, step: str, shape: dict, system: str, user: str) -> Any:
        strict = {"strict": True} if self.provider in STRICT_PROVIDERS else {}
        chain = self.model.with_structured_output(shape, method="json_schema", include_raw=True, **strict)
        if self.allowance:
            self.allowance.take()
        call = Call(step, cached=False)
        self.calls.append(call)
        for attempt in range(1, MAX_TRIES + 1):
            started = time.monotonic()
            try:
                out = chain.invoke([("system", system), ("human", user)])
            except Exception as e:  # each provider has its own error classes; anything we can't explain is raised again
                wait = self._wait_before_retry(e, attempt)
                if self.allowance:
                    self.allowance.take(wait)
                self.sleep(wait)
                call.waited += wait
                continue
            call.seconds += time.monotonic() - started
            usage = getattr(out["raw"], "usage_metadata", None) or {}
            call.tokens_in, call.tokens_out = usage.get("input_tokens", 0), usage.get("output_tokens", 0)
            return out["parsed"]
        raise AssertionError("unreachable: the last attempt either returns or raises")

    def _wait_before_retry(self, error: Exception, attempt: int) -> float:
        """Seconds to wait, or an LLMError if waiting won't help."""
        refusal = read_refusal(error)
        status = refusal.status
        name = NAMES.get(self.provider, self.provider.capitalize())
        kept = ". Answers already received are saved" if self.cache_dir else ""
        if status is None:
            if refusal.offline:
                raise LLMError(f"Couldn't reach {name}. Check your internet connection and try again") from error
            raise error
        if refusal.bad_key:
            raise LLMError(f"{name} rejected the key. Check {KEYS.get(self.provider, 'the API key')} in your .env file") from error
        if status == 413:
            raise LLMError(f"The request is too large for your {name} plan. Lower MAX_EVIDENCE_CHARS in graph.py, or ask about fewer policies") from error
        if status == 404:
            raise LLMError(f"{name} has no model called {self.spec.partition(':')[2]}. Check POLICYQA_MODEL in your .env file") from error
        if status != 429 and status < 500:
            raise LLMError(f"{name} refused the request ({status}): {error}") from error
        if refusal.day_used_up:  # the suggested wait can be seconds even when the day's allowance is gone
            raise LLMError(f"{name}'s daily limit was reached. Try again tomorrow, or use another model{kept}") from error
        wait = refusal.retry_after if refusal.retry_after is not None else float(2**attempt)
        reason = f"{name}'s rate limit was reached" if status == 429 else f"{name} is having problems ({status})"
        if wait > MAX_WAIT:
            raise LLMError(f"{reason}. Try again in about {round(wait / 60)} minutes{kept}") from error
        if attempt == MAX_TRIES:
            raise LLMError(f"{reason}, and {MAX_TRIES} tries failed. Wait a few minutes and run it again{kept}") from error
        return wait
