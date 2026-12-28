"""Synthetic test bank for the scenario merge and the monthly MI.

Plain idea: build a fictional bank, then plant two kinds of special customers into it.
  Mules       accounts that really follow a money-mule or fraud pattern (a "typology"). Alerts on them are true positives.
  Look-alikes genuine customers whose behaviour looks a bit like that pattern for an innocent reason
              (a shop banking its cash, a family collecting money for a wedding). Alerts on them are false positives.
Everyone else is an ordinary genuine customer, also a false positive if alerted.
The answer key (accounts.csv, columns role and typology) says who is who, so every alert can be marked right or wrong.

How strong each planted pattern is, is drawn at random on a log scale between a little under the loosest limit
of the scenarios it targets and well above the strictest one. So some planted mules only trip the loose
version of a rule and some trip every version, as in real life. Look-alikes sit around the loosest limit.

Nothing is real: account numbers start A_M_, counterparties start CP, branches are Branch 01 to 40,
jurisdictions are the fictional HRJ-1..3 (high risk) and FJ-A..D (ordinary). Seeds are fixed, so a rebuild
gives the same data.
"""
from __future__ import annotations

from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd

import scenario_library

S, W = scenario_library.S, scenario_library.W
LAKH = S.LAKH
HOUR = pd.Timedelta(hours=1)
SEGMENTS = W.SEGMENTS
CHANNELS = W.CHANNELS
IND_SEGS = ["Salaried", "Student", "Self-employed"]
NONIND_SEGS = ["Small business", "Company"]


# ------------------------------------------------------------------ themes
def theme_of(sc: dict) -> tuple:
    """The pattern a scenario looks for, without its limits. Scenarios with the same theme differ only in limits."""
    f, p = sc["family"], sc["params"]
    if f == "F03":
        return (f, "DR", p["in_ch"])
    if f == "F11":
        return (f, "ANY", "ANY")
    if f == "F12":
        return (f, "DR", p["entity"])
    if f == "F13":
        return (f, "CR", p["segment"])
    return (f, sc["trigger_dir"], sc["trigger_ch"])


def ladder(members: list[dict]) -> dict:
    """The spread of limits across scenarios that share a theme: the loosest and strictest of each."""
    ps = [m["params"] for m in members]

    def rng_of(key, conv=float):
        v = [conv(p[key]) for p in ps if key in p]
        return (min(v), max(v)) if v else (None, None)

    win = [S.WINDOW_HOURS[p["window"]] for p in ps if "window" in p]
    return {"min": rng_of("min"), "count": rng_of("count"), "min_in": rng_of("min_in"),
            "dormant": rng_of("dormant_days"), "age": rng_of("max_age"),
            "win": (min(win), max(win)) if win else (None, None)}


# ------------------------------------------------------------------ the bank
class Bank:
    def __init__(self, start: str, days: int, n_genuine: int, seed: int, id_base: int):
        self.start, self.days = pd.Timestamp(start), days
        self.end = self.start + pd.Timedelta(days=days)
        self.r = np.random.default_rng(seed)
        self.id_base = id_base
        self.acc: list[dict] = []
        self.rows: list[dict] = []
        self.cp_n = 0
        for _ in range(n_genuine):
            seg = self.r.choice(list(SEGMENTS), p=[SEGMENTS[s][0] for s in SEGMENTS])
            dormant = self.r.random() < 0.02
            self.add_account(seg, "genuine", dormant=dormant)

    # ids
    def add_account(self, seg, role, typology="", opened_days_before=None, dormant=False, dormant_days=None, month=""):
        i = self.id_base + len(self.acc)
        aid = f"A_M_{(10_000_000 + i * 37) * 982_451_653 % (9 * 10**14) + 10**14:015d}"
        age = int(opened_days_before if opened_days_before is not None else self.r.integers(200, 4000))
        gap = int(dormant_days if dormant_days is not None else (self.r.integers(200, 520) if dormant else self.r.integers(0, 6)))
        self.acc.append({"account_id": aid, "idx": i, "segment": seg, "entity_type": SEGMENTS[seg][1],
                         "branch": f"Branch {int(self.r.integers(1, 41)):02d}",
                         "risk_rating": str(self.r.choice(["Low", "Medium", "High"], p=[0.7, 0.25, 0.05])),
                         "opened_on": (self.start - pd.Timedelta(days=age)).date().isoformat(),
                         "days_since_last_txn_at_start": gap, "dormant": bool(dormant or dormant_days),
                         "role": role, "typology": typology, "planted_month": month})
        return aid

    def new_cp(self):
        self.cp_n += 1
        return f"CP{90_000_000 + self.cp_n:08d}"

    def tx(self, acct, ts, d, ch, amt, cp=None, country="IN", tag=""):
        if pd.Timestamp(ts) >= self.end:
            return
        self.rows.append({"account_id": acct, "ts": pd.Timestamp(ts), "direction": d, "channel": ch,
                          "amount": float(max(1, round(amt))), "counterparty": cp or self.new_cp(),
                          "cp_country": country, "story": tag})

    def lu(self, a, b):
        """A random number on a log scale between a and b."""
        a, b = max(a, 1e-9), max(b, a * 1.0001)
        return float(np.exp(self.r.uniform(np.log(a), np.log(b))))

    def slot(self, night=False, last_days=3, first_day=0):
        """A random start time inside the period."""
        day = int(self.r.integers(first_day, max(first_day + 1, self.days - last_days)))
        hour = float(self.r.uniform(0.5, 4.5) if night else self.r.uniform(9, 19))
        return self.start + pd.Timedelta(days=day, hours=hour)

    # ordinary activity for everyone who is not dormant (from the TM alerts demo's world.py, stretched over any period)
    def normal(self):
        acc = pd.DataFrame(self.acc)
        parts = []
        for seg, (_, _, rate, mix) in SEGMENTS.items():
            sub = acc[(acc.segment == seg) & ~acc.dormant]
            if sub.empty:
                continue
            n = self.r.poisson(rate * self.days, len(sub))
            ids = np.repeat(sub.account_id.values, n)
            idx = np.repeat(sub.idx.values, n)
            tot = len(ids)
            day = self.r.integers(0, self.days, tot)
            hour = np.clip(self.r.normal(14, 3.5, tot), 0, 23.99)
            ts = self.start + pd.to_timedelta(day, unit="D") + pd.to_timedelta(hour * 3600, unit="s")
            ch = self.r.choice(CHANNELS, size=tot, p=mix)
            amt = np.zeros(tot)
            for c in CHANNELS:
                m = ch == c
                amt[m] = W._amounts(self.r, c, m.sum())
            rnd = self.r.random(tot) < 0.04
            amt[rnd] = np.maximum(10_000, np.round(amt[rnd] / 10_000) * 10_000)
            d = np.where(self.r.random(tot) < 0.47, "CR", "DR")
            reg = self.r.integers(0, 8, tot)
            own = self.r.random(tot) < 0.85
            cp = np.where(own, [f"CP{(int(k) * 7919) % 900_000 + int(r):07d}" for k, r in zip(idx, reg)],
                          [f"CP{x:07d}" for x in self.r.integers(1_000_000, 9_999_999, tot)])
            country = np.where(ch == "SWIFT", self.r.choice(W.LOW_RISK, tot), "IN")
            parts.append(pd.DataFrame({"account_id": ids, "ts": ts, "direction": d, "channel": ch, "amount": amt,
                                       "counterparty": cp, "cp_country": country, "story": ""}))
        df = pd.concat(parts, ignore_index=True)
        opened = pd.to_datetime(acc.set_index("account_id").opened_on)
        return df[df.ts.values >= opened.reindex(df.account_id).values]

    def finish(self, out: Path) -> dict:
        out.mkdir(parents=True, exist_ok=True)
        tx = pd.concat([self.normal(), pd.DataFrame(self.rows)], ignore_index=True)
        tx["ts"] = pd.to_datetime(tx.ts).dt.floor("s")
        tx = tx.sort_values(["ts", "account_id"], kind="mergesort").reset_index(drop=True)
        tx["txn_id"] = [f"MTX{i + 1:08d}" for i in range(len(tx))]
        tx = tx[["txn_id", "account_id", "ts", "direction", "channel", "amount", "counterparty", "cp_country", "story"]]
        acc = pd.DataFrame(self.acc)
        reg = [(a, f"CP{(int(k) * 7919) % 900_000 + r:07d}") for a, k in zip(acc.account_id, acc.idx) for r in range(8)]
        pd.DataFrame(reg, columns=["account_id", "counterparty"]).to_csv(out / "payee_history.csv", index=False)
        acc.to_csv(out / "accounts.csv", index=False)
        tx.to_csv(out / "transactions.csv", index=False)
        return {"accounts": len(acc), "transactions": len(tx), "planted": int((acc.role != "genuine").sum())}


# ------------------------------------------------------------------ recipes: one per library rule family
def _split(b: Bank, total, n):
    w = b.r.dirichlet(np.ones(n))
    return [max(1.0, total * x) for x in w]


def plant(b: Bank, theme: tuple, L: dict, role: str, tag: str, month_first_day: int = 0, month_days: int | None = None):
    """Plant one mule (role='mule') or one look-alike (role='lookalike') for a theme. Returns the account id."""
    f, d, ch = theme
    mule = role == "mule"
    first, span = month_first_day, (month_days or b.days)
    r = b.r

    def when(night=False, room=3):
        day = int(r.integers(first, max(first + 1, first + span - room)))
        hour = float(r.uniform(0.5, 4.5) if night else r.uniform(9, 18))
        return b.start + pd.Timedelta(days=day, hours=hour)

    def acct(segs, **kw):
        return b.add_account(str(r.choice(segs)), role, tag, month=kw.pop("month", ""), **kw)

    lo_min, hi_min = L["min"]
    lo_c, hi_c = L["count"]
    lo_w, hi_w = L["win"]
    pick_ch = (lambda: str(r.choice(["UPI", "IMPS", "NEFT"], p=[0.6, 0.25, 0.15]))) if ch in ("ANY", None) else (lambda: ch)

    if f == "F01":                                   # one big transaction
        a = acct(IND_SEGS + NONIND_SEGS if mule else ["Company", "Small business", "Self-employed"])
        amt = b.lu(0.85 * lo_min, 2.5 * hi_min) if mule else b.lu(0.5 * lo_min, 1.3 * lo_min)
        t = when()
        b.tx(a, t, d, ch, amt, "SELF" if ch == "CASH" else None, tag=tag)
        if mule:                                     # the money moves on the same day (out after a credit, in before a debit)
            back = "IMPS" if ch not in ("RTGS", "NEFT") else ch
            if d == "CR":
                b.tx(a, t + HOUR * r.uniform(1, 5), "DR", back, amt * 0.95, tag=tag)
            else:
                b.tx(a, t - HOUR * r.uniform(1, 5), "CR", back, amt * 1.02, tag=tag)
    elif f == "F02":                                 # cash just under Rs 50,000
        a = acct(["Self-employed", "Salaried"] if mule else ["Small business", "Self-employed"])
        if mule:
            n = int(round(b.lu(max(2, lo_c - 1), hi_c + 3)))
            dur = b.lu(4, 24 * 9)
            t0 = when(room=10)
            for k in range(n):
                b.tx(a, t0 + pd.Timedelta(hours=dur * k / max(1, n - 1)), d, "CASH", r.uniform(45_000, 49_999), "SELF", tag=tag)
        else:                                        # trader banks the day's takings once a day
            t0 = when(room=12)
            for k in range(int(r.integers(5, 11))):
                b.tx(a, t0 + pd.Timedelta(days=k, hours=r.uniform(-1, 1)), d, "CASH", r.uniform(30_000, 49_999), "SELF", tag=tag)
    elif f == "F03":                                 # money in, nearly all out fast
        lo_in, hi_in = L["min_in"]
        a = acct(IND_SEGS if mule else ["Self-employed", "Small business"])
        t0 = when()
        total = b.lu(0.85 * lo_in, 3 * hi_in) if mule else b.lu(0.7 * lo_in, 2 * hi_in)
        n = int(r.integers(1, 5))
        t = t0
        for amt in _split(b, total, n):
            b.tx(a, t, "CR", ch, amt, "SELF" if ch == "CASH" else None, tag=tag)
            t += pd.Timedelta(minutes=float(r.uniform(2, 15)))
        gap = b.lu(0.2 * lo_w, 1.5 * hi_w) if mule else b.lu(1, 10)     # most mules move it within the window, some are slower
        share = r.uniform(0.82, 0.98) if mule else r.uniform(0.4, 0.85)
        b.tx(a, t + pd.Timedelta(hours=gap), "DR", "IMPS", total * share, tag=tag)
    elif f in ("F04", "F05"):                        # many different senders / beneficiaries
        a = acct(IND_SEGS if mule else ["Salaried", "Self-employed"])
        n = int(round(b.lu(0.8 * lo_c, 2.5 * hi_c) if mule else b.lu(3, 1.4 * lo_c)))
        dur = b.lu(0.3 * lo_w, 1.2 * hi_w) if mule else b.lu(6, 40)
        t0 = when()
        times = np.sort(r.uniform(0, dur * 3600, n))
        total = 0.0
        for s in times:
            amt = r.uniform(1_500, 45_000) if mule else r.uniform(500, 8_000)
            total += amt
            b.tx(a, t0 + pd.Timedelta(seconds=float(s)), d, pick_ch(), amt, tag=tag)
        if mule and f == "F04":                      # collection account pushes the money out
            b.tx(a, t0 + pd.Timedelta(seconds=float(times[-1])) + HOUR * r.uniform(0.2, 2), "DR", "IMPS", total * 0.9, tag=tag)
        if mule and f == "F05":                      # dispersal account was filled first
            b.tx(a, t0 - HOUR * r.uniform(0.5, 3), "CR", "NEFT", total * 1.02, tag=tag)
    elif f == "F06":                                 # many transactions fast
        a = acct(IND_SEGS if mule else ["Student", "Salaried"])
        n = int(round(b.lu(0.8 * lo_c, 2 * hi_c) if mule else b.lu(0.5 * lo_c, 1.2 * lo_c)))
        dur = b.lu(0.3 * lo_w, 1.1 * hi_w) if mule else b.lu(3, 24)
        t0 = when(night=mule and d == "DR")
        for s in np.sort(r.uniform(0, dur * 3600, n)):
            amt = (r.uniform(5_000, 60_000) if ch != "CASH" else r.uniform(10_000, 45_000)) if mule else r.uniform(50, 2_500)
            b.tx(a, t0 + pd.Timedelta(seconds=float(s)), d, pick_ch(), amt, "SELF" if ch == "CASH" else None, tag=tag)
    elif f == "F07":                                 # a lot of value in a period
        a = acct((IND_SEGS + (NONIND_SEGS if ch == "CASH" else [])) if mule else ["Self-employed", "Salaried"])
        total = b.lu(0.85 * lo_min, 2.5 * hi_min) if mule else b.lu(0.5 * lo_min, 1.3 * lo_min)
        n = int(r.integers(3, 9))
        dur = b.lu(2, 24 * 6)
        t0 = when(room=8)
        cap = {"UPI": 99_000, "CASH": 900_000}.get(ch, 2_000_000)
        n = max(n, int(np.ceil(total / cap)) + 1)
        for k, amt in enumerate(_split(b, total, n)):
            b.tx(a, t0 + pd.Timedelta(hours=dur * k / max(1, n - 1)), d, pick_ch() if ch != "CASH" else "CASH",
                 min(amt, cap), "SELF" if ch == "CASH" else None, tag=tag)
    elif f == "F08":                                 # dormant account wakes up
        lo_dd, hi_dd = L["dormant"]
        a = acct(["Salaried", "Self-employed", "Student"] if mule else ["Salaried", "Pensioner"],
                 dormant_days=int(r.integers(int(lo_dd) + 5, int(hi_dd) + 160)))
        amt = b.lu(0.85 * lo_min, 2.5 * hi_min) if mule else b.lu(0.5 * lo_min, 1.5 * lo_min)
        c = "CASH" if ch == "CASH" else str(r.choice(["NEFT", "IMPS", "CASH"], p=[0.5, 0.3, 0.2]))
        t = when()
        b.tx(a, t, "CR", c, amt, "SELF" if c == "CASH" else None, tag=tag)
        if mule:
            b.tx(a, t + HOUR * r.uniform(1, 8), "DR", "IMPS", amt * 0.95, tag=tag)
    elif f == "F09":                                 # new account, big credits
        t = when()
        age_hi = L["age"][1]
        opened = float(r.uniform(2, age_hi * 1.2)) if mule else float(r.uniform(5, age_hi))
        day_in = (t - b.start).total_seconds() / 86400
        a = acct(IND_SEGS if mule else ["Salaried"], opened_days_before=-(day_in - opened))
        total = b.lu(0.85 * lo_min, 2.5 * hi_min) if mule else b.lu(0.5 * lo_min, 2.5 * lo_min)
        for k, amt in enumerate(_split(b, total, int(r.integers(1, 5)))):
            b.tx(a, t + HOUR * k * r.uniform(0.5, 5), "CR", str(r.choice(["NEFT", "IMPS", "RTGS"])), amt, tag=tag)
        if mule:
            b.tx(a, t + HOUR * r.uniform(20, 30), "DR", "IMPS", total * 0.9, tag=tag)
    elif f == "F10":                                 # high-risk jurisdiction
        a = acct(["Company", "Small business", "Self-employed"])
        hi = max(hi_min, LAKH)
        for _ in range(int(r.integers(1, 4)) if mule else 1):
            amt = b.lu(0.3 * LAKH, 2.5 * hi) if mule else b.lu(0.2 * LAKH, 1.5 * LAKH)
            b.tx(a, when(), d, "SWIFT", amt, country=str(r.choice(W.HIGH_RISK)), tag=tag)
    elif f == "F11":                                 # round figures
        a = acct(["Self-employed", "Salaried"] if mule else ["Self-employed", "Salaried"])
        n = int(round(b.lu(2, 2.5 * hi_c) if mule else b.lu(2, lo_c + 1)))
        dur = b.lu(0.1 * lo_w, hi_w) if mule else b.lu(24, 24 * 20)
        t0 = when(room=8)
        for k in range(n):
            amt = (r.choice([50_000, 100_000, 150_000, 200_000, 300_000])) if mule else r.choice([20_000, 30_000, 50_000, 60_000])
            b.tx(a, t0 + pd.Timedelta(hours=dur * k / max(1, n - 1)), "CR" if k % 2 == 0 else "DR",
                 str(r.choice(["NEFT", "IMPS"])), float(amt), tag=tag)
    elif f == "F12":                                 # big debit to a new beneficiary
        segs = NONIND_SEGS if ch == "Non-individual" else ["Salaried", "Self-employed", "Pensioner"]
        a = acct(segs)
        amt = b.lu(0.85 * lo_min, 2.5 * hi_min) if mule else b.lu(0.5 * lo_min, 2 * lo_min)
        t = when(night=mule)
        if mule:                                     # account takeover: several new payees fast
            for amt_k in _split(b, amt * r.uniform(1, 2.5), int(r.integers(1, 4))):
                b.tx(a, t, "DR", str(r.choice(["IMPS", "UPI", "NEFT"])), max(amt_k, 0.85 * lo_min), tag=tag)
                t += pd.Timedelta(minutes=float(r.uniform(2, 20)))
        else:
            b.tx(a, t, "DR", "NEFT", amt, tag=tag)
    elif f == "F13":                                 # cash not in line with the customer
        a = acct([ch])
        total = b.lu(0.85 * lo_min, 2.5 * hi_min) if mule else b.lu(0.5 * lo_min, 1.3 * lo_min)
        n = int(r.integers(2, 6))
        t0 = when(room=8)
        for k, amt in enumerate(_split(b, total, n)):
            b.tx(a, t0 + pd.Timedelta(hours=r.uniform(0, 24 * 6)), "CR", "CASH", min(amt, 900_000), "SELF", tag=tag)
    else:
        raise ValueError(f)
    return b.acc[-1]["account_id"]
