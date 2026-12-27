"""What the chat command tells the person typing."""
from policyqa import cli
from policyqa.graph import build_graph
from tests.test_runs import INDEX, Meter, script


def test_chat_says_that_each_question_stands_alone(monkeypatch, capsys, tmp_path):
    monkeypatch.chdir(tmp_path)  # away from the real .env
    monkeypatch.setattr(cli, "_setup", lambda args: (INDEX, build_graph(INDEX, script()), Meter()))
    monkeypatch.setattr("builtins.input", lambda _: "quit")
    monkeypatch.setattr("sys.argv", ["policyqa", "chat"])
    cli.main()
    assert "Each question stands alone, so ask it in full." in capsys.readouterr().out
