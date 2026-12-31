"""The Argus dashboard look for this pane: same background, panels, gold titles, fonts and chart colours.

Nothing is copied by hand: it imports the dashboard's own theme file (argus/dashboard/theme.py), read-only, so the
pane always looks like the dashboard, and a change of colours there shows here too. The theme in .streamlit/config.toml
is the dashboard's, copied as it is (Streamlit needs it in the folder the app starts from).
"""
from __future__ import annotations

import html

import streamlit as st

import loader  # noqa: F401  (puts argus/dashboard on the import path)
import theme as T  # the ARGUS dashboard theme, used read-only

ARGUS_C, MH_C, BOTH_C, NEITHER_C = T.CYAN, T.GOLD, T.MINT, T.MUTED


def apply() -> None:
    """The dashboard's own CSS: navy gradient background, panels, gold titles, KPI band, fonts."""
    st.markdown(T.CSS, unsafe_allow_html=True)


def header(title: str, sub: str) -> None:
    with st.container(key="hdr"):
        st.markdown(f'<div class="hdr-t" title="{html.escape(title)}">{html.escape(title)}</div>'
                    f'<div class="hdr-s">{sub}</div>', unsafe_allow_html=True)


def band(items) -> None:
    """The dashboard's KPI band: gold labels, big white numbers, a small line under each."""
    cells = "".join(f'<div class="kb-i"><div class="kb-l" title="{html.escape(l)}">{html.escape(l)}</div>'
                    f'<div class="kb-v">{v}</div><div class="kb-s">{html.escape(s)}</div></div>' for l, v, s in items)
    st.markdown(f'<div class="kb">{cells}</div>', unsafe_allow_html=True)


def title(text: str) -> None:
    """A gold panel title, as on the dashboard."""
    st.markdown(f'<div class="pt">{html.escape(text)}</div>', unsafe_allow_html=True)


def note(text: str) -> None:
    st.markdown(f'<div class="note">{text}</div>', unsafe_allow_html=True)


def footer() -> None:
    st.markdown('<div class="foot">ARGUS · MuleHunter parallel run (simulated score) · Surojit S Pal · synthetic data · '
                'leads, never verdicts</div>', unsafe_allow_html=True)


def style(fig, chart_title: str | None = None, h: int = 340, legend: bool = False):
    """The dashboard's chart style: navy panel, muted grid, gold title, the same font and hover box."""
    fig.update_layout(
        height=h, margin=dict(l=12, r=12, t=34 if chart_title else 12, b=10), paper_bgcolor=T.PANEL, plot_bgcolor=T.PANEL,
        font=dict(family=T.FONT, color=T.TEXT, size=12), showlegend=legend,
        legend=dict(orientation="h", y=1.0, x=1, xanchor="right", yanchor="bottom", font=dict(color=T.MUTED)),
        hoverlabel=dict(bgcolor=T.BG, font_color="#fff", bordercolor=T.CYAN),
        title=dict(text=chart_title or "", x=0.01, font=dict(size=14, color=T.GOLD_T)))
    fig.update_xaxes(gridcolor=T.GRID, zerolinecolor=T.GRID, linecolor=T.GRID, tickfont=dict(color=T.MUTED))
    fig.update_yaxes(gridcolor=T.GRID, zerolinecolor=T.GRID, linecolor=T.GRID, tickfont=dict(color=T.MUTED))
    return fig
