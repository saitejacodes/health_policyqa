"""Draw the agent's steps, marking the ones a question has used so far."""
from __future__ import annotations

NAMES = {"understand": "Understand the question", "plan": "Plan the searches", "retrieve": "Search the policies", "judge": "Is this enough?",
         "write": "Write the answer", "verify": "Check quotes and numbers", "weigh_wait": "Work out the wait", "second_reader": "Second reader",
         "finalize": "Final answer", "not_found": "Say it wasn't found"}
MODEL_STEPS = {"understand", "judge", "write", "weigh_wait", "second_reader"}
ENDS = {"__start__", "__end__"}
WHEN = {("understand", "plan"): "a policy we have", ("understand", "not_found"): "not one we can answer", ("retrieve", "judge"): "new clauses",
        ("retrieve", "write"): "nothing new", ("retrieve", "not_found"): "nothing fits", ("judge", "retrieve"): "unclear", ("judge", "write"): "enough",
        ("judge", "not_found"): "nothing fits", ("verify", "write"): "a check failed", ("verify", "weigh_wait"): "a wait can change",
        ("verify", "second_reader"): "passed", ("weigh_wait", "write"): "a check failed", ("weigh_wait", "second_reader"): "passed",
        ("second_reader", "write"): "a meaning is off", ("second_reader", "finalize"): "passed"}


def edges_of(graph) -> list[tuple[str, str]]:
    """Read from the compiled agent, so the picture can't drift from the code."""
    return [(e.source, e.target) for e in graph.get_graph().edges]


def steps_graph(edges: list[tuple[str, str]], visited: list[str]) -> str:
    """Graphviz DOT. A step that ran is filled and numbered by its turns; grey steps and arrows were not used."""
    used = set(zip(visited, visited[1:]))
    lines = ["digraph {", '  bgcolor="transparent"; rankdir=TB; nodesep=0.3; ranksep=0.35;',
             '  node [shape=box, style="rounded,filled", fontname="Helvetica", fontsize=12];',
             '  edge [fontname="Helvetica", fontsize=10, fontcolor="#6b7280"];']
    for step in dict.fromkeys(s for edge in edges for s in edge if s not in ENDS):
        turns = ", ".join(str(n) for n, v in enumerate(visited, 1) if v == step)
        fill, line, text = ("#f3f4f6", "#c4c7cc", "#6b7280") if not turns else ("#dbeafe", "#1d4ed8", "#111827") if step in MODEL_STEPS else ("#dcfce7", "#15803d", "#111827")
        by = "model" if step in MODEL_STEPS else "code"  # in words too, because not everyone can tell the colours apart
        lines.append(f'  "{step}" [label="{turns + ". " if turns else ""}{NAMES.get(step, step)} ({by})", fillcolor="{fill}", color="{line}", fontcolor="{text}"];')
    for a, b in edges:
        if not {a, b} & ENDS:
            label = f'label="{WHEN[a, b]}", ' if (a, b) in WHEN else ""
            lines.append(f'  "{a}" -> "{b}" [{label}' + ('color="#2563eb", penwidth=2.5' if (a, b) in used else 'color="#c4c7cc", penwidth=1') + "];")
    return "\n".join([*lines, "}"])
