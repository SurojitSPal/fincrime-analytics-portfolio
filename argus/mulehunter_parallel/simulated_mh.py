"""ARGUS MuleHunter parallel run - step 2: the SIMULATED MuleHunter-style score.

Read this first
---------------
MuleHunter.AI is RBI Innovation Hub's machine-learning model for mule accounts. Banks run it in-house on their
own data, and it has no public API. So nothing here calls MuleHunter, copies it or claims to know its inside.
This file makes a stand-in score, "MuleHunter-style score (simulated)", so the parallel-run design (two models
side by side, an agreement matrix, a disagreement queue, monthly MI) can be shown on synthetic data.

How the stand-in works, in plain words
--------------------------------------
- It looks at ONE account at a time: how fast money leaves, how much is passed straight on, cash-outs, how many
  credits arrive and how bunched they are, amounts just under round limits, how many accounts it pays, and, when an account profile file is
  given, dormancy, account age, contact changes and shared devices.
- It does NOT look at complaint counts or fan-in from many victims. Those are Argus's network signals. Keeping
  them apart is a design choice for the simulation, so the two scores can disagree for real reasons. It is not a
  claim about which signals MuleHunter uses.
- The signals are added up with the weights in config/simulated_mh_weights.csv (you edit that file, not this
  code), then turned into 0 to 100 with the usual logistic curve: 100 / (1 + e^-total).
- A fixed, per-account "model noise" is added, worked out from the account number (the same account always gets
  the same value). It stands for a real model trained on other data: it will rank a few accounts differently
  for reasons nobody here can see. Set model_noise to 0 in the CSV to switch it off.
- Unlike Argus, this score is NOT scaled within the file. Argus ranks accounts against the others in the same
  batch; this score is on a fixed scale, as a deployed model's would be. That difference alone makes them
  disagree on small batches, and that is worth knowing.

Same file in, same scores out: there is no randomness.
"""
from __future__ import annotations

import hashlib
import math
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
WEIGHTS_FILE = HERE / "config" / "simulated_mh_weights.csv"
LABEL = "MuleHunter-style score (simulated)"
SHORT = "MH-style (sim.)"

# plain-words reason for each signal, used in the "what drove it" column
REASON = {
    "fast_move": "money moved on within {m}",
    "pass_through_fast": "passed on {p:.0f}% of what came in",
    "cash_out": "cash-out (ATM/AePS) in {p:.0f}% of its rows",
    "burst": "{v:.1f} credits per active day",
    "credits": "{v:.0f} credits in the file",
    "near_limit": "{p:.0f}% of credits just under a round limit",
    "fan_out": "paid {v:.0f} different accounts",
    "dormant_woken": "woken from dormant {v:.0f} days before its first complaint",
    "new_account": "account only {v:.0f} days old at its first complaint",
    "contact_change": "mobile or email changed just before its first complaint",
    "shared_device": "shares a device or mobile with {v:.0f} other account(s)",
}


def load_weights(path: Path = WEIGHTS_FILE) -> dict:
    t = pd.read_csv(path)
    return {str(k).strip(): float(v) for k, v in zip(t["signal"], t["weight"])}


def _noise(account_id: str) -> float:
    """A fixed number between -1 and 1 for each account, from its account number (no randomness)."""
    h = hashlib.sha256(("mh-sim|" + str(account_id)).encode()).hexdigest()
    return int(h[:8], 16) / 0xFFFFFFFF * 2 - 1


def _fast(minutes: float) -> float:
    if minutes is None or (isinstance(minutes, float) and math.isnan(minutes)):
        return 0.0
    if minutes <= 60:
        return 1.0
    return max(0.0, 1 - (minutes - 60) / (48 * 60 - 60))      # straight line down to 0 at 2 days


def signals(acc: pd.DataFrame) -> pd.DataFrame:
    """The signal values (before weights), one row per account."""
    mins = acc["minutes_to_move"].astype(float)
    fast = mins.map(_fast)
    s = pd.DataFrame(index=acc.index)
    s["fast_move"] = fast
    s["pass_through_fast"] = acc["pass_through"].astype(float) * (mins <= 24 * 60).astype(float)
    s["cash_out"] = acc["cash_out_share"].astype(float)
    s["burst"] = np.log1p(acc["credits_per_day"].astype(float).clip(lower=0)) - math.log(2)  # 1 credit a day = 0
    s["burst"] = s["burst"].clip(lower=0)
    # one payment just under a limit means little; it counts in full from 3 credits up
    s["near_limit"] = acc["near_limit_share"].astype(float) * ((acc["credits"].astype(float) - 1) / 2).clip(0, 1)
    s["credits"] = np.log1p(acc["credits"].astype(float)) - math.log(2)       # 1 credit = 0
    s["fan_out"] = np.log1p(acc["fan_out"].astype(float))
    d = acc["days_since_reactivation"].astype(float)
    s["dormant_woken"] = ((d >= 0) & (d <= 90)).astype(float)
    age = acc["account_age_days"].astype(float)
    s["new_account"] = ((age >= 0) & (age < 90)).astype(float)
    s["contact_change"] = acc["recent_contact_change"].astype(float).fillna(0.0)
    s["shared_device"] = np.log1p(acc["shares_device_mobile"].astype(float).fillna(0.0))
    return s


def _reason_text(name: str, row: pd.Series) -> str:
    m = row["minutes_to_move"]
    when = "" if pd.isna(m) else (f"{m:.0f} min" if m < 120 else f"{m / 60:.0f} hours")
    vals = {
        "fast_move": {"m": when}, "pass_through_fast": {"p": 100 * row["pass_through"]},
        "cash_out": {"p": 100 * row["cash_out_share"]}, "burst": {"v": row["credits_per_day"]}, "credits": {"v": row["credits"]},
        "near_limit": {"p": 100 * row["near_limit_share"]}, "fan_out": {"v": row["fan_out"]},
        "dormant_woken": {"v": row["days_since_reactivation"]}, "new_account": {"v": row["account_age_days"]},
        "contact_change": {}, "shared_device": {"v": row["shares_device_mobile"]},
    }[name]
    return REASON[name].format(**vals)


def score(acc: pd.DataFrame, weights: dict | None = None) -> pd.DataFrame:
    """Adds mh_score (0-100), mh_drivers (the top 3 signals that pushed it up) and mh_noise_points."""
    w = weights or load_weights()
    s = signals(acc)
    parts = pd.DataFrame({k: s[k] * w.get(k, 0.0) for k in s.columns})
    noise = acc["account_id"].astype(str).map(_noise) * w.get("model_noise", 0.0)
    total = w.get("intercept", 0.0) + parts.sum(axis=1) + noise
    out = acc.copy()
    out["mh_score"] = (100 / (1 + np.exp(-total))).round(1)
    base = (100 / (1 + np.exp(-(total - noise))))
    out["mh_noise_points"] = (out["mh_score"] - base).round(1)
    drivers = []
    for i, row in out.iterrows():
        top = parts.loc[i][parts.loc[i] > 0].sort_values(ascending=False).head(3)
        drivers.append("; ".join(_reason_text(n, row) for n in top.index) or "no behaviour signal")
    out["mh_drivers"] = drivers
    return out
