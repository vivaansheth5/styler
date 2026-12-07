"""Styler on Streamlit Community Cloud.

The same pipeline as the local app (rules -> metadata filter -> retrieve up to 5 -> checks -> grounded
answer), with a Streamlit page in front of it. The Gemini key comes from the app's Secrets, never from code.
"""
import os
import sys
import threading
from pathlib import Path

# Some hosts ship an old SQLite that ChromaDB refuses. If the newer packaged one is installed, use it.
try:
    __import__("pysqlite3")
    sys.modules["sqlite3"] = sys.modules.pop("pysqlite3")
except Exception:
    pass

import streamlit as st

st.set_page_config(page_title="Styler", page_icon="🛍️", layout="wide")

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("STYLER_PUBLIC", "1")
os.environ.setdefault("ANONYMIZED_TELEMETRY", "False")
os.environ.setdefault("GEMINI_MODEL", "gemini-3.5-flash-lite")
os.environ.setdefault("GEMINI_FALLBACK_MODELS", "gemini-3.1-flash-lite,gemini-flash-lite-latest")
os.environ.setdefault("STYLER_INDEX_DIR", "/tmp/styler-index")
try:
    if "GEMINI_API_KEY" in st.secrets:
        os.environ["GEMINI_API_KEY"] = str(st.secrets["GEMINI_API_KEY"]).strip()
except Exception:
    pass            # no Secrets set: Styler answers with its built-in writer

EXAMPLES = [
    "Kurtas under Rs 1,000 rated 4 stars or more",
    "Black t-shirts from Roadster",
    "Kurtas under Rs 100",
    "What is Myntra's return policy?",
]
STATUS = {"answer": "ANSWERS", "no_results": "NO RESULTS", "declined": "DECLINED"}


@st.cache_resource(show_spinner="Starting Styler: loading 78,684 products and the search index (about a minute the first time)...")
def get_styler():
    from styler import cloud
    from styler.catalog import Catalog
    from styler.config import Settings
    from styler.pipeline import Styler

    settings = Settings()
    cloud.restore_index(Catalog.load(settings), settings, ROOT)
    styler = Styler(settings)
    threading.Thread(target=cloud.hydrate_chroma, args=(styler,), daemon=True).start()
    return styler


def md(text) -> str:
    """Text shown as-is: Streamlit would read a dollar sign as the start of a formula."""
    return str(text).replace("$", "\\$")


def rupees(value) -> str:
    return f"Rs {float(value):,.0f}"


def render(r: dict) -> None:
    with st.chat_message("user"):
        st.markdown(md(r["query"]))
    with st.chat_message("assistant"):
        st.markdown(f"**{STATUS.get(r['status'], str(r['status']).upper())}**")
        st.markdown(md(r["answer"]).replace("\n", "  \n"))
        if r.get("detail"):
            st.caption(md(r["detail"]))
        for note in r.get("notes") or []:
            st.caption(md(note))
        if r.get("products"):
            st.markdown("**Sources**")
            for p in r["products"]:
                line = f"**[{p['n']}] {md(p['brand'])}** · {md(p['name'])}"
                if p.get("colour"):
                    line += f" ({md(p['colour'])})"
                line += f" · **{rupees(p['price'])}**"
                if p.get("mrp") and float(p["mrp"]) > float(p["price"]):
                    line += f" ~~{rupees(p['mrp'])}~~ · {int(p.get('discount') or 0)}% off"
                line += f" · {float(p['rating']):.1f}★ from {int(p['rating_count']):,} ratings"
                line += f" · [View on Myntra]({p['url']})"
                st.markdown(line)
        with st.expander("How Styler found it"):
            st.caption(f"Answered in {int(r.get('ms') or 0):,} ms")
            for i, step in enumerate(r.get("trace") or [], 1):
                if step.get("state") == "skip":
                    st.markdown(f"{i}. ~~{step['term']}~~ (not reached)")
                    continue
                head = f"**{i}. {step['term']}**" + (" · stopped here" if step.get("state") == "stop" else "")
                st.markdown(head + ("  \n" + md(step["summary"]) if step.get("summary") else ""))
                items = step.get("items") or []
                if items:
                    st.caption(" · ".join(f"{md(it['label'])}: {md(it['value'])}" for it in items))


styler = get_styler()
engine = styler.engine()
gen = engine["generator"]
if gen["kind"] == "gemini":
    answers = f"{gen['model']}, temperature {gen['temperature']}" if gen["model"] else "Gemini (checking which model answers)"
else:
    answers = "built-in writer (no Gemini key set)"

st.title("Styler")
st.markdown("Ask in plain words. Get real products, with sources.")
st.caption(f"{engine['products']:,} products, May 2023 · embeddings: {engine['embedder']['name']} · "
           f"vector store: {engine['store']['label']} · answers: {answers}")

if "turns" not in st.session_state:
    st.session_state.turns = []

picked = None
for column, example in zip(st.columns(len(EXAMPLES)), EXAMPLES):
    if column.button(example):
        picked = example
typed = st.chat_input("Ask about clothing or footwear, for example: cotton kurta for office under Rs 1,000")
question = (typed or picked or "").strip()[:400]
if question:
    with st.spinner("Searching the products..."):
        st.session_state.turns.append(styler.ask(question))

for turn in st.session_state.turns:
    render(turn)

st.caption("Prices and ratings are May 2023 dataset values, not current prices or stock. "
           "A student project, not affiliated with Myntra.")
