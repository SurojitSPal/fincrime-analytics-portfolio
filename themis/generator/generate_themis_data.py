"""THEMIS Phase 1: synthetic data generator.

Makes a fictional bank's accounts and 12 months of transactions, then plants
labelled cases around each scenario of the synthetic rulebook:

  positive  real (synthetic) laundering, either above the line (the scenario
            fires) or below the line (inside the 70-100% band), or in a
            behaviour no scenario covers (a planted gap);
  decoy     genuine customers who look suspicious near a line (false
            positives above it, genuine activity inside the band).

Everything comes from the files in ../config:
  generator_settings.csv  seed, size, dates, band ratios
  segments.csv            segment mix
  rulebook_v1.csv         scenario parameters (the generator reads the
                          thresholds so the planted cases sit where intended)
  injection_plan.csv      how many cases of each kind, segment and band

Synthetic data only. No real bank, customer, rulebook or figures.

Usage:
    python generator/generate_themis_data.py            # writes data/synthetic/
    python generator/generate_themis_data.py --out DIR
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from datetime import date, datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
CONFIG = ROOT / "config"
# planted cases on new-to-bank accounts need room after opening
NTB_ENGINEERED_OPEN_BY = date(2026, 4, 15)


# --------------------------------------------------------------------- config
def read_settings(path=CONFIG / "generator_settings.csv"):
    with open(path, newline="", encoding="utf-8") as f:
        return {r["setting"]: r["value"] for r in csv.DictReader(f)}


def read_rulebook(path=CONFIG / "rulebook_v1.csv"):
    rb = pd.read_csv(path, dtype={"scenario_id": str})
    return {r.scenario_id: r for r in rb.itertuples(index=False)}


class Gen:
    def __init__(self, settings, rulebook, plan, segments):
        self.s = settings
        self.rb = rulebook
        self.plan = plan
        self.segments = segments
        self.rng = np.random.default_rng(int(settings["seed"]))
        self.start = date.fromisoformat(settings["data_start"])
        self.end = date.fromisoformat(settings["data_end"])
        self.above = (float(settings["above_ratio_low"]), float(settings["above_ratio_high"]))
        self.btl = (float(settings["btl_ratio_low"]), float(settings["btl_ratio_high"]))
        self.cp_seq = 0
        self.merchants = [self.new_cp() for _ in range(120)]
        self.utilities = [self.new_cp() for _ in range(15)]
        self.employers = [self.new_cp() for _ in range(60)]

    # ----------------------------------------------------------- helpers
    def new_cp(self):
        self.cp_seq += 1
        return f"CP-{self.cp_seq:06d}"

    def u(self, a, b):
        return float(self.rng.uniform(a, b))

    def i(self, a, b):
        """Integer in [a, b] inclusive."""
        return int(self.rng.integers(a, b + 1))

    def amt(self, a, b):
        return round(self.u(a, b), 2)

    def ts(self, d: date, h0=7, h1=22):
        return datetime(d.year, d.month, d.day, self.i(h0, h1), self.i(0, 59), self.i(0, 59))

    def day_between(self, a: date, b: date) -> date:
        return a + timedelta(days=self.i(0, max(0, (b - a).days)))

    def ratio(self, band):
        lo, hi = self.above if band == "above" else self.btl
        return self.u(lo, hi)

    def split(self, total, k, lo, hi):
        """Split total into k amounts each in [lo, hi). Raises if impossible."""
        if k == 1 and total >= lo:
            return [round(total, 2)]
        if not (k * lo <= total < k * hi):
            raise ValueError(f"cannot split {total} into {k} parts in [{lo},{hi})")
        for _ in range(2000):
            w = self.rng.dirichlet(np.ones(k) * 4)
            parts = np.round(w * total, 2)
            parts[-1] = round(total - parts[:-1].sum(), 2)
            if parts.min() >= lo and parts.max() < hi:
                return [float(p) for p in parts]
        # fall back to near-equal parts
        base = round(total / k, 2)
        parts = [base] * (k - 1) + [round(total - base * (k - 1), 2)]
        return parts

    @staticmethod
    def tx(t, amount, direction, channel, cp):
        return {"ts": t, "amount": round(float(amount), 2), "direction": direction,
                "channel": channel, "counterparty_id": cp}

    # ----------------------------------------------------------- accounts
    def make_accounts(self):
        n = int(self.s["n_accounts"])
        counts = {}
        for seg in self.segments.itertuples():
            counts[seg.segment_code] = int(round(n * float(seg.share_pct) / 100))
        counts["RET"] += n - sum(counts.values())
        ntb_from = date.fromisoformat(self.s["ntb_open_from"])
        ntb_to = date.fromisoformat(self.s["ntb_open_to"])
        rows, k = [], 0
        for seg in ["RET", "SME", "HRO", "NTB"]:
            for _ in range(counts[seg]):
                k += 1
                if seg == "NTB":
                    opened = self.day_between(ntb_from, ntb_to)
                else:
                    opened = self.day_between(date(2008, 1, 1), date(2024, 12, 31))
                if seg == "RET":
                    salary = round(self.u(1700, 4600), 2)
                    declared = round(salary * self.u(1.0, 1.3), -1)
                    kyc = "low" if self.rng.random() < 0.85 else "medium"
                elif seg == "NTB":
                    salary = round(self.u(1500, 3200), 2)
                    declared = round(salary * self.u(1.0, 1.3), -1)
                    kyc = "medium" if self.rng.random() < 0.4 else "low"
                elif seg == "HRO":
                    salary = 0.0
                    declared = round(self.u(6500, 12000), -1)
                    kyc = "high"
                else:  # SME
                    salary = 0.0
                    declared = round(float(np.exp(self.rng.normal(np.log(45000), 0.45))), -2)
                    kyc = "medium"
                rows.append({
                    "account_id": f"ACC-{k:04d}", "segment": seg, "open_date": opened,
                    "kyc_risk": kyc, "declared_monthly_turnover": declared,
                    "_salary": salary, "_cash_business": seg == "SME" and self.rng.random() < 0.35,
                    "_employer": self.employers[self.i(0, len(self.employers) - 1)],
                    "_friends": [self.new_cp() for _ in range(self.i(3, 6))],
                    "_clients": [self.new_cp() for _ in range(self.i(5, 12) if seg == "HRO" else self.i(5, 20))],
                    "_suppliers": [self.new_cp() for _ in range(self.i(3, 10))],
                    "_landlord": self.new_cp(),
                    "_dormant": None,
                })
        return rows

    # ----------------------------------------------------------- baseline
    def month_days(self, y, m):
        first = date(y, m, 1)
        nxt = date(y + (m == 12), (m % 12) + 1, 1)
        return first, nxt - timedelta(days=1)

    def baseline(self, a):
        out = []
        seg = a["segment"]
        active_from = max(self.start, a["open_date"] + timedelta(days=2))
        y, m = active_from.year, active_from.month
        while date(y, m, 1) <= self.end:
            first, last = self.month_days(y, m)
            lo, hi = max(first, active_from), min(last, self.end)
            if lo <= hi:
                out += self.baseline_month(a, seg, lo, hi, first)
            y, m = (y + 1, 1) if m == 12 else (y, m + 1)
        if a["_dormant"]:
            da, db = a["_dormant"]
            out = [t for t in out if not (da <= t["ts"].date() < db)]
        return out

    def baseline_month(self, a, seg, lo, hi, first):
        t = []
        pick = lambda pool: pool[self.i(0, len(pool) - 1)]
        d = lambda: self.day_between(lo, hi)
        if seg in ("RET", "NTB"):
            pay_day = first + timedelta(days=self.i(24, 27))
            if lo <= pay_day <= hi and not (seg == "NTB" and pay_day < a["open_date"] + timedelta(days=20)):
                t.append(self.tx(self.ts(pay_day, 6, 9), a["_salary"] * self.u(0.98, 1.02), "C", "sepa", a["_employer"]))
            rent_day = first + timedelta(days=self.i(0, 3))
            if lo <= rent_day <= hi:
                t.append(self.tx(self.ts(rent_day), self.u(450, 1400) if seg == "RET" else self.u(400, 1000), "D", "sepa", a["_landlord"]))
            for _ in range(self.i(2, 3)):
                t.append(self.tx(self.ts(d()), self.u(25, 180), "D", "sepa", pick(self.utilities)))
            for _ in range(self.i(6, 14) if seg == "RET" else self.i(4, 9)):
                t.append(self.tx(self.ts(d()), self.u(4, 120), "D", "card", pick(self.merchants)))
            for _ in range(self.i(0, 2)):
                t.append(self.tx(self.ts(d()), round(self.u(20, 300), -1), "D", "atm", "ATM"))
            for _ in range(self.i(0, 2)):
                t.append(self.tx(self.ts(d()), self.u(10, 300), "C", "instant", pick(a["_friends"])))
            for _ in range(self.i(0, 2)):
                t.append(self.tx(self.ts(d()), self.u(10, 300), "D", "instant", pick(a["_friends"])))
        elif seg == "HRO":
            for _ in range(self.i(2, 6)):
                t.append(self.tx(self.ts(d()), self.u(100, 1500), "C", "instant", pick(a["_clients"])))
            for _ in range(self.i(2, 5)):
                t.append(self.tx(self.ts(d(), 9, 17), self.u(400, 2900), "C", "cash", "CASH"))
            for _ in range(self.i(5, 12)):
                t.append(self.tx(self.ts(d()), self.u(4, 150), "D", "card", pick(self.merchants)))
            for _ in range(self.i(1, 3)):
                t.append(self.tx(self.ts(d()), round(self.u(50, 400), -1), "D", "atm", "ATM"))
            for _ in range(self.i(1, 3)):
                t.append(self.tx(self.ts(d()), self.u(100, 1500), "D", "instant", pick(a["_suppliers"])))
            rent_day = first + timedelta(days=self.i(0, 3))
            if lo <= rent_day <= hi:
                t.append(self.tx(self.ts(rent_day), self.u(450, 1200), "D", "sepa", a["_landlord"]))
        else:  # SME
            turnover = a["declared_monthly_turnover"] * self.u(0.6, 0.95)
            n_in = self.i(6, 20)
            w = self.rng.dirichlet(np.ones(n_in) * 1.5)
            for share in w:
                amount = max(turnover * share, 150)
                if amount > 4900:  # big orders come through the planted decoys instead
                    amount = self.u(3500, 4900)
                ch = "sepa" if self.rng.random() < 0.7 else "instant"
                t.append(self.tx(self.ts(d(), 8, 20), amount, "C", ch, pick(a["_clients"])))
            if a["_cash_business"]:
                for _ in range(self.i(3, 5)):
                    t.append(self.tx(self.ts(d(), 9, 17), self.u(800, 4500), "C", "cash", "CASH"))
            spend = turnover * self.u(0.75, 0.95)
            payroll = min(spend * 0.35, 3000 * 8)
            n_staff = max(1, int(payroll // 2200))
            pay_day = first + timedelta(days=27)
            if lo <= pay_day <= hi:
                for _ in range(n_staff):
                    t.append(self.tx(self.ts(pay_day, 8, 11), self.u(1200, 3000), "D", "sepa", self.new_cp()))
            rest = spend - payroll
            n_out = self.i(4, 12)
            for share in self.rng.dirichlet(np.ones(n_out) * 1.5):
                amount = min(max(rest * share, 200), 8000)
                ch = "sepa" if self.rng.random() < 0.7 else "instant"
                t.append(self.tx(self.ts(d(), 8, 20), amount, "D", ch, pick(a["_suppliers"])))
            for _ in range(self.i(3, 10)):
                t.append(self.tx(self.ts(d()), self.u(20, 800), "D", "card", pick(self.merchants)))
        return t

    # ----------------------------------------------------------- injections
    def pattern_window(self, a, need_days, earliest_offset=30):
        lo = max(self.start + timedelta(days=earliest_offset), a["open_date"] + timedelta(days=earliest_offset))
        hi = self.end - timedelta(days=need_days + 5)
        if lo > hi:  # late-opened account: start soon after opening instead
            lo = max(self.start, a["open_date"] + timedelta(days=3))
        if lo > hi:
            raise RuntimeError(f"{a['account_id']} opened too late for a {need_days}-day pattern")
        return self.day_between(lo, hi)

    def inject(self, a, row):
        """Return (txns, exclusions, start, end, target_ratio).

        exclusions: list of (channels or None, direction or None, from_date, to_date)
        baseline rows matching any exclusion are removed so the planted case
        is measured cleanly against its own scenario.
        """
        beh, band, sc = row.behaviour_code, row.band, row.target_scenario
        p = self.rb.get(sc) if isinstance(sc, str) and sc else None
        fn = getattr(self, "inj_" + beh.replace("-", "_"))
        return fn(a, row, p, band)

    # STR-B1: cash deposits under the ceiling (THM-01)
    def inj_STR_B1(self, a, row, p, band):
        r = self.ratio(band)
        total = round(r * p.amount_threshold, 2)
        k = max(int(p.min_count), int(np.ceil(total / (p.per_txn_ceiling * 0.95))))
        while total / k < p.per_txn_floor * 1.02:
            k -= 1
        parts = self.split(total, k, p.per_txn_floor, p.per_txn_ceiling)
        d0 = self.pattern_window(a, 25)
        span = self.i(k - 1, int(p.window_days) - 2)
        days = sorted(self.rng.choice(np.arange(span + 1), size=k, replace=span + 1 < k))
        t = [self.tx(self.ts(d0 + timedelta(days=int(x)), 9, 16), amt, "C", "cash", "CASH")
             for x, amt in zip(days, parts)]
        end = d0 + timedelta(days=span)
        if row.kind == "positive":  # wired away a week later
            dest = self.new_cp()
            t.append(self.tx(self.ts(end + timedelta(days=self.i(6, 9))), total * self.u(0.85, 0.95), "D", "sepa", dest))
        excl = [(("cash",), "C", d0 - timedelta(days=12), end + timedelta(days=12))]
        return t, excl, d0, end, total / p.amount_threshold

    # STR-B2: inbound instant transfers split (THM-02)
    def inj_STR_B2(self, a, row, p, band):
        r = self.ratio(band)
        total = round(r * p.amount_threshold, 2)
        k = max(int(p.min_count), int(np.ceil(total / (p.per_txn_ceiling * 0.9))))
        parts = self.split(total, k, p.per_txn_floor, p.per_txn_ceiling)
        senders = [self.new_cp() for _ in range(self.i(2, 3))]
        d0 = self.pattern_window(a, 20)
        span = self.i(k - 1, int(p.window_days) - 2)
        t = []
        for j, amt in enumerate(parts):
            dd = d0 + timedelta(days=int(round(j * span / max(1, k - 1))))
            t.append(self.tx(self.ts(dd), amt, "C", "instant", senders[j % len(senders)]))
        end = d0 + timedelta(days=span)
        t.append(self.tx(self.ts(end + timedelta(days=self.i(5, 8))), total * self.u(0.85, 0.95), "D", "sepa", self.new_cp()))
        excl = [(("instant",), "C", d0 - timedelta(days=9), end + timedelta(days=9))]
        return t, excl, d0, end, total / p.amount_threshold

    # STR-B3: split across cash and transfers (no scenario: planted gap)
    def inj_STR_B3(self, a, row, p, band):
        d0 = self.pattern_window(a, 20)
        cash = [self.amt(4000, 9500) for _ in range(2)]
        inst = [self.amt(2000, 4800) for _ in range(2)]
        senders = [self.new_cp(), self.new_cp()]
        t = [self.tx(self.ts(d0 + timedelta(days=x), 9, 16), c, "C", "cash", "CASH") for x, c in zip((0, 3), cash)]
        t += [self.tx(self.ts(d0 + timedelta(days=x)), v, "C", "instant", s) for x, v, s in zip((1, 5), inst, senders)]
        end = d0 + timedelta(days=5)
        t.append(self.tx(self.ts(end + timedelta(days=self.i(6, 9))), (sum(cash) + sum(inst)) * 0.9, "D", "sepa", self.new_cp()))
        excl = [(("cash", "instant"), "C", d0 - timedelta(days=12), end + timedelta(days=12))]
        return t, excl, d0, end, None

    # RPM-B1: credit then out within hours (THM-03 / THM-04)
    def inj_RPM_B1(self, a, row, p, band):
        r = self.ratio(band)
        credit = round(r * p.amount_threshold, 2)
        d0 = self.pattern_window(a, 10)
        t_in = self.ts(d0, 8, 14)
        src = a["_clients"][0] if a["segment"] == "SME" else self.new_cp()
        t = [self.tx(t_in, credit, "C", "sepa", src)]
        share = self.u(max(p.ratio_pct / 100 + 0.03, 0.85), 0.98)
        n_out = self.i(1, 3)
        hours = sorted(self.u(3, min(p.window_hours - 6, 40)) for _ in range(n_out))
        outs = self.split(round(credit * share, 2), n_out, 1, credit) if n_out > 1 else [round(credit * share, 2)]
        if row.kind == "positive":
            dests, ch = [self.new_cp() for _ in range(n_out)], "instant"
        elif a["segment"] == "SME":
            dests, ch = [a["_suppliers"][j % len(a["_suppliers"])] for j in range(n_out)], "sepa"
        else:
            dests, ch = [a["_friends"][0]] * n_out, "instant"  # own account elsewhere
        for h, v, dst in zip(hours, outs, dests):
            t.append(self.tx(t_in + timedelta(hours=h), v, "D", ch, dst))
        return t, [], d0, d0 + timedelta(days=2), credit / p.amount_threshold

    # MUL-B1: many senders into one account (THM-05)
    def inj_MUL_B1(self, a, row, p, band):
        r = self.ratio(band)
        total = round(r * p.amount_threshold, 2)
        n = self.i(int(p.min_counterparties) + 1, 15) if band == "above" else self.i(int(p.min_counterparties), 11)
        parts = self.split(total, n, 40, total)
        d0 = self.pattern_window(a, 15, earliest_offset=35)
        span = self.i(1, int(p.window_days) - 2)
        t = [self.tx(self.ts(d0 + timedelta(days=self.i(0, span))), v, "C", "instant", self.new_cp()) for v in parts]
        end = d0 + timedelta(days=span)
        if row.kind == "positive":
            for v in self.split(round(total * self.u(0.88, 0.96), 2), self.i(2, 3), 1, total):
                t.append(self.tx(self.ts(end + timedelta(days=self.i(0, 1))) + timedelta(hours=1), v, "D", "instant", self.new_cp()))
        excl = [(None, "C", d0 - timedelta(days=8), end + timedelta(days=8))]
        return t, excl, d0, end, total / p.amount_threshold

    # MUL-B2: many senders then cash out (THM-06)
    def inj_MUL_B2(self, a, row, p, band):
        r = self.ratio(band)
        total = round(r * p.amount_threshold, 2)
        both = a["segment"] == "NTB"  # planted overlap with THM-05
        if both:
            total = round(max(total, self.u(3300, 4200)), 2)
            n = self.i(8, 11)
        else:
            n = self.i(int(p.min_counterparties), 7)
        parts = self.split(total, n, 40, total)
        d0 = self.pattern_window(a, 12, earliest_offset=35)
        t = [self.tx(self.ts(d0 + timedelta(days=self.i(0, 2))), v, "C", "instant", self.new_cp()) for v in parts]
        cash_out = total * self.u(0.78, 0.95)
        day = d0 + timedelta(days=3)
        while cash_out > 1:
            v = min(cash_out, self.amt(400, 500))
            t.append(self.tx(self.ts(day), v, "D", "atm", "ATM"))
            cash_out -= v
            if self.rng.random() < 0.5:
                day += timedelta(days=1)
        end = max(x["ts"].date() for x in t)
        excl = [(None, "C", d0 - timedelta(days=8), end + timedelta(days=8)),
                (("atm", "cash"), "D", d0 - timedelta(days=8), end + timedelta(days=8))]
        return t, excl, d0, end, total / p.amount_threshold

    # MUL-B3: high inflow in the first 30 days of a new account (THM-12)
    def inj_MUL_B3(self, a, row, p, band):
        r = self.ratio(band)
        total = round(r * p.amount_threshold, 2)
        d0 = a["open_date"] + timedelta(days=self.i(2, 8))
        k = self.i(3, 6) if row.kind == "positive" else self.i(1, 2)
        parts = self.split(total, k, 300, total)
        t = []
        for v in parts:
            dd = d0 + timedelta(days=self.i(0, int(p.window_days) - 12))
            ch = "instant" if row.kind == "positive" else "sepa"
            src = self.new_cp() if row.kind == "positive" else a["_friends"][0]
            t.append(self.tx(self.ts(dd), v, "C", ch, src))
        end = max(x["ts"].date() for x in t)
        if row.kind == "positive":
            for v in self.split(round(total * 0.9, 2), self.i(2, 4), 1, total):
                t.append(self.tx(self.ts(end + timedelta(days=self.i(3, 6))), v, "D", "instant", self.new_cp()))
        excl = [(None, "C", a["open_date"], a["open_date"] + timedelta(days=int(p.window_days) + 2))]
        return t, excl, d0, end, total / p.amount_threshold

    # MUL-B4: a month far above the declared turnover (THM-11)
    def inj_MUL_B4(self, a, row, p, band):
        r = self.ratio(band)
        need = p.ratio_pct / 100
        if a["segment"] == "SME":
            total = round(a["declared_monthly_turnover"] * self.u(need + 0.2, need + 1.0), 2)
        else:
            total = round(r * p.amount_threshold, 2)
            a["declared_monthly_turnover"] = min(a["declared_monthly_turnover"], round(total / (need + 0.3), -1))
        d0 = self.pattern_window(a, 40)
        first, last = self.month_days(d0.year, d0.month)
        k = self.i(4, 7) if a["segment"] != "SME" else self.i(15, 30)
        cap = 6000 if a["segment"] == "SME" else 4999
        while total / k >= cap:
            k += 1
        parts = self.split(total, k, 50, cap)
        srcs = [self.new_cp() for _ in range(k)] if row.kind == "positive" else a["_clients"]
        t = []
        for j, v in enumerate(parts):
            # spread so no 7-day window has 8 senders
            dd = first + timedelta(days=int(j * (last - first).days / k))
            t.append(self.tx(self.ts(dd), v, "C", "sepa", srcs[j % len(srcs)]))
        excl = [(None, "C", first, last)]
        if row.kind == "positive":
            for j in range(3):
                t.append(self.tx(self.ts(first + timedelta(days=8 + 9 * j)), total * 0.28, "D", "sepa", self.new_cp()))
        return t, excl, first, last, total / p.amount_threshold

    # DOR-B1: dormant account wakes with a large inflow (THM-07)
    def inj_DOR_B1(self, a, row, p, band):
        r = self.ratio(band)
        total = round(r * p.amount_threshold, 2)
        da, db = a["_dormant"]
        k = self.i(1, 3)
        parts = self.split(total, k, 200, total + 1)
        t = [self.tx(self.ts(db + timedelta(days=0 if j == 0 else self.i(1, int(p.window_days) - 3))), v, "C",
                     "sepa", self.new_cp()) for j, v in enumerate(parts)]
        end = max(x["ts"].date() for x in t)
        if row.kind == "positive":
            t.append(self.tx(self.ts(end + timedelta(days=self.i(8, 12))), total * 0.9, "D", "instant", self.new_cp()))
        excl = [(None, None, db, db + timedelta(days=int(p.window_days) + 10))]
        return t, excl, db, end, total / p.amount_threshold

    # DOR-B2: dormant account wakes and passes money out (THM-08)
    def inj_DOR_B2(self, a, row, p, band):
        r = self.ratio(band)
        total = round(r * p.amount_threshold, 2)
        da, db = a["_dormant"]
        t_in = self.ts(db, 8, 13)
        t = [self.tx(t_in, total, "C", "instant", self.new_cp())]
        outs = self.split(round(total * self.u(0.86, 0.96), 2), self.i(2, 3), 1, total)
        for v in outs:
            t.append(self.tx(t_in + timedelta(hours=self.u(20, 100)), v, "D", "instant", self.new_cp()))
        excl = [(None, None, db, db + timedelta(days=int(p.window_days) + 5))]
        return t, excl, db, db + timedelta(days=5), total / p.amount_threshold

    # THG-B1: outbound payments just under the single-payment limit (THM-09)
    def inj_THG_B1(self, a, row, p, band):
        k = self.i(4, 6) if band == "above" else 3
        lo = p.ref_limit * p.band_low_pct / 100
        pays = [self.amt(lo + 5, p.ref_limit - 1) for _ in range(k)]
        d0 = self.pattern_window(a, 45)
        dest = [self.new_cp() for _ in range(self.i(1, 3))] if row.kind == "positive" else [a["_landlord"]]
        t = []
        fund = sum(pays) * self.u(1.0, 1.05)
        for j, v in enumerate(self.split(round(fund, 2), 3, 1, fund)):
            t.append(self.tx(self.ts(d0 + timedelta(days=j)), v, "C", "sepa", self.new_cp()))
        for j, v in enumerate(pays):
            t.append(self.tx(self.ts(d0 + timedelta(days=4 + j * self.i(4, 5))), v, "D", "instant", dest[j % len(dest)]))
        end = max(x["ts"].date() for x in t)
        excl = [(("instant",), "D", d0 - timedelta(days=32), end + timedelta(days=32))]
        return t, excl, d0, end, k / p.min_count

    # THG-B2: cash deposits just under the ceiling (THM-10)
    def inj_THG_B2(self, a, row, p, band):
        k = self.i(3, 4) if band == "above" else 2
        lo = p.ref_limit * p.band_low_pct / 100
        d0 = self.pattern_window(a, 40)
        t = [self.tx(self.ts(d0 + timedelta(days=j * self.i(7, 8)), 9, 16), self.amt(lo + 10, p.ref_limit - 1),
                     "C", "cash", "CASH") for j in range(k)]
        end = max(x["ts"].date() for x in t)
        t.append(self.tx(self.ts(end + timedelta(days=self.i(6, 9))), sum(x["amount"] for x in t) * 0.9, "D", "sepa", self.new_cp()))
        excl = [(("cash",), "C", d0 - timedelta(days=32), end + timedelta(days=32))]
        return t, excl, d0, end, k / p.min_count

    # THG-B3: ATM withdrawals just under a daily limit (no scenario: planted gap)
    def inj_THG_B3(self, a, row, p, band):
        d0 = self.pattern_window(a, 40)
        days = sorted(set(int(x) for x in self.rng.choice(np.arange(30), size=self.i(12, 18), replace=False)))
        wd = [self.amt(450, 499.99) for _ in days]
        t = []
        for j, v in enumerate(self.split(round(sum(wd) * 1.02, 2), 4, 1, sum(wd) * 2)):
            t.append(self.tx(self.ts(d0 + timedelta(days=j * 7)), v, "C", "instant", self.new_cp()))
        t += [self.tx(self.ts(d0 + timedelta(days=x)), v, "D", "atm", "ATM") for x, v in zip(days, wd)]
        end = max(x["ts"].date() for x in t)
        excl = [(("atm",), "D", d0 - timedelta(days=5), end + timedelta(days=5))]
        return t, excl, d0, end, None

    # ----------------------------------------------------------- dormant background
    def inj_BG_DORMANT(self, a, row, p, band):
        da, db = a["_dormant"]
        v = self.amt(300, 3000)
        t = [self.tx(self.ts(db), v, "C", "sepa", a["_friends"][0])]
        excl = [(None, None, db, db + timedelta(days=20))]
        return t, excl, db, db, None

    # ----------------------------------------------------------- run
    def run(self):
        accounts = self.make_accounts()
        by_seg = {}
        for a in accounts:
            by_seg.setdefault(a["segment"], []).append(a)
        for seg in by_seg:
            self.rng.shuffle(by_seg[seg])
        used = set()
        assignments = []  # (account, plan row)

        def take(seg, n):
            pool = [a for a in by_seg[seg] if a["account_id"] not in used
                    and (seg != "NTB" or a["open_date"] <= NTB_ENGINEERED_OPEN_BY)]
            if len(pool) < n:
                raise RuntimeError(f"not enough {seg} accounts for the plan")
            chosen = pool[:n]
            used.update(a["account_id"] for a in chosen)
            return chosen

        for row in self.plan.itertuples(index=False):
            for a in take(row.segment_code, int(row.count)):
                if row.behaviour_code == "DOR-B1":
                    da = self.day_between(date(2025, 8, 15), date(2025, 10, 15))
                    a["_dormant"] = (da, da + timedelta(days=self.i(165, 205)))
                elif row.behaviour_code == "DOR-B2":
                    da = self.day_between(date(2025, 8, 15), date(2025, 11, 15))
                    a["_dormant"] = (da, da + timedelta(days=self.i(100, 140)))
                assignments.append((a, row))

        # background: genuine dormant accounts that wake with small sums
        bg = pd.Series({"kind": "background", "typology_code": "", "behaviour_code": "BG-DORMANT",
                        "target_scenario": "", "segment_code": "RET", "band": "none", "count": 1,
                        "story": "Genuine dormant account wakes with a small credit"})
        for a in take("RET", 20):
            da = self.day_between(date(2025, 8, 15), date(2025, 11, 15))
            a["_dormant"] = (da, da + timedelta(days=self.i(160, 220)))
            assignments.append((a, bg))

        txns, label_txn_idx, labels = [], [], {}
        exclusions = {}
        planted = {}
        for a, row in assignments:
            t, excl, s, e, ratio = self.inject(a, row)
            planted[a["account_id"]] = t
            exclusions[a["account_id"]] = excl
            labels[a["account_id"]] = {
                "engineered": row.kind, "is_true_positive": int(row.kind == "positive"),
                "typology_code": row.typology_code or None, "behaviour_code": row.behaviour_code,
                "target_scenario": row.target_scenario if isinstance(row.target_scenario, str) and row.target_scenario else None,
                "band": row.band, "target_ratio": None if ratio is None else round(ratio, 4),
                "pattern_start": s, "pattern_end": e, "story": row.story,
            }

        for a in accounts:
            base = self.baseline(a)
            for ch, direction, f, to in exclusions.get(a["account_id"], []):
                base = [x for x in base if not (
                    (ch is None or x["channel"] in ch) and (direction is None or x["direction"] == direction)
                    and f <= x["ts"].date() <= to)]
            for x in base:
                x["account_id"] = a["account_id"]
                x["_planted"] = 0
            txns += base
            for x in planted.get(a["account_id"], []):
                x["account_id"] = a["account_id"]
                x["_planted"] = 1
                txns.append(x)

        df = pd.DataFrame(txns)
        df = df[(df["ts"] >= pd.Timestamp(self.start)) & (df["ts"] < pd.Timestamp(self.end + timedelta(days=1)))]
        df = df.sort_values(["ts", "account_id", "direction", "amount"], kind="mergesort").reset_index(drop=True)
        df.insert(0, "txn_id", [f"TXN-{k:07d}" for k in range(1, len(df) + 1)])
        df["amount"] = df["amount"].round(2)

        acc = pd.DataFrame([{k: v for k, v in a.items() if not k.startswith("_")} for a in accounts])
        lab = []
        for a in accounts:
            l = labels.get(a["account_id"]) or {
                "engineered": "none", "is_true_positive": 0, "typology_code": None, "behaviour_code": None,
                "target_scenario": None, "band": "none", "target_ratio": None, "pattern_start": None,
                "pattern_end": None, "story": None}
            lab.append({"account_id": a["account_id"], **l})
        lab = pd.DataFrame(lab)
        label_txns = df.loc[df["_planted"] == 1, ["txn_id", "account_id"]].reset_index(drop=True)
        df = df.drop(columns="_planted")
        return acc, df, lab, label_txns


def report_periods(start: date, end: date):
    rows = []
    y, m = start.year, start.month
    while date(y, m, 1) <= end:
        first = date(y, m, 1)
        nxt = date(y + (m == 12), (m % 12) + 1, 1)
        rows.append({"period_key": f"M{y}-{m:02d}", "period_type": "month",
                     "period_start": first, "period_end": nxt - timedelta(days=1)})
        y, m = nxt.year, nxt.month
    q = {}
    for r in rows:
        d = r["period_start"]
        key = f"Q{d.year}-{(d.month - 1) // 3 + 1}"
        q.setdefault(key, [r["period_start"], r["period_end"]])
        q[key][1] = r["period_end"]
    rows += [{"period_key": k, "period_type": "quarter", "period_start": v[0], "period_end": v[1]} for k, v in q.items()]
    return pd.DataFrame(rows)


def sha256(path: Path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def generate(out_dir: Path, config_dir: Path = CONFIG):
    settings = read_settings(config_dir / "generator_settings.csv")
    rulebook = read_rulebook(config_dir / "rulebook_v1.csv")
    plan = pd.read_csv(config_dir / "injection_plan.csv", dtype=str, keep_default_na=False)
    plan["count"] = plan["count"].astype(int)
    segments = pd.read_csv(config_dir / "segments.csv")
    g = Gen(settings, rulebook, plan, segments)
    acc, txn, lab, ltx = g.run()
    out_dir.mkdir(parents=True, exist_ok=True)
    files = {
        "accounts.csv": acc,
        "transactions.csv": txn.assign(ts=txn["ts"].dt.strftime("%Y-%m-%d %H:%M:%S")),
        "labels.csv": lab,
        "label_txns.csv": ltx,
        "report_periods.csv": report_periods(g.start, g.end),
    }
    for name, frame in files.items():
        frame.to_csv(out_dir / name, index=False, lineterminator="\n")
    manifest = {
        "generator": "themis/generator/generate_themis_data.py",
        "seed": int(settings["seed"]),
        "synthetic_only": True,
        "rows": {k: int(len(v)) for k, v in files.items()},
        "sha256": {k: sha256(out_dir / k) for k in files},
        "config_sha256": {p.name: sha256(p) for p in sorted(config_dir.glob("*.csv"))},
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default=str(ROOT / "data" / "synthetic"))
    args = ap.parse_args()
    m = generate(Path(args.out))
    print("THEMIS synthetic data written to", args.out)
    for k, v in m["rows"].items():
        print(f"  {k:20s} {v:>8,d} rows")
    print("Synthetic only: no real bank, customer or rulebook data.")


if __name__ == "__main__":
    main()
