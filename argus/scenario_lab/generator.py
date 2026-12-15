"""Synthetic test data for the Scenario lab.

Builds a fictional bank ledger: genuine customers in five segments, look-alike
customers (innocent behaviour that resembles a mule pattern) and planted mule
accounts for each typology. It also returns the answer key, so a scenario rule
can be scored: caught, missed and wrongly flagged.

Everything is random but repeatable: the same settings and seed give the same
data. No real names, banks, accounts or figures are used. Dates sit in a
fictional 90-day test period.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from typologies import TYPOLOGY_IDS

PERIOD_START = pd.Timestamp("2026-01-01")
PERIOD_DAYS = 90
HISTORY_DAYS = 30            # genuine activity also runs this many days before the test period
DAY = 86400
HOUR = 3600

SEGMENTS = ["salaried", "student", "senior", "self_employed", "merchant"]
SEGMENT_MIX = [0.40, 0.15, 0.12, 0.20, 0.13]
DIGITAL = {"UPI", "IMPS", "NEFT", "RTGS"}
DIFFICULTY = {"Easy": 0.0, "Realistic": 0.2, "Hard": 0.4}   # share of planted mules that try to stay under thresholds


@dataclass
class Dataset:
    accounts: pd.DataFrame
    txns: pd.DataFrame
    answer: pd.DataFrame          # one row per planted mule: account_id, typology, evasive, activity_start
    settings: dict = field(default_factory=dict)

    @property
    def mule_ids(self) -> set:
        return set(self.answer["account_id"])


class _Builder:
    def __init__(self, seed: int):
        self.r = np.random.default_rng(seed)
        self.rows = []           # (account, t_seconds, dir, amount, channel, counterparty, cp_type, device, location)
        self.accounts = []
        self.answer = []
        self.lookalike_of = {}
        self.n_acc = 0
        self.n_dev = 0
        self.n_cp = 0
        self.t_end = PERIOD_DAYS * DAY

    # ---------------------------------------------------------------- ids
    def new_account(self, segment, role, open_days_before, income, typology=None):
        self.n_acc += 1
        aid = f"ACC{self.n_acc:06d}"
        self.accounts.append(dict(account_id=aid, segment=segment, role=role,
                                  open_date=PERIOD_START - pd.Timedelta(days=int(open_days_before)),
                                  declared_monthly_income=int(round(income, -2)), typology=typology))
        return aid

    def device(self, prefix="DEV"):
        self.n_dev += 1
        return f"{prefix}{self.n_dev:06d}"

    def cp(self, prefix="P"):
        self.n_cp += 1
        return f"{prefix}{self.n_cp:07d}"

    def add(self, acc, t, d, amt, ch, cp, cpt, dev=None, loc=None):
        if amt <= 0:
            return
        if d == "DR" and ch in DIGITAL and dev is None:
            dev = self.devices.get(acc)
        self.rows.append((acc, int(t), d, float(round(amt, 2)), ch, cp, cpt, dev, loc))

    # ------------------------------------------------------------ helpers
    def u(self, a, b):
        return float(self.r.uniform(a, b))

    def i(self, a, b):
        return int(self.r.integers(a, b + 1))

    def day_time(self, day, night=False):
        """A time on a day (seconds from period start). Night = 22:00 to 04:00."""
        if night:
            h = self.u(22, 28)
        else:
            h = self.u(8, 21.5)
        return day * DAY + h * HOUR

    def months(self):
        return range(-1, PERIOD_DAYS // 30)          # -1 = the history month before the period

    # -------------------------------------------------- genuine behaviour
    def genuine(self, acc, seg, scale=1.0, start_day=-HISTORY_DAYS, end_day=PERIOD_DAYS):
        r = self
        friends = [self.cp() for _ in range(r.i(3, 8))]
        span = range(start_day, end_day)
        if seg in ("salaried", "senior"):
            emp = f"EMP{r.i(1, 400):04d}" if seg == "salaried" else f"PEN{r.i(1, 40):03d}"
            inc = r.incomes[acc]
            for m in r.months():
                lo, hi = max(m * 30, start_day), min(m * 30 + 29, end_day - 1)
                if lo > hi:
                    continue
                d0 = m * 30 + 1
                if lo <= d0 <= hi:
                    r.add(acc, r.day_time(d0), "CR", inc * r.u(0.97, 1.03), "NEFT", emp, "employer")
                for _ in range(int(r.i(8, 20) * scale)):
                    r.add(acc, r.day_time(r.i(lo, hi)), "DR",
                          r.u(150, 5000), r.r.choice(["UPI", "POS"]), f"M{r.i(1, 3000):05d}", "merchant")
                for _ in range(r.i(1, 3)):
                    r.add(acc, r.day_time(r.i(lo, hi)), "DR",
                          r.u(2000, 10000) // 100 * 100, "ATM", None, "cash", loc=f"ATM-{r.i(1, 60):03d}")
                for _ in range(r.i(0, 2)):
                    r.add(acc, r.day_time(r.i(lo, hi)), "DR",
                          r.u(1000, 20000), "IMPS", r.r.choice(friends), "individual")
                for _ in range(r.i(0, 3)):
                    r.add(acc, r.day_time(r.i(lo, hi)), "CR",
                          r.u(200, 5000), "UPI", r.r.choice(friends), "individual")
        elif seg == "student":
            family = friends[:2]
            for m in r.months():
                lo, hi = max(m * 30, start_day), min(m * 30 + 29, end_day - 1)
                if lo > hi:
                    continue
                for _ in range(r.i(1, 3)):
                    d = r.i(lo, hi)
                    r.add(acc, r.day_time(d), "CR", r.u(3000, 20000), "UPI", r.r.choice(family), "individual")
                for _ in range(r.i(0, 5)):
                    d = r.i(lo, hi)
                    r.add(acc, r.day_time(d), "CR", r.u(100, 1500), "UPI", r.r.choice(friends), "individual")
                for _ in range(int(r.i(10, 25) * scale)):
                    d = r.i(lo, hi)
                    r.add(acc, r.day_time(d), "DR", r.u(50, 1500), "UPI", f"M{r.i(1, 3000):05d}", "merchant")
                for _ in range(r.i(0, 2)):
                    d = r.i(lo, hi)
                    r.add(acc, r.day_time(d), "DR", r.u(500, 5000) // 100 * 100, "ATM", None, "cash", loc=f"ATM-{r.i(1, 60):03d}")
        elif seg == "self_employed":
            clients = [f"B{r.i(1, 5000):05d}" for _ in range(r.i(4, 10))]
            suppliers = [f"S{r.i(1, 5000):05d}" for _ in range(r.i(2, 5))]
            for m in r.months():
                lo, hi = max(m * 30, start_day), min(m * 30 + 29, end_day - 1)
                if lo > hi:
                    continue
                for _ in range(r.i(3, 8)):
                    d = r.i(lo, hi)
                    r.add(acc, r.day_time(d), "CR", r.u(10000, 150000), r.r.choice(["NEFT", "IMPS"]), r.r.choice(clients), "business")
                for _ in range(r.i(2, 6)):
                    d = r.i(lo, hi)
                    r.add(acc, r.day_time(d), "DR", r.u(5000, 80000), r.r.choice(["NEFT", "IMPS"]), r.r.choice(suppliers), "business")
                for _ in range(int(r.i(5, 15) * scale)):
                    d = r.i(lo, hi)
                    r.add(acc, r.day_time(d), "DR", r.u(100, 6000), r.r.choice(["UPI", "POS"]), f"M{r.i(1, 3000):05d}", "merchant")
                for _ in range(r.i(0, 2)):
                    d = r.i(lo, hi)
                    r.add(acc, r.day_time(d), "DR", r.u(2000, 20000) // 100 * 100, "ATM", None, "cash", loc=f"ATM-{r.i(1, 60):03d}")
        elif seg == "merchant":
            suppliers = [f"S{r.i(1, 5000):05d}" for _ in range(r.i(2, 4))]
            rate = r.u(1.0, 4.5) * scale
            regulars = [self.cp("C") for _ in range(r.i(20, 60))]
            branch = f"BR-{r.i(1, 40):03d}"
            deposits_cash = r.r.random() < 0.3
            take = 0.0
            for d in span:
                for _ in range(r.r.poisson(rate)):
                    payer = r.r.choice(regulars) if r.r.random() < 0.6 else self.cp("C")
                    a = r.u(50, 3000)
                    take += a
                    r.add(acc, r.day_time(d), "CR", a, "UPI", payer, "individual")
                if d % r.i(3, 5) == 0 and take > 0:
                    r.add(acc, r.day_time(d), "DR", take * r.u(0.4, 0.7), "IMPS", r.r.choice(suppliers), "business")
                    take = 0.0
                if deposits_cash and d % 4 == 0:
                    r.add(acc, r.day_time(d), "CR", r.u(5000, 30000), "CASH_DEP", None, "cash", loc=branch)
                if r.r.random() < 0.08:
                    r.add(acc, r.day_time(d), "DR", r.u(2000, 10000) // 100 * 100, "ATM", None, "cash", loc=f"ATM-{r.i(1, 60):03d}")

    # ------------------------------------------------------- look-alikes
    def lookalike(self, tid):
        r = self
        if tid == "T1":       # small shop: many UPI payers, takings drawn out as cash at the ATM
            acc = r.make("merchant", "look-alike", r.u(400, 4000), r.u(20000, 60000))
            regulars = [self.cp("C") for _ in range(r.i(30, 80))]
            take = 0.0
            for d in range(-HISTORY_DAYS, PERIOD_DAYS):
                for _ in range(r.r.poisson(r.u(4, 9))):
                    a = r.u(100, 3000)
                    take += a
                    r.add(acc, r.day_time(d), "CR", a, "UPI", r.r.choice(regulars) if r.r.random() < 0.5 else self.cp("C"), "individual")
                if d % 2 == 0 and take > 2000:
                    left = take * r.u(0.7, 0.95)
                    while left > 500:
                        w = min(left, 10000)
                        r.add(acc, r.day_time(d + 1), "DR", w // 100 * 100, "ATM", None, "cash", loc=f"ATM-{r.i(1, 60):03d}")
                        left -= w
                    take = 0.0
        elif tid == "T2":     # everyday cash by cardless withdrawal
            acc = r.make("salaried", "look-alike", r.u(400, 4000), r.u(20000, 90000))
            r.genuine(acc, "salaried")
            for d in range(-HISTORY_DAYS, PERIOD_DAYS, r.i(4, 9)):
                r.add(acc, r.day_time(d), "DR", r.u(1000, 5000) // 100 * 100, "UPI_ATM", None, "cash", loc=f"ATM-{r.i(1, 60):03d}")
        elif tid == "T3":     # pays suppliers the same day clients pay
            acc = r.make("self_employed", "look-alike", r.u(400, 4000), r.u(50000, 300000))
            clients = [f"B{r.i(1, 5000):05d}" for _ in range(r.i(3, 6))]
            suppliers = [f"S{r.i(1, 5000):05d}" for _ in range(r.i(2, 4))]
            for d in range(-HISTORY_DAYS, PERIOD_DAYS, r.i(3, 8)):
                tot = 0.0
                t0 = r.day_time(d)
                for _ in range(r.i(2, 3)):
                    a = r.u(50000, 300000)
                    tot += a
                    r.add(acc, t0 + r.u(0, 3) * HOUR, "CR", a, "NEFT", r.r.choice(clients), "business")
                r.add(acc, t0 + r.u(3, 8) * HOUR, "DR", tot * r.u(0.85, 0.97), "NEFT", r.r.choice(suppliers), "business")
            r.genuine(acc, "self_employed", scale=0.5)
        elif tid == "T4":     # returns after a long gap, one large credit, mostly kept
            acc = r.make("salaried", "look-alike", r.u(1500, 5000), r.u(30000, 150000))
            day = r.i(5, 80)
            r.add(acc, (day - r.i(200, 600)) * DAY, "DR", r.u(500, 3000), "ATM", None, "cash", loc=f"ATM-{r.i(1, 60):03d}")
            big = r.u(300000, 3000000)
            t = r.day_time(day)
            r.add(acc, t, "CR", big, "RTGS", self.cp(), "individual")
            spend = r.u(0.0, 0.3) if r.r.random() < 0.75 else r.u(0.5, 0.65)   # a quarter make a big purchase
            if spend > 0.01:
                r.add(acc, t + r.u(24, 120) * HOUR, "DR", big * spend, "RTGS", f"S{r.i(1, 5000):05d}", "business")
            r.genuine(acc, "salaried", scale=0.5, start_day=day + 1)
        elif tid == "T5":     # trader who banks the takings in cash every day at the home branch
            acc = r.make(r.r.choice(["self_employed", "merchant"]), "look-alike", r.u(400, 4000), r.u(30000, 100000))
            branch = f"BR-{r.i(1, 40):03d}"
            start = r.i(-HISTORY_DAYS, 40)
            for d in range(start, min(PERIOD_DAYS, start + r.i(20, 60))):
                if r.r.random() < 0.8:
                    r.add(acc, r.day_time(d), "CR", r.u(15000, 60000), "CASH_DEP", None, "cash",
                          loc=branch if r.r.random() < 0.9 else f"BR-{r.i(1, 40):03d}")
            r.genuine(acc, "self_employed", scale=0.5)
        elif tid == "T6":     # own-money crypto investor
            acc = r.make("salaried", "look-alike", r.u(400, 4000), r.u(40000, 150000))
            r.genuine(acc, "salaried")
            for m in r.months():
                for _ in range(r.i(1, 3)):
                    r.add(acc, r.day_time(r.i(max(m * 30, -HISTORY_DAYS), m * 30 + 29)), "DR", r.u(5000, 50000),
                          "IMPS", f"VDA-EX{r.i(1, 6):02d}", "vda")
        elif tid == "T7":     # new account, one family gift, moved to own deposit
            acc = r.make("salaried", "look-alike", r.u(10, 80), r.u(20000, 60000))
            day = r.i(5, 80)
            t = r.day_time(day)
            gift = r.u(200000, 1000000)
            r.add(acc, t, "CR", gift, r.r.choice(["NEFT", "RTGS"]), self.cp(), "individual")
            r.add(acc, t + r.u(1, 10) * HOUR, "DR", gift * r.u(0.8, 1.0), "IMPS", f"OWN-{acc}", "own_account")
            r.genuine(acc, "salaried", scale=0.6, start_day=max(day - 20, -HISTORY_DAYS))
        elif tid == "T8":     # casual (some heavy) gamer
            acc = r.make(r.r.choice(["student", "salaried"]), "look-alike", r.u(300, 3000), r.u(10000, 60000))
            r.genuine(acc, self.accounts[-1]["segment"])
            heavy = r.r.random() < 0.25
            for d in range(-HISTORY_DAYS, PERIOD_DAYS):
                if r.r.random() < (0.5 if heavy else 0.12):
                    agg = f"GAME-AGG{r.i(1, 8):02d}"
                    r.add(acc, r.day_time(d), "DR", r.u(200, 3000), "UPI", agg, "gaming")
                    if r.r.random() < (0.9 if heavy else 0.3):
                        r.add(acc, r.day_time(d) + HOUR, "CR", r.u(300, 6000 if heavy else 2000), "UPI", agg, "gaming")
        elif tid == "T9":     # family sharing one phone (2 or 3 accounts)
            dev = self.device()
            for _ in range(r.i(2, 3)):
                seg = r.r.choice(["salaried", "student", "senior"])
                acc = r.make(seg, "look-alike", r.u(400, 4000), r.u(15000, 80000), lookalike_of="T9")
                self.devices[acc] = dev
                r.genuine(acc, seg)
            return
        self.lookalike_of[acc] = tid

    def make(self, seg, role, open_before, income, typology=None, lookalike_of=None):
        acc = self.new_account(seg, role, open_before, income, typology)
        self.incomes[acc] = income
        self.devices[acc] = self.device() if self.r.random() < 0.9 else None
        if self.devices[acc] is None:
            self.devices[acc] = self.device()
        if lookalike_of:
            self.lookalike_of[acc] = lookalike_of
        return acc

    # ----------------------------------------------------------- mules
    def mule(self, tid, evasive, cluster_dev=None):
        r = self
        seg = r.r.choice(["student", "salaried", "self_employed", "senior", "merchant"], p=[0.4, 0.35, 0.15, 0.05, 0.05])
        t0_day = r.i(3, 80)
        t0 = r.day_time(t0_day)
        open_before = r.u(200, 2000)
        if tid == "T7":
            open_before = (r.u(100, 200) if evasive else r.u(10, 80)) - t0_day
        income = r.u(12000, 30000) if tid == "T7" else r.u(10000, 45000)
        acc = r.make(seg, "mule", max(open_before, 1), income, typology=tid)
        if cluster_dev:
            self.devices[acc] = cluster_dev
        if tid != "T4":               # light everyday activity so the account does not look empty
            r.genuine(acc, "student", scale=0.3, start_day=max(-HISTORY_DAYS, int(-open_before)))
        start = t0

        if tid in ("T1", "T2"):
            for burst in range(r.i(1, 2)):
                tb = t0 + burst * r.u(8, 20) * DAY
                if tb > self.t_end - 3 * DAY:
                    break
                n = r.i(3, 4) if evasive else r.i(6, 14)
                span = r.u(6, 60)
                tot = 0.0
                for _ in range(n):
                    a = r.u(5000, 40000)
                    tot += a
                    r.add(acc, tb + r.u(0, span) * HOUR, "CR", a, r.r.choice(["UPI", "IMPS"]), self.cp("V"), "individual")
                left = tot * (r.u(0.5, 0.65) if evasive and r.r.random() < 0.5 else r.u(0.75, 0.95))
                t = tb + r.u(1, 8) * HOUR
                cap = 20000 if tid == "T1" else 10000
                atms = [f"ATM-{r.i(1, 60):03d}" for _ in range(r.i(2, 5))]
                while left > 500:
                    w = min(left, r.u(0.5, 1.0) * cap)
                    t += r.u(0.3, (span + 30) / 8) * HOUR
                    r.add(acc, t, "DR", w // 100 * 100, "ATM" if tid == "T1" else "UPI_ATM", None, "cash", loc=r.r.choice(atms))
                    left -= w
        elif tid == "T3":
            n = r.i(3, 8)
            late = evasive and r.r.random() < 0.5
            ratio = r.u(0.7, 0.8) if evasive and not late else r.u(0.9, 0.99)
            payees = [self.cp("X") for _ in range(r.i(1, 4))]
            for _ in range(n):
                tc = t0 + r.u(0, 20) * HOUR
                a = r.u(20000, 150000)
                r.add(acc, tc, "CR", a, r.r.choice(["IMPS", "NEFT", "UPI"]), self.cp("V"), "individual")
                lag = r.u(26, 40) if late else r.u(1, 10)
                r.add(acc, tc + lag * HOUR, "DR", a * ratio, r.r.choice(["IMPS", "NEFT"]), r.r.choice(payees), "individual")
        elif tid == "T4":
            gap = r.u(120, 170) if evasive else r.u(200, 700)
            r.add(acc, t0 - gap * DAY, "DR", r.u(500, 3000), "ATM", None, "cash", loc=f"ATM-{r.i(1, 60):03d}")
            self.devices[acc] = self.device("DEVN")           # new device at reactivation
            tot = 0.0
            days = r.u(1, 5)
            for _ in range(r.i(4, 10)):
                a = r.u(25000, 120000)
                tot += a
                r.add(acc, t0 + r.u(0, days * 24) * HOUR, "CR", a, r.r.choice(["IMPS", "NEFT", "UPI"]), self.cp("V"), "individual")
            left = tot * r.u(0.7, 0.95)
            t = t0 + r.u(2, 12) * HOUR
            payees = [self.cp("X") for _ in range(r.i(2, 5))]
            while left > 1000:
                w = min(left, r.u(20000, 100000))
                t += r.u(1, 20) * HOUR
                if r.r.random() < 0.8:
                    r.add(acc, t, "DR", w, "IMPS", r.r.choice(payees), "individual")
                else:
                    w = min(w, 20000)
                    r.add(acc, t, "DR", w // 100 * 100, "ATM", None, "cash", loc=f"ATM-{r.i(1, 60):03d}")
                left -= w
        elif tid == "T5":
            n = r.i(4, 9)
            spread = r.u(10, 14) if evasive and r.r.random() < 0.5 else r.u(2, 6)
            low_amt = evasive and spread < 10
            branches = [f"BR-{r.i(1, 40):03d}" for _ in range(1 if spread >= 10 else r.i(2, 4))]
            tot = 0.0
            for _ in range(n):
                a = r.u(30000, 39000) if low_amt else r.u(42000, 49900)
                tot += a
                r.add(acc, t0 + r.u(0, spread * 24) * HOUR, "CR", a // 100 * 100, "CASH_DEP", None, "cash", loc=r.r.choice(branches))
            r.add(acc, t0 + (spread + r.u(0.2, 2)) * DAY, "DR", tot * r.u(0.8, 0.95), "IMPS", self.cp("X"), "individual")
        elif tid == "T6":
            tot = 0.0
            for _ in range(r.i(3, 8)):
                a = r.u(10000, 60000)
                tot += a
                r.add(acc, t0 + r.u(0, 48) * HOUR, "CR", a, r.r.choice(["UPI", "IMPS"]), self.cp("V"), "individual")
            ratio = r.u(0.4, 0.55) if evasive else r.u(0.7, 0.95)
            left = tot * ratio
            t = t0 + r.u(4, 30) * HOUR
            while left > 1000:
                w = min(left, r.u(10000, 60000))
                t += r.u(0.5, 6) * HOUR
                dest = r.r.choice([f"VDA-EX{r.i(1, 6):02d}", f"P2P{r.i(1, 300):04d}"])
                r.add(acc, t, "DR", w, r.r.choice(["IMPS", "UPI"]), dest, "vda")
                left -= w
            if evasive:
                r.add(acc, t + 2 * HOUR, "DR", min(tot * 0.3, 20000) // 100 * 100, "ATM", None, "cash", loc=f"ATM-{r.i(1, 60):03d}")
        elif tid == "T7":
            victim = self.cp("V")
            tot = 0.0
            for k in range(r.i(1, 2)):
                a = r.u(200000, 2500000)
                tot += a
                r.add(acc, t0 + k * r.u(1, 5) * HOUR, "CR", a, r.r.choice(["RTGS", "NEFT"]), victim, "individual")
            left = tot * r.u(0.85, 0.99)
            t = t0 + r.u(0.5, 3) * HOUR
            payees = [self.cp("X") for _ in range(r.i(2, 6))]
            while left > 1000:
                w = min(left, r.u(100000, 500000))
                t += r.u(0.2, 2) * HOUR
                r.add(acc, t, "DR", w, r.r.choice(["IMPS", "RTGS"]), r.r.choice(payees), "individual")
                left -= w
        elif tid == "T8":
            n = r.i(7, 9) if evasive else r.i(12, 40)
            days = r.u(9, 12) if evasive else r.u(5, 7)
            tot = 0.0
            for _ in range(n):
                a = r.u(2000, 15000)
                tot += a
                r.add(acc, t0 + r.u(0, days * 24) * HOUR, "CR", a, "UPI", f"GAME-AGG{r.i(1, 8):02d}", "gaming")
            left = tot * r.u(0.75, 0.95)
            t = t0 + r.u(2, 10) * HOUR
            step = days * 24 / max(3, n // 3)
            while left > 500:
                w = min(left, r.u(5000, 30000))
                t += r.u(0.5, step) * HOUR
                r.add(acc, t, "DR", w, r.r.choice(["UPI", "IMPS"]), self.cp("X"), "individual")
                left -= w
        elif tid == "T9":
            tot = 0.0
            days = r.u(10, 25)
            for _ in range(r.i(3, 8)):
                a = r.u(5000, 40000)
                tot += a
                tc = t0 + r.u(0, days * 24) * HOUR
                r.add(acc, tc, "CR", a, r.r.choice(["UPI", "IMPS"]), self.cp("V"), "individual")
                r.add(acc, tc + r.u(0.5, 6) * HOUR, "DR", a * r.u(0.8, 0.95), "IMPS", self.cp("X"), "individual")
        self.answer.append(dict(account_id=acc, typology=tid, evasive=bool(evasive),
                                activity_start=PERIOD_START + pd.Timedelta(seconds=int(start))))
        return acc


def generate(n_genuine: int = 1200, mules_per_typology: int = 20, lookalikes_per_typology: int = 20,
             difficulty: str = "Realistic", seed: int = 7, typologies=None) -> Dataset:
    """Build one fictional test population. Same settings + seed = same data."""
    typologies = list(typologies or TYPOLOGY_IDS)
    b = _Builder(seed)
    b.incomes, b.devices = {}, {}
    ev_share = DIFFICULTY.get(difficulty, 0.2)

    segs = b.r.choice(SEGMENTS, size=n_genuine, p=SEGMENT_MIX)
    for seg in segs:
        inc = {"salaried": b.u(20000, 150000), "student": b.u(0, 8000), "senior": b.u(15000, 60000),
               "self_employed": b.u(30000, 250000), "merchant": b.u(25000, 120000)}[seg]
        acc = b.make(seg, "genuine", b.u(200, 5000), inc)
        b.genuine(acc, seg)
    for tid in typologies:
        for _ in range(lookalikes_per_typology if tid != "T9" else max(1, lookalikes_per_typology // 2)):
            b.lookalike(tid)
    for tid in typologies:
        if tid == "T9":
            made = 0
            while made < mules_per_typology:
                size = min(b.i(4, 8), mules_per_typology - made)
                evasive = b.r.random() < ev_share
                if evasive:
                    size = min(3, mules_per_typology - made)
                dev = b.device("DEVH")
                for _ in range(size):
                    b.mule("T9", evasive, cluster_dev=dev)
                made += size
        else:
            for _ in range(mules_per_typology):
                b.mule(tid, b.r.random() < ev_share)

    acc = pd.DataFrame(b.accounts)
    acc["lookalike_of"] = acc["account_id"].map(b.lookalike_of)
    tx = pd.DataFrame(b.rows, columns=["account_id", "t", "direction", "amount", "channel", "counterparty",
                                       "counterparty_type", "device_id", "location"])
    tx = tx[tx["t"] < PERIOD_DAYS * DAY].copy()
    tx["timestamp"] = PERIOD_START + pd.to_timedelta(tx["t"], unit="s")
    tx = tx.sort_values(["account_id", "t"], kind="mergesort").reset_index(drop=True)
    tx.insert(0, "txn_id", [f"TX{i:08d}" for i in range(1, len(tx) + 1)])
    ans = pd.DataFrame(b.answer, columns=["account_id", "typology", "evasive", "activity_start"])
    settings = dict(n_genuine=n_genuine, mules_per_typology=mules_per_typology,
                    lookalikes_per_typology=lookalikes_per_typology, difficulty=difficulty, seed=seed,
                    typologies=typologies, period_start=str(PERIOD_START.date()), period_days=PERIOD_DAYS)
    return Dataset(acc, tx, ans, settings)


def export_frames(ds: Dataset) -> dict[str, pd.DataFrame]:
    """Tables for download. The answer key is kept separate so the data can be shown without it."""
    tx = ds.txns.drop(columns=["t"]).copy()
    acc = ds.accounts.drop(columns=["role", "typology", "lookalike_of"])
    key = ds.accounts[["account_id", "role", "typology", "lookalike_of"]].copy()
    key = key.merge(ds.answer[["account_id", "evasive", "activity_start"]], on="account_id", how="left")
    return {"transactions": tx, "accounts": acc, "answer_key": key}
