"""ARGUS dashboard engine: a workbook goes in, numbers come out.

No database and no Streamlit in this file, so every function can be tested on its own.
Scoring uses the SAME formulas and weights as the governed Phase 3 scorer
(argus/analysis/score_network.py, method phase3_v3), written with pandas so it needs
neither PostgreSQL nor NetworkX.

HONEST LIMITS
- Upload mode is exploration. Nothing here is approved, audit-chained or stored.
  Official runs go through the governed pipeline (maker-checker, audit chain).
- Scores are computed over the accounts that appear in the file. The governed run also
  includes accounts with no activity, so min-max scaling can differ slightly.
- Output is an investigative lead, never a verdict.
"""

from __future__ import annotations

import difflib
import io
import math
import re
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
REF = HERE / "reference"

# ---- Phase 3 (phase3_v3) scoring constants: change in ONE place only ---------------
FAN_IN_WEIGHT = 0.4
COMPLAINT_WEIGHT = 0.4
VELOCITY_WEIGHT = 0.2
DEFAULT_SCORE_CUTOFF = 70
DEFAULT_COMPLAINT_CUTOFF = 5

# ---------------------------------------------------------------------------------
# Column mapping
# ---------------------------------------------------------------------------------
# name: (label, required, tuple of accepted header spellings, already "normalised")
FIELDS = {
    "complaint_id": ("Complaint ID", True, (
        "complaintid", "complaintno", "complaintnumber", "acknowledgementno", "acknowledgmentno",
        "ackno", "ack", "ackid", "acknowledgementnumber", "caseid", "caseno", "ncrpid")),
    "to_account": ("Receiving (mule) account", True, (
        "toaccountid", "toaccount", "toaccountno", "muleaccount", "muleaccountid", "beneficiaryaccount",
        "creditaccount", "recipientaccount", "destinationaccount", "receiveraccount", "accountnoto",
        "toaccountnumber", "beneficiaryaccountno", "acct", "account", "accountno", "accountnumber", "beneficiary")),
    "amount": ("Transaction amount", True, (
        "amount", "txnamount", "transactionamount", "amt", "disputedamount", "hopamount",
        "transferamount", "value")),
    "from_account": ("Sending account", False, (
        "fromaccountid", "fromaccount", "fromaccountno", "senderaccount", "debitaccount", "sourceaccount",
        "remitteraccount", "payeraccount", "accountnofrom", "fromaccountnumber")),
    "timestamp": ("Transaction date and time", False, (
        "txntimestamp", "timestamp", "transactiondatetime", "transactiondate", "txndate", "txndatetime",
        "datetime", "transactiontime", "transferdate", "date", "time")),
    "hop_sequence": ("Layer / hop number", False, (
        "hopsequence", "hop", "layer", "layerno", "layernumber", "sequence", "seq", "step", "hopno")),
    "channel": ("Payment channel", False, (
        "channel", "paymentmode", "paymentchannel", "txnmode", "transactionmode", "mode", "txntype",
        "transactiontype")),
    "victim_state": ("Victim state", False, (
        "victimstate", "complaintstate", "statename", "state")),
    "victim_district": ("Victim district", False, (
        "victimdistrict", "complaintdistrict", "districtname", "district")),
    "complaint_loss": ("Total loss in the complaint", False, (
        "totalamountlost", "amountlost", "totalloss", "fraudamount", "complaintamount", "reportedamount",
        "totalamount", "loss")),
    "reported_date": ("Complaint reported date", False, (
        "reporteddate", "complaintdate", "datereported", "reportdate", "incidentdate")),
    "device": ("Device fingerprint", False, ("devicefingerprint", "deviceid", "device")),
    "ip": ("IP address (hashed)", False, ("ipaddresshash", "ipaddress", "ip")),
}
HOP_FIELDS = ["complaint_id", "to_account", "amount", "from_account", "timestamp", "hop_sequence",
              "channel", "victim_state", "victim_district", "complaint_loss", "reported_date", "device", "ip"]
COMPLAINT_FIELDS = ["complaint_id", "victim_state", "victim_district", "complaint_loss", "reported_date"]


def norm(text) -> str:
    return re.sub(r"[^a-z0-9]", "", str(text).lower())


def guess_mapping(columns, fields=None):
    """Best guess of which column holds which field. Exact header match first, then
    'contains' for longer spellings. One column is never given to two fields."""
    fields = fields or HOP_FIELDS
    cols = {c: norm(c) for c in columns}
    mapping, used = {f: None for f in fields}, set()
    for f in fields:  # pass 1: exact
        for syn in FIELDS[f][2]:
            hit = next((c for c, n in cols.items() if n == syn and c not in used), None)
            if hit is not None:
                mapping[f], _ = hit, used.add(hit)
                break
    for f in fields:  # pass 2: contains (longer spellings only, to avoid 'date' matching everything)
        if mapping[f] is not None:
            continue
        for syn in FIELDS[f][2]:
            if len(syn) < 7:
                continue
            hit = next((c for c, n in cols.items() if syn in n and c not in used), None)
            if hit is not None:
                mapping[f], _ = hit, used.add(hit)
                break
    # pass 3: keyword rules for account columns ("Sender Acct", "Debit A/c", "Credit Account No")
    FROM_K = ("sender", "from", "remitter", "payer", "debit", "source", "origin")
    TO_K = ("benef", "receiver", "recipient", "credit", "mule", "destination", "payee", "toacc", "toa")
    for f, keys in (("from_account", FROM_K), ("to_account", TO_K)):
        if f not in mapping or mapping[f] is not None:
            continue
        hit = next((c for c, n in cols.items() if c not in used and any(k in n for k in keys)
                    and any(a in n for a in ("acc", "acct", "ac", "no", "number", "id"))), None)
        if hit is not None:
            mapping[f] = hit
            used.add(hit)
    return mapping


def missing_required(mapping, fields=None):
    fields = fields or HOP_FIELDS
    return [FIELDS[f][0] for f in fields if FIELDS[f][1] and not mapping.get(f)]


# ---------------------------------------------------------------------------------
# Reading workbooks
# ---------------------------------------------------------------------------------
def detect_header_row(raw: pd.DataFrame, look=15) -> int:
    """First row (0-based) that looks like a header: most non-blank text cells in the top rows."""
    best, best_n = 0, -1
    for i in range(min(look, len(raw))):
        row = raw.iloc[i]
        n = sum(isinstance(v, str) and v.strip() != "" for v in row)
        if n > best_n:
            best, best_n = i, n
    return best


def with_header(raw: pd.DataFrame, header_row: int) -> pd.DataFrame:
    df = raw.iloc[header_row + 1:].copy()
    names, seen = [], {}
    for j, v in enumerate(raw.iloc[header_row]):
        name = str(v).strip() if not pd.isna(v) and str(v).strip() else f"Column {j + 1}"
        seen[name] = seen.get(name, 0) + 1
        names.append(name if seen[name] == 1 else f"{name} ({seen[name]})")
    df.columns = names
    return df.reset_index(drop=True)


def read_tables(filename: str, data: bytes) -> dict[str, pd.DataFrame]:
    """Every sheet as a raw frame (no header applied). CSV becomes a single 'csv' table."""
    if filename.lower().endswith((".csv", ".txt")):
        for enc in ("utf-8-sig", "latin-1"):
            try:
                return {"csv": pd.read_csv(io.BytesIO(data), header=None, dtype=object, encoding=enc)}
            except UnicodeDecodeError:
                continue
        raise ValueError("Could not read the CSV file (unknown text encoding).")
    return pd.read_excel(io.BytesIO(data), sheet_name=None, header=None, dtype=object)


def auto_sheets(tables: dict[str, pd.DataFrame]):
    """(hops_sheet, complaints_sheet or None), chosen by how many expected headers each sheet has."""
    framed = {name: with_header(raw, detect_header_row(raw)) for name, raw in tables.items() if len(raw) > 1}
    if not framed:
        raise ValueError("The workbook has no readable sheet.")
    hop_score = {n: sum(v is not None for v in guess_mapping(df.columns, HOP_FIELDS).values()) for n, df in framed.items()}
    hops_sheet = max(hop_score, key=hop_score.get)
    rest = {n: df for n, df in framed.items() if n != hops_sheet}
    comp_sheet, best = None, 2
    for n, df in rest.items():
        m = guess_mapping(df.columns, COMPLAINT_FIELDS)
        score = sum(v is not None for v in m.values())
        if m["complaint_id"] and score > best:
            comp_sheet, best = n, score
    return hops_sheet, comp_sheet


# ---------------------------------------------------------------------------------
# Cleaning
# ---------------------------------------------------------------------------------
_BLANK = {"", "nan", "none", "null", "-", "na", "n/a", "nat"}


def _clean_id(series: pd.Series) -> pd.Series:
    def f(x):
        if x is None or (not isinstance(x, str) and pd.isna(x)):
            return None
        if isinstance(x, float) and x.is_integer():
            x = int(x)
        x = str(x).strip()
        return None if x.lower() in _BLANK else x
    return series.map(f)


def _clean_amount(series: pd.Series) -> pd.Series:
    def f(x):
        if isinstance(x, str):
            x = re.sub(r"(?i)\b(rs|inr)\b\.?", "", x).replace(",", "")
            x = re.sub(r"[^0-9.\-]", "", x)
        return x
    return pd.to_numeric(series.map(f), errors="coerce")


def _clean_ts(series: pd.Series) -> pd.Series:
    """ISO dates (2025-11-22) are read as written; everything else is read day-first (05/01/2026 = 5 Jan)."""
    import warnings
    s = series.astype(object)
    iso = s.map(lambda x: isinstance(x, str) and bool(re.match(r"^\d{4}-\d{2}-\d{2}", x.strip())))
    out = pd.Series(pd.NaT, index=s.index, dtype="datetime64[ns]")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        if iso.any():
            out[iso] = pd.to_datetime(s[iso], errors="coerce")
        if (~iso).any():
            out[~iso] = pd.to_datetime(s[~iso], errors="coerce", dayfirst=True)
    return out


# state names: canonical list comes from the boundary file, so the map always matches
def _canonical_states() -> list[str]:
    return pd.read_csv(REF / "state_centroids.csv")["state"].tolist()


_ALIASES = {
    "jammukashmir": "Jammu and Kashmir", "jk": "Jammu and Kashmir", "jandk": "Jammu and Kashmir",
    "jammuandkashmir": "Jammu and Kashmir", "nctofdelhi": "Delhi", "nctdelhi": "Delhi", "delhincr": "Delhi",
    "newdelhi": "Delhi", "orissa": "Odisha", "pondicherry": "Puducherry", "uttaranchal": "Uttarakhand",
    "andamannicobar": "Andaman and Nicobar Islands", "andamannicobarislands": "Andaman and Nicobar Islands",
    "andamanandnicobar": "Andaman and Nicobar Islands", "dadraandnagarhaveli": "Dadra and Nagar Haveli and Daman and Diu",
    "damananddiu": "Dadra and Nagar Haveli and Daman and Diu", "dadranagarhavelidamandiu": "Dadra and Nagar Haveli and Daman and Diu",
    "dnhdd": "Dadra and Nagar Haveli and Daman and Diu", "telengana": "Telangana", "chattisgarh": "Chhattisgarh",
    "himachal": "Himachal Pradesh", "arunachal": "Arunachal Pradesh", "wb": "West Bengal", "lehladakh": "Ladakh",
    "tn": "Tamil Nadu", "up": "Uttar Pradesh", "mp": "Madhya Pradesh", "ap": "Andhra Pradesh",
    "dadraandnagarhavelianddamananddiu": "Dadra and Nagar Haveli and Daman and Diu",
}


def normalise_state(series: pd.Series):
    """Map spellings to the boundary file's state names. Returns (canonical series, unmatched values)."""
    canon = _canonical_states()
    lookup = {norm(c): c for c in canon}
    lookup.update(_ALIASES)
    cache, unmatched = {}, set()

    def f(x):
        if x is None or (not isinstance(x, str) and pd.isna(x)):
            return None
        key = norm(x)
        if key in cache:
            return cache[key]
        hit = lookup.get(key)
        if hit is None:
            close = difflib.get_close_matches(key, list(lookup), n=1, cutoff=0.86)
            hit = lookup[close[0]] if close else None
        if hit is None:
            unmatched.add(str(x))
        cache[key] = hit
        return hit
    return series.map(f), sorted(unmatched)


_DIST = None


def _district_table():
    global _DIST
    if _DIST is None:
        d = pd.read_csv(REF / "district_centroids_all.csv")
        d["key"] = d["district"].map(norm)
        _DIST = d
    return _DIST


def place_districts(pairs: pd.DataFrame) -> pd.DataFrame:
    """pairs: columns state, district. Adds lat, lon and level (exact / fuzzy / state / none).

    A district that cannot be found is placed at its state's centre rather than dropped, and
    the share placed exactly is reported so the map is never over-claimed.
    """
    dist, states = _district_table(), pd.read_csv(REF / "state_centroids.csv").set_index("state")
    out = []
    for st, di in zip(pairs["state"], pairs["district"]):
        lat = lon = None
        level = "none"
        if isinstance(st, str):
            sub = dist[dist["state"] == st]
            key = norm(di) if isinstance(di, str) else ""
            if key:
                hit = sub[sub["key"] == key]
                if hit.empty and len(sub):
                    close = difflib.get_close_matches(key, sub["key"].tolist(), n=1, cutoff=0.82)
                    hit = sub[sub["key"] == close[0]] if close else hit
                    if hit.empty:  # one-word prefix match, e.g. 'Mumbai Suburban' -> 'Mumbai'
                        first = key[:5]
                        cand = sub[sub["key"].str.startswith(first)] if len(first) >= 5 else sub.iloc[0:0]
                        hit = cand if len(cand) == 1 else hit
                    level = "fuzzy" if not hit.empty else level
                else:
                    level = "exact" if not hit.empty else level
                if not hit.empty:
                    lat, lon = float(hit.iloc[0]["lat"]), float(hit.iloc[0]["lon"])
            if lat is None and st in states.index:
                lat, lon, level = float(states.loc[st, "lat"]), float(states.loc[st, "lon"]), "state"
        out.append((lat, lon, level))
    res = pairs.copy().reset_index(drop=True)
    res["lat"], res["lon"], res["level"] = zip(*out) if out else ([], [], [])
    return res


@dataclass
class Dataset:
    hops: pd.DataFrame            # complaint_id, from_id, to_id, amount, ts, seq, channel, device, ip
    complaints: pd.DataFrame      # complaint_id, state, district, loss, reported, first_ts
    notes: list = field(default_factory=list)
    health: dict = field(default_factory=dict)


def prepare(hops_df: pd.DataFrame, mapping: dict, complaints_df: pd.DataFrame | None = None,
            comp_mapping: dict | None = None) -> Dataset:
    """Clean a raw hops table (and optional complaints table) into a Dataset."""
    notes = []
    miss = missing_required(mapping)
    if miss:
        raise ValueError("Please map these required columns: " + ", ".join(miss))

    def col(f):
        c = mapping.get(f)
        return hops_df[c] if c and c in hops_df.columns else pd.Series([None] * len(hops_df), index=hops_df.index, dtype=object)

    h = pd.DataFrame({
        "complaint_id": _clean_id(col("complaint_id")),
        "from_id": _clean_id(col("from_account")),
        "to_id": _clean_id(col("to_account")),
        "amount": _clean_amount(col("amount")),
        "ts": _clean_ts(col("timestamp")),
        "seq_raw": pd.to_numeric(col("hop_sequence"), errors="coerce"),
        "channel": col("channel"),
        "device": _clean_id(col("device")),
        "ip": _clean_id(col("ip")),
    })
    n0 = len(h)
    bad_id = h["complaint_id"].isna() | h["to_id"].isna()
    bad_amt = ~(h["amount"] > 0)
    drop = bad_id | bad_amt
    if drop.any():
        notes.append(f"{int(drop.sum())} of {n0} rows were ignored (blank complaint ID or receiving account, "
                     f"or amount missing or not positive).")
    keep_idx = h.index[~drop]
    h = h.loc[keep_idx].copy()
    src = hops_df.loc[keep_idx]
    if len(h) == 0:
        raise ValueError("No usable rows after cleaning. Check the column mapping.")

    if not mapping.get("from_account"):
        notes.append("No sending-account column matched: pass-through speed and fan-in from named senders cannot be measured, "
                     "so hub scores rest mainly on complaint counts.")
    h["channel"] = h["channel"].map(lambda x: "Unknown" if x is None or (not isinstance(x, str) and pd.isna(x)) or str(x).strip() == ""
                                    else str(x).strip().upper())
    if h["ts"].isna().all():
        notes.append("No usable date/time column: timing charts and the fast pass-through signal are off.")
    elif h["ts"].isna().any():
        notes.append(f"{int(h['ts'].isna().sum())} rows have a date/time that could not be read.")

    # hop number: the file's own layer if present, otherwise order by time, otherwise row order
    h = h.reset_index(drop=True)
    h["order"] = np.arange(len(h))
    if h["seq_raw"].notna().any():
        h["seq"] = h["seq_raw"].fillna(0).astype(int)
    else:
        h = h.sort_values(["complaint_id", "ts", "order"], kind="stable")
        h["seq"] = h.groupby("complaint_id").cumcount() + 1
        h = h.sort_values("order")
    h = h.drop(columns=["seq_raw", "order"]).reset_index(drop=True)
    src = src.reset_index(drop=True)

    # ---- complaints -----------------------------------------------------------
    first_hop = h.sort_values(["complaint_id", "seq", "ts"], kind="stable").groupby("complaint_id").head(1).set_index("complaint_id")
    comp = pd.DataFrame({"complaint_id": h["complaint_id"].unique()}).set_index("complaint_id")
    comp["first_ts"] = h.groupby("complaint_id")["ts"].min()
    comp["first_amount"] = first_hop["amount"]

    def pull(df, cmap, f):
        c = cmap.get(f) if cmap else None
        return df[c] if c and c in df.columns else None

    have = {}
    if complaints_df is not None and comp_mapping and comp_mapping.get("complaint_id"):
        cdf = complaints_df.copy()
        cdf["_cid"] = _clean_id(cdf[comp_mapping["complaint_id"]])
        cdf = cdf.dropna(subset=["_cid"]).drop_duplicates("_cid").set_index("_cid")
        for f in ("victim_state", "victim_district", "complaint_loss", "reported_date"):
            s = pull(cdf, comp_mapping, f)
            if s is not None:
                have[f] = s.reindex(comp.index)
    for f in ("victim_state", "victim_district", "complaint_loss", "reported_date"):
        if f in have or not mapping.get(f) or mapping[f] not in src.columns:
            continue
        s = pd.Series(src[mapping[f]].values, index=h["complaint_id"].values)
        have[f] = s[~s.index.duplicated(keep="first")].reindex(comp.index)

    comp["state_raw"] = have.get("victim_state", pd.Series([None] * len(comp), index=comp.index))
    comp["district_raw"] = have.get("victim_district", pd.Series([None] * len(comp), index=comp.index))
    comp["state"], bad_states = normalise_state(comp["state_raw"])
    if bad_states:
        notes.append(f"{len(bad_states)} state name(s) not recognised and left off the map: " + ", ".join(bad_states[:5]) + ("..." if len(bad_states) > 5 else ""))
    comp["district"] = comp["district_raw"].map(lambda x: None if x is None or (not isinstance(x, str) and pd.isna(x)) else str(x).strip())
    if "complaint_loss" in have:
        comp["loss"] = _clean_amount(have["complaint_loss"])
        comp["loss"] = comp["loss"].fillna(comp["first_amount"])
    else:
        comp["loss"] = comp["first_amount"]
        notes.append("No complaint-loss column: loss per complaint is taken as the amount of its FIRST hop.")
    comp["reported"] = _clean_ts(have["reported_date"]) if "reported_date" in have else pd.NaT
    comp["reported"] = comp["reported"].fillna(comp["first_ts"])
    comp = comp.reset_index()[["complaint_id", "state", "district", "loss", "reported", "first_ts"]]

    health = {
        "rows_read": n0, "rows_used": len(h), "complaints": len(comp),
        "state_known_pct": float(comp["state"].notna().mean() * 100),
        "district_known_pct": float(comp["district"].notna().mean() * 100),
        "time_known_pct": float(h["ts"].notna().mean() * 100),
        "channel_known_pct": float((h["channel"] != "Unknown").mean() * 100),
    }
    health["score"] = round(np.mean([100 * len(h) / n0, health["state_known_pct"], health["time_known_pct"],
                                     health["channel_known_pct"]]), 1)
    return Dataset(hops=h, complaints=comp, notes=notes, health=health)


# ---------------------------------------------------------------------------------
# Scoring (phase3_v3 formulas)
# ---------------------------------------------------------------------------------
def _log1p_minmax(series: pd.Series, invert=False) -> pd.Series:
    t = np.log1p(series.astype(float))
    lo, hi = t.min(), t.max()
    scaled = t * 0 if hi == lo else (t - lo) / (hi - lo) * 100
    return (100 - scaled) if invert else scaled


def score_accounts(hops: pd.DataFrame) -> pd.DataFrame:
    """One row per account in the file with the Phase 3 signals and score (no hub flag yet)."""
    acc = pd.Index(sorted(set(hops["to_id"].dropna()) | set(hops["from_id"].dropna())), name="account_id")
    # complaints touched (as sender OR receiver)
    touched = pd.concat([hops[["complaint_id", "to_id"]].rename(columns={"to_id": "a"}),
                         hops[["complaint_id", "from_id"]].rename(columns={"from_id": "a"})]).dropna()
    complaints = touched.groupby("a")["complaint_id"].nunique().reindex(acc, fill_value=0)
    fan_in_total = hops.groupby("to_id").size().reindex(acc, fill_value=0)
    src = hops["from_id"].fillna("EXTERNAL_SOURCE")
    fan_in_unique = hops.assign(src=src).groupby("to_id")["src"].nunique().reindex(acc, fill_value=0)

    # fastest drain: credit -> first debit of the SAME account in the SAME complaint
    drain = pd.Series(np.nan, index=acc)
    cr = hops.dropna(subset=["ts"])[["complaint_id", "to_id", "ts"]].rename(columns={"to_id": "a", "ts": "t"})
    db = hops.dropna(subset=["ts", "from_id"])[["complaint_id", "from_id", "ts"]].rename(columns={"from_id": "a", "ts": "td"})
    if len(cr) and len(db):
        m = pd.merge_asof(cr.sort_values("t"), db.sort_values("td"), left_on="t", right_on="td",
                          by=["complaint_id", "a"], direction="forward", allow_exact_matches=True)
        m = m.dropna(subset=["td"])
        if len(m):
            gap = (m["td"] - m["t"]).dt.total_seconds()
            drain.update(gap.groupby(m["a"]).min())

    df = pd.DataFrame({
        "account_id": acc, "fan_in_unique_count": fan_in_unique.values, "fan_in_total_hops": fan_in_total.values,
        "distinct_complaint_count": complaints.values, "min_drain_seconds": drain.values,
    })
    fallback = df["min_drain_seconds"].max()
    fallback = 0 if pd.isna(fallback) else fallback
    filled = df["min_drain_seconds"].fillna(fallback)
    df["sig_fan_in"] = FAN_IN_WEIGHT * _log1p_minmax(df["fan_in_unique_count"])
    df["sig_complaints"] = COMPLAINT_WEIGHT * _log1p_minmax(df["distinct_complaint_count"])
    df["sig_velocity"] = VELOCITY_WEIGHT * _log1p_minmax(filled, invert=True)
    df["mule_hub_score"] = df["sig_fan_in"] + df["sig_complaints"] + df["sig_velocity"]
    return df


def apply_hub_rule(scores: pd.DataFrame, score_cut=DEFAULT_SCORE_CUTOFF, complaint_cut=DEFAULT_COMPLAINT_CUTOFF):
    s = scores.copy()
    s["is_hub"] = (s["mule_hub_score"] >= score_cut) | (s["distinct_complaint_count"] >= complaint_cut)
    s = s.sort_values(["mule_hub_score", "account_id"], ascending=[False, True]).reset_index(drop=True)
    hubs = s[s["is_hub"]]
    width = max(2, len(str(len(hubs))))
    alias = {a: f"Hub{i:0{width}d}" for i, a in enumerate(hubs["account_id"], 1)}
    s["hub_label"] = s["account_id"].map(alias)
    return s, alias


def hub_profile(ds: Dataset, scores: pd.DataFrame, alias: dict, hub_id: str, show_ids: bool = False,
                score_cut=DEFAULT_SCORE_CUTOFF, complaint_cut=DEFAULT_COMPLAINT_CUTOFF) -> dict:
    """Everything the Hub profile page shows for one hub, over the WHOLE file (not the dashboard filters).
    Counterparties and complaints are masked (Acct001, Cmp0001) unless show_ids is on. Money in rupees."""
    h = ds.hops
    row = scores.set_index("account_id").loc[hub_id]
    cin = h[h["to_id"] == hub_id].copy()
    cout = h[h["from_id"] == hub_id].copy()
    comp_ids = sorted(set(cin["complaint_id"]) | set(cout["complaint_id"]))

    # masking
    cp_names: dict = {}

    def who(a):
        if a is None or (not isinstance(a, str) and pd.isna(a)):
            return "External source"
        if a in alias:
            return a if show_ids else alias[a]
        if show_ids:
            return a
        return cp_names.setdefault(a, f"Acct{len(cp_names) + 1:03d}")

    cm: dict = {}

    def cmp_(c):
        return c if show_ids else cm.setdefault(c, f"Cmp{len(cm) + 1:04d}")

    p: dict = {"hub_id": hub_id, "label": alias.get(hub_id, hub_id), "display": hub_id if show_ids else alias.get(hub_id, hub_id)}
    ranks = list(alias)
    p["rank"], p["n_hubs"] = ranks.index(hub_id) + 1 if hub_id in ranks else None, len(ranks)
    p["score"] = float(row["mule_hub_score"])
    p["signals"] = {"Fan-in (unique senders)": float(row["sig_fan_in"]), "Complaints touched": float(row["sig_complaints"]),
                    "Speed of pass-through": float(row["sig_velocity"])}
    p["reasons"] = ([f"score {p['score']:.1f} is at or above {score_cut}"] if p["score"] >= score_cut else []) + \
                   ([f"touches {int(row['distinct_complaint_count'])} complaints (cut-off {complaint_cut})"] if row["distinct_complaint_count"] >= complaint_cut else [])
    recv, sent = float(cin["amount"].sum()), float(cout["amount"].sum())
    tot_hub_recv = float(h[h["to_id"].isin(alias)]["amount"].sum())
    p["k"] = {"complaints": len(comp_ids), "received": recv, "sent_on": sent, "retained": recv - sent,
              "pass_through_pct": (sent / recv * 100) if recv else 0.0, "unique_senders": int(row["fan_in_unique_count"]),
              "unique_receivers": int(cout["to_id"].nunique()), "in_txns": len(cin), "out_txns": len(cout),
              "fastest_drain": None if pd.isna(row["min_drain_seconds"]) else float(row["min_drain_seconds"]),
              "share_of_hub_money": (recv / tot_hub_recv * 100) if tot_hub_recv else 0.0}

    # drain gaps (each credit to the next debit of this hub in the same complaint)
    gaps = pd.Series(dtype=float)
    cr = cin.dropna(subset=["ts"])[["complaint_id", "ts"]].rename(columns={"ts": "t"})
    db = cout.dropna(subset=["ts"])[["complaint_id", "ts"]].rename(columns={"ts": "td"})
    if len(cr) and len(db):
        m = pd.merge_asof(cr.sort_values("t"), db.sort_values("td"), left_on="t", right_on="td", by="complaint_id", direction="forward")
        gaps = (m["td"] - m["t"]).dt.total_seconds().dropna()
    p["gaps"] = gaps
    p["median_gap"] = float(gaps.median()) if len(gaps) else None

    # flow over time
    ev = pd.concat([cin.assign(d="in")[["ts", "amount", "d"]], cout.assign(d="out")[["ts", "amount", "d"]]]).dropna(subset=["ts"])
    if len(ev):
        span = (ev["ts"].max() - ev["ts"].min()).days
        freq = "M" if span > 120 else "D"
        ev["period"] = ev["ts"].dt.to_period(freq).dt.to_timestamp()
        f = ev.pivot_table(index="period", columns="d", values="amount", aggfunc="sum", fill_value=0.0).reset_index()
        for c in ("in", "out"):
            if c not in f:
                f[c] = 0.0
        p["flow"], p["flow_freq"] = f, ("month" if freq == "M" else "day")
        hrs = cin.dropna(subset=["ts"]).groupby(cin["ts"].dt.hour).size().reindex(range(24), fill_value=0)
        p["hours"] = hrs
    else:
        p["flow"], p["flow_freq"], p["hours"] = pd.DataFrame(columns=["period", "in", "out"]), "month", None

    # layer position and channels of money arriving
    ly = cin.groupby("seq").agg(transfers=("amount", "size"), money=("amount", "sum")).reset_index()
    ly["layer"] = "Layer " + ly["seq"].astype(int).astype(str)
    p["layers"] = ly
    ch = cin.groupby("channel").agg(transfers=("amount", "size"), money=("amount", "sum")).reset_index().sort_values("money", ascending=False)
    p["channels"] = ch

    # victims
    c = ds.complaints[ds.complaints["complaint_id"].isin(comp_ids)]
    st_ = c.dropna(subset=["state"]).groupby("state").agg(complaints=("complaint_id", "count"), loss=("loss", "sum")).reset_index() \
        .sort_values("loss", ascending=False)
    p["states"] = st_
    p["victim_loss"] = float(c["loss"].sum())

    # counterparties
    up = cin.assign(src=cin["from_id"]).groupby("src", dropna=False).agg(transfers=("amount", "size"), money=("amount", "sum")).reset_index() \
        .sort_values("money", ascending=False)
    up["Sender"] = [who(a) for a in up["src"]]
    up["is_hub"] = up["src"].isin(alias)
    dn = cout.groupby("to_id").agg(transfers=("amount", "size"), money=("amount", "sum")).reset_index().sort_values("money", ascending=False)
    dn["Receiver"] = [who(a) for a in dn["to_id"]]
    dn["is_hub"] = dn["to_id"].isin(alias)
    p["upstream"], p["downstream"] = up, dn

    # ledger
    led = pd.concat([cin.assign(direction="IN", counterparty=cin["from_id"]), cout.assign(direction="OUT", counterparty=cout["to_id"])])
    led = led.sort_values(["ts", "seq"], na_position="last")
    p["ledger"] = pd.DataFrame({"Time": led["ts"], "Direction": led["direction"], "Counterparty": [who(a) for a in led["counterparty"]],
                                "Amount": led["amount"].values, "Channel": led["channel"].values, "Layer": led["seq"].values,
                                "Complaint": [cmp_(x) for x in led["complaint_id"]]})
    return p


def benford(amounts: pd.Series) -> dict:
    a = amounts[amounts > 0].astype(float).to_numpy()
    n = len(a)
    if n == 0:
        return {"n": 0, "observed": [0] * 9, "expected": [0] * 9, "mad": 0.0, "level": "n/a"}
    digits = (a / np.power(10.0, np.floor(np.log10(a)))).astype(int)
    digits = np.clip(digits, 1, 9)
    obs = np.array([(digits == d).sum() for d in range(1, 10)]) / n
    exp = np.array([math.log10(1 + 1 / d) for d in range(1, 10)])
    mad = float(np.abs(obs - exp).mean())
    level = "close" if mad <= 0.006 else "acceptable" if mad <= 0.012 else "marginal" if mad <= 0.015 else "nonconformity"
    return {"n": n, "observed": (obs * 100).tolist(), "expected": (exp * 100).tolist(), "mad": mad, "level": level}


# ---------------------------------------------------------------------------------
# Views for the dashboard (filters apply here; hubs are always judged on the FULL file)
# ---------------------------------------------------------------------------------
DRAIN_BUCKETS = [(60, "Under 1 min"), (600, "1-10 min"), (3600, "10-60 min"), (6 * 3600, "1-6 hours"),
                 (24 * 3600, "6-24 hours"), (float("inf"), "Over 24 hours")]


def layer_table(h: pd.DataFrame, c: pd.DataFrame) -> pd.DataFrame:
    """Concentration by layer. Layer 0 = the victim, Layer 1 = first receiving (mule) account,
    Layers 2 and 3 = the next hops, Other layers = hop 4 and beyond."""
    n_c, loss = len(c), float(c["loss"].sum())
    seq = h["seq"].astype(int) if len(h) else pd.Series(dtype=int)
    shift = 1 if len(seq) and seq.min() == 0 else 0
    lab = (seq + shift).clip(lower=1).where((seq + shift) <= 3, 4)
    g = h.assign(L=lab.values).groupby("L") if len(h) else None
    rows = [("Layer 0 (victim)", n_c, n_c, loss)]
    for k, name in ((1, "Layer 1"), (2, "Layer 2"), (3, "Layer 3"), (4, "Other layers (4+)")):
        if g is not None and k in g.groups:
            s = g.get_group(k)
            rows.append((name, int(s["to_id"].nunique()), int(s["complaint_id"].nunique()), float(s["amount"].sum())))
        else:
            rows.append((name, 0, 0, 0.0))
    df = pd.DataFrame(rows, columns=["layer", "accounts", "complaints", "money"])
    tot = df["accounts"].sum()
    df["accounts_pct"] = df["accounts"] / tot * 100 if tot else 0.0
    df["complaints_pct"] = df["complaints"] / n_c * 100 if n_c else 0.0
    df["money_pct"] = df["money"] / loss * 100 if loss else 0.0
    return df


def build_view(ds: Dataset, scores: pd.DataFrame, alias: dict, complaint_ids) -> dict:
    """All the aggregates the charts need, for the chosen complaints. Money is in rupees."""
    ids = set(complaint_ids)
    h = ds.hops[ds.hops["complaint_id"].isin(ids)]
    c = ds.complaints[ds.complaints["complaint_id"].isin(ids)]
    hub_ids = set(alias)
    v: dict = {"n_complaints": len(c), "n_hops": len(h)}

    touched = pd.concat([h[["complaint_id", "to_id"]].rename(columns={"to_id": "a"}),
                         h[["complaint_id", "from_id"]].rename(columns={"from_id": "a"})]).dropna()
    hub_touch = touched[touched["a"].isin(hub_ids)]
    linked = set(hub_touch["complaint_id"])
    c = c.assign(hub_linked=c["complaint_id"].isin(linked))
    v["complaints"] = c

    # KPIs
    drain = scores.loc[scores["is_hub"], "min_drain_seconds"].dropna()
    v["kpi"] = {
        "complaints": len(c), "loss": float(c["loss"].sum()), "receiving_accounts": int(h["to_id"].nunique()),
        "hubs": len(hub_ids), "hub_linked_complaints": len(linked),
        "hub_linked_loss_share": float(c.loc[c["hub_linked"], "loss"].sum() / c["loss"].sum() * 100) if c["loss"].sum() else 0.0,
        "median_drain_seconds": float(drain.median()) if len(drain) else None,
        "avg_layers": float(h.groupby("complaint_id").size().mean()) if len(h) else 0.0,
    }

    # hub table (filtered counts)
    recv = h[h["to_id"].isin(hub_ids)].groupby("to_id")["amount"].sum()
    sent = h[h["from_id"].isin(hub_ids)].groupby("from_id")["amount"].sum()
    comp_n = hub_touch.groupby("a")["complaint_id"].nunique()
    ht = scores[scores["is_hub"]][["account_id", "hub_label", "mule_hub_score", "fan_in_unique_count", "min_drain_seconds"]].copy()
    ht["complaints"] = ht["account_id"].map(comp_n).fillna(0).astype(int)
    ht["received"] = ht["account_id"].map(recv).fillna(0.0)
    ht["sent_on"] = ht["account_id"].map(sent).fillna(0.0)
    v["hubs"] = ht.sort_values("mule_hub_score", ascending=False).reset_index(drop=True)

    # pareto of funds received by hubs
    p = ht.sort_values("received", ascending=False).reset_index(drop=True)
    tot = p["received"].sum()
    p["cum_share"] = (p["received"].cumsum() / tot * 100) if tot else 0.0
    v["pareto"] = p

    # states and districts
    g = c.groupby("state", dropna=True).agg(complaints=("complaint_id", "count"), loss=("loss", "sum"),
                                            hub_linked=("hub_linked", "sum")).reset_index()
    g["hub_linked_loss"] = g["state"].map(c[c["hub_linked"]].groupby("state")["loss"].sum()).fillna(0.0)
    v["states"] = g
    d = c.dropna(subset=["state"]).assign(district=lambda x: x["district"].fillna("(not given)"))
    dg = d.groupby(["state", "district"]).agg(complaints=("complaint_id", "count"), loss=("loss", "sum"),
                                              hub_linked=("hub_linked", "sum")).reset_index()
    v["districts"] = place_districts(dg.rename(columns={})[["state", "district"]]).merge(dg, on=["state", "district"])

    # time trend
    t = c.dropna(subset=["reported"]).copy()
    if len(t):
        t["month"] = t["reported"].dt.to_period("M").dt.to_timestamp()
        v["monthly"] = t.groupby("month").agg(complaints=("complaint_id", "count"), loss=("loss", "sum")).reset_index()
    else:
        v["monthly"] = pd.DataFrame(columns=["month", "complaints", "loss"])

    # channel mix and depth
    ch = h.groupby("channel").agg(hops=("amount", "size"), amount=("amount", "sum")).reset_index().sort_values("amount", ascending=False)
    v["channels"] = ch
    depth = h.groupby("complaint_id").size().value_counts().sort_index().reset_index()
    depth.columns = ["layers", "complaints"]
    v["depth"] = depth

    # when money moves (weekday x hour)
    ht_ = h.dropna(subset=["ts"])
    if len(ht_):
        heat = ht_.assign(dow=ht_["ts"].dt.dayofweek, hour=ht_["ts"].dt.hour).groupby(["dow", "hour"]).size().unstack(fill_value=0)
        heat = heat.reindex(index=range(7), columns=range(24), fill_value=0)
        v["heat"] = heat
        v["heat_has_hours"] = bool((ht_["ts"].dt.hour != 0).any())
    else:
        v["heat"], v["heat_has_hours"] = None, False

    # pass-through speed of hubs
    def bucket(sec):
        for lim, name in DRAIN_BUCKETS:
            if sec < lim:
                return name
    dd = drain.map(bucket).value_counts().reindex([n for _, n in DRAIN_BUCKETS], fill_value=0)
    v["drain"] = dd.reset_index().rename(columns={"index": "speed", "min_drain_seconds": "hubs", "count": "hubs"})
    v["drain"].columns = ["speed", "hubs"]

    v["benford"] = benford(h["amount"])
    v["layers"] = layer_table(h, c)

    # sankey: state -> hub -> channel (top slices only, so it stays readable)
    top_hubs = v["hubs"].sort_values("received", ascending=False).head(6)
    flows = h[h["to_id"].isin(top_hubs["account_id"])].merge(ds.complaints[["complaint_id", "state"]], on="complaint_id", how="left")
    flows["state"] = flows["state"].fillna("State not given")
    top_states = flows.groupby("state")["amount"].sum().sort_values(ascending=False).head(8).index
    flows["state_s"] = np.where(flows["state"].isin(top_states), flows["state"], "Other states")
    flows["hub"] = flows["to_id"].map(alias)
    v["sankey_a"] = flows.groupby(["state_s", "hub"])["amount"].sum().reset_index()
    v["sankey_b"] = flows.groupby(["hub", "channel"])["amount"].sum().reset_index()
    return v


# ---------------------------------------------------------------------------------
# Template workbook
# ---------------------------------------------------------------------------------
def make_template_xlsx() -> bytes:
    """A small, clearly fictional workbook showing the expected layout."""
    hops = pd.DataFrame({
        "complaint_id": ["DEMO0001"] * 3 + ["DEMO0002"] * 2,
        "hop_sequence": [1, 2, 3, 1, 2],
        "from_account": [None, "ACC-A1", "ACC-B1", None, "ACC-A1"],
        "to_account": ["ACC-A1", "ACC-B1", "ACC-C1", "ACC-A1", "ACC-B2"],
        "amount": [50000, 48000, 47000, 12000, 11500],
        "channel": ["UPI", "IMPS", "NEFT", "UPI", "IMPS"],
        "timestamp": pd.to_datetime(["2026-01-05 10:00", "2026-01-05 10:07", "2026-01-05 11:20",
                                      "2026-01-09 15:00", "2026-01-09 15:03"]),
    })
    comps = pd.DataFrame({
        "complaint_id": ["DEMO0001", "DEMO0002"],
        "victim_state": ["Karnataka", "Tamil Nadu"],
        "victim_district": ["Bengaluru Urban", "Chennai"],
        "total_amount_lost": [50000, 12000],
        "reported_date": pd.to_datetime(["2026-01-05", "2026-01-09"]),
    })
    readme = pd.DataFrame({"Sheet": ["hops (required)", "complaints (optional)"],
                           "What goes there": [
                               "One row per money transfer. Needs complaint ID, receiving account and amount. "
                               "Sending account, date and time, hop number and channel unlock more charts.",
                               "One row per complaint: victim state, district, total loss, reported date. "
                               "These can also sit on the hops sheet instead."],
                           "Note": ["Column names do not have to match: the app guesses and lets you correct them.",
                                    "Fictional demo rows only. Delete them and paste your own data."]})
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        hops.to_excel(xw, sheet_name="hops", index=False)
        comps.to_excel(xw, sheet_name="complaints", index=False)
        readme.to_excel(xw, sheet_name="README", index=False)
    return buf.getvalue()
