"""Web UI: upload policies, ask, and see each answer proved on the PDF page.  Run: streamlit run app.py --server.address localhost"""
import hashlib
import json
import tempfile
from pathlib import Path

import numpy as np
import streamlit as st
from dotenv import load_dotenv

from policyqa.backends import get_backend, get_embeddings
from policyqa.graph import LABELS, NOT_FOUND, SILENT, build_graph
from policyqa.health import ADVICE, Health
from policyqa.index import PolicyIndex
from policyqa.llm import LLMError
from policyqa.proof import render_proof
from policyqa.runs import LOG, NOT_AN_ANSWER, QuestionTooLong, answer_question
from policyqa.steps import NAMES, edges_of, steps_graph
from policyqa.uploads import MAX_NAME, UploadError, display_name, read_uploads

load_dotenv()
st.set_option("client.showErrorDetails", "none")  # Streamlit Cloud turns this back on; never show a stack trace to a visitor

DATA = Path(".policyqa")
READY = Path("policies/ready")  # read in advance by policies/make_ready.py, so nobody waits for these
MAX_QUESTIONS = 30  # per visit. It protects the day's model allowance from one open tab; reloading the page resets it
EXAMPLES = ["Is cataract surgery covered in the first year?", "How long do I wait for a pre-existing disease?",
            "Are dental implants covered?"]

st.set_page_config(page_title="Health Policy Q&A", layout="wide")


def plain(s: str) -> str:
    """Policy text goes into markdown; stop $, * and friends from being read as formatting."""
    return "".join("\\" + ch if ch in "\\`*_{}[]<>#$~|" else ch for ch in s)


@st.cache_resource(show_spinner=False)
def search_model():
    return get_embeddings()


@st.cache_resource(show_spinner="Opening the policies…")
def load_ready():
    """The policies the page opens with, or None if there are none."""
    if not (READY / "chunks.jsonl").exists():
        return None
    health = {name: Health(**h) for name, h in json.loads((READY / "health.json").read_text(encoding="utf-8")).items()}
    return PolicyIndex.load(READY, search_model()), [], health, {p.name: p.read_bytes() for p in READY.glob("*.pdf")}


@st.cache_resource(show_spinner="Reading your policies. This can take a minute or more for each PDF…", max_entries=4)
def load(key: str, _files: list[tuple[str, bytes]]):
    """The uploaded policies, next to the ready ones."""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        index, notes, health = read_uploads(_files, root, search_model())
        pdfs = {str(p): p.read_bytes() for p in root.iterdir() if p.suffix.lower() == ".pdf"}
    if ready := load_ready():
        both = PolicyIndex(ready[0].chunks + index.chunks)
        if index.vecs is not None:  # join the vectors, so nothing is embedded twice
            both.vecs, both.emb = np.vstack([ready[0].vecs, index.vecs]), index.emb
        return both, notes, ready[2] | health, ready[3] | pdfs
    return index, notes, health, pdfs


def advice(verdict: str) -> str:
    return ADVICE[verdict] + (" Don't trust answers from it. If it isn't a health policy, remove it." if verdict == "unreadable" else "")


with st.sidebar:
    st.header("Policies")
    files = st.file_uploader("Policy wording PDFs", type="pdf", accept_multiple_files=True)
    st.caption("Public policy wordings only. Never upload a customer's own policy.")

st.title("Health Policy Q&A")
try:
    ready = load_ready()
except SystemExit as e:  # the search model could not be downloaded
    st.error(str(e))
    st.stop()
if not files and not ready:
    st.write("Upload one or more policy wordings to begin. Every answer is shown on the page it came from.")
    st.stop()

typed = st.session_state.setdefault("typed_names", {})  # kept per visitor, by file
taken = set(ready[0].policies) if ready else set()
names = [display_name(f.name, taken, typed.get(f.file_id, "")) for f in files]
# a new name counts as a new upload, so search, answers and citations can't be left with the old one
uploads = [(f"{name}.pdf", f.getvalue()) for name, f in zip(names, files)]
try:
    index, notes, health, pdfs = ready if not files else load(
        hashlib.sha256(b"".join(name.encode() + content for name, content in uploads)).hexdigest(), uploads)
    graph = build_graph(index, (backend := get_backend(cache_dir=DATA / "llm-cache")))
except (UploadError, LLMError, SystemExit) as e:  # these messages are written for the reader
    st.error(str(e))
    st.stop()
with st.sidebar:
    # a visitor's own policies are asked first. The ready ones can be added to compare
    chosen = st.multiselect("Policies to ask about", index.policies, default=[p for p in index.policies if p in names] or index.policies)
if files:
    with st.sidebar, st.expander("Correct a policy name"), st.form("names", border=False):
        boxes = [(f, name, st.text_input(f"Name for {plain(f.name)}", name, max_chars=MAX_NAME)) for f, name in zip(files, names) if name in index.policies]
        st.caption("The name is sent to the model provider with your question. Changing it reads the PDFs again.")
        if st.form_submit_button("Use these names"):
            typed.update({f.file_id: text for f, name, text in boxes if text != name})
            st.rerun()
for line in notes:
    st.warning(plain(line))

st.write("Loaded: " + ", ".join(f"**{plain(p)}**" + (" (read cleanly)" if health[p].verdict == "good" else "") for p in index.policies))
for policy, read in health.items():
    if read.verdict != "good":
        tell = st.error if read.verdict == "unreadable" else st.warning
        tell(f"**{plain(policy)}:** {advice(read.verdict)}\n\n" + "\n".join(f"- {plain(r)}" for r in read.reasons))
if not chosen:
    st.warning("No policy is chosen. Choose at least one policy in the sidebar to ask a question.")
    st.stop()
st.caption("Your question and the matching clauses are sent to the model provider. Leave out names, policy numbers and other personal details.")
st.caption("Each question stands alone, so ask it in full.")
with st.container():  # in the page, not pinned: a pinned box scrolls past the verdict to the bottom
    question = st.chat_input("Ask about these policies")
for ex in EXAMPLES:
    if st.button(ex):
        question = ex
if not question:
    st.stop()

asked = st.session_state.get("asked", 0)
if asked >= MAX_QUESTIONS:
    st.error(f"You have asked {MAX_QUESTIONS} questions in this visit, which is the limit. Reload the page to start again.")
    st.stop()
st.session_state["asked"] = asked + 1

st.subheader(plain(question))
with st.status("Reading the policies…", expanded=True) as status:
    picture, words = st.columns([2, 3])
    drawing, edges, visited, details = picture.empty(), edges_of(graph), [], []
    drawing.graphviz_chart(steps_graph(edges, visited))

    def show(t):
        visited.append(t["node"])
        drawing.graphviz_chart(steps_graph(edges, visited))
        words.markdown(f"{len(visited)}. **{NAMES.get(t['node'], t['node'])}**: {plain(t['msg'])}".replace(". ", "\\. ", 1))
        details.extend((len(visited), line) for key in ("searches", "followed", "gaps", "problems") for line in t.get(key) or [])
    try:
        # with every policy chosen, a question that names one is still answered from that one alone
        only = chosen if len(chosen) < len(index.policies) else None
        done = answer_question(graph, backend.llm, index, question, only, on_trace=show, log=DATA / LOG)
    except QuestionTooLong as e:
        status.update(label="Question not sent", state="error")
        st.error(str(e))
        st.stop()
    if done.final and "not_found" not in visited:
        drawing.graphviz_chart(steps_graph(edges, [*visited, "finalize"]))
    paid = [c for c in done.calls if not c.cached]
    picture.caption(f"Blue steps use the model, green steps are code. {len(paid)} model calls, {len(done.calls) - len(paid)} saved replies, "
                    f"{sum(c.tokens_in + c.tokens_out for c in paid):,} tokens. Run {done.run_id}")
    status.update(label="How I got this answer" if done.final else "The model could not finish", state="complete" if done.final else "error",
                  expanded=False)

with st.expander("Every search, reference and check"):
    for step, line in details:
        st.caption(f"Step {step}: {plain(line)}")

if not done.final:
    st.error(done.error)
    if done.nearest:
        st.warning(NOT_AN_ANSWER)
    for c in done.nearest:
        with st.container(border=True):
            st.markdown(f"**{plain(c['policy'])}**")
            st.caption(plain(f"PDF p.{c['page_start']}, {c['clause']}"))
            st.write(plain(c["text"]))
    st.stop()

final = done.final
if not final["policies"]:
    st.write(plain(final["text"]))

for row in range(0, len(final["policies"]), 3):
    group = final["policies"][row:row + 3]
    for col, answer in zip(st.columns(len(group)), group):
        with col, st.container(border=True):
            st.markdown(f"**{plain(answer['policy'])}**")
            read = health[answer["policy"]]
            if read.verdict != "good":
                st.caption(advice(read.verdict))
            if not answer["citations"]:
                st.write(f"{NOT_FOUND} {SILENT}")
            elif answer["summary"]:
                st.markdown(f"### {plain(answer['summary'])}")
                if answer["verdict"] != "not a coverage question":
                    st.caption(f"Verdict: {answer['verdict']}")
            if answer["check"]:
                st.info(f"Check this: {plain(answer['check'])}")
            for gap in answer["unresolved"]:
                st.warning(f"Couldn't confirm the {plain(gap)}")
            for c in answer["citations"]:
                st.write((f"**{LABELS[c['kind']]}:** " if c["kind"] in LABELS else "") + plain(c["statement"]))
                st.caption(plain(f"{c['page']}, {c['clause']}"))
                proof = None
                if c["source"] in pdfs:
                    proof = render_proof(pdfs[c["source"]], c["page_start"], c["page_end"], c["quote"], c["clause_text"])
                if proof:
                    st.image(proof[0], caption=f"PDF page {proof[1]}", width="stretch")
                else:
                    st.markdown(f"> {plain(c['quote'])}")
