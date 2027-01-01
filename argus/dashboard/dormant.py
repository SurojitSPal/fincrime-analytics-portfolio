"""Woken from dormant: an optional account profile file, loaded beside the complaint file, for the hub list.

Display only: it changes no score, flag or cut-off, and nothing is written to disk. Only two columns are read,
Account Number and Reactivated From Dormant Date (the names ingest/load_account_profile.py uses); every other
column is left behind.

The rule is the one the AI risk score uses (app/ai_risk_score.py, _profile_signals): woken from dormant in the
90 days up to the account's first complaint. No profile file, no row for the account, or a date that cannot be
read is "Not known", never "No".
"""
from __future__ import annotations

import re

import pandas as pd

import engine as E

WINDOW_DAYS = 90
COLUMN = "Woken from dormant"
NOT_KNOWN = "Not known"
ACCOUNT, REACTIVATED = "account number", "reactivated from dormant date"


def _norm(x) -> str:
    return re.sub(r"\s+", " ", str(x)).strip().lower()


def read_profile(name: str, data: bytes) -> dict:
    """{account matching key: (reactivation date or NaT, date_is_readable)}. One row per account, the last one wins."""
    for raw in E.read_tables(name, data).values():
        for i in range(min(15, len(raw))):
            heads = [_norm(c) for c in raw.iloc[i]]
            if ACCOUNT not in heads or REACTIVATED not in heads:
                continue
            body = raw.iloc[i + 1:]
            keys = E.account_key(E._clean_id(body.iloc[:, heads.index(ACCOUNT)]))
            text = E._clean_id(body.iloc[:, heads.index(REACTIVATED)])
            dates = E._clean_ts(body.iloc[:, heads.index(REACTIVATED)])
            # a blank cell is a readable "never woken"; something written that is not a date is not
            return {k: (d, pd.notna(d) or pd.isna(t)) for k, t, d in zip(keys, text, dates) if isinstance(k, str)}
    raise ValueError("The profile file needs the columns 'Account Number' and 'Reactivated From Dormant Date'.")


def first_complaints(hops: pd.DataFrame, complaints: pd.DataFrame) -> dict:
    """{account matching key: date of the first complaint it appears in}, over the whole file."""
    t = pd.concat([hops[["complaint_id", "to_id"]].rename(columns={"to_id": "a"}),
                   hops[["complaint_id", "from_id"]].rename(columns={"from_id": "a"})]).dropna()
    t = t.assign(key=E.account_key(t["a"]),
                 day=t["complaint_id"].map(complaints.set_index("complaint_id")["reported"]))
    return t.dropna(subset=["key"]).groupby("key")["day"].min().to_dict()


def statuses(accounts, profile: dict | None, first: dict) -> list[str]:
    """'Yes · dd-mm-yyyy', 'No' or 'Not known' for each account, in order."""
    out = []
    for key in E.account_key(pd.Series(list(accounts), dtype=object)):
        row = (profile or {}).get(key)
        if row is None or not row[1]:
            out.append(NOT_KNOWN)
            continue
        woken, day0 = row[0], first.get(key)
        if pd.isna(woken):
            out.append("No")
        elif day0 is None or pd.isna(day0):
            out.append(NOT_KNOWN)                      # no complaint date to measure the 90 days from
        else:
            days = (pd.Timestamp(day0).normalize() - pd.Timestamp(woken).normalize()).days
            out.append(f"Yes · {woken:%d-%m-%Y}" if 0 <= days <= WINDOW_DAYS else "No")
    return out


def summary(labels, states) -> str:
    """One line for the top of the hub list."""
    yes = [f"{lab} ({s.split(' · ')[1]})" for lab, s in zip(labels, states) if s.startswith("Yes")]
    no, unknown = states.count("No"), states.count(NOT_KNOWN)
    head = f"{COLUMN}: {len(yes)} of {len(states)} hubs"
    if yes:
        head += " · " + ", ".join(yes[:8]) + (f" and {len(yes) - 8:,} more" if len(yes) > 8 else "")
    return f"{head} · {no:,} not woken · {unknown:,} not known. Woken means in the {WINDOW_DAYS} days before the first complaint."
