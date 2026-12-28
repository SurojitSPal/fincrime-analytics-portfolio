"""A stand-in for streamlit, so the app's screens can be run in a test without a browser.
Every call is accepted; choices return their first option (or the pane named in STUB_PANE)."""
import os
import types


class _Stop(Exception):
    pass


class Box:
    def __getattr__(self, name):
        return getattr(st, name)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _choice(label, options, index=0, **k):
    options = list(options)
    if k.get("key") == "pane" and os.environ.get("STUB_PANE"):
        return os.environ["STUB_PANE"]
    return options[index if index is not None else 0] if options else None


def _noop(*a, **k):
    return Box()


st = types.ModuleType("streamlit")
st.__dict__.update({
    "set_page_config": _noop, "title": _noop, "subheader": _noop, "markdown": _noop, "caption": _noop, "write": _noop,
    "info": _noop, "warning": _noop, "error": _noop, "metric": _noop, "dataframe": _noop, "line_chart": _noop,
    "bar_chart": _noop, "download_button": lambda *a, **k: False, "link_button": _noop, "button": lambda *a, **k: False,
    "radio": _choice, "selectbox": _choice, "text_input": lambda *a, **k: os.environ.get("STUB_TEXT", ""),
    "columns": lambda spec, **k: [Box() for _ in range(spec if isinstance(spec, int) else len(spec))],
    "expander": _noop, "container": _noop, "spinner": _noop, "rerun": _noop,
    "stop": lambda: (_ for _ in ()).throw(_Stop()),
    "cache_data": types.SimpleNamespace(clear=lambda: None),
})
st.cache_data = type("CD", (), {"__call__": lambda self, *a, **k: (a[0] if a and callable(a[0]) else (lambda f: f)),
                                "clear": staticmethod(lambda: None)})()
st.sidebar = Box()
StopApp = _Stop
