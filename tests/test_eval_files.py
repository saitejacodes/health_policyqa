"""Every question file can be scored with the normal command. Two of them used to come out as 0 of 0."""
import json
from pathlib import Path

import pytest

from policyqa.evaluate import questions_in

FILES = ["questions", "star_questions", "star_held_out", "held_out_2", "held_out_3"]


@pytest.mark.parametrize("name", FILES)
def test_every_question_is_either_practice_or_held_out(name, capsys):
    path = Path(f"eval/{name}.json")
    practice, held_out = questions_in(path, held_out=False), questions_in(path, held_out=True)
    assert len(practice) + len(held_out) == len(json.loads(path.read_text(encoding="utf-8")))
    assert not {q["id"] for q in practice} & {q["id"] for q in held_out}
    assert bool(practice) == ("held_out" not in name)  # held-out questions are never asked by accident
    assert ("--held-out" in capsys.readouterr().out) == bool(held_out)  # and it says that they were left out
