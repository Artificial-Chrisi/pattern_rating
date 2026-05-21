"""
Image Labeler — Streamlit App
==============================
Folder structure expected:
    images/
        random/   ← images produced by random sampling
        network/  ← images produced by your network

User labels each image as "Good" or "Bad".
Stats show the breakdown per source (no ground truth / no correct-incorrect).

Run with:
    streamlit run app.py
"""

import streamlit as st
import random
from pathlib import Path
import pandas as pd

# ── Config ────────────────────────────────────────────────────────────────────
IMAGE_ROOT  = Path(".")
RANDOM_DIR  = IMAGE_ROOT / "random"
NETWORK_DIR = IMAGE_ROOT / "network"
IMG_EXTS    = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp"}

# ── Page setup ────────────────────────────────────────────────────────────────
st.set_page_config(page_title="Image Labeler", page_icon="🔍", layout="centered")

st.markdown("""
<style>
    .block-container { padding-top: 2rem; }
    div[data-testid="column"] button {
        width: 100%; height: 3.5rem;
        font-size: 1.2rem; font-weight: 700; border-radius: 0.6rem;
    }
</style>
""", unsafe_allow_html=True)


# ── Helpers ───────────────────────────────────────────────────────────────────
@st.cache_data
def load_image_list():
    """Return list of (path, source) tuples, shuffled."""
    items = []
    for source, directory in [("random", RANDOM_DIR), ("network", NETWORK_DIR)]:
        if directory.exists():
            for f in directory.iterdir():
                if f.suffix.lower() in IMG_EXTS:
                    items.append((str(f), source))
    random.shuffle(items)
    return items


def pick_next_image(images, seen_paths):
    unseen = [img for img in images if img[0] not in seen_paths]
    return random.choice(unseen) if unseen else None


def build_matrix(results):
    """2×2 breakdown: rows = source, cols = user label."""
    rg = sum(1 for r in results if r["source"] == "random"  and r["label"] == "good")
    rb = sum(1 for r in results if r["source"] == "random"  and r["label"] == "bad")
    ng = sum(1 for r in results if r["source"] == "network" and r["label"] == "good")
    nb = sum(1 for r in results if r["source"] == "network" and r["label"] == "bad")
    df = pd.DataFrame(
        [[rg, rb], [ng, nb]],
        index  =pd.Index(["Random",  "Network"], name="Source"),
        columns=pd.Index(["Good", "Bad"],         name="Your label"),
    )
    return df, rg, rb, ng, nb


# ── Session-state init ────────────────────────────────────────────────────────
if "images"      not in st.session_state:
    st.session_state.images      = load_image_list()
if "seen"        not in st.session_state:
    st.session_state.seen        = set()
if "results"     not in st.session_state:
    st.session_state.results     = []   # list of {path, source, label}
if "current"     not in st.session_state:
    st.session_state.current     = pick_next_image(st.session_state.images, set())
if "show_stats"  not in st.session_state:
    st.session_state.show_stats  = False


# ── Callback ──────────────────────────────────────────────────────────────────
def label_image(user_label: str):
    current = st.session_state.current
    if current is None:
        return
    path, source = current
    st.session_state.results.append({"path": path, "source": source, "label": user_label})
    st.session_state.seen.add(path)
    st.session_state.current    = pick_next_image(st.session_state.images, st.session_state.seen)
    st.session_state.show_stats = False


# ── Main UI ───────────────────────────────────────────────────────────────────
st.title("🔍 Image Labeler")

images  = st.session_state.images
current = st.session_state.current
results = st.session_state.results
n_total = len(images)
n_done  = len(results)

if not n_total:
    st.warning(
        "No images found. "
        "Create `images/random/` and `images/network/` folders and add images there."
    )
    st.stop()

st.progress(n_done / n_total, text=f"{n_done} / {n_total} images labeled")

# ── Image + buttons ───────────────────────────────────────────────────────────
if current:
    img_path, _ = current   # source hidden from user
    st.image(img_path, use_container_width=True)

    st.write("")
    col1, col2 = st.columns(2)
    with col1:
        st.button("✅  Good", key="btn_good", on_click=label_image, args=("good",),
                  use_container_width=True, type="primary")
    with col2:
        st.button("❌  Bad", key="btn_bad", on_click=label_image, args=("bad",),
                  use_container_width=True)
else:
    st.success("🎉 All images labeled!")

# ── Stats ─────────────────────────────────────────────────────────────────────
st.write("")
st.divider()

if results:
    if st.button("📊  Show Statistics", use_container_width=True):
        st.session_state.show_stats = not st.session_state.show_stats

if st.session_state.show_stats and results:
    df, rg, rb, ng, nb = build_matrix(results)

    st.subheader("Statistics")

    # Top-level metrics
    n_random  = rg + rb
    n_network = ng + nb
    c1, c2, c3 = st.columns(3)
    c1.metric("Total labeled",   n_done)
    c2.metric("Random images",   n_random)
    c3.metric("Network images",  n_network)

    st.write("")
    st.write("#### Breakdown by source")
    st.dataframe(
        df.style
          .background_gradient(cmap="Blues", axis=None)
          .format("{:d}"),
        use_container_width=True,
    )

    # Simple bar chart
    st.write("#### Distribution")
    chart_df = pd.DataFrame({
        "Good": [rg, ng],
        "Bad":  [rb, nb],
    }, index=["Random", "Network"])
    st.bar_chart(chart_df)

# ── Reset ─────────────────────────────────────────────────────────────────────
if results:
    if st.button("🔄  Reset session", use_container_width=True):
        for key in ["seen", "results", "show_stats"]:
            del st.session_state[key]
        st.session_state.images  = load_image_list()
        st.session_state.current = pick_next_image(st.session_state.images, set())
        st.rerun()
