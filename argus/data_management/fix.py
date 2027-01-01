"""Sub-tab 4, Fix and approve: the standard fixes, worked out on a COPY of the file. The original is never changed.

Nothing here is applied by itself: approval.py sends the change list to a second-line approver first.

Rules kept here on purpose:
  * a blank is never filled in and a wrong value is never guessed;
  * two accounts that differ by a leading zero are left for a person (they may be different accounts);
  * only exact duplicates of the original rows are removed;
  * every change is listed, and a second person approves before it is applied.
"""
from __future__ import annotations

import re
import pandas as pd

import core
import quality as Q
from core import E

STEPS = {
    "spaces": "Trim extra spaces in every column",
    "accounts": "Remove spaces, apostrophes and hyphens inside numeric account numbers",
    "dates": "Write readable dates one way (dd-mm-yyyy)",
    "amounts": "Remove Rs and commas from amounts",
    "modes": "Write payment modes as on the reference list",
    "states": "Write state names as on the map's state list",
    "layers": "Write layers as plain numbers",
    "duplicates": "Remove rows that repeat another row exactly",
}
DATE_FIELDS = ("timestamp", "reported_date", "escalation_date", "action_date")
AMOUNT_FIELDS = ("amount", "disputed", "onward_amount")


def _spaces(x: str) -> str:
    return re.sub(r"\s+", " ", x).strip()


def _account(x: str) -> str:
    bare = re.sub(r"[\s'\-]", "", x)
    return bare if bare.isdigit() else x


def _amount(x: str) -> str:
    bare = re.sub(r"(?i)\b(rs|inr)\b\.?|₹|,|\s", "", x)
    return bare if re.fullmatch(r"-?\d+(\.\d+)?", bare) else x


def _date(x: str) -> str:
    t = E._clean_ts(pd.Series([x], dtype=object)).iloc[0]
    if pd.isna(t):
        return x
    return t.strftime("%d-%m-%Y %H:%M:%S") if re.search(r"\d:\d", x) else t.strftime("%d-%m-%Y")


def _layer(x: str) -> str:
    m = re.fullmatch(r"(?i)\s*(layer|l)?\s*[-:]?\s*(\d+)(\.0)?\s*", x)
    return m.group(2) if m else x


def _edit(out: pd.DataFrame, column: str, step: str, fn, log: list) -> None:
    for i, old in out[column].items():
        if core.is_blank(old) or not isinstance(old, str):
            continue
        new = fn(old)
        if new != old:
            out.at[i, column] = new
            log.append({"Data row": i + 1, "Column": column, "Before": old, "After": new, "Step": STEPS[step]})


def apply(f: core.Loaded, steps) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(cleaned copy, change log). f.df is not touched."""
    out = f.df.copy()
    log: list = []
    modes = {E.norm(m): m for m in Q.reference_modes()}
    if "spaces" in steps:
        for c in out.columns:
            _edit(out, c, "spaces", _spaces, log)
    per_field = [("accounts", core.ACCOUNT_FIELDS, _account), ("dates", DATE_FIELDS, _date),
                 ("amounts", AMOUNT_FIELDS, _amount), ("modes", ("channel",), lambda x: modes.get(E.norm(x), x)),
                 ("layers", ("hop_sequence",), _layer)]
    for step, fields, fn in per_field:
        if step in steps:
            for fld in fields:
                if f.has(fld):
                    _edit(out, f.mapping[fld], step, fn, log)
    if "states" in steps and f.has("victim_state"):
        col = f.mapping["victim_state"]
        canon, _ = E.normalise_state(out[col].map(lambda x: None if core.is_blank(x) else x))
        for i, old in out[col].items():
            new = canon[i]
            if isinstance(new, str) and isinstance(old, str) and new != old:
                out.at[i, col] = new
                log.append({"Data row": i + 1, "Column": col, "Before": old, "After": new, "Step": STEPS["states"]})
    if "duplicates" in steps:
        dup = f.df.map(core.text).duplicated(keep="first")
        for i in dup[dup].index:
            log.append({"Data row": int(i) + 1, "Column": "(whole row)", "Before": "repeats an earlier row",
                        "After": "removed", "Step": STEPS["duplicates"]})
        out = out[~dup]
    changes = pd.DataFrame(log, columns=["Data row", "Column", "Before", "After", "Step"])
    return out, changes


def cleaned_copy(f: core.Loaded, out: pd.DataFrame) -> core.Loaded:
    return core.Loaded(name=f.name, sha=f.sha, df=out.reset_index(drop=True), mapping=f.mapping)


def before_after(f: core.Loaded, out: pd.DataFrame, today=None) -> dict:
    """What the fixes change: rules passed, and the hubs the dashboard's own scoring would flag."""
    new = cleaned_copy(f, out)
    r0, r1 = Q.run_rules(f, today), Q.run_rules(new, today)
    res = {"failed_before": sum(r.verdict == "FAIL" for r in r0), "failed_after": sum(r.verdict == "FAIL" for r in r1),
           "results_after": r1}
    s0, h0 = core.detection(f.df, f.mapping)
    s1, h1 = core.detection(new.df, new.mapping)
    if s0 is None or s1 is None:
        res["detection_error"] = h0 if s0 is None else h1
        return res
    # a spelling that disappears because it was merged into a flagged account is not a hub that was lost
    def key_set(ids):
        return set(Q.keys(pd.Series(sorted(ids), dtype=object)).dropna()) if ids else set()

    after = key_set(h1)
    gone = sorted(h0 - h1)
    merged = [a for a in gone if key_set([a]) <= after]
    res.update({"accounts_before": len(s0), "accounts_after": len(s1), "hubs_before": len(h0), "hubs_after": len(h1),
                "hubs_new": sorted(h1 - h0), "hubs_merged": merged, "hubs_gone": [a for a in gone if a not in merged]})
    return res


def csv_bytes(df: pd.DataFrame) -> bytes:
    """CSV for download. Cells that a spreadsheet would run as a formula are kept as text."""
    def safe(x):
        if isinstance(x, str) and x[:1] in ("=", "+", "@", "\t", "\r"):
            return "'" + x
        return x
    return df.map(safe).to_csv(index=False).encode("utf-8")
