"""Sub-tab 3, Dictionary: meaning, critical data elements, sensitivity, owner, steward and rules per column.
Edits change these notes only, never the data. Saved on this computer in state/."""
from __future__ import annotations

import io

import pandas as pd

import core

EDITABLE = ["meaning", "critical", "why", "sensitivity", "owner_role", "steward_role"]
HEAD = {"column": "Column", "field": "Read by Argus as", "meaning": "Meaning", "critical": "Critical", "why": "Why",
        "sensitivity": "Sensitivity", "owner_role": "Owner (role)", "steward_role": "Steward (role)", "rules": "Quality rules"}
SENSITIVITY = ["Public", "Internal", "Confidential", "Restricted"]


def _saved():
    return core.STATE / "dictionary.csv"


def base() -> pd.DataFrame:
    d = pd.read_csv(core.CONFIG / "data_dictionary.csv", keep_default_na=False).set_index("field")
    if _saved().exists():
        mine = pd.read_csv(_saved(), keep_default_na=False).set_index("field")
        for fld in mine.index:
            for c in EDITABLE:
                d.loc[fld, c] = mine.loc[fld, c]
    return d.fillna("")


def table(f: core.Loaded, rules: pd.DataFrame) -> pd.DataFrame:
    """One line per column of the uploaded file. Columns the dictionary does not know are listed as such."""
    d = base()
    field_of = {c: fld for fld, c in f.mapping.items()}
    rows = []
    for c in f.df.columns:
        fld = field_of.get(c, "")
        ids = [r["rule_id"] for r in rules.to_dict("records") if fld and fld in str(r["columns"]).split(";")]
        info = d.loc[fld].to_dict() if fld in d.index else {
            "meaning": "Not in the dictionary yet", "critical": "No", "why": "", "sensitivity": "Internal",
            "owner_role": "", "steward_role": ""}
        rows.append({"column": c, "field": fld or f"other:{c}", **{k: info.get(k, "") for k in EDITABLE},
                     "rules": ", ".join(ids)})
    return pd.DataFrame(rows)


def save(edited: pd.DataFrame) -> None:
    """Keep the edits for known fields and for other columns by name."""
    core.STATE.mkdir(parents=True, exist_ok=True)
    new = edited[["field"] + EDITABLE]
    if _saved().exists():
        old = pd.read_csv(_saved(), keep_default_na=False)
        new = pd.concat([old[~old["field"].isin(new["field"])], new])
    new.to_csv(_saved(), index=False)


def apply_saved_other(t: pd.DataFrame) -> pd.DataFrame:
    """Columns outside the dictionary keep their saved notes too."""
    if not _saved().exists():
        return t
    mine = pd.read_csv(_saved(), keep_default_na=False).set_index("field")
    for i, fld in t["field"].items():
        if fld in mine.index:
            for c in EDITABLE:
                t.loc[i, c] = mine.loc[fld, c]
    return t


def build(f: core.Loaded, rules: pd.DataFrame) -> pd.DataFrame:
    return apply_saved_other(table(f, rules))


def excel(t: pd.DataFrame) -> bytes:
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        t.rename(columns=HEAD).to_excel(xw, sheet_name="Data dictionary", index=False)
        ws = xw.sheets["Data dictionary"]
        for col in ws.columns:
            ws.column_dimensions[col[0].column_letter].width = min(max(len(str(c.value or "")) for c in col) + 2, 55)
        ws.freeze_panes = "B2"
    return buf.getvalue()
