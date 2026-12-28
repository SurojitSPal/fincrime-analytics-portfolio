"""ARGUS Hub: one screen to start, open and stop every Argus part (like Anaconda Navigator, for Argus).

Run:  streamlit run hub_app.py --server.port 8760 --server.address 127.0.0.1   (ARGUS_Hub.bat does this)
Everything runs on this computer only. The Hub reads no data file and sends no data to any part:
it only starts a part, opens its page in a new tab, runs its command, or stops it.
"""
from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent))
import control as C            # noqa: E402
import movepack as M           # noqa: E402
from parts import GROUPS, HUB_PORT, PARTS, REPO  # noqa: E402

st.set_page_config(page_title="ARGUS Hub", page_icon="🧭", layout="wide")
st.markdown("""<style>
.block-container { padding-top: 1.4rem; }
div[class*="st-key-tile_"] { min-height: 190px; }
div[class*="st-key-tile_"] p { margin-bottom: .25rem; }
</style>""", unsafe_allow_html=True)

ss = st.session_state
ss.setdefault("notes", [])
ss.setdefault("outputs", {})
settings = C.load_settings()


def note(ok: bool, msg: str) -> None:
    ss["notes"].append((ok, msg))


# ------------------------------------------------------------------ sidebar: settings and move pack
sb = st.sidebar
sb.markdown("## 🧭 ARGUS Hub")
sb.caption(f"This computer only · 127.0.0.1:{HUB_PORT}")

with sb.expander("⚙️ Settings", expanded=False):
    web_parts = [p for p in PARTS if p.kind == "web"]
    usual = st.multiselect("My usual set (started by one button)", [p.key for p in web_parts],
                           default=[k for k in settings["usual"] if k in {p.key for p in web_parts}],
                           format_func=lambda k: next(p.name for p in web_parts if p.key == k), key="set_usual")
    db_host = st.text_input("THEMIS database address", settings["db_host"], key="set_db_host")
    db_port = st.number_input("THEMIS database port", 1, 65535, int(settings["db_port"]), key="set_db_port")
    if st.button("Save settings", key="save_settings", width="stretch"):
        C.save_settings({**settings, "usual": usual, "db_host": db_host.strip() or "127.0.0.1", "db_port": int(db_port)})
        note(True, "Settings saved on this laptop.")
        st.rerun()

with sb.expander("🚚 Move to a new laptop", expanded=False):
    st.caption("Packs this laptop's own records (sign-offs, review decisions, desk states, Hub settings) into one zip. "
               "Spreadsheets, upload copies and anything that looks like real data are never packed.")
    if st.button("Make move pack", key="mp_make", width="stretch"):
        path, msg = M.make()
        note(path is not None, msg)
        if path:
            ss["mp_path"] = str(path)
    if ss.get("mp_path") and Path(ss["mp_path"]).exists():
        p = Path(ss["mp_path"])
        st.download_button(f"Download {p.name}", p.read_bytes(), p.name, "application/zip", key="mp_dl", width="stretch")
        st.caption("Also saved in argus/hub/local/move_packs/.")
    st.divider()
    up = st.file_uploader("Restore a move pack (on the new laptop)", type=["zip"], key="mp_up")
    if up is not None:
        try:
            good, bad = M.check(up.getvalue())
            st.caption(f"{len(good)} file(s) to restore" + (f", {len(bad)} refused by the data rules." if bad else "."))
            if st.button("Restore now", key="mp_restore", type="primary", width="stretch", disabled=not good):
                note(True, M.restore(up.getvalue()))
                st.rerun()
        except Exception as e:  # not a zip, or not a move pack
            st.warning(f"Cannot use this file: {e}")

with sb.expander("🔒 Data rules", expanded=False):
    st.markdown("- Every part runs on fictional data, on this computer only.\n"
                "- Real NCRP exports stay on this laptop. They never go in a move pack or to GitHub.\n"
                "- Every result is a lead, never a verdict. A person always decides.")

# ------------------------------------------------------------------ header and health bar
st.markdown("# 🧭 ARGUS Hub")
st.caption("One screen for every Argus part. Press Start, then Open. Parts start only when you press them, "
           "so a slower laptop is not loaded with everything at once.")

h = C.health(settings)
age = C.lists_age_days()
cols = st.columns(5)
cols[0].metric("Python", h["python"], h["env"] or "Anaconda", delta_color="off")
cols[1].metric("Free memory", f"{h['ram_free_gb']} GB" if h["ram_free_gb"] is not None else "n/a",
               f"of {h['ram_total_gb']} GB" if h["ram_total_gb"] else "", delta_color="off")
cols[2].metric("Free disk", f"{h['disk_free_gb']} GB" if h["disk_free_gb"] is not None else "n/a", "", delta_color="off")
cols[3].metric("THEMIS database", "Running" if h["db"] else "Not running", "needed by THEMIS and ATLAS", delta_color="off")
cols[4].metric("Sanctions lists", h["lists"] or "Not downloaded",
               ("over 1 day old" if age is not None and age > 1 else "current") if h["lists"] else "",
               delta_color="inverse" if age is not None and age > 1 else "off")

a1, a2, a3, _ = st.columns([1.2, 1, 1, 3])
if a1.button("▶ Start my usual set", key="start_usual", type="primary", width="stretch"):
    with st.spinner("Starting your usual set..."):
        for name, ok, msg in C.start_usual(settings) or [("", False, "Your usual set is empty. Choose it in Settings.")]:
            note(ok, msg)
    st.rerun()
if a2.button("■ Stop all", key="stop_all", width="stretch"):
    res = C.stop_all()
    for name, ok, msg in res or [("", True, "Nothing was running.")]:
        note(ok, msg)
    st.rerun()
if a3.button("↻ Refresh", key="refresh", width="stretch"):
    st.rerun()

for ok, msg in ss["notes"]:
    (st.success if ok else st.warning)(msg)
ss["notes"] = []


# ------------------------------------------------------------------ tiles
def light(p) -> str:
    if not p.installed():
        return "⛔ Not installed"
    if p.kind == "web":
        if C.running(p):
            return "🟢 Running"
        return "🟠 Needs the database" if p.needs_db and not h["db"] else "⚪ Not running"
    if p.kind == "cmd":
        return "🟠 Needs the database" if p.needs_db and not h["db"] else "⚪ Ready to run"
    return "⚪ Opens in its own program"


def tile(col, p) -> None:
    box = col.container(border=True, key=f"tile_{p.key}")
    box.markdown(f"**{p.emoji} {p.name}**  \n{light(p)}")
    box.caption(p.purpose)
    inst = p.installed()
    if not inst and p.note:
        box.caption(f"ℹ️ {p.note}")
    if p.kind == "web":
        b1, b2 = box.columns(2)
        if inst and C.running(p):
            b1.link_button("Open ↗", p.url, width="stretch", type="primary", help=f"Opens {p.url} in a new tab")
            if b2.button("Stop", key=f"stop_{p.key}", width="stretch"):
                note(*C.stop(p))
                st.rerun()
        else:
            if b1.button("Start", key=f"start_{p.key}", width="stretch", type="primary",
                         disabled=not inst or (p.needs_db and not h["db"])):
                with st.spinner(f"Starting {p.name}..."):
                    note(*C.start(p))
                st.rerun()
            b2.button("Stop", key=f"stop_{p.key}", width="stretch", disabled=True)
    elif p.kind == "cmd":
        for i, (label, args) in enumerate(p.commands):
            if box.button(label, key=f"cmd_{p.key}_{i}", width="stretch", disabled=not inst or (p.needs_db and not h["db"])):
                with st.spinner(f"{label}... (this can take a minute)"):
                    ok, out = C.run_command(p, args)
                ss["outputs"][p.key] = (label, ok, out)
        if p.key in ss["outputs"]:
            label, ok, out = ss["outputs"][p.key]
            with box.expander(f"{'✅' if ok else '⚠️'} Result: {label}", expanded=False):
                st.code(out, language=None)
    else:
        if box.button("Open", key=f"open_{p.key}", width="stretch", type="primary", disabled=not inst):
            note(*C.open_file(p.path))
            st.rerun()
    meta = []
    if p.port:
        meta.append(f"127.0.0.1:{p.port}")
    if p.sop:
        meta.append(f"SOP {p.sop}")
    if meta:
        box.caption(" · ".join(meta))
    if p.guide and (REPO / p.guide).exists() and sys.platform == "win32":
        if box.button("📖 Guide", key=f"guide_{p.key}", width="stretch"):
            note(*C.open_file(REPO / p.guide))
            st.rerun()


for gkey, gtitle, gdesc in GROUPS:
    members = [p for p in PARTS if p.group == gkey]
    st.markdown(f"### {gtitle}")
    st.caption(gdesc)
    for row in range(0, len(members), 3):
        cs = st.columns(3)
        for col, p in zip(cs, members[row:row + 3]):
            tile(col, p)

st.divider()
st.caption("ARGUS Hub starts and opens parts only. It reads no data file and sends nothing over the network. "
           "Designed by Surojit S Pal; software written with Claude to that design.")
