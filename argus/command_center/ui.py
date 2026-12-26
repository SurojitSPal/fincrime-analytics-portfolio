"""A thin layer between the screens and the page, so the same screen code can draw two ways:

- StUI: the live Streamlit page (cc_app.py).
- HtmlUI: a static HTML picture of a screen (tools/build_preview.py), used for previews and checks.

Screens only call: columns, panel, html, chart, select, radio, text, multiselect, toggle, fragment.
"""
from __future__ import annotations

import html as _h
import itertools

import cc_charts as C

_ids = itertools.count()


class StUI:
    def __init__(self, target):
        self.t = target
        self.live = True

    def columns(self, ratios, gap="small", vertical_alignment="top"):
        return [StUI(c) for c in self.t.columns(ratios, gap=gap, vertical_alignment=vertical_alignment)]

    def panel(self, key: str):
        return StUI(self.t.container(key=f"ccp_{key}"))

    def box(self, key: str):
        """A plain keyed group (no styling), so the tour can point at it."""
        return StUI(self.t.container(key=key))

    def html(self, s: str):
        self.t.markdown(s, unsafe_allow_html=True)

    def chart(self, fig, key: str):
        self.t.plotly_chart(fig, width="stretch", config=C.config_for(fig), key=f"cc_ch_{key}")

    def select(self, label, options, key, index=0, fmt=None):
        return self.t.selectbox(label, options, index=index, key=key, format_func=fmt or str, label_visibility="collapsed")

    def radio(self, label, options, key, index=0):
        return self.t.radio(label, options, index=index, key=key, horizontal=True, label_visibility="collapsed")

    def text(self, label, key, placeholder=""):
        return self.t.text_input(label, key=key, placeholder=placeholder, label_visibility="collapsed")

    def multiselect(self, label, options, default, key):
        return self.t.multiselect(label, options, default=default, key=key)

    def toggle(self, label, key, value=True):
        return self.t.toggle(label, value=value, key=key)

    def popover(self, label, key=None):
        import inspect
        if key is None or "key" in inspect.signature(self.t.popover).parameters:
            return StUI(self.t.popover(label, width="stretch", key=key) if key else self.t.popover(label, width="stretch"))
        # Streamlit before popover(key=...) (e.g. 1.51): a keyed container keeps the st-key-... class the tour points at
        return StUI(self.t.container(key=key).popover(label, width="stretch"))

    def fragment(self, fn, run_every=None):
        import streamlit as st
        with self.t:                     # the fragment writes through `st`, so it stays inside its own container
            st.fragment(run_every=run_every)(lambda: fn(StUI(st)))()


class HtmlUI:
    """Collects the same calls into HTML. Widgets show their default value and do nothing."""

    def __init__(self, kind="root", ratio=1.0, key=""):
        self.kind, self.ratio, self.key = kind, ratio, key
        self.parts: list = []
        self.live = False

    def columns(self, ratios, gap="small", vertical_alignment="top"):
        row = HtmlUI("row")
        cols = [HtmlUI("col", r) for r in ratios]
        row.parts = cols
        self.parts.append(row)
        return cols

    def panel(self, key: str):
        p = HtmlUI("panel", key=key)
        self.parts.append(p)
        return p

    def box(self, key: str):
        b = HtmlUI("box", key=key)
        self.parts.append(b)
        return b

    def html(self, s: str):
        self.parts.append(s)

    def chart(self, fig, key: str):
        div = f"chart_{key}_{next(_ids)}"
        self.parts.append(fig.to_html(full_html=False, include_plotlyjs=False, config=C.config_for(fig), div_id=div))

    def _box(self, text, key=""):
        self.parts.append(f'<div class="fake-in st-key-{_h.escape(str(key))}">{_h.escape(str(text))}</div>')

    def select(self, label, options, key, index=0, fmt=None):
        v = list(options)[index]
        self._box((fmt or str)(v) + "  ▾", key)
        return v

    def radio(self, label, options, key, index=0):
        opts = list(options)
        self.parts.append(f'<div class="fake-radio st-key-{key}">' + "".join(
            f'<span class="{"on" if i == index else ""}">{_h.escape(o)}</span>' for i, o in enumerate(opts)) + "</div>")
        return opts[index]

    def text(self, label, key, placeholder=""):
        self.parts.append(f'<div class="fake-in muted st-key-{key}">🔍 {_h.escape(placeholder)}</div>')
        return ""

    def multiselect(self, label, options, default, key):
        return list(default)

    def toggle(self, label, key, value=True):
        return value

    def popover(self, label, key=None):
        self._box(label + "  ▾", key or "")
        return HtmlUI("hidden")

    def fragment(self, fn, run_every=None):
        fn(self)

    def render(self) -> str:
        inner = "".join(p if isinstance(p, str) else p.render() for p in self.parts)
        if self.kind == "row":
            return f'<div class="h-row">{inner}</div>'
        if self.kind == "col":
            return f'<div class="h-col" style="flex:{self.ratio} 1 0">{inner}</div>'
        if self.kind == "panel":
            return f'<div class="h-panel st-key-ccp_{self.key}">{inner}</div>'
        if self.kind == "box":
            return f'<div class="h-box st-key-{self.key}">{inner}</div>'
        if self.kind == "hidden":
            return ""
        return inner


PREVIEW_CSS = """
<style>
body { margin:0; }
.h-row { display:flex; gap:12px; align-items:stretch; margin-bottom:12px; }
.h-col { min-width:0; display:flex; flex-direction:column; gap:12px; }
.h-panel { display:flex; flex-direction:column; gap:6px; }
.h-box > .h-row { margin-bottom:0; }
.tour-btn { width:100%; margin:10px 0 4px; padding:8px 10px; border-radius:10px; border:1px solid rgba(31,209,165,.45); background:rgba(31,209,165,.1);
  color:#E6EEF2; font:inherit; font-size:.84rem; cursor:pointer; }
.fake-in { border:1px solid rgba(120,200,190,.13); background:rgba(18,31,41,.85); border-radius:10px; padding:8px 12px; color:#E6EEF2; font-size:.82rem; }
.fake-in.muted { color:#8396A3; }
.fake-radio { display:flex; gap:6px; flex-wrap:wrap; }
.fake-radio span { font-size:.74rem; color:#8396A3; border:1px solid rgba(120,200,190,.13); padding:3px 10px; border-radius:8px; }
.fake-radio span.on { color:#fff; border-color:rgba(31,209,165,.5); background:rgba(31,209,165,.12); }
.h-shell { display:flex; min-height:100vh; }
.h-side { width:250px; flex:none; padding:16px 14px; }
.h-main { flex:1; min-width:0; padding:18px 20px; }
.h-nav a { text-decoration:none; }
.h-nav div { padding:8px 10px; border-radius:10px; color:#C9D6DD; font-size:.86rem; margin-bottom:2px; }
.h-nav div.on { color:#fff; border:1px solid rgba(31,209,165,.35); background:linear-gradient(90deg,rgba(31,209,165,.16),rgba(31,209,165,.03)); }
</style>
"""
