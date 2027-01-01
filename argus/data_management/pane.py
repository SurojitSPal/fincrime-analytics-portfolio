"""The data management sub-tabs, drawn on a file already loaded. Used by the pane (dm_app.py) and by the
dashboard's data check (gate.py), so both show the same thing."""
from __future__ import annotations

from datetime import date

import pandas as pd
import streamlit as st

import approval as A
import approval_ui as U
import core
import dictionary as D
import fix as X
import issues as I
import lineage as L
import look
import marked as M
import quality as Q


@st.cache_data(show_spinner="Running the quality rules...")
def _checks(key: str, _f, today: str):
    return Q.run_rules(_f, today)


@st.cache_data(show_spinner="Scoring a copy with the dashboard's formula...")
def _hubs(key: str, _f):
    scores, hubs = core.detection(_f.df, _f.mapping)
    return (None, hubs) if scores is None else (len(scores), hubs)


def key_of(f: core.Loaded) -> str:
    """One key for a file read in one way: the same file with another sheet, header row or matching is checked again."""
    return "|".join([f.sha, f.name, f.sheet, str(f.header_number), repr(sorted(f.mapping.items())), f.version])


def checks(f: core.Loaded):
    return _checks(key_of(f), f, date.today().isoformat())


def controls_and_cells(f: core.Loaded, results, prefix: str, original: core.Loaded | None = None, applied=()) -> None:
    """The table of controls with score, pass mark and gap, then the exact cell of every failure. Click to open."""
    table = Q.control_table(results)
    look.title("Controls: score against pass mark")
    st.caption("Click a control to list its cells. A control can pass and still have a few exceptions.")
    picked = st.dataframe(table, hide_index=True, width="stretch", on_select="rerun", selection_mode="single-row",
                          key=f"{prefix}_controls")
    rows = _selected(picked)
    loc = Q.locations(f, results)
    if loc.empty:
        st.success("No row failed any control that could be tested on this file.")
        return
    control = table["Control"].iloc[rows[0]] if rows else None
    if control not in set(loc["Control"]):
        control = None
    real = st.toggle("Show real values", value=False, key=f"{prefix}_real",
                     help="Off: account, card and reference numbers show the last four only.")
    if real:
        st.markdown('<div class="id-warn">⚠️ <b>Real values are visible.</b> Switch this off before sharing your screen.</div>',
                    unsafe_allow_html=True)
    shown = loc if real else Q.masked_locations(f, loc)
    if control:
        shown = shown[shown["Control"] == control]
    shown = shown.reset_index(drop=True)
    place = f"sheet {f.sheet}" if f.sheet else "the CSV file"
    look.title(f"Where each failure is ({control or 'all controls'}: {len(shown):,} cells, row and column as Excel shows them in {place})")
    st.caption("Click a line to see that row with the cell marked.")
    hit = st.dataframe(shown.drop(columns="_i"), hide_index=True, width="stretch", on_select="rerun",
                       selection_mode="single-row", key=f"{prefix}_cells_{control}", height=320)
    n = _selected(hit)
    line = shown.iloc[n[0] if n and n[0] < len(shown) else 0]
    _show_row(f, line, real)
    a, b = st.columns(2)
    out = shown.drop(columns="_i")
    a.download_button("Download this list (CSV)", X.csv_bytes(out), f"{I.stem(f.name)}_failures.csv", "text/csv",
                      width="stretch", key=f"{prefix}_list")
    if b.button("Make a marked Excel copy", width="stretch", key=f"{prefix}_make",
                help="Your rows with failing cells coloured, and a Failures sheet whose cell links open each one."):
        st.session_state[f"{prefix}_marked"] = key_of(f)
    if st.session_state.get(f"{prefix}_marked") == key_of(f):
        b.download_button("Download the marked copy (holds real values)", M.workbook(f, loc, table, original, applied),
                          f"{I.stem(f.name)}_marked.xlsx", width="stretch", key=f"{prefix}_get")


def _selected(event) -> list:
    try:
        return list(event.selection.rows)
    except (AttributeError, KeyError, TypeError):
        return []


def _show_row(f: core.Loaded, line: pd.Series, real: bool) -> None:
    """That row of the file, one column per line, with the failing cell marked."""
    i = int(line["_i"])
    hidden = {f.mapping[x] for x in core.MASKED_FIELDS if f.has(x)}
    cells = []
    for c in f.df.columns:
        v = core.text(f.df[c].iloc[i])
        cells.append({"Cell": f"{f.letter(c)}{f.row_no(i)}", "Column name": c,
                      "Value": v if real or c not in hidden or not v else core.mask(v),
                      "": "◀ fails here" if line["Column name"] in (c, "(whole row)") else ""})
    t = pd.DataFrame(cells)
    t = t.sort_values("", key=lambda s: s == "", kind="stable")       # the failing cell comes first
    look.title(f"Row {f.row_no(i)}, {line['Control']}: {line['What is wrong']}")
    st.dataframe(t.style.apply(lambda r: ["background-color:#7A1F2B; color:#fff" if r[""] else "" for _ in r], axis=1),
                 hide_index=True, width="stretch", height=260)


def render(loaded: core.Loaded) -> None:
    """The KPI band and the sub-tabs, on the loaded file with every approved change applied."""
    f, applied = A.current(loaded)
    results = checks(f)
    failed = [r for r in results if r.verdict == "FAIL"]
    n_accounts, hubs = _hubs(key_of(f), f)
    log = I.load()
    look.band([("Rows in file", f"{len(f.df):,}", f.name), ("Rules run", sum(r.tests > 0 for r in results), "of " + str(len(results))),
               ("Rules failed", len(failed), "see Quality"),
               ("Hubs on this file", len(hubs) if n_accounts is not None else "-", "dashboard formula"),
               ("Open issues", int((log["status"] != "Closed").sum()), "see Issue log")])

    if applied:
        st.warning(A.summary(applied))
    tab_q, tab_l, tab_d, tab_f, tab_i = st.tabs(["✅ Quality", "🔗 Lineage", "📖 Dictionary", "🛠️ Fix and approve", "📋 Issue log"])

    # ------------------------------------------------------------------ Quality
    with tab_q:
        look.tiles(Q.by_dimension(results).to_dict("records"))
        with st.expander("What cannot be tested"):
            for what, why in Q.not_testable(results):
                st.markdown(f"**{what}.** {why}")
        controls_and_cells(f, results, "q", loaded, applied)
        look.title("Reconciliation: every row counted once")
        st.dataframe(Q.reconcile(f), hide_index=True, width="stretch")
        with st.expander("Column profile"):
            st.dataframe(Q.profile(f), hide_index=True, width="stretch")

    # ------------------------------------------------------------------ Lineage
    with tab_l:
        w = L.weights()
        look.flow([("Your columns", "Account, complaint ID, layer, date, amount"),
                   ("Cleaning", "Trim, read dates and amounts, link sender to receiver"),
                   ("Signals", ", ".join(f"{k} {v:g}" for k, v in w.items())),
                   ("Score", "0 to 100 for each account"), ("Flag", L.hub_rule())])
        look.title("What a failed rule affects, worst first")
        imp = L.impact(f, results, hubs if n_accounts is not None else None)
        if imp.empty:
            st.success("No rule failed, so no output is flagged.")
        else:
            st.dataframe(imp, hide_index=True, width="stretch")
        if n_accounts is None:
            st.caption(f"This file could not be scored, so hub rows are not counted: {hubs}")
        look.title("Column to score signal")
        st.dataframe(L.column_map(f), hide_index=True, width="stretch")

    # ------------------------------------------------------------------ Dictionary
    with tab_d:
        look.note("Critical means the column moves a score or a report. Edits change these notes only, never your data. "
                  "Owners and stewards are roles, not names.")
        t = D.build(f, Q.load_rules())
        crit = int((t["critical"] == "Yes").sum())
        st.caption(f"{len(t)} columns, {crit} critical data elements.")
        only = st.toggle("Show critical data elements only", value=False)
        view = t[t["critical"] == "Yes"] if only else t
        edited = st.data_editor(
            view, hide_index=True, width="stretch", disabled=["column", "field", "rules"], key=f"dict_{f.sha[:8]}_{only}",
            column_config={**{k: st.column_config.Column(v) for k, v in D.HEAD.items()},
                           "critical": st.column_config.SelectboxColumn("Critical", options=["Yes", "No"]),
                           "sensitivity": st.column_config.SelectboxColumn("Sensitivity", options=D.SENSITIVITY)})
        a, b = st.columns(2)
        if a.button("Save dictionary notes", width="stretch"):
            D.save(edited)
            st.success("Saved on this computer.")
        b.download_button("Download dictionary (Excel)", D.excel(D.build(f, Q.load_rules())), "argus_data_dictionary.xlsx",
                          width="stretch")

    # ------------------------------------------------------------------ Fix and approve
    with tab_f:
        U.propose(loaded, results)
        U.record(loaded)

    # ------------------------------------------------------------------ Issue log
    with tab_i:
        look.note("Fix at source before patching a file. An issue closes only when its rule passes on the file, or its "
                  "cleaned copy, and a fix note is written. High severity is due in 2 days, medium in 7, low in 30.")
        if st.button(f"Raise issues for the {len(failed)} failed rules", disabled=not failed):
            n = I.raise_from(f, results)
            st.session_state["raised"] = f"{n} issue(s) opened." if n else "Each failed rule already has an open issue."
            st.rerun()
        if st.session_state.get("raised"):
            st.success(st.session_state.pop("raised"))
        for msg in st.session_state.pop("refused", []):
            st.error(msg)
        log = I.load()
        if log.empty:
            st.info("No issues yet.")
        else:
            late = I.overdue(log)
            look.band([("Open", int((log["status"] != "Closed").sum()), "not yet closed"), ("Overdue", int(late.sum()), "past due date"),
                       ("Closed", int((log["status"] == "Closed").sum()), "with evidence")])
            view = log.copy()
            view["due_date"] = pd.to_datetime(view["due_date"], errors="coerce").dt.date
            edited = st.data_editor(
                view, hide_index=True, width="stretch", key="issue_editor",
                disabled=[c for c in I.COLUMNS if c not in I.EDITABLE],
                column_config={"root_cause": st.column_config.SelectboxColumn("Root cause", options=I.CAUSES),
                               "status": st.column_config.SelectboxColumn("Status", options=I.STATUSES),
                               "due_date": st.column_config.DateColumn("Due date", format="DD-MM-YYYY")})
            a, b = st.columns(2)
            if a.button("Save issue changes", type="primary", width="stretch"):
                edited = edited.copy()
                edited["due_date"] = edited["due_date"].map(lambda d: "" if pd.isna(d) else d.isoformat())
                st.session_state["refused"] = I.update(edited, f, results)
                if not st.session_state["refused"]:
                    st.session_state["raised"] = "Issue log saved."
                st.session_state.pop("issue_editor", None)
                st.rerun()
            b.download_button("Download issue log (CSV)", X.csv_bytes(log), "argus_issue_log.csv", "text/csv", width="stretch")
