"""A limit the wording leaves to the customer's own Policy Schedule: say so, and never give an amount."""
from policyqa.graph import build_graph, run
from policyqa.index import PolicyIndex
from policyqa.schemas import Claim, Draft, PolicyDraft
from tests.test_agent import Script
from tests.test_retrieval import FILLER, chunk

HERBAL = chunk("herbal", "6. Herbal care. We will cover herbal care during the Policy Period up to the Annual Sum Insured specified in the Policy Schedule provided\n"
               "that \u2013\ni. The person stays in a herbal hospital.\nii. Cover is on a reimbursement basis.", "6", "Herbal care")
TABLE = chunk("table", "Herbal care | Plan 1: Up to 20,000", "Table of Benefits", "Inbuilt Benefits")
SAYS_SO = "The policy wording leaves this limit to your own Policy Schedule. Check the amount there."
QUOTE = "We will cover herbal care during the Policy Period"


def answer(statement="Herbal care is paid for.", index=PolicyIndex([HERBAL, *FILLER])):
    pays = Claim(kind="benefit", chunk_id="herbal", quote=QUOTE, statement=statement)
    draft = Draft(policies=[PolicyDraft(policy="Demo", verdict="covered", summary="Yes, it is paid for.", claims=[pays])])
    script = Script([draft], policies=[], query="herbal care")
    return run(build_graph(index, script), "Is herbal care covered?")["final"], script


def test_a_limit_left_to_the_schedule_is_said_and_quoted():
    final, _ = answer()
    assert final["policies"][0]["verdict"] == "covered with conditions" and SAYS_SO in final["text"]
    assert any(c["quote"].endswith("specified in the Policy Schedule provided that") for c in final["citations"])


def test_an_amount_the_wording_does_not_give_never_reaches_the_customer():
    final, script = answer("Herbal care is paid for up to Rs 50,000.")
    assert "50,000" not in final["text"] and "50000" in script.feedback[1]


def test_a_policy_whose_table_gives_the_amounts_is_not_sent_to_the_schedule():
    assert SAYS_SO not in answer(index=PolicyIndex([HERBAL, TABLE, *FILLER]))[0]["text"]


def test_it_is_not_said_twice():
    assert SAYS_SO not in answer("Herbal care is paid for, up to the amount in your Policy Schedule.")[0]["text"]
