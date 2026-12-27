"""What the model must return at each step. Groq's strict mode forces replies into these shapes."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

Kind = Literal["benefit", "waiting period", "exclusion", "limit", "definition", "answer"]
ClaimKind = Literal["benefit", "waiting period", "exclusion", "exception", "limit", "definition", "answer"]
QuestionKind = Literal["coverage", "fact", "unrelated"]
Verdict = Literal["covered", "not covered", "covered with conditions", "depends on your policy schedule", "not found",
                  "not a coverage question"]


class SubQuery(BaseModel):
    facet: str = Field(description="What this search looks for, e.g. 'waiting period'")
    query: str = Field(description="Search query using words likely to appear in the policy text")


class Understanding(BaseModel):
    kind: QuestionKind = Field(description="coverage: is something paid for, when, or how much. fact: anything else a policy document "
                                           "might state. unrelated: not about health insurance")
    policies_named: list[str] = Field(description="Policies or insurers the question names, as written. Empty if it names none")
    sub_queries: list[SubQuery] = Field(description="1 to 3 searches that put the question in policy language")


class ChecklistItem(BaseModel):
    policy: str = Field(description="Exact policy name as given in the excerpts")
    kind: Kind
    status: Literal["found", "absent", "unclear"] = Field(
        description="found: an excerpt settles it. absent: searched, and nothing in the policy applies. unclear: needed, but not settled yet")
    chunk_ids: list[str] = Field(description="The excerpts that settle it or bear on it. Empty if none")
    missing: str = Field(description="For unclear items, what is still missing. Otherwise empty")
    query: str = Field(description="For unclear items, a NEW search to find it. Otherwise empty")


class Judgement(BaseModel):
    reasoning: str = Field(description="One or two sentences")
    items: list[ChecklistItem]


class WaitReading(BaseModel):
    """What the clauses and the customer say about one wait. No verdict: waits.py works that out."""
    wait_chunk_id: str = Field(description="id of the excerpt that gives the length of the wait for this treatment, in months. Often a benefits table row")
    wait_quote: str = Field(description="The passage or table row with that length, copied VERBATIM")
    wait_months: int = Field(description="The length in months, for the customer's plan if they named one. 0 if no excerpt gives it")
    change_number: int = Field(description="Which numbered sentence changes this wait")
    change: Literal["shorter by a fixed time", "removed", "reduced by earlier cover"]
    shorter_by_months: int = Field(description="Months the wait is shortened by, if fixed. 1 year is 12. Otherwise 0")
    condition: str = Field(description="A yes or no question asking the customer whether the sentence's full condition is true for them")
    condition_met: Literal["yes", "no", "not said"] = Field(description="Whether the customer's own words answer that question")
    held_words: str = Field(description="The customer's exact words for how long they have had THIS policy at the time they ask about, e.g. "
                                        "'bought 5 months ago' or 'in the first year'. Empty if they don't say")
    held_months: int | None = Field(description="Those words in months. 'last month' is 1, 'in the first year' is 0. null if they don't say")
    earlier_words: str = Field(description="The customer's exact words for how long an EARLIER insurer covered them. Empty if they don't say")
    earlier_months: int | None = Field(description="Those words in months. null if they don't say")
    gap: Literal["no break", "break", "not said"] = Field(description="Whether the customer says there was a break between the two policies")


class WaitFacts(WaitReading):
    """A reading plus the sentence it picked. Code fills these in, so the model can't misquote it."""
    change_chunk_id: str
    change_quote: str


class Claim(BaseModel):
    kind: ClaimKind = Field(description="Which part of the answer this claim supports")
    chunk_id: str = Field(description="id of the excerpt this claim comes from")
    quote: str = Field(description="A short passage copied VERBATIM from that excerpt that supports the claim")
    statement: str = Field(description="The claim in plain English, one or two sentences")


class Outcome(BaseModel):
    verdict: Literal["covered", "covered with conditions", "not covered"] = Field(description="For the time the customer asks about")
    chunk_id: str = Field(description="id of the excerpt that decides this outcome")
    quote: str = Field(description="A short passage copied VERBATIM from that excerpt")
    statement: str = Field(description="What happens in this case and why, in one plain sentence")


class OpenFact(BaseModel):
    check: str = Field(description="A yes or no question about the customer's own policy that they can check, e.g. 'Does your schedule show a co-payment?'")
    if_yes: Outcome
    if_no: Outcome


class PolicyDraft(BaseModel):
    policy: str = Field(description="Exact policy name as given in the excerpts")
    depends_on: list[OpenFact] = Field(default_factory=list, description=(
        "At most one. A fact about THIS policy that the customer has not given (how it was bought, which plan or option was chosen) and that the "
        "excerpts say changes a wait, limit or exclusion here. Work out the result both ways for the time asked about. Empty if there is none, or "
        "if the customer already gave the fact. Accidents, illnesses and earlier policies are exceptions, not such facts"))
    verdict: Verdict
    summary: str = Field(description="One or two plain sentences that answer the question first. Empty if not found")
    claims: list[Claim]
    exception_words: str = Field(default="", description=(
        "The customer's exact words, copied from the question, that show an exception to an exclusion applies to them, such as an accident they "
        "mention or a measurement that meets the clause's condition. Naming the treatment alone is not enough. Otherwise empty"))


class Draft(BaseModel):
    policies: list[PolicyDraft] = Field(description="One entry per target policy")


class Review(BaseModel):
    supported: list[bool] = Field(description="One entry per claim, in order: does the quote alone support the statement?")
    summaries_ok: list[bool] = Field(description="One entry per policy, in order: do the verdict and summary follow from its supported claims?")
    reasons: list[str] = Field(description="Short reason for each problem found")
