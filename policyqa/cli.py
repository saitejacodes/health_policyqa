from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

from dotenv import find_dotenv, load_dotenv

from .llm import Call

DATA = Path(os.environ.get("POLICYQA_DATA", ".policyqa"))
DIM, BOLD, CYAN, RESET = ("\033[2m", "\033[1m", "\033[36m", "\033[0m") if sys.stdout.isatty() else ("",) * 4


def print_trace(t: dict):
    print(f"{CYAN}{t['node']:>13}{RESET}  {t['msg']}")
    for key in ("queries", "searches", "followed", "gaps", "problems"):
        for line in t.get(key) or []:
            print(f"{DIM}               {'· ' + str(line)[:200]}{RESET}")
    if t.get("reasoning"):
        print(f"{DIM}               why: {t['reasoning'][:300]}{RESET}")


def print_usage(calls: list[Call]):
    paid = [c for c in calls if not c.cached]
    text = f"{len(paid)} model calls, {sum(c.tokens_in + c.tokens_out for c in paid):,} tokens"
    if reused := len(calls) - len(paid):
        text += f", {reused} answers reused"
    if waited := sum(c.waited for c in paid):
        text += f", waited {waited:.0f}s for the rate limit"
    print(f"{DIM}\n({text}){RESET}")


def _setup(args):
    from .backends import get_backend, get_embeddings
    from .graph import build_graph
    from .index import PolicyIndex
    index = PolicyIndex.load(DATA, get_embeddings())
    backend = get_backend(args.model, None if args.no_cache else DATA / "llm-cache")
    return index, build_graph(index, backend, max_rounds=args.rounds, k=args.k, one_search=args.one_search), backend.llm


def cmd_ingest(args):
    from .ingest import ingest_dir
    print(f"Reading PDFs in {args.folder}")
    n = len(ingest_dir(Path(args.folder), DATA))
    print(f"Saved {n} chunks to {DATA}/chunks.jsonl")


def cmd_ask(args):
    from .runs import LOG, answer_question
    index, graph, llm = _setup(args)
    t0 = time.time()
    done = answer_question(graph, llm, index, args.question, args.policy, print_trace if args.trace else None, DATA / LOG)
    if args.trace:
        print()
    print(done.text())
    if args.trace:
        print(f"{DIM}\n({time.time() - t0:.1f}s, run {done.run_id}){RESET}")
    print_usage(done.calls)
    if done.error:
        sys.exit(1)
    r = done.result
    if args.proof:
        from .proof import render_proof
        for n, c in enumerate(r["final"]["citations"], 1):
            img = render_proof(Path(c["source"]).read_bytes(), c["page_start"], c["page_end"], c["quote"], c["clause_text"])
            if img:
                out = Path(args.proof)
                out.mkdir(parents=True, exist_ok=True)
                (out / f"source-{n}.png").write_bytes(img[0])
                print(f"proof of [{n}]: {out / f'source-{n}.png'}")
    if args.save_trace:
        Path(args.save_trace).write_text(json.dumps({"question": args.question, **r}, indent=2, ensure_ascii=False), encoding="utf-8")


def cmd_chat(args):
    from .runs import LOG, QuestionTooLong, answer_question
    index, graph, llm = _setup(args)
    print(f"{BOLD}Policies loaded:{RESET} {', '.join(index.policies)}")
    print("Ask a question. 'trace on|off' toggles the working, 'quit' exits.")
    print("Each question stands alone, so ask it in full.")
    trace = args.trace
    while True:
        try:
            q = input(f"\n{BOLD}> {RESET}").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if q in ("quit", "exit"):
            break
        if q in ("trace on", "trace off"):
            trace = q.endswith("on")
            continue
        if q:
            try:
                done = answer_question(graph, llm, index, q, args.policy, print_trace if trace else None, DATA / LOG)
            except QuestionTooLong as e:
                print(f"\n{e}")
                continue
            print("\n" + done.text())
            print_usage(done.calls)


def cmd_runs(args):
    """What recent questions cost and how they ended. The questions themselves are never recorded."""
    from .runs import LOG, recent_runs
    runs = recent_runs(DATA / LOG, args.n)
    if not runs:
        print(f"No runs recorded in {DATA} yet")
    for r in runs:
        print(f"{r['at']}  {r['run']}  {r['seconds']:>6}s  {r['model_calls']:>2} calls  {r['tokens_in'] + r['tokens_out']:>7,} tokens  "
              f"{r['outcome']}  {', '.join(r['verdicts'])}")


def cmd_clauses(args):
    """Show how a PDF was split. Check this first on every new policy."""
    from .index import PolicyIndex
    for c in PolicyIndex.load(DATA).chunks:
        if not args.policy or any(p.lower() in c["policy"].lower() for p in args.policy):
            print(f"{c['policy']} p{c['page_start']:<3} {c['clause'][:70]:<72} {len(c['text']):>5} chars")


def cmd_search(args):
    """Raw retrieval, no LLM. Use it to see why an answer missed a clause."""
    from .backends import get_embeddings
    from .index import PolicyIndex
    index = PolicyIndex.load(DATA, get_embeddings())
    for pol in index.policies:
        print(f"\n{BOLD}{pol}{RESET}")
        for c, _ in index.search(args.query, k=args.k, policy=pol):
            print(f"  p.{c['page_start']}  {c['clause']}\n{DIM}        {' '.join(c['text'].split())[:220]}{RESET}")


def cmd_attack(args):
    """Feed the checks deliberately wrong claims and count what gets through."""
    from .attack import run_attack
    from .backends import get_backend
    from .index import PolicyIndex
    backend = get_backend(args.model, DATA / "llm-cache") if args.with_model else None
    print(f"{'attack':<18}{'stopped':>12}")
    for kind, (n, total) in run_attack(PolicyIndex.load(DATA), backend, args.per_kind).items():
        if kind == "correct":
            good = (n, total)
        elif kind in ("flipped meaning", "dropped condition") and not backend:
            print(f"{kind:<18}{'needs --with-model':>20}   ({n}/{total} by code alone)")
        else:
            print(f"{kind:<18}{f'{n}/{total}':>12}")
    print(f"\ncorrect claims wrongly rejected: {good[0]}/{good[1]}")


def cmd_eval(args):
    from .evaluate import run_answer_eval, run_eval, run_evidence_eval, run_retrieval_eval
    path = Path(args.questions)
    has_evidence = "evidence" in json.loads(path.read_text(encoding="utf-8"))[0]
    if args.retrieval_only:
        from .backends import get_embeddings
        from .index import PolicyIndex
        index = PolicyIndex.load(DATA, get_embeddings())
        if has_evidence:
            raise SystemExit(run_evidence_eval(index, path, args.held_out))
        raise SystemExit(run_retrieval_eval(index, path, args.k))
    index, graph, llm = _setup(args)
    if has_evidence:
        save_to = DATA / "results" / f"{'one-search' if args.one_search else 'agent'}{'-held-out' if args.held_out else ''}.json"
        code = run_answer_eval(index, graph, path, save_to, held_out=args.held_out, limit=args.limit)
        print(f"Answers saved to {save_to}")
    else:
        code = run_eval(index, graph, path, verbose=args.trace, limit=args.limit)
    print_usage(llm.take_calls())
    raise SystemExit(code)


def main():
    p = argparse.ArgumentParser(prog="policyqa", description="Ask questions about health insurance policy wordings.")
    sub = p.add_subparsers(required=True)
    s = sub.add_parser("ingest", help="read every PDF in a folder")
    s.add_argument("folder"); s.set_defaults(fn=cmd_ingest)
    s = sub.add_parser("clauses", help="list detected clauses")
    s.add_argument("--policy", action="append"); s.set_defaults(fn=cmd_clauses)
    s = sub.add_parser("attack", help="test the citation checks with deliberately wrong claims")
    s.add_argument("--with-model", action="store_true", help="also test the second reader (one model call per claim)")
    s.add_argument("--model"); s.add_argument("--per-kind", type=int, default=200); s.set_defaults(fn=cmd_attack)
    s = sub.add_parser("search", help="show matching clauses, no LLM needed")
    s.add_argument("query"); s.add_argument("-k", type=int, default=4); s.set_defaults(fn=cmd_search)
    s = sub.add_parser("runs", help="list recent runs: time, model calls, tokens and outcome")
    s.add_argument("-n", type=int, default=10); s.set_defaults(fn=cmd_runs)
    for name, fn, h in [("ask", cmd_ask, "ask one question"), ("chat", cmd_chat, "interactive session"), ("eval", cmd_eval, "score a question set")]:
        s = sub.add_parser(name, help=h)
        if name == "ask":
            s.add_argument("question")
            s.add_argument("--save-trace", metavar="FILE")
            s.add_argument("--proof", metavar="FOLDER", help="save each cited page as an image with the quote highlighted")
        if name == "eval":
            s.add_argument("questions")
            s.add_argument("--retrieval-only", action="store_true", help="check the right clauses are found; no LLM")
            s.add_argument("--limit", type=int, help="score only the first N questions")
            s.add_argument("--held-out", action="store_true", help="score the held-out questions; use only for the final result")
        s.add_argument("--policy", action="append", help="limit to a policy (repeatable)")
        s.add_argument("--trace", action="store_true", help="show the agent's working")
        s.add_argument("--model", help="overrides POLICYQA_MODEL")
        s.add_argument("--no-cache", action="store_true", help="ask the model again instead of reusing saved answers; use when measuring time")
        s.add_argument("--one-search", action="store_true", help="the simple version, for comparison: one search, no checklist")
        s.add_argument("--rounds", type=int, default=3, help="max search rounds")
        s.add_argument("-k", type=int, default=4, help="excerpts per search per policy")
        s.set_defaults(fn=fn)
    a = p.parse_args()
    load_dotenv(find_dotenv(usecwd=True))
    try:
        a.fn(a)
    except KeyboardInterrupt:
        sys.exit(130)
    except Exception as e:  # bad key, unknown model, rate limit: show the reason, not a stack trace
        if os.environ.get("POLICYQA_DEBUG"):
            raise
        sys.exit(f"Error: {e}\n(set POLICYQA_DEBUG=1 for the full traceback)")


if __name__ == "__main__":
    main()
