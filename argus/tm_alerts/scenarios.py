"""The scenario library: 200 fictional TM scenarios, named "SCN 1: Scenario 1" to "SCN 200: Scenario 200".

They are built from 13 rule families. Each family is one plain idea (for example "credits from many
different senders"); the 200 scenarios are that idea with a different channel, time window or limit,
the way a real bank's library holds the same rule many times over for UPI, IMPS, cash and so on.
Every scenario has a one-line description, so an analyst always knows what Scenario 57 checks.

Fictional only. No bank's real rule, number or limit is copied here.
"""
from __future__ import annotations

LAKH = 100_000
WINDOW_HOURS = {"30 min": 0.5, "1 hour": 1, "3 hours": 3, "6 hours": 6, "24 hours": 24, "7 days": 168}

CODES = {"F01": "HIGH_VALUE_TXN", "F02": "CASH_BELOW_LINE", "F03": "PASS_THROUGH", "F04": "MANY_SENDERS",
         "F05": "MANY_BENEFICIARIES", "F06": "VELOCITY", "F07": "CUMULATIVE_VALUE", "F08": "DORMANT_REACTIVATED",
         "F09": "NEW_ACCOUNT_CREDITS", "F10": "HIGH_RISK_JURISDICTION", "F11": "ROUND_FIGURES", "F12": "NEW_BENEFICIARY_DEBIT",
         "F13": "PROFILE_MISMATCH"}

FAMILIES = {
    "F01": ("High-value single transaction", 45, "Large-value movement"),
    "F02": ("Just below the cash reporting line", 55, "Structuring"),
    "F03": ("Rapid pass-through (money in, money out)", 60, "Mule pass-through / layering"),
    "F04": ("Credits from many different senders", 55, "Mule collection account"),
    "F05": ("Debits to many different beneficiaries", 50, "Dispersal / layering"),
    "F06": ("High transaction velocity", 40, "Unusual activity / account takeover"),
    "F07": ("High cumulative value in a period", 50, "Large-value movement"),
    "F08": ("Dormant account suddenly active", 55, "Dormant account misuse"),
    "F09": ("New account with high credits", 55, "New-account mule"),
    "F10": ("High-risk jurisdiction transfer", 60, "Cross-border risk"),
    "F11": ("Repeated round-figure amounts", 40, "Layering"),
    "F12": ("Large debit to a new beneficiary", 45, "Account takeover / cyber fraud"),
    "F13": ("Cash deposits not in line with profile", 50, "Profile mismatch"),
}

# Velocity and pattern rules are tuned for personal accounts; busy business accounts would flood them,
# so (as most banks do) these families run on individual accounts only. Cumulative cash (F07 CASH) runs on all.
INDIVIDUAL_ONLY = {"F04", "F05", "F06", "F07", "F09", "F11"}

DIR_WORD = {"CR": "credit", "DR": "debit"}


def _rs(x: float) -> str:
    """Indian rupee style, e.g. 1500000 -> Rs 15,00,000."""
    n = int(round(x))
    s = str(abs(n))
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        s = ",".join(parts) + "," + tail
    return ("-" if n < 0 else "") + "Rs " + s


def lakh(x: float) -> str:
    v = x / LAKH
    return f"Rs {v:g} lakh"


def catalogue() -> list[dict]:
    rows: list[dict] = []

    def add(fam, trigger_dir, trigger_ch, params, desc):
        scope = "Individual" if fam in INDIVIDUAL_ONLY and not (fam == "F07" and trigger_ch == "CASH") else None
        if scope:
            desc += " (individual accounts)"
        rows.append({"family": fam, "scope": scope, "family_name": FAMILIES[fam][0], "weight": FAMILIES[fam][1],
                     "typology": FAMILIES[fam][2], "trigger_dir": trigger_dir, "trigger_ch": trigger_ch,
                     "params": params, "description": desc})

    # F01 high-value single transaction: 2 directions x 5 channels x 2 limits = 20
    tiers = {"CASH": (5, 10), "UPI": (0.5, 1), "IMPS": (2, 5), "NEFT": (5, 10), "RTGS": (10, 25)}
    for d in ("CR", "DR"):
        for ch, (a, b) in tiers.items():
            for t in (a, b):
                add("F01", d, ch, {"min": t * LAKH},
                    f"Single {ch} {DIR_WORD[d]} of {lakh(t * LAKH)} or more")
    # F02 just below Rs 50,000 cash line: 2 directions x 3 counts x 2 windows = 12
    for d in ("CR", "DR"):
        for c in (3, 4, 5):
            for w in ("24 hours", "7 days"):
                add("F02", d, "CASH", {"count": c, "window": w, "lo": 45_000, "hi": 49_999},
                    f"{c} or more cash {DIR_WORD[d]}s between Rs 45,000 and Rs 49,999 within {w}")
    # F03 rapid pass-through: 4 incoming channels x 3 gaps x 2 limits = 24 (fires on the debit)
    for ch in ("UPI", "IMPS", "NEFT", "CASH"):
        for w in ("30 min", "1 hour", "3 hours"):
            for m in (0.5, 1):
                add("F03", "DR", None, {"in_ch": ch, "window": w, "min_in": m * LAKH, "share": 0.8},
                    f"Debit taking out 80% or more of {ch} credits of {lakh(m * LAKH)}+ received in the last {w}")
    # F04 / F05 many counterparties: 4 channels x 3 windows x 2 counts = 24 each
    for fam, d, word in (("F04", "CR", "different senders"), ("F05", "DR", "different beneficiaries")):
        for ch in ("UPI", "IMPS", "NEFT", "ANY"):
            for w in ("1 hour", "6 hours", "24 hours"):
                for c in (5, 10):
                    chw = "any channel" if ch == "ANY" else ch
                    add(fam, d, ch, {"count": c, "window": w},
                        f"{DIR_WORD[d].capitalize()}s by {chw} {'from' if d == 'CR' else 'to'} {c} or more {word} within {w}")
    # F06 velocity: 2 directions x 4 channels x 3 windows = 24
    vel = {"UPI": {"1 hour": 10, "6 hours": 25, "24 hours": 50}, "IMPS": {"1 hour": 8, "6 hours": 15, "24 hours": 30},
           "CASH": {"1 hour": 3, "6 hours": 5, "24 hours": 8}, "ANY": {"1 hour": 15, "6 hours": 35, "24 hours": 70}}
    for d in ("CR", "DR"):
        for ch, ws in vel.items():
            for w, c in ws.items():
                chw = "any channel" if ch == "ANY" else ch
                add("F06", d, ch, {"count": c, "window": w}, f"{c} or more {chw} {DIR_WORD[d]}s within {w}")
    # F07 cumulative value: 2 directions x 3 channels x 2 windows x 2 limits = 24
    cum = {"CASH": {"24 hours": (5, 10), "7 days": (10, 20)}, "UPI": {"24 hours": (2, 5), "7 days": (5, 10)},
           "ANY": {"24 hours": (10, 25), "7 days": (25, 50)}}
    for d in ("CR", "DR"):
        for ch, ws in cum.items():
            for w, ts in ws.items():
                for t in ts:
                    chw = "any channel" if ch == "ANY" else ch
                    add("F07", d, ch, {"min": t * LAKH, "window": w},
                        f"Total {chw} {DIR_WORD[d]}s of {lakh(t * LAKH)} or more within {w}")
    # F08 dormant reactivation: 2 dormancy lengths x 3 limits x 2 channels = 12
    for days in (180, 365):
        for m in (0.5, 1, 5):
            for ch in ("ANY", "CASH"):
                chw = "any" if ch == "ANY" else "cash"
                add("F08", "CR", ch, {"dormant_days": days, "min": m * LAKH, "active_days": 30},
                    f"{chw.capitalize()} credit of {lakh(m * LAKH)}+ within 30 days of waking after {days}+ days with no activity")
    # F09 new account: 2 ages x 3 limits = 6
    for age in (30, 90):
        for m in (1, 2, 5):
            add("F09", "CR", "ANY", {"max_age": age, "min": m * LAKH, "window": "24 hours"},
                f"Account under {age} days old receiving {lakh(m * LAKH)}+ in credits within 24 hours")
    # F10 high-risk jurisdiction: 2 directions x 3 limits = 6
    for d in ("CR", "DR"):
        for m in (0, 1, 5):
            lim = "any amount" if m == 0 else f"{lakh(m * LAKH)} or more"
            add("F10", d, "SWIFT", {"min": m * LAKH},
                f"Cross-border {DIR_WORD[d]} with a high-risk jurisdiction (fictional list), {lim}")
    # F11 round figures: 2 counts x 2 limits x 2 windows = 8 (any direction)
    for c in (3, 5):
        for m in (0.5, 1):
            for w in ("24 hours", "7 days"):
                add("F11", None, None, {"count": c, "min": m * LAKH, "window": w},
                    f"{c} or more round-figure transactions (multiples of Rs 10,000) of {lakh(m * LAKH)}+ within {w}")
    # F12 large debit to a new beneficiary: 4 limits x 2 entity types = 8
    for m in (0.5, 1, 2, 5):
        for et in ("Individual", "Non-individual"):
            add("F12", "DR", None, {"min": m * LAKH, "entity": et},
                f"{et} account debit of {lakh(m * LAKH)}+ to a beneficiary never paid before")
    # F13 profile mismatch: 4 segments x 2 limits = 8
    for seg in ("Student", "Salaried", "Homemaker", "Pensioner"):
        for m in (1, 2):
            add("F13", "CR", "CASH", {"segment": seg, "min": m * LAKH, "window": "7 days"},
                f"{seg} customer with cash deposits of {lakh(m * LAKH)}+ within 7 days")

    assert len(rows) == 200, len(rows)
    for i, r in enumerate(rows, 1):
        r["no"] = i
        r["name"] = f"SCN {i}: Scenario {i}"
        r["code"] = f"S{i}_{CODES[r['family']]}"
    return rows


def as_table():
    import pandas as pd
    return pd.DataFrame([{"Scenario Name": r["name"], "Applies to": r["scope"] or "All accounts", "Rule family": r["family_name"], "Typology": r["typology"],
                          "What it checks": r["description"]} for r in catalogue()])
