"""Sub-tab 1, Quality: column profile, data-quality rules by dimension, and reconciliation. Looks only."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

import core
from core import E

DIMENSIONS = ["Completeness", "Uniqueness", "Validity", "Consistency", "Integrity", "Timeliness",
              "Reasonableness", "Currency"]   # no Accuracy: nothing trusted to compare the file with
IFSC_RE = re.compile(r"^[A-Z]{4}0[A-Z0-9]{6}$")


@dataclass
class Result:
    rule_id: str
    rule: str
    dimension: str
    columns: list
    severity: str
    threshold: float
    why: str
    tests: int = 0
    rows: list = field(default_factory=list)     # data row positions that failed
    note: str = ""

    @property
    def exceptions(self) -> int:
        return len(self.rows)

    @property
    def pass_pct(self):
        return None if not self.tests else 100.0 * (self.tests - self.exceptions) / self.tests

    @property
    def verdict(self) -> str:
        if not self.tests:
            return "NOT TESTED"
        return "PASS" if self.pass_pct >= self.threshold - 1e-9 else "FAIL"


def load_rules(path=None) -> pd.DataFrame:
    return pd.read_csv(path or core.CONFIG / "rules.csv")


def amounts(s: pd.Series) -> pd.Series:
    return E._clean_amount(s.map(lambda x: None if core.is_blank(x) else x))


def dates(s: pd.Series) -> pd.Series:
    return E._clean_ts(s)


def layers(f: core.Loaded) -> pd.Series:
    return E.parse_layer(f.col("hop_sequence"))


def keys(s: pd.Series) -> pd.Series:
    """The dashboard's matching key: letters and digits only, leading zeros dropped."""
    return E.account_key(s.map(lambda x: None if core.is_blank(x) else x))


def account_variants(f: core.Loaded) -> dict:
    """matching key -> set of the different spellings found, across every account column."""
    seen: dict = {}
    for fld in core.ACCOUNT_FIELDS:
        if not f.has(fld):
            continue
        raw = f.col(fld)
        for k, v in zip(keys(raw), raw):
            if k is None or (not isinstance(k, str) and pd.isna(k)):
                continue
            seen.setdefault(k, set()).add(core.text(v))
    return {k: v for k, v in seen.items() if len(v) > 1}


def _positions(mask: pd.Series) -> list:
    return [int(i) for i in mask[mask.fillna(False).astype(bool)].index]


def _filled(f, fld):
    s = f.col(fld)
    return len(s), _positions(core.blank_mask(s))


def split_lines(f: core.Loaded) -> pd.Series:
    """True for the second and later lines of a split in an NCRP layout: no transaction amount of its own,
    an onward amount, and the same complaint, account and transaction ID as a line that does carry the amount."""
    none = pd.Series(False, index=f.df.index)
    if not (f.has("amount") and f.has("onward_amount") and f.has("utr")):
        return none
    blank = core.blank_mask(f.col("amount"))
    key = (f.col("complaint_id").map(core.text) + "|" + f.col("to_account").map(core.text) + "|"
           + f.col("utr").map(core.text))
    return blank & ~core.blank_mask(f.col("onward_amount")) & key.isin(set(key[~blank]))


def usual_spellings(f: core.Loaded) -> dict:
    """matching key -> the spelling used most often, for accounts written more than one way."""
    var = account_variants(f)
    count: dict = {}
    for fld in core.ACCOUNT_FIELDS:
        if f.has(fld):
            raw = f.col(fld)
            for k, v in zip(keys(raw), raw.map(core.text)):
                if isinstance(k, str) and k in var:
                    count.setdefault(k, {}).setdefault(v, 0)
                    count[k][v] += 1
    plain = lambda v: (bool(re.search(r"\s", v)) + v.startswith("0"), len(v))
    return {k: sorted(c, key=lambda v: (-c[v], plain(v)))[0] for k, c in count.items()}


def _check(rule_id: str, f: core.Loaded, today: pd.Timestamp):
    """Returns (number of rows tested, positions that failed, note)."""
    n = len(f.df)
    if rule_id in ("DQ01", "DQ02", "DQ03", "DQ04", "DQ05", "DQ06"):
        fld = {"DQ01": "complaint_id", "DQ02": "to_account", "DQ03": "amount", "DQ04": "timestamp",
               "DQ05": "victim_state", "DQ06": "victim_district"}[rule_id]
        if not f.has(fld):
            return 0, [], "Column not in this file"
        total, bad = _filled(f, fld)
        if rule_id == "DQ03":
            split = split_lines(f)
            bad = [i for i in bad if not split[i]]
            return total, bad, f"{int(split.sum())} split lines carry the onward amount only, and pass" if split.any() else ""
        return total, bad, ""
    if rule_id == "DQ07":
        dup = f.df.map(core.text).duplicated(keep="first")
        return n, _positions(dup), "The first copy is kept, later copies fail"
    if rule_id == "DQ08":
        if not f.has("utr"):
            return 0, [], "Column not in this file"
        t = pd.DataFrame({"u": keys(f.col("utr")), "a": keys(f.col("to_account")), "m": amounts(f.col("amount"))})
        t = t[t["u"].notna() & t["m"].notna()]
        kinds = t.drop_duplicates(["u", "a", "m"]).groupby("u").size()
        bad = t["u"].isin(kinds[kinds > 1].index)
        return len(t), _positions(bad), "A split repeats the same ID, account and amount, and passes"
    if rule_id == "DQ09":
        bad = pd.Series(False, index=f.df.index)
        have = [x for x in ("amount", "disputed", "onward_amount") if f.has(x)]
        if not have:
            return 0, [], "Column not in this file"
        for fld in have:
            raw = f.col(fld)
            v = amounts(raw)
            bad |= ~core.blank_mask(raw) & (v.isna() | (v <= 0))
        return n, _positions(bad), ""
    if rule_id == "DQ10":
        bad = pd.Series(False, index=f.df.index)
        have = [x for x in ("timestamp", "reported_date", "escalation_date", "action_date") if f.has(x)]
        if not have:
            return 0, [], "Column not in this file"
        for fld in have:
            raw = f.col(fld)
            bad |= ~core.blank_mask(raw) & dates(raw).isna()
        return n, _positions(bad), ""
    if rule_id == "DQ11":
        if not f.has("hop_sequence"):
            return 0, [], "Column not in this file"
        raw = f.col("hop_sequence")
        bad = ~core.blank_mask(raw) & ~raw.map(lambda x: bool(re.fullmatch(r"\s*\d+(\.0)?\s*", core.text(x))))
        return int((~core.blank_mask(raw)).sum()), _positions(bad), ""
    if rule_id == "DQ12":
        if not f.has("victim_state"):
            return 0, [], "Column not in this file"
        raw = f.col("victim_state")
        canon = set(E._canonical_states())
        bad = ~core.blank_mask(raw) & ~raw.map(lambda x: core.text(x) in canon)
        return int((~core.blank_mask(raw)).sum()), _positions(bad), "Exact spelling on the map's state list"
    if rule_id == "DQ13":
        if not f.has("ifsc"):
            return 0, [], "Column not in this file"
        raw = f.col("ifsc")
        bad = ~core.blank_mask(raw) & ~raw.map(lambda x: bool(IFSC_RE.match(core.text(x))))
        return int((~core.blank_mask(raw)).sum()), _positions(bad), ""
    if rule_id == "DQ14":
        if not f.has("to_account"):
            return 0, [], "Column not in this file"
        usual = usual_spellings(f)
        bad = pd.Series(False, index=f.df.index)
        for fld in core.ACCOUNT_FIELDS:
            if f.has(fld):
                raw = f.col(fld)
                bad |= pd.Series([isinstance(k, str) and k in usual and v != usual[k]
                                  for k, v in zip(keys(raw), raw.map(core.text))], index=f.df.index)
        return n, _positions(bad), f"{len(usual)} account(s) found written more than one way"
    if rule_id == "DQ15":
        if not f.has("channel"):
            return 0, [], "Column not in this file"
        raw = f.col("channel")
        filled = raw[~core.blank_mask(raw)].map(core.text)
        ref = {E.norm(m): m for m in reference_modes()}
        usual = filled.groupby(filled.map(E.norm)).agg(lambda s: s.value_counts().index[0]).to_dict()
        bad = filled.map(lambda x: x != ref.get(E.norm(x), usual.get(E.norm(x))))
        return len(filled), _positions(bad), "Compared with the reference list of payment modes"
    if rule_id == "DQ16":
        if not (f.has("disputed") and f.has("amount")):
            return 0, [], "Column not in this file"
        d, a = amounts(f.col("disputed")), amounts(f.col("amount"))
        both = d.notna() & (a > 0)
        return int(both.sum()), _positions(both & (d > a + 0.005)), ""
    if rule_id == "DQ17":
        if not (f.has("timestamp") and f.has("reported_date")):
            return 0, [], "Column not in this file"
        t, r = dates(f.col("timestamp")), dates(f.col("reported_date"))
        both = t.notna() & r.notna()
        note = ""
        if f.has("hop_sequence"):
            # money can move on to later layers after the victim has complained: only the victim's own transfer is tested
            both &= layers(f).fillna(1) <= 1
            note = "Tested on the victim's own transfer (layer 1); later layers can move after the complaint"
        return int(both.sum()), _positions(both & (t.dt.normalize() > r.dt.normalize())), note
    if rule_id == "DQ18":
        if not (f.has("hop_sequence") and f.has("onward_account") and f.has("complaint_id")):
            return 0, [], "Needs layer and money transfer TO columns"
        lay = layers(f)
        cid = f.col("complaint_id").map(core.text)
        acc, onw = keys(f.col("to_account")), keys(f.col("onward_account"))
        sent = {(c, int(l), k) for c, l, k in zip(cid, lay, onw) if pd.notna(l) and isinstance(k, str)}
        utr = keys(f.col("utr")) if f.has("utr") else pd.Series(None, index=f.df.index, dtype=object)
        onu = keys(f.col("onward_utr")) if f.has("onward_utr") else pd.Series(None, index=f.df.index, dtype=object)
        sent_utr = {(c, int(l), k) for c, l, k in zip(cid, lay, onu) if pd.notna(l) and isinstance(k, str)}
        tested, bad = 0, []
        for i in f.df.index:
            if pd.isna(lay[i]) or lay[i] < 2 or not isinstance(acc[i], str):
                continue
            tested += 1
            up = int(lay[i]) - 1
            if (cid[i], up, acc[i]) not in sent and (cid[i], up, utr[i]) not in sent_utr:
                bad.append(int(i))
        return tested, bad, ""
    if rule_id == "DQ19":
        rep = "escalation_date" if f.has("escalation_date") else "reported_date"
        if not (f.has("timestamp") and f.has(rep)):
            return 0, [], "Column not in this file"
        t, r = dates(f.col("timestamp")), dates(f.col(rep))
        both = t.notna() & r.notna()
        return int(both.sum()), _positions(both & ((r - t).dt.total_seconds() > 30 * 86400)), ""
    if rule_id == "DQ20":
        if not f.has("amount"):
            return 0, [], "Column not in this file"
        a = amounts(f.col("amount"))
        good = a[a > 0]
        if len(good) < 8:
            return 0, [], "Too few amounts to judge"
        logs = np.log10(good)
        q1, q3 = logs.quantile(0.25), logs.quantile(0.75)
        limit = float(10 ** (q3 + 1.5 * (q3 - q1)))
        return len(good), _positions(a > limit), f"Limit for this file: {limit:,.0f} (far outside the usual spread)"
    if rule_id == "DQ21":
        if not f.has("timestamp"):
            return 0, [], "Column not in this file"
        t = dates(f.col("timestamp")).dropna()
        if t.empty:
            return 0, [], "No readable dates"
        age = (today.normalize() - t.max().normalize()).days
        return 1, ([int(t.idxmax())] if age > 90 else []), f"Latest transaction is {age} days before {today:%d %b %Y}"
    return 0, [], "No check is written for this rule"


def reference_modes() -> list:
    return pd.read_csv(core.CONFIG / "reference_modes.csv")["mode"].tolist()


def run_rules(f: core.Loaded, today=None, rules: pd.DataFrame | None = None) -> list[Result]:
    today = pd.Timestamp(today) if today is not None else pd.Timestamp.today()
    out = []
    for r in (load_rules() if rules is None else rules).to_dict("records"):
        res = Result(r["rule_id"], r["rule"], r["dimension"], str(r["columns"]).split(";"), r["severity"],
                     float(r["threshold_pct"]), r["why"])
        res.tests, res.rows, res.note = _check(res.rule_id, f, today)
        out.append(res)
    return out


def rows_to_fix(r: Result) -> int:
    """Fewest rows to put right for the control to reach its pass mark."""
    if r.verdict != "FAIL":
        return 0
    allowed = int(r.tests * (100.0 - r.threshold) / 100.0 + 1e-9)
    return max(r.exceptions - allowed, 1)


def control_table(results) -> pd.DataFrame:
    """One line per control: score, pass mark, gap. Worst first: failed, then by severity."""
    order = {"FAIL": 0, "PASS": 1, "NOT TESTED": 2}
    sev = {"high": 0, "medium": 1, "low": 2}
    rows = []
    for r in sorted(results, key=lambda r: (order[r.verdict], sev.get(r.severity, 3), r.rule_id)):
        score = r.pass_pct
        rows.append({
            "Control": r.rule_id, "What is checked": r.rule, "Dimension": r.dimension, "Priority": r.severity,
            "Score %": None if score is None else round(score, 1), "Pass mark %": r.threshold,
            "Gap (points)": None if score is None else round(max(r.threshold - score, 0), 1),
            "Rows tested": r.tests, "Rows failed": r.exceptions, "Rows to fix to pass": rows_to_fix(r),
            "Result": r.verdict})
    return pd.DataFrame(rows)


def fault_fields(f: core.Loaded, rule_id: str, rows: list) -> dict:
    """data row -> the field(s) at fault in that row, for one control."""
    single = {"DQ01": "complaint_id", "DQ02": "to_account", "DQ03": "amount", "DQ04": "timestamp",
              "DQ05": "victim_state", "DQ06": "victim_district", "DQ08": "utr", "DQ11": "hop_sequence",
              "DQ12": "victim_state", "DQ13": "ifsc", "DQ15": "channel", "DQ16": "disputed", "DQ17": "timestamp",
              "DQ18": "hop_sequence", "DQ19": "timestamp", "DQ20": "amount", "DQ21": "timestamp"}
    if rule_id in single:
        return {i: [single[rule_id]] for i in rows}
    if rule_id == "DQ09":
        have = [x for x in ("amount", "disputed", "onward_amount") if f.has(x)]
        raws = {x: f.col(x) for x in have}
        nums = {x: amounts(raws[x]) for x in have}
        return {i: [x for x in have if not core.is_blank(raws[x].iloc[i]) and not nums[x].iloc[i] > 0] for i in rows}
    if rule_id == "DQ10":
        have = [x for x in ("timestamp", "reported_date", "escalation_date", "action_date") if f.has(x)]
        raws = {x: f.col(x) for x in have}
        read = {x: dates(raws[x]) for x in have}
        return {i: [x for x in have if not core.is_blank(raws[x].iloc[i]) and pd.isna(read[x].iloc[i])] for i in rows}
    if rule_id == "DQ14":
        usual = usual_spellings(f)
        have = [x for x in core.ACCOUNT_FIELDS if f.has(x)]
        k = {x: keys(f.col(x)) for x in have}
        v = {x: f.col(x).map(core.text) for x in have}
        return {i: [x for x in have if isinstance(k[x].iloc[i], str) and k[x].iloc[i] in usual
                    and v[x].iloc[i] != usual[k[x].iloc[i]]] for i in rows}
    return {i: [] for i in rows}          # DQ07: the whole row


def first_copies(f: core.Loaded) -> dict:
    """data row of a repeat -> data row it repeats."""
    seen: dict = {}
    out = {}
    for i, row in enumerate(f.df.map(core.text).itertuples(index=False, name=None)):
        if row in seen:
            out[i] = seen[row]
        else:
            seen[row] = i
    return out


def locations(f: core.Loaded, results) -> pd.DataFrame:
    """Every failing cell with its place in the file: row number and column letter, as Excel shows them.
    Exceptions inside a control that still meets its pass mark are listed too, after the failed controls."""
    out = []
    copies = None
    for r in sorted(results, key=lambda r: r.verdict != "FAIL"):
        state = "FAIL" if r.verdict == "FAIL" else "within pass mark"
        for i, fields in fault_fields(f, r.rule_id, r.rows).items():
            row = f.row_no(i)
            if r.rule_id == "DQ07":
                copies = first_copies(f) if copies is None else copies
                last = f.letter(f.df.columns[-1])
                out.append({"Control": r.rule_id, "Control result": state, "Priority": r.severity, "Cell": f"A{row}:{last}{row}", "Row": row,
                            "Column": f"A to {last}", "Column name": "(whole row)",
                            "Value": f"repeats row {f.row_no(copies[i])}", "What is wrong": r.rule, "_i": i})
                continue
            for fld in fields:
                col = f.mapping[fld]
                letter = f.letter(col)
                value = core.text(f.df[col].iloc[i]) or "(blank)"
                out.append({"Control": r.rule_id, "Control result": state, "Priority": r.severity, "Cell": f"{letter}{row}", "Row": row,
                            "Column": letter, "Column name": col, "Value": value, "What is wrong": r.rule, "_i": i})
    cols = ["Control", "Control result", "Priority", "Cell", "Row", "Column", "Column name", "Value", "What is wrong", "_i"]
    return pd.DataFrame(out, columns=cols)


def masked_locations(f: core.Loaded, loc: pd.DataFrame) -> pd.DataFrame:
    """The same list with account, card and reference values cut to the last four characters."""
    hidden = {f.mapping[x] for x in core.MASKED_FIELDS if f.has(x)}
    t = loc.copy()
    m = t["Column name"].isin(hidden) & (t["Value"] != "(blank)")
    t.loc[m, "Value"] = t.loc[m, "Value"].map(core.mask)
    return t


def results_table(results) -> pd.DataFrame:
    return pd.DataFrame([{
        "Rule": r.rule_id, "Check": r.rule, "Dimension": r.dimension, "Severity": r.severity, "Tested": r.tests,
        "Failed": r.exceptions, "Pass %": None if r.pass_pct is None else round(r.pass_pct, 1),
        "Threshold %": r.threshold, "Result": r.verdict, "Note": r.note} for r in results])


def by_dimension(results) -> pd.DataFrame:
    """One line per dimension. No single overall score: an average hides a bad column."""
    rows = []
    for d in DIMENSIONS:
        rs = [r for r in results if r.dimension == d and r.tests]
        bad = [r for r in rs if r.verdict == "FAIL"]
        rows.append({"Dimension": d, "Rules run": len(rs), "Rules failed": len(bad),
                     "Result": "NOT TESTED" if not rs else ("FAIL" if bad else "PASS"),
                     "Why": "; ".join(r.rule for r in bad)})
    return pd.DataFrame(rows)


def not_testable(results) -> list:
    """(what, why) for everything the screen cannot test: accuracy always, then any rule that had nothing to run on."""
    out = [("Accuracy", "Needs a trusted source to compare with, such as core banking records, KYC or CKYC records, "
                        "PAN verification, a company registry or the NCRP complaint record. None is connected here.")]
    out += [(f"{r.rule_id}: {r.rule}", f"Could not run on this file. {r.note or 'No rows to test'}.") for r in results if not r.tests]
    return out


def profile(f: core.Loaded) -> pd.DataFrame:
    field_of = {c: fld for fld, c in f.mapping.items()}
    out = []
    for c in f.df.columns:
        s = f.df[c]
        filled = s[~core.blank_mask(s)].map(core.text)
        hide = field_of.get(c) in core.MASKED_FIELDS
        top = filled.value_counts()
        example = top.index[0] if len(top) else ""
        out.append({
            "Column": c, "Read by Argus as": field_of.get(c, ""), "Filled %": round(100 * len(filled) / max(len(s), 1), 1),
            "Blank": int(len(s) - len(filled)), "Different values": int(filled.nunique()),
            "Shortest": int(filled.str.len().min()) if len(filled) else 0,
            "Longest": int(filled.str.len().max()) if len(filled) else 0,
            "Most common": core.mask(example) if hide else example[:40]})
    return pd.DataFrame(out)


def reconcile(f: core.Loaded) -> pd.DataFrame:
    """Rows and money in the file, split into what can and cannot be scored, each row counted once."""
    a = amounts(f.col("amount"))
    reason = pd.Series("Usable for scoring", index=f.df.index, dtype=object)
    reason[~(a > 0)] = "No usable amount"
    reason[core.blank_mask(f.col("to_account"))] = "No receiving account"
    reason[core.blank_mask(f.col("complaint_id"))] = "No complaint ID"
    reason[split_lines(f)] = "Split line, onward amount only"
    money = a.where(a > 0, 0).fillna(0)
    t = pd.DataFrame({"Group": reason, "amt": money}).groupby("Group").agg(Rows=("amt", "size"), Amount=("amt", "sum"))
    t = t.reindex(["Usable for scoring", "Split line, onward amount only", "No complaint ID", "No receiving account",
                   "No usable amount"]).fillna(0)
    t.loc["Total in file"] = [len(f.df), money.sum()]
    t = t.reset_index()
    t["Rows"] = t["Rows"].astype(int)
    t["Amount"] = t["Amount"].round(2)
    return t
