"""THEMIS Phase 1: checks on the loaded database.

Run by load_phase1.py after every load, or on its own:
    python checks/check_phase1_db.py

Each check prints PASS, FAIL or INFO. INFO lines are findings the design
expects (for example the two planted coverage gaps), not errors.
Synthetic data only.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "load"))

REQUIRED = {  # parameters each logic template needs
    "CUM_SUB_CEILING": ["amount_threshold", "window_days", "min_count", "per_txn_floor", "per_txn_ceiling"],
    "PASS_THROUGH": ["amount_threshold", "window_hours", "ratio_pct"],
    "FAN_IN": ["amount_threshold", "window_days", "min_counterparties"],
    "FAN_IN_CASHOUT": ["amount_threshold", "window_days", "min_counterparties", "ratio_pct"],
    "DORMANT_REACTIVATION": ["amount_threshold", "window_days", "dormancy_days"],
    "DORMANT_PASS_OUT": ["amount_threshold", "window_days", "dormancy_days", "ratio_pct"],
    "BAND_HUGGING": ["window_days", "min_count", "ref_limit", "band_low_pct"],
    "PROFILE_DEVIATION": ["amount_threshold", "ratio_pct"],
    "NEW_ACCOUNT_INFLOW": ["amount_threshold", "window_days"],
}
EXPECTED_GAPS = {"STR-B3", "THG-B3"}


def one(cur, sql, *args):
    cur.execute(sql, args)
    return cur.fetchone()[0]


def run_checks(conn, manifest: dict | None = None):
    cur = conn.cursor()
    out = []

    def add(name, ok, detail, info=False):
        out.append({"check": name, "result": "INFO" if info else ("PASS" if ok else "FAIL"), "detail": detail})

    if manifest:
        for table, file in [("accounts", "accounts.csv"), ("transactions", "transactions.csv"),
                            ("labels", "labels.csv"), ("label_txns", "label_txns.csv"),
                            ("report_periods", "report_periods.csv")]:
            n = one(cur, f"SELECT count(*) FROM {table}")
            add(f"rows {table}", n == manifest["rows"][file], f"{n} in table, {manifest['rows'][file]} in file")

    n_acc = one(cur, "SELECT count(*) FROM accounts")
    add("accounts 500-1000", 500 <= n_acc <= 1000, f"{n_acc} accounts")
    cur.execute("SELECT a.segment, count(*), s.share_pct FROM accounts a JOIN segments s ON s.segment_code = a.segment "
                "GROUP BY a.segment, s.share_pct ORDER BY 1")
    for seg, n, share in cur.fetchall():
        got = 100.0 * n / n_acc
        add(f"segment mix {seg}", abs(got - float(share)) <= 1.0, f"{got:.1f}% vs planned {share}%")

    add("no transaction outside the window",
        one(cur, "SELECT count(*) FROM transactions WHERE ts < '2025-07-01' OR ts >= '2026-07-01'") == 0, "window 2025-07-01 to 2026-06-30")
    add("no transaction before account opening",
        one(cur, "SELECT count(*) FROM transactions t JOIN accounts a USING (account_id) WHERE t.ts::date < a.open_date") == 0, "")
    add("new-to-bank accounts open inside the window",
        one(cur, "SELECT count(*) FROM accounts WHERE segment = 'NTB' AND open_date < '2025-07-01'") == 0, "")
    add("every account has a label row",
        one(cur, "SELECT count(*) FROM accounts a LEFT JOIN labels l USING (account_id) WHERE l.account_id IS NULL") == 0, "")

    prev = one(cur, "SELECT avg(is_true_positive)::float FROM labels")
    add("true-positive prevalence 5-12%", 0.05 <= prev <= 0.12, f"{100 * prev:.1f}% of accounts")
    cur.execute("SELECT typology_code, count(*) FROM labels WHERE is_true_positive = 1 GROUP BY 1 ORDER BY 1")
    per_typ = dict(cur.fetchall())
    add("positives in all 5 typologies", len(per_typ) == 5 and min(per_typ.values()) >= 8, json.dumps(per_typ))
    cur.execute("SELECT target_scenario, count(*) FROM labels WHERE band = 'btl' GROUP BY 1 ORDER BY 1")
    btl = dict(cur.fetchall())
    add("planted below-the-line cases", sum(btl.values()) >= 30, json.dumps(btl))

    cur.execute("SELECT * FROM scenarios ORDER BY scenario_id")
    cols = [d[0] for d in cur.description]
    bad = []
    for r in cur.fetchall():
        row = dict(zip(cols, r))
        missing = [p for p in REQUIRED[row["logic_template"]] if row[p] is None]
        if missing or row[row["primary_param"]] is None:
            bad.append(f"{row['scenario_id']}: {missing or row['primary_param']}")
    add("every scenario has the parameters its template needs", not bad, "; ".join(bad) or "all scenarios complete")
    n_sc = one(cur, "SELECT count(*) FROM scenarios")
    add("rulebook 10-15 scenarios", 10 <= n_sc <= 15, f"{n_sc} scenarios")

    cur.execute("SELECT b.behaviour_code FROM typology_behaviours b LEFT JOIN scenarios s USING (behaviour_code) "
                "WHERE s.scenario_id IS NULL ORDER BY 1")
    gaps = {r[0] for r in cur.fetchall()}
    add("uncovered behaviours are only the two planted gaps", gaps == EXPECTED_GAPS, ", ".join(sorted(gaps)))
    add("planted gaps (for Phase 3 to find)", True, ", ".join(sorted(gaps)), info=True)
    add("alerts table empty until Phase 2", one(cur, "SELECT count(*) FROM alerts") == 0, "")
    return out


def print_checks(results):
    for r in results:
        print(f"  {r['result']:4s}  {r['check']}" + (f"  ({r['detail']})" if r["detail"] else ""))
    fails = sum(r["result"] == "FAIL" for r in results)
    print(f"\n{len(results)} checks, {fails} failed.")
    return fails


if __name__ == "__main__":
    from load_phase1 import connect, read_env
    conn = connect(read_env())
    sys.exit(1 if print_checks(run_checks(conn)) else 0)
