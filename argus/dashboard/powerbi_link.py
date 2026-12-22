"""Sidebar entry from the ARGUS dashboard to the Power BI MI report (argus/powerbi).

The report is its own pane: it opens in Power BI Desktop (Windows, free), next to the dashboard,
the same way the Scenario lab and Review desk open in their own tabs. The dashboard sends no data
to it. The report reads only the synthetic CSV files in argus/powerbi/data/, built by
argus/powerbi/build_powerbi_data.py from the repo's own generator, never an uploaded file.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

PBI_DIR = Path(__file__).resolve().parents[1] / "powerbi"
PBIP = PBI_DIR / "ARGUS_MI.pbip"
LOG = PBI_DIR / "data" / "build_log.csv"
PAGES = [("1 Overview", "complaints, loss, month-on-month, % via hub accounts, money frozen, golden hour"),
         ("2 Mule accounts", "accounts by risk band and the top accounts by mule hub score (masked)"),
         ("3 Money trail", "where the money ended: held, moved on, cashed out, sent back; layers reached"),
         ("4 Response time", "API against manual response, actions within 60 minutes, what the bank did")]


def installed() -> bool:
    return PBIP.exists()


def built_on() -> str | None:
    try:
        row = pd.read_csv(LOG).iloc[0]
        return f"{int(row['Complaints']):,} synthetic complaints, {row['FirstDate']} to {row['LastDate']}"
    except Exception:  # no build yet
        return None


def open_report() -> tuple[bool, str]:
    """Point the model at this laptop's data folder, then open the .pbip in Power BI Desktop."""
    if sys.platform != "win32":
        return False, "Power BI Desktop runs on Windows. Open argus\\powerbi\\ARGUS_MI.pbip on your laptop."
    if not (PBI_DIR / "data" / "fact_complaints.csv").exists():
        return False, "The report data is not built yet. Double-click argus\\powerbi\\Open_ARGUS_PowerBI.bat once."
    sys.path.insert(0, str(PBI_DIR / "tools"))
    try:
        import set_data_folder
        set_data_folder.set_folder(str(PBI_DIR / "data"))
        os.startfile(str(PBIP))  # type: ignore[attr-defined]  (Windows only)
    except OSError:
        return False, "Windows could not open the report. Install Power BI Desktop (free) from the Microsoft Store."
    except Exception as e:  # unexpected: show it plainly
        return False, f"Could not open the report: {e}"
    return True, "Opening in Power BI Desktop. It takes a few seconds; press Refresh there to reload the CSV files."


def render(sb) -> None:
    """Draw the Power BI MI report entry in the dashboard sidebar."""
    if not installed():
        return
    sb.markdown("**Power BI MI report**")
    if sb.button("📊 Open Power BI MI report", width="stretch", key="pbi_open",
                 help="Opens the management report in Power BI Desktop (synthetic data only)."):
        ok, msg = open_report()
        (sb.success if ok else sb.warning)(msg)
    with sb.expander("What the report shows", expanded=False):
        for name, what in PAGES:
            st.markdown(f"**{name}:** {what}")
        info = built_on()
        st.caption((f"Data: {info}. " if info else "") + "Synthetic only. Leads, never verdicts. "
                   "Guide: argus/powerbi/POWERBI_GUIDE.md")
