"""Home screen of the ARGUS dashboard (Phase 12): one large tile per part, each with an icon, its headline number
and a small chart, under a hero band with the hub risk gauge and a whole-India hotspot map.

Display only: every number and mini chart comes from the view the dashboard already built. A click on a tile's
Open button jumps to that part through the same 'goto' route the chart clicks use, so no page, filter or score
logic changes. Three looks (Cards, Grid, Split) are offered; the page tabs above every page are the slim tile bar.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Optional

import streamlit as st

LOOKS = ("Cards", "Grid", "Split")
# variants of the Split look (a second switch appears when Split is picked)
SPLIT_STYLES = ("Map left", "Map right", "Stacked rail", "Big map", "List")
DEFAULT_LOOK = "Split"            # Surojit's pick (30 Dec): Home opens on Split
DEFAULT_SPLIT = "Map left"        # in the Map left style


@dataclass
class Tile:
    key: str             # container key suffix (hometile_<key>)
    icon: str
    name: str
    value: str           # headline number, already formatted (may hold the unit tag)
    value_label: str     # what the number is
    desc: str            # one line on what the part shows
    colour: str
    page: Optional[str] = None                 # page tab to open; None = no jump (add-ons open from the strip)
    on_open: Optional[Callable[[], None]] = None   # extra step before the jump (e.g. open the top hub's profile)
    button: str = "Open"
    chart: str = ""                            # small inline SVG (visuals.py), display only
    chart_label: str = ""


def _tile(t: Tile, compact: bool = False) -> None:
    with st.container(key=f"hometile_{t.key}"):
        chart = (f'<div class="tl-c">{t.chart}</div><div class="tl-cl">{t.chart_label}</div>') if t.chart else ""
        desc = "" if compact else f'<div class="tl-d">{t.desc}</div>'
        st.markdown(f'<div class="tl-top"><span class="tl-ic">{t.icon}</span><span class="tl-n">{t.name}</span></div>'
                    f'<div class="tl-v">{t.value}</div><div class="tl-vl">{t.value_label}</div>'
                    f'{chart}{desc}', unsafe_allow_html=True)
        if t.page is None:
            st.button(t.button, key=f"go_{t.key}", width="stretch", disabled=True)
        elif st.button(t.button, key=f"go_{t.key}", width="stretch", type="primary"):
            if t.on_open:
                t.on_open()
            st.session_state["goto"] = t.page
            st.session_state["nav_n"] = st.session_state.get("nav_n", 0) + 1
            st.rerun()


def _row(t: Tile) -> None:
    """One tile as a slim row: icon, name and number, its mini chart, and the Open button on the right."""
    with st.container(key=f"hometile_{t.key}"):
        c = st.columns([1.35, 1.5, 0.62], gap="small", vertical_alignment="center")
        c[0].markdown(f'<div class="tl-top"><span class="tl-ic">{t.icon}</span><span class="tl-n">{t.name}</span></div>'
                      f'<div class="tl-rv"><span class="tl-v">{t.value}</span><span class="tl-vl">{t.value_label}</span></div>',
                      unsafe_allow_html=True)
        c[1].markdown(f'<div class="tl-c">{t.chart}</div><div class="tl-cl">{t.chart_label}</div>' if t.chart else "",
                      unsafe_allow_html=True)
        if t.page is None:
            c[2].button("Strip at top", key=f"go_{t.key}", width="stretch", disabled=True)
        elif c[2].button(t.button, key=f"go_{t.key}", width="stretch", type="primary"):
            if t.on_open:
                t.on_open()
            st.session_state["goto"] = t.page
            st.session_state["nav_n"] = st.session_state.get("nav_n", 0) + 1
            st.rerun()


def _colours(tiles):
    st.markdown("<style>" + "".join(f".st-key-hometile_{t.key}{{--tc:{t.colour}}}" for t in tiles) + "</style>", unsafe_allow_html=True)


def _grid(tiles, per_row, compact=False):
    for i in range(0, len(tiles), per_row):
        row = tiles[i:i + per_row]
        cols = st.columns(len(row) if i else per_row, gap="small")   # a short last row spreads across the full width
        for col, t in zip(cols, row):
            with col:
                _tile(t, compact)


def render(tiles: list[Tile], hero_html: str = "", side_html: str = "", look: str = DEFAULT_LOOK,
           split_style: str = DEFAULT_SPLIT, rail_html: str = "", bigmap_html: str = "") -> None:
    """Draw the home screen in one of the three looks (and, for Split, one of its variants).
    hero_html: the band across the top; side_html: map and gauge panel; rail_html: map, gauge, ring and trend stacked;
    bigmap_html: a large map with the top 10 hotspot list beside it. All display only."""
    _colours(tiles)
    if look == "Split":
        if split_style == "Map right":            # tiles first, the map and gauge panel on the right
            left, right = st.columns([2.1, 1], gap="small")
            with left:
                _grid(tiles, 3, compact=True)
            with right:
                st.markdown(side_html, unsafe_allow_html=True)
        elif split_style == "Stacked rail":       # a narrow rail of map, gauge, loss ring and trend; tiles two a row
            left, right = st.columns([1, 2.2], gap="small")
            with left:
                st.markdown(rail_html, unsafe_allow_html=True)
            with right:
                _grid(tiles, 2, compact=True)
        elif split_style == "Big map":            # half the width for a big map and the top 10 list; tiles two a row
            left, right = st.columns([1.25, 1], gap="small")
            with left:
                st.markdown(bigmap_html, unsafe_allow_html=True)
            with right:
                _grid(tiles, 2, compact=True)
        elif split_style == "List":               # map and gauge panel, tiles as slim rows with their mini charts
            left, right = st.columns([1, 2.1], gap="small")
            with left:
                st.markdown(side_html, unsafe_allow_html=True)
            with right:
                for t in tiles:
                    _row(t)
        else:                                     # Map left: tall map and gauge panel on the left, tiles on the right
            left, right = st.columns([1, 2.1], gap="small")
            with left:
                st.markdown(side_html, unsafe_allow_html=True)
            with right:
                _grid(tiles, 3, compact=True)
        return
    st.markdown(hero_html, unsafe_allow_html=True)
    if look == "Grid":                        # everything on one screen: 5 short tiles a row
        _grid(tiles, 5, compact=True)
    else:                                     # Cards: 3 a row, full tiles with a line on each part
        _grid(tiles, 3)
