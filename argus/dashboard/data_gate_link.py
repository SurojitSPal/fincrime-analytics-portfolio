"""Puts the data check and data management steps in front of the dashboard details (argus/data_management/gate.py).

The dashboard calls run() once it has read a file and matched its columns. Set ARGUS_SKIP_DATA_CHECK=1 to go straight
to the details (the dashboard's own tests do this).
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

DM_DIR = Path(__file__).resolve().parents[1] / "data_management"


def installed() -> bool:
    return (DM_DIR / "gate.py").exists()


def run(up, mapping: dict, demo_dirs, progress=None, hops_raw=None, source_label="", sheet=None, header=None):
    """Returns (rows to score, file label). Approved corrections are put onto a copy of the rows, and the label then
    says the data was modified, so it shows on screen and in the PDFs. The dashboard's scoring is not touched."""
    if not installed() or os.environ.get("ARGUS_SKIP_DATA_CHECK"):
        return hops_raw, source_label
    if str(DM_DIR) not in sys.path:
        sys.path.append(str(DM_DIR))
    import gate

    if up is not None:
        name, data = up.name, up.getvalue()
    else:                                   # the Demo button's transfer file
        path = next((d / "complaint_hops.csv" for d in demo_dirs if (d / "complaint_hops.csv").exists()), None)
        if path is None:
            return hops_raw, source_label
        name, data = path.name, path.read_bytes()
    original, _, applied = gate.run(name, data, sheet, None if header is None else int(header), mapping,
                                    on_hold=progress.clear if progress is not None else None)
    if not applied:
        return hops_raw, source_label
    out = gate.A.onto(hops_raw, original, applied)
    if out is None:
        import streamlit as st
        st.error("The approved changes could not be matched to these rows, so nothing is shown. Upload the file again.")
        st.stop()
    checkers = ", ".join(sorted({c["decided_by"] for c in applied}))
    return out, f"{source_label} (modified data, approved by {checkers})"
