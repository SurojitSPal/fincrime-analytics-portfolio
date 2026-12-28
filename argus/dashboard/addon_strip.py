"""Add-on strip along the top of the ARGUS dashboard (replaces the add-on cards that filled the sidebar).

One compact row of buttons, so the sidebar starts with "1 · Load your file" and the main area keeps its full width.
It reuses each add-on's own module (screening_link, command_center_link, lab_link, powerbi_link, tm_alerts_link):
the same running checks, the same start functions and the same button keys. An add-on that is running shows an
Open button (or a drop-down with one link per tab); one that is not running shows its Start button.
The dashboard sends no data to any add-on: each link only opens that add-on in a new browser tab.
"""
from __future__ import annotations

import streamlit as st

import command_center_link as CC
import lab_link as LAB
import powerbi_link as PBI
import screening_link as SCR
import tm_alerts_link as TM
import lea_desk_link as LEA
import hub_link as HUB

CSS = """<style>
.st-key-addon_strip { background: rgba(255,255,255,.025); border: 1px solid rgba(120,200,190,.13); border-radius: 12px;
  padding: 10px 12px !important; gap: .45rem !important; overflow: visible; }
.st-key-addon_strip button, .st-key-addon_strip a { min-height: 2.5rem; }
.st-key-addon_strip button p, .st-key-addon_strip a p { font-size: 15px !important; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
</style>"""


def _start_button(col, label: str, key: str, tip: str, starter, fail_msg: str, note) -> None:
    if col.button(label, key=key, width="stretch", help=tip):
        with st.spinner(f"{label.replace('Start ', 'Starting ')}..."):
            ok = starter()
        if ok:
            st.rerun()
        note.warning(fail_msg)


def entries() -> list[str]:
    """Names of the add-ons installed here, in strip order (for tests and the How-it-works text)."""
    out = []
    for name, ok in (("Sanctions screening", SCR.installed()), ("Command Center", CC.installed()), ("Scenario lab", LAB.lab_installed()),
                     ("Review desk", LAB.desk_installed()), ("Power BI MI report", PBI.installed()), ("TM alerts", TM.installed()), ("LEA requests desk", LEA.installed()), ("ARGUS Hub", HUB.installed())):
        if ok:
            out.append(name)
    return out


def render(target=st) -> None:
    """Draw the strip at the current place in the main area (call before the page header)."""
    names = entries()
    if not names:
        return
    target.markdown(CSS, unsafe_allow_html=True)
    box = target.container(key="addon_strip")
    cols = iter(box.columns(len(names), gap="small"))
    note = box.empty()                                  # a start that fails says so here, under the strip

    if SCR.installed():
        c = next(cols)
        if SCR.running():
            pop = c.popover("🛡️ Sanctions screening", width="stretch", help="UN · OFAC · UAPA lists screened against synthetic customers")
            for label, key, tip in SCR.TABS:
                pop.link_button(f"{label} ↗", f"{SCR.URL}/?tab={key}", width="stretch", help=tip)
            d = SCR.lists_date()
            if (SCR.SCR_DIR / "data" / ".update.lock").exists():
                pop.caption("Updating the lists in the background...")
            pop.caption(f"Lists: {d}. They refresh when ARGUS starts if over 24 hours old." if d
                        else "Lists not downloaded yet: press Update lists now on the Lists tab.")
        else:
            _start_button(c, "🛡️ Start Sanctions screening", "scr_start",
                          "Starts the screening app (public lists, synthetic customers) in a minimised window.",
                          SCR.start, "Sanctions screening did not start. Try argus\\screening\\ARGUS_Screening.bat.", note)

    if CC.installed():
        c = next(cols)
        if CC.running():
            c.link_button("🛰️ Command Center ↗", CC.URL, width="stretch",
                          help="Front page: KPI tiles, India heatmap and one screen per theme. Synthetic data. The dashboard sends it no data.")
        else:
            _start_button(c, "🛰️ Start Command Center", "cc_start", "Starts the Command Center (synthetic data only) in a minimised window.",
                          CC.start, "The Command Center did not start. Try argus\\command_center\\ARGUS_Command_Center.bat.", note)

    if LAB.lab_installed():
        c = next(cols)
        if LAB.lab_running():
            c.link_button("🧪 Scenario lab ↗", LAB.URL, width="stretch",
                          help="Test scenario rules on fictional data with a known answer key.")
        else:
            _start_button(c, "🧪 Start Scenario lab", "lab_start", "Starts the Scenario lab server (synthetic data only) in a minimised window.",
                          LAB.start_lab, "The Scenario lab did not start. Try argus\\scenario_lab\\ARGUS_Scenario_Lab.bat.", note)

    if LAB.desk_installed():
        c = next(cols)
        if LAB.desk_running():
            pop = c.popover("🔎 Review desk", width="stretch", help="Alert review, below-the-line testing, STR drafter, tuning memos, QC sample")
            for label, key, tip in LAB.DESK_TABS:
                pop.link_button(f"{label} ↗", f"{LAB.DESK_URL}/?tab={key}", width="stretch", help=tip)
            pop.caption("Each opens in a new tab, on fictional data.")
        else:
            _start_button(c, "🔎 Start Review desk", "desk_start", "Starts the Review desk server (synthetic data only) in a minimised window.",
                          LAB.start_desk, "The Review desk did not start. Try argus\\scenario_lab\\ARGUS_Review_Desk.bat.", note)

    if PBI.installed():
        c = next(cols)
        pop = c.popover("📊 Power BI MI report", width="stretch", help="The management report in Power BI Desktop (synthetic data only)")
        if pop.button("📊 Open in Power BI Desktop", key="pbi_open", width="stretch", type="primary",
                      help="Opens the management report in Power BI Desktop (synthetic data only)."):
            ok, msg = PBI.open_report()
            st.toast(msg)
            if not ok:
                note.warning(msg)
        for name, what in PBI.PAGES:
            pop.markdown(f"**{name}:** {what}")
        info = PBI.built_on()
        pop.caption((f"Data: {info}. " if info else "") + "Synthetic only. Leads, never verdicts. Guide: argus/powerbi/POWERBI_GUIDE.md")

    if TM.installed():
        c = next(cols)
        if TM.running():
            c.link_button("📈 TM alerts ↗", TM.URL, width="stretch",
                          help="Alert engine, mock case manager, TM analytics dashboard and MIS. Fictional bank. The dashboard sends it no data.")
        else:
            _start_button(c, "📈 Start TM alerts", "tm_start", "Starts the TM alerts app (fictional data only) in a minimised window.",
                          TM.start, "TM alerts did not start. Try argus\\tm_alerts\\ARGUS_TM_Alerts.bat.", note)

    if LEA.installed():
        c = next(cols)
        if LEA.running():
            c.link_button("🚔 LEA desk ↗", LEA.URL, width="stretch",
                          help="Police and cyber cell mails into freeze, lien and unfreeze actions, maker-checker. "
                               "Fictional mails. The dashboard sends it no data.")
        else:
            _start_button(c, "🚔 Start LEA desk", "lea_start", "Starts the LEA requests desk (fictional mails only) in a "
                          "minimised window.", LEA.start,
                          "The LEA requests desk did not start. Try argus\\lea_desk\\ARGUS_LEA_Desk.bat.", note)

    if HUB.installed():
        c = next(cols)
        if HUB.running():
            c.link_button("🧭 ARGUS Hub ↗", HUB.URL, width="stretch",
                          help="One screen to start, open and stop every Argus part. The dashboard sends it no data.")
        else:
            _start_button(c, "🧭 Start ARGUS Hub", "hub_start", "Starts the ARGUS Hub in a minimised window.", HUB.start,
                          "The ARGUS Hub did not start. Try argus\\hub\\ARGUS_Hub.bat.", note)
