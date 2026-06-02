"""
Image Labeler — Shiny for Python
==================================
Folder structure expected:
    images/
        random/   ← images produced by random sampling
        network/  ← images produced by your network

Install:
    pip install shiny matplotlib

Run:
    shiny run app.py
"""

import base64
import csv
import io
import random
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import numpy as np

from shiny import App, reactive, render, ui

# ── Config ─────────────────────────────────────────────────────────────────────
IMAGE_ROOT  = Path("images")
SOURCES     = ["random", "network"]
IMG_EXTS    = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp"}


# ── Helpers ────────────────────────────────────────────────────────────────────
def load_image_list() -> list[tuple[str, str]]:
    """Return a shuffled list of (path_str, source) tuples."""
    items: list[tuple[str, str]] = []
    for source in SOURCES:
        d = IMAGE_ROOT / source
        if d.exists():
            for f in sorted(d.iterdir()):
                if f.suffix.lower() in IMG_EXTS:
                    items.append((str(f), source))
    random.shuffle(items)
    return items


def path_to_data_uri(path: str) -> str:
    ext  = Path(path).suffix.lower().lstrip(".")
    mime = "jpeg" if ext in ("jpg", "jpeg") else ext
    with open(path, "rb") as fh:
        b64 = base64.b64encode(fh.read()).decode()
    return f"data:image/{mime};base64,{b64}"


# ── CSS ────────────────────────────────────────────────────────────────────────
CSS = """
body { background: #f0f2f5; font-family: 'Segoe UI', system-ui, sans-serif; }

.card {
    max-width: 680px;
    margin: 2.5rem auto;
    background: #fff;
    border-radius: 16px;
    box-shadow: 0 4px 24px rgba(0,0,0,.08);
    padding: 2.2rem 2.4rem;
}

h2.app-title { font-size: 1.6rem; font-weight: 800; margin: 0 0 .25rem; }
.subtitle    { color: #6b7280; font-size: .9rem; margin: 0 0 1.4rem; }

/* progress bar */
.prog-wrap  { background: #e5e7eb; border-radius: 6px; height: 8px; margin-bottom: .4rem; }
.prog-fill  { height: 8px; border-radius: 6px; background: #6366f1; transition: width .35s; }
.prog-label { font-size: .82rem; color: #9ca3af; margin-bottom: 1.2rem; text-align: right; }

/* image */
.img-frame {
    border-radius: 10px;
    overflow: hidden;
    background: #f9fafb;
    margin-bottom: 1.4rem;
    border: 1px solid #e5e7eb;
    min-height: 200px;
    display: flex; align-items: center; justify-content: center;
}
.img-frame img { width: 100%; display: block; }

/* label buttons */
.btn-row { display: flex; gap: .9rem; margin-bottom: 1.6rem; }

.btn-good, .btn-bad {
    flex: 1; height: 3.4rem;
    font-size: 1.05rem; font-weight: 700;
    border: 2px solid transparent;
    border-radius: 10px; cursor: pointer;
    transition: transform .1s, box-shadow .1s;
}
.btn-good:hover, .btn-bad:hover {
    transform: translateY(-2px);
    box-shadow: 0 4px 12px rgba(0,0,0,.15);
}
.btn-good { background: #22c55e; color: #fff; border-color: #16a34a; }
.btn-bad  { background: #ef4444; color: #fff; border-color: #dc2626; }

/* utility buttons */
.btn-secondary {
    width: 100%; height: 2.8rem;
    font-size: .95rem; font-weight: 600;
    border-radius: 8px; border: none; cursor: pointer;
    transition: background .15s;
}
.btn-stats { background: #6366f1; color: #fff; margin-bottom: .6rem; }
.btn-stats:hover { background: #4f46e5; }
.btn-reset { background: #e5e7eb; color: #374151; }
.btn-reset:hover { background: #d1d5db; }

/* done banner */
.done-banner {
    text-align: center; padding: 2.5rem 0;
    font-size: 1.4rem; font-weight: 800; color: #16a34a;
}

/* metrics strip */
.metric-strip { display: flex; gap: .8rem; margin: 1rem 0 1.4rem; }
.metric-box {
    flex: 1; background: #f3f4f6; border-radius: 10px;
    padding: .8rem .5rem; text-align: center;
}
.metric-val { font-size: 1.8rem; font-weight: 800; color: #111827; line-height: 1; }
.metric-lbl { font-size: .75rem; color: #6b7280; margin-top: .25rem; }

/* matrix table */
.matrix-wrap { margin-bottom: 1.4rem; }
.matrix-wrap table { width: 100%; border-collapse: collapse; font-size: .95rem; }
.matrix-wrap th, .matrix-wrap td {
    padding: .55rem .9rem; text-align: center;
    border: 1px solid #e5e7eb;
}
.matrix-wrap thead th { background: #f9fafb; font-weight: 700; }
.matrix-wrap tbody td:first-child { font-weight: 700; background: #f9fafb; }
.cell-hi { background: #ede9fe !important; font-weight: 800; }

/* divider */
hr.section { border: none; border-top: 1px solid #e5e7eb; margin: 1.2rem 0; }
"""


# ── Static UI ──────────────────────────────────────────────────────────────────
app_ui = ui.page_fluid(
    ui.tags.style(CSS),
    ui.div(
        {"class": "card"},
        ui.tags.h2("🔍 Pattern rating", class_="app-title"),
        ui.tags.p("Label each image as Good or Bad", class_="subtitle"),

        # progress bar
        ui.output_ui("progress_ui"),

        # main area (image + buttons OR done message)
        ui.output_ui("main_ui"),

        ui.tags.hr(class_="section"),

        # stats toggle button (hidden until at least 1 result)
        ui.output_ui("stats_btn_ui"),

        # stats panel
        ui.output_ui("stats_ui"),

        # download button (hidden until at least 1 result)
        ui.output_ui("download_btn_ui"),

        # reset button (hidden until at least 1 result)
        ui.output_ui("reset_btn_ui"),
    ),
)


# ── Server ─────────────────────────────────────────────────────────────────────
def server(input, output, session):

    # ── Reactive state ─────────────────────────────────────────────────────────
    _images: list[tuple[str, str]] = load_image_list()

    all_images  = reactive.Value(_images)
    seen        = reactive.Value(set())
    results     = reactive.Value([])      # list of {path, source, label}
    current     = reactive.Value(random.choice(_images) if _images else None)
    show_stats  = reactive.Value(False)

    def pick_next():
        unseen = [img for img in all_images() if img[0] not in seen()]
        return random.choice(unseen) if unseen else None

    # ── Label callbacks ────────────────────────────────────────────────────────
    @reactive.effect
    @reactive.event(input.btn_good)
    def _on_good():
        _record("good")

    @reactive.effect
    @reactive.event(input.btn_bad)
    def _on_bad():
        _record("bad")

    def _record(label: str):
        cur = current()
        if cur is None:
            return
        path, source = cur
        results.set(results() + [{"path": path, "source": source, "label": label}])
        seen.set(seen() | {path})
        current.set(pick_next())
        show_stats.set(False)

    @reactive.effect
    @reactive.event(input.btn_stats)
    def _toggle_stats():
        show_stats.set(not show_stats())

    @reactive.effect
    @reactive.event(input.btn_reset)
    def _reset():
        fresh = load_image_list()
        all_images.set(fresh)
        seen.set(set())
        results.set([])
        current.set(random.choice(fresh) if fresh else None)
        show_stats.set(False)

    # ── Renders ────────────────────────────────────────────────────────────────
    @render.ui
    def progress_ui():
        n_total = len(all_images())
        n_done  = len(results())
        pct     = round(n_done / n_total * 100) if n_total else 0
        return ui.div(
            ui.div(ui.div(style=f"width:{pct}%", class_="prog-fill"), class_="prog-wrap"),
            ui.div(f"{n_done} / {n_total} labeled", class_="prog-label"),
        )

    @render.ui
    def main_ui():
        imgs = all_images()
        if not imgs:
            return ui.p("⚠️ No images found. Create images/random/ and images/network/.",
                        style="color:#ef4444;")
        cur = current()
        if cur is None:
            return ui.div({"class": "done-banner"}, "🎉 All images labeled!")
        path, _ = cur
        src = path_to_data_uri(path)
        return ui.div(
            ui.div(ui.tags.img(src=src), class_="img-frame"),
            ui.div(
                {"class": "btn-row"},
                ui.input_action_button("btn_good", "✅  Good", class_="btn-good"),
                ui.input_action_button("btn_bad",  "❌  Bad",  class_="btn-bad"),
            ),
        )

    @render.ui
    def stats_btn_ui():
        if not results():
            return ui.div()
        lbl = "📊  Hide Statistics" if show_stats() else "📊  Show Statistics"
        return ui.input_action_button("btn_stats", lbl, class_="btn-secondary btn-stats")

    @render.ui
    def stats_ui():
        if not show_stats() or not results():
            return ui.div()

        res = results()
        rg = sum(1 for r in res if r["source"] == "random"  and r["label"] == "good")
        rb = sum(1 for r in res if r["source"] == "random"  and r["label"] == "bad")
        ng = sum(1 for r in res if r["source"] == "network" and r["label"] == "good")
        nb = sum(1 for r in res if r["source"] == "network" and r["label"] == "bad")
        nr = rg + rb
        nn = ng + nb

        # highlight the larger cell per row
        def hi(val, row_max):
            return {"class": "cell-hi"} if val == row_max and val > 0 else {}

        return ui.div(
            ui.div(
                {"class": "metric-strip"},
                ui.div(ui.div(str(len(res)), class_="metric-val"),
                       ui.div("Total labeled",   class_="metric-lbl"), class_="metric-box"),
                ui.div(ui.div(str(nr),           class_="metric-val"),
                       ui.div("Random images",   class_="metric-lbl"), class_="metric-box"),
                ui.div(ui.div(str(nn),           class_="metric-val"),
                       ui.div("Network images",  class_="metric-lbl"), class_="metric-box"),
            ),
            ui.tags.h5("Breakdown", style="margin:0 0 .6rem;font-size:1rem;"),
            ui.div(
                {"class": "matrix-wrap"},
                ui.tags.table(
                    ui.tags.thead(ui.tags.tr(
                        ui.tags.th("Source"),
                        ui.tags.th("✅ Good"),
                        ui.tags.th("❌ Bad"),
                        ui.tags.th("Total"),
                    )),
                    ui.tags.tbody(
                        ui.tags.tr(
                            ui.tags.td("Random"),
                            ui.tags.td(str(rg), **hi(rg, max(rg, rb))),
                            ui.tags.td(str(rb), **hi(rb, max(rg, rb))),
                            ui.tags.td(str(nr)),
                        ),
                        ui.tags.tr(
                            ui.tags.td("Network"),
                            ui.tags.td(str(ng), **hi(ng, max(ng, nb))),
                            ui.tags.td(str(nb), **hi(nb, max(ng, nb))),
                            ui.tags.td(str(nn)),
                        ),
                    ),
                )
            ),
            ui.output_plot("bar_chart"),
        )

    @render.plot
    def bar_chart():
        res = results()
        if not res:
            return

        rg = sum(1 for r in res if r["source"] == "random"  and r["label"] == "good")
        rb = sum(1 for r in res if r["source"] == "random"  and r["label"] == "bad")
        ng = sum(1 for r in res if r["source"] == "network" and r["label"] == "good")
        nb = sum(1 for r in res if r["source"] == "network" and r["label"] == "bad")

        fig, ax = plt.subplots(figsize=(6, 3))
        x     = np.arange(2)
        width = 0.35

        bars_good = ax.bar(x - width/2, [rg, ng], width, label="Good",
                           color="#22c55e", zorder=3)
        bars_bad  = ax.bar(x + width/2, [rb, nb], width, label="Bad",
                           color="#ef4444", zorder=3)

        for bar in list(bars_good) + list(bars_bad):
            h = bar.get_height()
            if h > 0:
                ax.text(bar.get_x() + bar.get_width()/2, h + .08, str(int(h)),
                        ha="center", va="bottom", fontsize=9, fontweight="bold")

        ax.set_xticks(x)
        ax.set_xticklabels(["Random", "Network"], fontsize=11)
        ax.yaxis.set_major_locator(mticker.MaxNLocator(integer=True))
        ax.set_ylabel("Count")
        ax.legend()
        ax.grid(axis="y", linestyle="--", alpha=.5, zorder=0)
        ax.set_axisbelow(True)
        ax.spines[["top", "right"]].set_visible(False)
        fig.patch.set_alpha(0)
        ax.set_facecolor("#f9fafb")
        fig.tight_layout()
        return fig

    @render.ui
    def download_btn_ui():
        if not results():
            return ui.div()
        return ui.div(
            ui.download_button("download_data", "📥  Download Results (CSV)",
                             class_="btn-secondary",
                             style="background: #3b82f6; color: #fff; margin-bottom: .6rem;"),
        )

    @render.download(
        filename="pattern_rating_results.csv",
        media_type="text/csv",
    )
    def download_data():
        res = results()
        if not res:
            return

        # Create CSV content
        output = io.StringIO()
        fieldnames = ["path", "source", "label"]
        writer = csv.DictWriter(output, fieldnames=fieldnames)
        writer.writeheader()
        for row in res:
            writer.writerow(row)

        # Also append summary statistics
        rg = sum(1 for r in res if r["source"] == "random" and r["label"] == "good")
        rb = sum(1 for r in res if r["source"] == "random" and r["label"] == "bad")
        ng = sum(1 for r in res if r["source"] == "network" and r["label"] == "good")
        nb = sum(1 for r in res if r["source"] == "network" and r["label"] == "bad")
        nr = rg + rb
        nn = ng + nb

        output.write("\n\nSummary Statistics\n")
        output.write("Source,Good,Bad,Total\n")
        output.write(f"Random,{rg},{rb},{nr}\n")
        output.write(f"Network,{ng},{nb},{nn}\n")
        output.write(f"Total,{rg+ng},{rb+nb},{len(res)}\n")

        yield output.getvalue().encode("utf-8")

    @render.ui
    def reset_btn_ui():
        if not results():
            return ui.div()
        return ui.input_action_button("btn_reset", "🔄  Reset session",
                                      class_="btn-secondary btn-reset",
                                      style="margin-top:.4rem;")


app = App(app_ui, server)
