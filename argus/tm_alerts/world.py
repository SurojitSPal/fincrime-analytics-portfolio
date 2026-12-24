"""Builds the fictional bank: accounts and 14 days of transactions, with a few planted stories.

Nothing here is real. Account numbers are made up (A_F_ and 15 digits), counterparties start with CP,
branches are "Branch 01" to "Branch 40". The seed is fixed, so every run gives the same data.

Planted stories (written to data/stories.csv) give the demo something to find:
  S1 one mule account collecting 160 UPI credits in about 4 hours (the 100-alerts-in-5-hours example)
  S2 a cyber-attack surge: 45 accounts each taking many UPI credits in one afternoon
  S3 cash structuring just under Rs 50,000      S4 large cash into two business accounts
  S5 dormant accounts waking up                 S6 transfers with a high-risk jurisdiction
  S7 round-figure layering                      S8 account takeover: many fast UPI debits
  S9 cash deposits that do not fit the customer (student, homemaker)

Run:  python world.py        (writes data/accounts.csv, data/transactions.csv, data/stories.csv)
"""
from __future__ import annotations

import os
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
DATA = Path(os.environ.get("ARGUS_TM_DATA", HERE / "data"))
SEED = 2412
START = pd.Timestamp("2026-12-01 00:00:00")
DAYS = 14
END = START + pd.Timedelta(days=DAYS)
N_ACCOUNTS = 2000

SEGMENTS = {  # share, entity type, mean transactions a day, channel mix (UPI, IMPS, NEFT, RTGS, CASH, SWIFT)
    "Salaried": (0.38, "Individual", 1.4, (0.70, 0.10, 0.08, 0.00, 0.12, 0.00)),
    "Student": (0.10, "Individual", 0.9, (0.90, 0.04, 0.01, 0.00, 0.05, 0.00)),
    "Homemaker": (0.08, "Individual", 0.5, (0.80, 0.05, 0.03, 0.00, 0.12, 0.00)),
    "Pensioner": (0.08, "Individual", 0.4, (0.45, 0.05, 0.15, 0.00, 0.35, 0.00)),
    "Self-employed": (0.16, "Individual", 2.5, (0.60, 0.12, 0.10, 0.01, 0.17, 0.00)),
    "Small business": (0.13, "Non-individual", 5.0, (0.55, 0.12, 0.13, 0.02, 0.18, 0.00)),
    "Company": (0.07, "Non-individual", 8.0, (0.25, 0.20, 0.35, 0.10, 0.08, 0.02)),
}
CHANNELS = ("UPI", "IMPS", "NEFT", "RTGS", "CASH", "SWIFT")
MEDIAN_AMT = {"UPI": 700, "IMPS": 9_000, "NEFT": 30_000, "RTGS": 450_000, "CASH": 12_000, "SWIFT": 150_000}
CAP_AMT = {"UPI": 100_000, "IMPS": 500_000, "NEFT": 2_000_000, "RTGS": 5_000_000, "CASH": 900_000, "SWIFT": 3_000_000}
HIGH_RISK = ("HRJ-1", "HRJ-2", "HRJ-3")          # fictional high-risk jurisdictions
LOW_RISK = ("FJ-A", "FJ-B", "FJ-C", "FJ-D")      # fictional ordinary jurisdictions


def account_id(i: int) -> str:
    """A made-up 15-digit account number after A_F_, one to one with i (a prime multiplier mod 9 x 10^14)."""
    return f"A_F_{(10_000_000 + i * 37) * 982_451_653 % (9 * 10**14) + 10**14:015d}"


def build_accounts(rng: np.random.Generator) -> pd.DataFrame:
    segs = list(SEGMENTS)
    seg = rng.choice(segs, size=N_ACCOUNTS, p=[SEGMENTS[s][0] for s in segs])
    age = rng.integers(200, 4000, N_ACCOUNTS)
    young = rng.random(N_ACCOUNTS) < 0.03
    age[young] = rng.integers(5, 90, young.sum())
    gap = rng.integers(0, 6, N_ACCOUNTS)
    dormant = (rng.random(N_ACCOUNTS) < 0.025) & ~young
    gap[dormant] = rng.integers(200, 520, dormant.sum())
    return pd.DataFrame({
        "account_id": [account_id(i) for i in range(N_ACCOUNTS)],
        "segment": seg,
        "entity_type": [SEGMENTS[s][1] for s in seg],
        "branch": [f"Branch {b:02d}" for b in rng.integers(1, 41, N_ACCOUNTS)],
        "risk_rating": rng.choice(["Low", "Medium", "High"], size=N_ACCOUNTS, p=[0.7, 0.25, 0.05]),
        "opened_on": [(START - pd.Timedelta(days=int(a))).date().isoformat() for a in age],
        "days_since_last_txn_at_start": gap,
        "dormant": dormant,
    })


def _amounts(rng, ch, n):
    a = rng.lognormal(np.log(MEDIAN_AMT[ch]), 0.9, n)
    if ch == "RTGS":
        a = np.maximum(a, 200_000)
    return np.clip(np.round(a), 10, CAP_AMT[ch])


def build_normal(acc: pd.DataFrame, rng: np.random.Generator) -> pd.DataFrame:
    parts = []
    for seg, (_, _, rate, mix) in SEGMENTS.items():
        sub = acc[(acc.segment == seg) & ~acc.dormant]
        if sub.empty:
            continue
        n = rng.poisson(rate * DAYS, len(sub))
        ids = np.repeat(sub.account_id.values, n)
        tot = len(ids)
        day = rng.integers(0, DAYS, tot)
        hour = np.clip(rng.normal(14, 3.5, tot), 0, 23.99)
        ts = START + pd.to_timedelta(day, unit="D") + pd.to_timedelta(hour * 3600 + rng.integers(0, 60, tot), unit="s")
        ch = rng.choice(CHANNELS, size=tot, p=mix)
        amt = np.zeros(tot)
        for c in CHANNELS:
            m = ch == c
            amt[m] = _amounts(rng, c, m.sum())
        rnd = rng.random(tot) < 0.04
        amt[rnd] = np.maximum(10_000, np.round(amt[rnd] / 10_000) * 10_000)
        d = np.where(rng.random(tot) < 0.47, "CR", "DR")
        reg = rng.integers(0, 8, tot)
        own = rng.random(tot) < 0.85
        cp = np.where(own, [f"CP{(int(a[4:]) * 7919) % 900_000 + r:07d}" for a, r in zip(ids, reg)],
                      [f"CP{x:07d}" for x in rng.integers(1_000_000, 9_999_999, tot)])
        parts.append(pd.DataFrame({"account_id": ids, "ts": ts, "direction": d, "channel": ch, "amount": amt,
                                   "counterparty": cp, "cp_country": "IN", "story": ""}))
    df = pd.concat(parts, ignore_index=True)
    sw = df.channel == "SWIFT"
    df.loc[sw, "cp_country"] = rng.choice(LOW_RISK, sw.sum())
    return df


class _Planter:
    def __init__(self, acc, rng):
        self.acc, self.rng, self.rows, self.stories = acc, rng, [], []
        self.used: set[str] = set()

    def pick(self, n, **cond):
        a = self.acc[~self.acc.account_id.isin(self.used)]
        for k, v in cond.items():
            a = a[a[k].isin(v if isinstance(v, (list, tuple)) else [v])]
        ids = list(self.rng.choice(a.account_id.values, size=n, replace=False))
        self.used.update(ids)
        return ids

    def tx(self, acct, ts, d, ch, amt, cp, story, country="IN"):
        self.rows.append({"account_id": acct, "ts": pd.Timestamp(ts), "direction": d, "channel": ch,
                          "amount": float(round(amt)), "counterparty": cp, "cp_country": country, "story": story})

    def new_cp(self):
        return f"CP{int(self.rng.integers(10_000_000, 99_999_999)):08d}"

    def mule_burst(self, acct, start, hours, n_credits, story, out_every=12):
        """Many UPI credits from new senders, money pushed out by IMPS every few credits."""
        r = self.rng
        times = np.sort(r.uniform(0, hours * 3600, n_credits))
        bucket, bens = 0.0, [self.new_cp() for _ in range(6)]
        for i, s in enumerate(times):
            amt = r.uniform(1_500, 45_000)
            t = pd.Timestamp(start) + pd.Timedelta(seconds=float(s))
            self.tx(acct, t, "CR", "UPI", amt, self.new_cp(), story)
            bucket += amt
            if (i + 1) % out_every == 0:
                self.tx(acct, t + pd.Timedelta(minutes=float(r.uniform(3, 12))), "DR", "IMPS", bucket * 0.92,
                        bens[i % len(bens)], story)
                bucket = 0.0


def plant(acc: pd.DataFrame, rng: np.random.Generator) -> tuple[pd.DataFrame, pd.DataFrame]:
    p = _Planter(acc, rng)
    D = lambda day, h, m=0: START + pd.Timedelta(days=day - 1, hours=h, minutes=m)  # noqa: E731

    a = p.pick(1, segment="Salaried")[0]
    p.mule_burst(a, D(9, 10), 4, 160, "S1")
    p.stories.append(("S1", "Mule collection burst", a, "9 Dec 10:00-14:00",
                      "160 UPI credits from new senders in about 4 hours, pushed out by IMPS"))

    surge = p.pick(45, segment=["Salaried", "Student", "Self-employed"])
    for acct in surge:
        st = D(12, 13) + pd.Timedelta(minutes=float(rng.uniform(0, 180)))
        p.mule_burst(acct, st, float(rng.uniform(1, 2)), int(rng.integers(6, 13)), "S2", out_every=4)
    p.stories.append(("S2", "Cyber-attack surge", f"{len(surge)} accounts", "12 Dec 13:00-18:00",
                      "Many accounts each taking 6-12 UPI credits from new senders in 1-2 hours"))

    for acct in p.pick(3, segment=["Self-employed", "Salaried"]):
        for day in range(3, 8):
            for k in range(int(rng.integers(3, 6))):
                p.tx(acct, D(day, 10 + 2 * k, int(rng.integers(0, 50))), "CR", "CASH", rng.uniform(45_000, 49_900),
                     "SELF", "S3")
        p.stories.append(("S3", "Cash structuring", acct, "3-7 Dec", "3-5 cash deposits a day just under Rs 50,000"))

    for acct in p.pick(2, segment="Small business"):
        for k, amt in enumerate([180_000, 250_000, 520_000, 140_000, 310_000]):
            p.tx(acct, D(6, 9 + 2 * k), "CR", "CASH", amt + rng.uniform(-5_000, 5_000), "SELF", "S4")
        p.tx(acct, D(6, 20), "DR", "RTGS", 1_250_000, p.new_cp(), "S4")
        p.stories.append(("S4", "Large cash into a business account", acct, "6 Dec",
                          "About Rs 14 lakh cash in one day, then one RTGS out"))

    dormant = acc[acc.dormant].account_id.tolist()
    for acct in dormant[:12]:
        p.used.add(acct)
        day = int(rng.integers(2, 13))
        amt = float(rng.choice([60_000, 150_000, 600_000]))
        ch = "CASH" if rng.random() < 0.4 else "NEFT"
        p.tx(acct, D(day, 11), "CR", ch, amt, p.new_cp() if ch != "CASH" else "SELF", "S5")
        p.tx(acct, D(day, 15), "DR", "IMPS", amt * 0.95, p.new_cp(), "S5")
        p.stories.append(("S5", "Dormant account wakes up", acct, f"{day} Dec", "Credit after long silence, sent on the same day"))

    for acct in p.pick(5, segment=["Company", "Small business", "Self-employed"]):
        for k in range(int(rng.integers(2, 5))):
            d = "CR" if k % 2 == 0 else "DR"
            p.tx(acct, D(int(rng.integers(1, 15)), 12), d, "SWIFT", rng.uniform(80_000, 900_000), p.new_cp(), "S6",
                 country=str(rng.choice(HIGH_RISK)))
        p.stories.append(("S6", "High-risk jurisdiction", acct, "1-14 Dec", "Cross-border transfers with a high-risk jurisdiction"))

    for acct in p.pick(3, segment=["Self-employed", "Small business"]):
        for k in range(6):
            p.tx(acct, D(10, 10 + k), "CR" if k % 2 == 0 else "DR", "NEFT", float(rng.choice([100_000, 200_000, 300_000])),
                 p.new_cp(), "S7")
        p.stories.append(("S7", "Round-figure layering", acct, "10 Dec", "Six round lakh transfers in and out in 6 hours"))

    for acct in p.pick(2, segment="Salaried"):
        st = D(int(rng.integers(4, 12)), 2)
        for k in range(16):
            p.tx(acct, st + pd.Timedelta(minutes=3.5 * k), "DR", "UPI", rng.uniform(20_000, 99_000), p.new_cp(), "S8")
        p.stories.append(("S8", "Account takeover", acct, str(st.date()), "16 UPI debits to new payees in 1 hour at night"))

    for acct in p.pick(4, segment=["Student", "Homemaker"]):
        for k in range(3):
            p.tx(acct, D(5 + k, 12), "CR", "CASH", rng.uniform(55_000, 95_000), "SELF", "S9")
        p.stories.append(("S9", "Cash not in line with profile", acct, "5-7 Dec", "Rs 1.6-2.9 lakh cash in 3 days"))

    stories = pd.DataFrame(p.stories, columns=["story", "title", "accounts", "when", "what"])
    return pd.DataFrame(p.rows), stories


def finish(tx: pd.DataFrame) -> pd.DataFrame:
    tx["ts"] = pd.to_datetime(tx.ts).dt.floor("s")
    tx = tx.sort_values(["ts", "account_id"], kind="mergesort").reset_index(drop=True)
    tx["txn_id"] = [f"FTX{i + 1:08d}" for i in range(len(tx))]
    tx["amount"] = tx.amount.round(0)
    return tx[["txn_id", "account_id", "ts", "direction", "channel", "amount", "counterparty", "cp_country", "story"]]


def build(data_dir: Path | None = None) -> dict:
    data_dir = Path(data_dir or DATA)
    data_dir.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(SEED)
    acc = build_accounts(rng)
    normal = build_normal(acc, rng)
    planted, stories = plant(acc, rng)
    tx = finish(pd.concat([normal, planted], ignore_index=True))
    acc.to_csv(data_dir / "accounts.csv", index=False)
    # payees each customer already paid before 1 Dec (the bank's beneficiary register), so "new beneficiary" is fair
    reg = [(a, f"CP{(int(a[4:]) * 7919) % 900_000 + r:07d}") for a in acc.account_id for r in range(8)]
    pd.DataFrame(reg, columns=["account_id", "counterparty"]).to_csv(data_dir / "payee_history.csv", index=False)
    tx.to_csv(data_dir / "transactions.csv", index=False)
    stories.to_csv(data_dir / "stories.csv", index=False)
    for f in ("injected.csv",):
        (data_dir / f).unlink(missing_ok=True)
    return {"accounts": len(acc), "transactions": len(tx), "stories": len(stories)}


# ----------------------------------------------------------------- demo button: inject a new event
INJECT_KINDS = {
    "mule": "One mule account collects about 150 UPI credits in 4 hours",
    "surge": "Cyber-attack surge: 30 accounts each take 6-12 UPI credits in one afternoon",
    "cash": "Large cash: one business account takes about Rs 14 lakh cash in a day",
}


def inject(kind: str, day: int, hour: int, data_dir: Path | None = None, seed: int | None = None) -> dict:
    """Add a fresh event to data/injected.csv (the engine reads it with the main file). Returns what was added."""
    data_dir = Path(data_dir or DATA)
    acc = pd.read_csv(data_dir / "accounts.csv")
    old = pd.read_csv(data_dir / "injected.csv") if (data_dir / "injected.csv").exists() else pd.DataFrame()
    rng = np.random.default_rng(seed if seed is not None else SEED + 100 + len(old))
    p = _Planter(acc, rng)
    base = pd.read_csv(data_dir / "transactions.csv", usecols=["account_id", "story"], keep_default_na=False)
    p.used.update(base[base.story != ""].account_id)
    if not old.empty:
        p.used.update(old.account_id)
    tag = f"INJ{1 + (old.story.nunique() if not old.empty else 0)}"
    start = START + pd.Timedelta(days=day - 1, hours=hour)
    if kind == "mule":
        accts = p.pick(1, segment="Salaried")
        p.mule_burst(accts[0], start, 4, 150, tag)
    elif kind == "surge":
        accts = p.pick(30, segment=["Salaried", "Student", "Self-employed"])
        for a in accts:
            p.mule_burst(a, start + pd.Timedelta(minutes=float(rng.uniform(0, 150))), float(rng.uniform(1, 2)),
                         int(rng.integers(6, 13)), tag, out_every=4)
    elif kind == "cash":
        accts = p.pick(1, segment="Small business")
        for k, amt in enumerate([200_000, 450_000, 380_000, 260_000, 150_000]):
            p.tx(accts[0], start + pd.Timedelta(hours=2 * k), "CR", "CASH", amt, "SELF", tag)
    else:
        raise ValueError(kind)
    new = pd.DataFrame(p.rows)
    new["ts"] = pd.to_datetime(new.ts).dt.floor("s")
    new["ts"] = new.ts.dt.strftime("%Y-%m-%d %H:%M:%S")
    pd.concat([old, new], ignore_index=True).to_csv(data_dir / "injected.csv", index=False)
    return {"tag": tag, "kind": kind, "accounts": accts, "transactions": len(new), "start": str(start)}


def epoch_seconds(s: pd.Series) -> pd.Series:
    """Seconds since 1970 for a date column, whatever time resolution this pandas version uses."""
    return (pd.to_datetime(s) - pd.Timestamp("1970-01-01")) // pd.Timedelta(seconds=1)


def load(data_dir: Path | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Accounts and all transactions (main file plus anything injected), with txn ids."""
    data_dir = Path(data_dir or DATA)
    if not (data_dir / "transactions.csv").exists():
        build(data_dir)
    acc = pd.read_csv(data_dir / "accounts.csv")
    tx = pd.read_csv(data_dir / "transactions.csv", parse_dates=["ts"], keep_default_na=False)
    if (data_dir / "injected.csv").exists():
        inj = pd.read_csv(data_dir / "injected.csv", parse_dates=["ts"], keep_default_na=False)
        inj["txn_id"] = [f"FTX9{i + 1:07d}" for i in range(len(inj))]
        tx = pd.concat([tx, inj[tx.columns]], ignore_index=True).sort_values(["ts", "account_id"], kind="mergesort")
    tx["amount"] = tx.amount.astype(float)
    return acc, tx.reset_index(drop=True)


if __name__ == "__main__":
    print(build())
