"""Draws every Command Center screen as a static HTML page (no Streamlit needed), from the same screen code.

Used for previews and checks. Widgets show their default value and do nothing; links show as links.
    python tools/build_preview.py [output_folder]          (default: preview/ next to cc_app.py)
"""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))

import plotly.offline  # noqa: E402

import addons as A  # noqa: E402
import cc_data as D  # noqa: E402
import cc_theme as T  # noqa: E402
import cc_tour  # noqa: E402
import cc_views as V  # noqa: E402
from ui import PREVIEW_CSS, HtmlUI  # noqa: E402


def page(i: int, w: D.World, plotly_src: str) -> str:
    name, _, fn = V.SCREENS[i]
    ui = HtmlUI()
    ctx = V.Ctx(w=w, days=7, bands=["High", "Medium", "Low"], status={a.key: False for a in A.ADDONS}, preview=True)
    fn(ui, ctx)
    nav = "".join(f'<a href="{fname(j)}"><div class="{"on" if j == i else ""}">{"◉" if j == 0 else "•"}&nbsp; {n}</div></a>'
                  for j, (n, _, _) in enumerate(V.SCREENS))
    adds = "".join(f'<div class="sb-i"><span class="d"></span>{a.emoji} {a.name}</div>' for a in A.ADDONS)
    side = (f'<div class="h-side" data-testid="stSidebar"><div class="brand">{T.LOGO}<div><div class="bt">ARGUS</div>'
            f'<div class="bs">Mule-network intelligence</div></div></div><div class="h-nav st-key-screen">{nav}</div>'
            '<div class="st-key-cc_tour_btn"><button class="tour-btn" onclick="window.ccTour&&window.ccTour()">🧭&nbsp; Take the tour</button></div>'
            f'<div class="st-key-cc_addons"><div class="sb-h">Add-ons</div>{adds}</div><div class="sb-card"><div class="t">🧠 Explainable scores</div><div class="x">'
            'Every score lists the reasons that add up to it. Leads for review, never verdicts. All figures are synthetic.</div></div></div>')
    css = T.CSS.replace(".stApp {", "body {", 1)
    meta = ('<meta name="viewport" content="width=device-width, initial-scale=1"><meta name="claude:search" content="A static preview of the '
            'ARGUS Command Center, a dark financial crime monitoring dashboard with KPI tiles, an India risk heatmap, alert tables and charts. '
            'Nine screens cover transaction monitoring, mule accounts, sanctions screening, KYC, cases, geography, control testing and the AI '
            'risk score. All figures are synthetic.">')
    note = ('<div class="hd-s" style="margin:-6px 0 10px;color:#F5A524">Static preview of the Streamlit app: buttons, filters and the live '
            'feed only work in the app itself. Synthetic data.</div>')
    return (f'<!DOCTYPE html><html><head><meta charset="utf-8"><title>ARGUS Command Center · {name}</title>{meta}{plotly_src}{css}{PREVIEW_CSS}'
            f'</head><body class="stApp"><div class="h-shell">{side}<div class="h-main">{note}{ui.render()}</div></div>'
            f'{cc_tour.preview_js(name)}</body></html>')


def fname(i: int) -> str:
    return "index.html" if i == 0 else V.SCREENS[i][0].lower().replace(" ", "_") + ".html"


def main(out: Path, inline: bool = False) -> list[Path]:
    out.mkdir(parents=True, exist_ok=True)
    w = D.build()
    # Plotly's own script is saved once beside the pages, so the preview needs no internet and every page uses the same copy
    (out / "plotly.min.js").write_text(plotly.offline.get_plotlyjs(), encoding="utf-8")
    src = (f"<script>{plotly.offline.get_plotlyjs()}</script>" if inline
           else '<script src="plotly.min.js" charset="utf-8"></script>')
    files = []
    for i, (name, _, _) in enumerate(V.SCREENS):
        f = out / fname(i)
        f.write_text(page(i, w, src), encoding="utf-8")
        files.append(f)
    return files


if __name__ == "__main__":
    dest = Path(sys.argv[1]) if len(sys.argv) > 1 and not sys.argv[1].startswith("--") else HERE / "preview"
    for f in main(dest, inline="--inline" in sys.argv):
        print(f)
