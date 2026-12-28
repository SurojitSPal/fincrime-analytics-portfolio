"""Measures how much the Argus TM scenario library's 200 scenarios overlap, and merges the ones that overlap above 50%.

Step by step, in plain words:
1. Build a test bank (bank.py) for 61 days, with mules and look-alikes planted for every pattern the 200
   scenarios look for (a "theme": for example "credits from many senders by UPI").
2. Run the library's own alert engine with all 200 scenarios on it, unchanged.
3. Turn each scenario's alerts into "cases": one case = one account on one day. (An analyst works an account
   on a day, not each alert row, so two scenarios that flag the same account on the same day are doing the same job.)
4. Overlap of two scenarios = the share of the smaller scenario's cases that the other scenario also raised.
   This is how TM teams usually say it: "70% of Scenario 58's cases are already raised by Scenario 57", so 58 adds
   little. 100% means one is fully inside the other, 0% means they never flag the same account-day.
   A scenario with fewer than 5 cases on the test bank is too thin to measure. For it, overlap is 100% only if
   its limits alone show another scenario catches everything it catches (same pattern, looser or equal limits),
   and 0% otherwise. The stricter Jaccard figure (shared cases / all cases of both) is shown beside it.
5. Merge: scenarios join one group only if EVERY pair inside the group overlaps above 50% (so a group never
   grows by a chain of weak links). The tightest pairs are joined first.
6. A merged scenario fires whenever any of its original scenarios would fire, so it catches everything they
   caught, but raises one alert per transaction instead of one per original scenario.
"""
from __future__ import annotations

from itertools import combinations
from pathlib import Path

import numpy as np
import pandas as pd

import bank as B
import scenario_library

E, S, W = scenario_library.E, scenario_library.S, scenario_library.W
THRESHOLD = 0.50
CAL_START, CAL_DAYS = "2026-05-01", 61
CAL_MULES, CAL_LOOKALIKES = 20, 10
MIN_CASES = 5


def themes(cat: list[dict]) -> dict[tuple, list[dict]]:
    out: dict[tuple, list[dict]] = {}
    for sc in cat:
        out.setdefault(B.theme_of(sc), []).append(sc)
    return out


def build_calibration(out: Path, n_genuine: int = 1200, seed: int = 2812) -> dict:
    cat = scenario_library.catalogue()
    bk = B.Bank(CAL_START, CAL_DAYS, n_genuine, seed, id_base=0)
    for k, (th, members) in enumerate(themes(cat).items()):
        L = B.ladder(members)
        tag = f"CAL{k + 1:02d}"
        for _ in range(CAL_MULES):
            B.plant(bk, th, L, "mule", tag)
        for _ in range(CAL_LOOKALIKES):
            B.plant(bk, th, L, "lookalike", tag)
    return bk.finish(out)


def run_engine(data_dir: Path, start: str) -> pd.DataFrame:
    """The library's alert engine, unchanged. Only its clock start is set to this bank's first day (used for dormancy)."""
    W.START = pd.Timestamp(start)
    acc, tx = W.load(data_dir)
    al = E.run(acc, tx, data_dir)
    al["day"] = pd.to_datetime(al.txn_time).dt.date.astype(str)
    return al


def cases(al: pd.DataFrame) -> dict[int, set]:
    c = {int(s): set() for s in range(1, 201)}
    for s, a, d in al[["scenario_no", "entity_id", "day"]].drop_duplicates().itertuples(index=False):
        c[int(s)].add((a, d))
    return c


def jaccard(c: dict[int, set]) -> pd.DataFrame:
    """Shared cases / all cases of both (the strict measure, shown for reference)."""
    ids = sorted(c)
    m = np.eye(len(ids))
    for i, j in combinations(range(len(ids)), 2):
        a, b = c[ids[i]], c[ids[j]]
        u = len(a | b)
        m[i, j] = m[j, i] = (len(a & b) / u) if u else 0.0
    return pd.DataFrame(m, index=ids, columns=ids)


def overlap_matrix(c: dict[int, set], cat: dict[int, dict] | None = None) -> pd.DataFrame:
    """Share of the smaller scenario's cases also raised by the other (the measure used to merge)."""
    cat = cat or {sc["no"]: sc for sc in scenario_library.catalogue()}
    ids = sorted(c)
    m = np.eye(len(ids))
    for i, j in combinations(range(len(ids)), 2):
        a, b = c[ids[i]], c[ids[j]]
        if min(len(a), len(b)) >= MIN_CASES:
            v = len(a & b) / min(len(a), len(b))
        else:                                           # too thin to measure: go by the limits alone
            v = 1.0 if (_looser_or_equal(cat[ids[i]], cat[ids[j]]) or _looser_or_equal(cat[ids[j]], cat[ids[i]])) else 0.0
        m[i, j] = m[j, i] = v
    return pd.DataFrame(m, index=ids, columns=ids)


def cluster(J: pd.DataFrame, threshold: float = THRESHOLD) -> list[list[int]]:
    """Complete-linkage grouping: two groups join only if every pair across them overlaps above the threshold."""
    groups = [[i] for i in J.index]
    M = J.values
    pos = {s: k for k, s in enumerate(J.index)}
    while True:
        best, pair = threshold, None
        for a, b in combinations(range(len(groups)), 2):
            ia = [pos[s] for s in groups[a]]
            ib = [pos[s] for s in groups[b]]
            link = M[np.ix_(ia, ib)].min()
            if link > best:
                best, pair = link, (a, b)
        if pair is None:
            return [sorted(g) for g in groups]
        a, b = pair
        groups[a] = groups[a] + groups[b]
        del groups[b]


# ------------------------------------------------------------------ describing a merged scenario
def _looser_or_equal(a: dict, b: dict) -> bool:
    """True if scenario a, by its limits alone, fires on everything scenario b fires on."""
    ta, tb = B.theme_of(a), B.theme_of(b)
    if ta[:2] != tb[:2]:
        return False
    if ta[2] != tb[2] and ta[2] != "ANY":               # 'any channel' covers one channel; nothing else does
        return False
    p, q = a["params"], b["params"]
    for k in ("min", "count", "min_in", "dormant_days"):
        if k in p and p[k] > q.get(k, p[k]):
            return False
    if "max_age" in p and p["max_age"] < q["max_age"]:
        return False
    if "window" in p:
        wp, wq = S.WINDOW_HOURS[p["window"]], S.WINDOW_HOURS[q["window"]]
        if a["family"] == "F03" and wp != wq:          # pass-through: a longer look-back is not simply looser
            return False
        if wp < wq:                                    # counts and totals: a longer window is looser
            return False
    return True


FAMILY_SHORT = {"F01": "high value", "F02": "cash under Rs 50,000", "F03": "pass-through", "F04": "many senders",
                "F05": "many beneficiaries", "F06": "velocity", "F07": "cumulative value", "F08": "dormant wakes",
                "F09": "new account", "F10": "high-risk jurisdiction", "F11": "round figures",
                "F12": "new beneficiary", "F13": "profile mismatch"}

MULE_STORY = {
    "F01": "One large {ch} {dir} that does not fit the account, and the money moves on the same day.",
    "F02": "Repeated cash {dir}s between Rs 45,000 and Rs 49,999 over hours or days, to stay under the PAN line.",
    "F03": "{ch} money comes in and 80% or more goes out by IMPS within minutes or hours: a stepping-stone account.",
    "F04": "Collection mule: many people who never paid this customer before send money by {ch} in a short time; it is pushed out.",
    "F05": "Dispersal mule: the account is filled, then sends money to many new beneficiaries by {ch} in a short time.",
    "F06": "A burst of {ch} {dir}s far faster than the customer's normal pace (collection, or account takeover at night).",
    "F07": "A total of {ch} {dir}s in a day or a week far above the customer's normal, spread over several transactions.",
    "F08": "An account silent for months is rented out: a large {ch} credit arrives and leaves within hours.",
    "F09": "A newly opened account takes large credits within a day and sends them on: opened to be used as a mule.",
    "F10": "Cross-border {dir}s with a (fictional) high-risk jurisdiction, sometimes several in a period.",
    "F11": "Round lakh transfers in and out in a short time: layering with made-up 'loans' or 'advances'.",
    "F12": "Account takeover: one or more large debits to payees the customer never paid before, often at night.",
    "F13": "A {ch} customer deposits cash in a week far above what the profile explains.",
}
LOOKALIKE_STORY = {
    "F01": "A business or self-employed customer making a genuine one-off large {ch} payment or receipt.",
    "F02": "A small trader banking the day's cash takings once a day, some days just under Rs 50,000.",
    "F03": "A self-employed customer who pays a supplier part of a client's payment later the same day.",
    "F04": "A customer collecting small contributions from friends and family for a wedding or a society festival.",
    "F05": "A customer paying many small bills and helpers in a day (rent split, domestic staff, fees).",
    "F06": "A heavy UPI user making many very small payments in a day.",
    "F07": "A customer moving savings for a big purchase, a little above the usual total.",
    "F08": "A customer back from abroad who receives a one-off large credit after months of silence and keeps it.",
    "F09": "A new salary account that receives a joining bonus or relocation payment in the first weeks.",
    "F10": "A genuine exporter or importer with a modest trade payment to a high-risk jurisdiction.",
    "F11": "A customer paying rent, fees and advances in round figures over a few weeks.",
    "F12": "A genuine first payment to a new payee: a builder, a school or a hospital.",
    "F13": "A {ch} customer depositing gift or festival cash, a little above the usual.",
}


def _fill(text: str, th: tuple) -> str:
    f, d, ch = th
    chw = {"ANY": "any channel", None: "any channel"}.get(ch, ch)
    return text.format(ch=chw, dir=S.DIR_WORD.get(d, "transaction"))


def short_limits(sc: dict) -> str:
    """The anchor's limits in a few words, so two merged scenarios on the same pattern can be told apart."""
    p, bits = sc["params"], []
    if "count" in p:
        bits.append(f"{p['count']}+")
    if "min" in p and p["min"]:
        bits.append(S.lakh(p["min"]).replace("Rs ", "Rs "))
    if "min_in" in p:
        bits.append(S.lakh(p["min_in"]) + " credits")
    if "window" in p:
        bits.append(f"in {p['window']}")
    if "dormant_days" in p:
        bits.append(f"after {p['dormant_days']} days dormant")
    if "max_age" in p:
        bits.append(f"under {p['max_age']} days old")
    return " ".join(bits) or "any amount"


def describe(members: list[dict], counts: dict[int, int]) -> dict:
    """Name, plain description, typology and look-alike for one merged (or kept) scenario."""
    anchor = max(members, key=lambda m: (counts.get(m["no"], 0), -m["no"]))
    th = B.theme_of(anchor)
    fams = sorted({m["family"] for m in members})
    covers_all = all(_looser_or_equal(anchor, m) for m in members)
    chans = sorted({str(B.theme_of(m)[2]) for m in members})
    dirs = sorted({str(B.theme_of(m)[1]) for m in members})
    label = " + ".join(FAMILY_SHORT[f] for f in fams)
    label = label[0].upper() + label[1:]
    chans = [{"ANY": "any channel"}.get(x, x) for x in chans]
    dirw = "/".join({"CR": "credits", "DR": "debits", "ANY": "in and out"}[x] for x in dirs)
    name = f"{label}, {'/'.join(chans)} {dirw} (lead: {short_limits(anchor)})"
    if len(members) == 1:
        how = anchor["description"]
        logic = "Kept as it is: no group overlaps it above 50% on every pair."
    elif covers_all:
        how = anchor["description"]
        logic = (f"Merged: keeps the loosest version, SCN {anchor['no']}, whose limits already cover the "
                 f"{len(members) - 1} stricter or narrower version(s).")
    else:
        how = "Fires when any of these would fire: " + "; ".join(f"SCN {m['no']}: {m['description']}" for m in members)
        logic = "Merged: one scenario that fires when any of its originals would fire (they catch mostly the same cases)."
    return {"anchor_no": anchor["no"], "theme": th, "families": ",".join(fams), "name": name, "what_it_checks": how,
            "merge_logic": logic, "typology": anchor["typology"],
            "mule_story": _fill(MULE_STORY[anchor["family"]], th),
            "lookalike_story": _fill(LOOKALIKE_STORY[anchor["family"]], th)}


def merge(al: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, list[list[int]]]:
    """Returns (final scenarios, merge register, overlap pairs above 30%, groups)."""
    cat = {sc["no"]: sc for sc in scenario_library.catalogue()}
    c = cases(al)
    J = overlap_matrix(c, cat)
    JA = jaccard(c)
    groups = cluster(J)
    counts = {s: len(v) for s, v in c.items()}
    raw = al.groupby("scenario_no").size().to_dict()
    groups.sort(key=lambda g: (min(cat[s]["family"] for s in g), min(g)))
    finals, register = [], []
    for k, g in enumerate(groups, 1):
        mid = f"M{k:02d}"
        members = [cat[s] for s in g]
        info = describe(members, counts)
        sub = J.loc[g, g].values
        pairs = sub[np.triu_indices(len(g), 1)] if len(g) > 1 else np.array([])
        union = set().union(*(c[s] for s in g))
        txn_after = int(al.loc[al.scenario_no.isin(g), "txn_id"].nunique())
        # the closest other group, by its weakest link to this one (what would have to be above 50% to merge)
        best_k, best_v = None, -1.0
        for k2, g2 in enumerate(groups, 1):
            if g2 is g:
                continue
            v = float(J.loc[g, g2].values.min())
            if v > best_v:
                best_k, best_v = k2, v
        reason = info["merge_logic"]
        if len(g) > 1:
            reason += (f" Every pair overlaps {pairs.min():.0%} or more (average {pairs.mean():.0%}) on the test bank's cases.")
            thin = [s for s in g if counts[s] < MIN_CASES]
            if thin:
                reason += (" " + ", ".join(f"SCN {s}" for s in thin) + " had too few test cases to measure, so it joined"
                           " only because its limits show another member already catches everything it would.")
        if best_k is not None:
            reason += (f" Closest other group: M{best_k:02d}, whose weakest pair with this one is {best_v:.0%}"
                       " (needs above 50% to merge, so kept apart).")
        near_s, near_v = (f"M{best_k:02d}" if best_k else ""), best_v
        finals.append({"merged_id": mid, "name": f"{mid}: {info['name']}", "members": ";".join(map(str, g)),
                       "n_members": len(g), "anchor": f"SCN {info['anchor_no']}", "rule_families": info["families"],
                       "typology_id": f"T-{mid}", "typology": info["typology"], "what_it_checks": info["what_it_checks"],
                       "planted_typology": info["mule_story"], "look_alike": info["lookalike_story"],
                       "theme": "|".join(map(str, info["theme"]))})
        register.append({"merged_id": mid, "merged_name": f"{mid}: {info['name']}",
                         "originals": ", ".join(f"SCN {s}" for s in g), "n_originals": len(g),
                         "min_pair_overlap_pct": round(100 * pairs.min(), 1) if len(g) > 1 else None,
                         "avg_pair_overlap_pct": round(100 * pairs.mean(), 1) if len(g) > 1 else None,
                         "avg_pair_jaccard_pct": round(100 * JA.loc[g, g].values[np.triu_indices(len(g), 1)].mean(), 1) if len(g) > 1 else None,
                         "thin_members": ", ".join(f"SCN {s}" for s in g if counts[s] < MIN_CASES),
                         "test_alerts_before": int(sum(raw.get(s, 0) for s in g)),
                         "test_alerts_after": txn_after,
                         "test_cases_after": len(union),
                         "closest_other_group": near_s, "closest_group_weakest_pair_pct": round(100 * max(near_v, 0), 1),
                         "reason": reason})
    pr = []
    ids = list(J.index)
    for i, j in combinations(range(len(ids)), 2):
        v = J.values[i, j]
        if v > 0.30:
            pr.append({"scn_a": ids[i], "scn_b": ids[j], "overlap_pct": round(100 * v, 1),
                       "jaccard_pct": round(100 * JA.values[i, j], 1),
                       "cases_a": counts[ids[i]], "cases_b": counts[ids[j]]})
    return pd.DataFrame(finals), pd.DataFrame(register), pd.DataFrame(pr).sort_values("overlap_pct", ascending=False), groups
