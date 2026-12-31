"""ARGUS MuleHunter parallel run - step 1: read a file and get Argus's own scores.

Plain words: this file opens an NCRP-layout file (CSV or Excel) and hands it to the ARGUS dashboard's own engine
(argus/dashboard/engine.py). The engine cleans it, builds the money trail and gives every account its Argus hub
score and hub flag, exactly as the dashboard does. Nothing in the dashboard is changed: we only call it.

It also works out a few plain facts per account from the same rows (money in, money out, cash-out, fan-out,
amounts just under round limits, first complaint date). Both the Argus reasons and the simulated
MuleHunter-style score are built from these facts.

Synthetic data only. Leads, never verdicts.
"""
from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
DASH = HERE.parent / "dashboard"
if str(DASH) not in sys.path:
    sys.path.insert(0, str(DASH))

import engine as E  # noqa: E402  (the ARGUS dashboard engine, used read-only)

SAMPLES = HERE / "sample_data"
KEYS = SAMPLES / "answer_keys"
CASH_OUT_ACTIONS = ("withdrawal through atm", "aadhaar enabled payment system", "cash withdrawal", "aeps")
ROUND_LIMITS = (10_000, 20_000, 50_000, 100_000, 200_000)   # amounts "just under" these look structured
JUST_UNDER = 0.90                                              # 90% to 99.99% of a limit counts as just under

# Roles in the demo answer keys that are planted mules. "Onward (one-off)" and "receiver" accounts appear once,
# one step down the trail; the key does not call them mules, so they are not counted as confirmed.
CONFIRMED_WORDS = ("hub", "mule", "splitter", "layering ring", "dormant account", "new account", "slow collector")
NOT_CONFIRMED_WORDS = ("onward", "receiver", "ordinary")


# Typology of each answer-key role, for the typology MI. Downstream one-off accounts take the typology of the
# pattern they sit under; they are not confirmed mules, so they can only show up as false flags.
TYPOLOGY_WORDS = [
    ("fan-in hub", "Fan-in hub"), ("hub's onward", "Fan-in hub"),
    ("cash-out mule", "Quick cash-out"),
    ("layering ring", "Rapid layering"),
    ("structuring mule", "Structuring"),
    ("dormant account", "Dormant or new account burst"), ("new account", "Dormant or new account burst"),
    ("burst account", "Dormant or new account burst"),
    ("fan-out splitter", "Fan-out split"), ("splitter's receiver", "Fan-out split"),
    ("slow collector", "Slow collector"),
]
TYPOLOGY_ORDER = ["Fan-in hub", "Rapid layering", "Quick cash-out", "Fan-out split", "Dormant or new account burst",
                  "Structuring", "Slow collector", "Other labelled mule", "Ordinary (no typology)"]


def typology(role: str) -> str:
    r = str(role).lower()
    for word, name in TYPOLOGY_WORDS:
        if word in r:
            return name
    if "ordinary" in r or r in ("", "nan", "none"):
        return "Ordinary (no typology)"
    return "Other labelled mule" if any(w in r for w in CONFIRMED_WORDS) else "Ordinary (no typology)"


@dataclass
class Batch:
    name: str            # file name, shown on screen
    accounts: pd.DataFrame   # one row per account: Argus score + plain facts (+ confirmed, if a key is known)
    notes: list
    has_key: bool
    has_profile: bool


def sample_files() -> list[Path]:
    """The 8 synthetic demo sheets bundled in sample_data/ (account-profile files left out)."""
    return sorted(p for p in SAMPLES.glob("ARGUS_demo_*.csv") if "account_profiles" not in p.name)


def _frame(name: str, data: bytes) -> pd.DataFrame:
    tables = E.read_tables(name, data)
    hops_sheet, _ = E.auto_sheets(tables)
    raw = tables[hops_sheet]
    return E.with_header(raw, E.detect_header_row(raw))


def confirmed_from_key(key: pd.DataFrame) -> pd.Series:
    """Answer key (account, role) -> True for a planted mule, False otherwise."""
    role = key["role"].astype(str).str.lower()
    yes = role.map(lambda r: any(w in r for w in CONFIRMED_WORDS) and not any(w in r for w in NOT_CONFIRMED_WORDS))
    return pd.Series(yes.values, index=key["account"].astype(str))


def read_profile(data: bytes, name: str) -> pd.DataFrame:
    """Account profile file (Phase 8 layout): account, open date, contact changes, reactivation, device/mobile/IP."""
    t = E.read_tables(name, data)
    df = E.with_header(next(iter(t.values())), 0)
    df.columns = [str(c).strip() for c in df.columns]
    out = pd.DataFrame({"account_id": df["Account Number"].astype(str).str.strip()})
    for col, new in (("Account Open Date", "opened"), ("Last Mobile Change Date", "mobile_changed"),
                     ("Last Email Change Date", "email_changed"), ("Reactivated From Dormant Date", "reactivated")):
        out[new] = pd.to_datetime(df[col], format="%d-%m-%Y", errors="coerce") if col in df else pd.NaT
    for col, new in (("Device ID", "device"), ("Mobile Number", "mobile"), ("IP Address", "ip")):
        out[new] = df[col].astype(str).str.strip() if col in df else None
    return out


def account_facts(ds, scores: pd.DataFrame) -> pd.DataFrame:
    """Plain facts per account from the cleaned rows and the money trail (no scoring here)."""
    h, R = ds.hops, ds.rows
    acc = scores[["account_id", "mule_hub_score", "is_hub", "fan_in_unique_count", "distinct_complaint_count",
                  "min_drain_seconds", "hub_label"]].copy()
    acc = acc.rename(columns={"mule_hub_score": "argus_score", "is_hub": "argus_flag",
                              "fan_in_unique_count": "fan_in", "distinct_complaint_count": "complaints"})
    acc = acc.set_index("account_id")
    money_in = h.groupby("to_id")["amount"].sum()
    money_out = h.dropna(subset=["from_id"]).groupby("from_id")["amount"].sum()
    fan_out = h.dropna(subset=["from_id"]).groupby("from_id")["to_id"].nunique()
    acc["money_in"] = money_in.reindex(acc.index).fillna(0.0)
    acc["money_out"] = money_out.reindex(acc.index).fillna(0.0)
    acc["fan_out"] = fan_out.reindex(acc.index).fillna(0).astype(int)
    acc["pass_through"] = np.where(acc["money_in"] > 0, np.minimum(acc["money_out"] / acc["money_in"].where(acc["money_in"] > 0, 1), 1.0), 0.0)

    rows = R.dropna(subset=["account"])
    act = rows["action"].fillna("").str.lower()
    cash = act.map(lambda a: any(w in a for w in CASH_OUT_ACTIONS))
    acc["cash_out_share"] = cash.groupby(rows["account"]).mean().reindex(acc.index).fillna(0.0)
    acc["first_layer"] = rows.groupby("account")["layer"].min().reindex(acc.index)
    acc["first_complaint"] = rows.groupby("account")["complaint_date"].min().reindex(acc.index)

    # amounts arriving just under a round limit (structuring)
    inc = h[h["amount"] > 0]
    under = inc["amount"].map(lambda a: any(JUST_UNDER * L <= a < L for L in ROUND_LIMITS))
    acc["near_limit_share"] = under.groupby(inc["to_id"]).mean().reindex(acc.index).fillna(0.0)
    acc["credits"] = inc.groupby("to_id").size().reindex(acc.index).fillna(0).astype(int)
    span = inc.dropna(subset=["ts"]).groupby("to_id")["ts"].agg(lambda s: (s.max() - s.min()).total_seconds() / 86400)
    acc["credit_days"] = (span.reindex(acc.index).fillna(0.0) + 1).clip(lower=1)
    acc["credits_per_day"] = acc["credits"] / acc["credit_days"]

    # shared beneficiaries: other accounts in this file that sent money to the same onward account
    sends = h.dropna(subset=["from_id"])[["from_id", "to_id"]].drop_duplicates()
    pairs = sends.merge(sends, on="to_id", suffixes=("", "_other"))
    pairs = pairs[pairs["from_id"] != pairs["from_id_other"]]
    acc["shared_beneficiary_with"] = pairs.groupby("from_id")["from_id_other"].nunique().reindex(acc.index).fillna(0).astype(int)
    acc["minutes_to_move"] = acc["min_drain_seconds"] / 60
    return acc.reset_index()


def add_profile(acc: pd.DataFrame, prof: pd.DataFrame | None) -> pd.DataFrame:
    """Join account-profile signals where a profile file is given; neutral values otherwise."""
    acc = acc.copy()
    acc["profile_known"] = False
    for c in ("days_since_reactivation", "account_age_days", "recent_contact_change", "shares_device_mobile"):
        acc[c] = np.nan
    if prof is None or prof.empty:
        return acc
    p = prof.drop_duplicates("account_id").set_index("account_id")
    known = acc["account_id"].isin(p.index)
    acc.loc[known, "profile_known"] = True
    fc = acc.set_index("account_id")["first_complaint"]
    pp = p.reindex(acc["account_id"])
    fcv = fc.reindex(acc["account_id"]).values
    react = (pd.to_datetime(fcv) - pd.to_datetime(pp["reactivated"].values)).days
    acc["days_since_reactivation"] = np.where(known, react, np.nan)
    acc["account_age_days"] = np.where(known, (pd.to_datetime(fcv) - pd.to_datetime(pp["opened"].values)).days, np.nan)
    mob = (pd.to_datetime(fcv) - pd.to_datetime(pp["mobile_changed"].values)).days
    eml = (pd.to_datetime(fcv) - pd.to_datetime(pp["email_changed"].values)).days
    recent = ((mob >= 0) & (mob <= 30)) | ((eml >= 0) & (eml <= 30))
    acc["recent_contact_change"] = np.where(known, recent.astype(float), np.nan)
    share = 0
    for col in ("device", "mobile"):
        counts = p[col].map(p[col].value_counts())
        share = share + (counts.reindex(acc["account_id"]).fillna(1).values - 1)
    acc["shares_device_mobile"] = np.where(known, share, np.nan)
    return acc


def load(name: str, data: bytes, profile: tuple[str, bytes] | None = None,
         key: pd.DataFrame | None = None, score_cut=E.DEFAULT_SCORE_CUTOFF, complaint_cut=E.DEFAULT_COMPLAINT_CUTOFF) -> Batch:
    """Read one file, score it with Argus's own engine, add the plain facts. Returns a Batch."""
    df = _frame(name, data)
    mapping = E.guess_mapping(df.columns)
    ds = E.prepare(df, mapping)
    scores = E.score_accounts(ds.hops, ds.ncrp)
    scores, _ = E.apply_hub_rule(scores, score_cut, complaint_cut)
    acc = account_facts(ds, scores)
    prof = read_profile(profile[1], profile[0]) if profile else None
    acc = add_profile(acc, prof)
    acc.insert(0, "batch", Path(name).stem)
    if key is not None:
        conf = confirmed_from_key(key)
        acc["confirmed_mule"] = acc["account_id"].astype(str).map(conf).fillna(False).astype(bool)
        roles = pd.Series(key["role"].astype(str).values, index=key["account"].astype(str))
        acc["role"] = acc["account_id"].astype(str).map(roles).fillna("ordinary")
        acc["typology"] = acc["role"].map(typology)
    else:
        acc["confirmed_mule"] = pd.NA
        acc["role"] = pd.NA
        acc["typology"] = pd.NA
    return Batch(name=name, accounts=acc, notes=list(ds.notes), has_key=key is not None, has_profile=prof is not None)


def load_sample(path: Path, **cuts) -> Batch:
    """A bundled demo sheet, with its answer key and (for Story 7) its account profile."""
    stem = path.stem
    key_file = KEYS / f"{stem}_roles.csv"
    key = pd.read_csv(key_file, dtype=str) if key_file.exists() else None
    prof_file = path.with_name(f"{stem}_account_profiles.csv")
    profile = (prof_file.name, prof_file.read_bytes()) if prof_file.exists() else None
    return load(path.name, path.read_bytes(), profile=profile, key=key, **cuts)
