"""The steps drawing says in words, not only by colour, who does each step."""
import re

import pytest

from policyqa.graph import build_graph
from policyqa.steps import ENDS, WHEN, edges_of, steps_graph
from tests.test_runs import INDEX, script


@pytest.mark.parametrize("visited", [[], ["understand", "plan", "retrieve", "judge"]], ids=["before it starts", "part way"])
def test_every_step_says_whether_the_model_or_code_does_it(visited):
    labels = dict(re.findall(r'^  "(\w+)" \[label="([^"]*)"', steps_graph(edges_of(build_graph(INDEX, script())), visited), re.M))
    by_model = {step for step, label in labels.items() if label.endswith(" (model)")}
    assert by_model == {"understand", "judge", "write", "weigh_wait", "second_reader"}
    assert all(label.endswith(" (code)") for step, label in labels.items() if step not in by_model) and len(labels) == 10


def test_every_branch_says_when_it_is_taken():
    """The words are ours, so this fails if the agent gets a branch without any, or loses a branch that has some."""
    edges = [e for e in edges_of(build_graph(INDEX, script())) if not set(e) & ENDS]
    branches = {(a, b) for a, b in edges if len([e for e in edges if e[0] == a]) > 1}
    drawn = set(re.findall(r'"(\w+)" -> "(\w+)" \[label="[^"]+"', steps_graph(edges, [])))
    assert drawn == branches == set(WHEN)
