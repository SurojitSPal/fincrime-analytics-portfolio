"""The Argus dashboard look for this pane: it imports the dashboard's own theme file, read-only."""
from __future__ import annotations

import html

import streamlit as st

import core  # noqa: F401  (puts argus/dashboard on the import path)
import theme as T

COLOURS = {"PASS": T.MINT, "FAIL": T.CORAL, "NOT TESTED": T.MUTED, "NOT TESTABLE": T.GOLD}


def apply() -> None:
    st.markdown(T.CSS, unsafe_allow_html=True)


def header(title: str, sub: str) -> None:
    st.markdown(f'<div class="hero"><div><h1>{html.escape(title)}</h1><div class="sub">{html.escape(sub)}</div></div></div>',
                unsafe_allow_html=True)


def band(items) -> None:
    cells = "".join(f'<div class="kb-i"><div class="kb-l">{html.escape(str(l))}</div><div class="kb-v">{html.escape(str(v))}</div>'
                    f'<div class="kb-s">{html.escape(str(s))}</div></div>' for l, v, s in items)
    st.markdown(f'<div class="kb">{cells}</div>', unsafe_allow_html=True)


def title(text: str) -> None:
    st.markdown(f'<div class="pt">{html.escape(text)}</div>', unsafe_allow_html=True)


def note(text: str) -> None:
    st.markdown(f'<div class="note">{html.escape(text)}</div>', unsafe_allow_html=True)


# A long result such as NOT TESTABLE is set smaller and may wrap, so it stays inside its card.
TILE_CSS = (
    "<style>"
    ".ss.ss-dq .ss-i{padding:9px 11px}"
    ".ss.ss-dq .ss-i .ss-v{font-size:clamp(1.05rem,1.4vw,1.5rem)}"
    ".ss.ss-dq .ss-i .ss-v.long{font-size:clamp(.9rem,1.05vw,1.15rem);white-space:normal}"
    "</style>")


def tiles(rows) -> None:
    """One coloured card per quality dimension."""
    cards = "".join(
        f'<div class="ss-i" style="--c:{COLOURS.get(r["Result"], T.MUTED)}"><div class="ss-l">{html.escape(r["Dimension"])}</div>'
        f'<div class="ss-v{" long" if len(r["Result"]) > 8 else ""}" style="color:{COLOURS.get(r["Result"], T.MUTED)}">{html.escape(r["Result"])}</div>'
        f'<div class="ss-s">{r["Rules failed"]} of {r["Rules run"]} rules failed</div></div>' for r in rows)
    st.markdown(f'{TILE_CSS}<div class="ss ss-dq" style="grid-template-columns:repeat(auto-fit,minmax(150px,1fr))">{cards}</div>',
                unsafe_allow_html=True)


def flow(steps) -> None:
    """A left-to-right chain of boxes."""
    arrow = f'<div style="align-self:center;color:{T.GOLD};font-size:1.4rem">→</div>'
    boxes = arrow.join(
        f'<div style="flex:1;background:{T.PANEL};border:1px solid #2E4A8F;border-radius:10px;padding:10px 12px;min-width:0">'
        f'<div style="color:{T.GOLD_T};font-weight:700">{html.escape(t)}</div>'
        f'<div style="color:{T.TEXT};font-size:.84rem">{html.escape(d)}</div></div>' for t, d in steps)
    st.markdown(f'<div style="display:flex;gap:8px;align-items:stretch;margin:6px 0 12px">{boxes}</div>', unsafe_allow_html=True)


def footer() -> None:
    st.markdown('<div class="foot">ARGUS · Data management · Surojit S Pal · synthetic data in this repository · '
                'leads, never verdicts</div>', unsafe_allow_html=True)
