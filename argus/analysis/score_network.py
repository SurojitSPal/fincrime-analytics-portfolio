import os
import sys
import math
import hashlib
from bisect import bisect_left
from datetime import datetime
from collections import defaultdict
from pathlib import Path

from dotenv import load_dotenv
import psycopg2
from psycopg2.extras import Json
import networkx as nx

# Phase 5: the audit chain lives in ONE shared module (argus/governance).
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from governance import audit_chain

load_dotenv()

DB_CONFIG = {
    "host": os.getenv("DB_HOST"),
    "port": os.getenv("DB_PORT"),
    "dbname": os.getenv("DB_NAME"),
    "user": os.getenv("DB_USER"),
    "password": os.getenv("DB_PASSWORD"),
}
# DOMAIN CALL (2026-11-29): a device/IP links accounts only if seen in this many different complaints
MIN_COMPLAINTS_FOR_DEVICE_LINK = 2
# Domain calls locked 2026-11-15 — see Build Tracker
FAN_IN_WEIGHT = 0.4
COMPLAINT_WEIGHT = 0.4
VELOCITY_WEIGHT = 0.2
HUB_SCORE_THRESHOLD = 70
HUB_COMPLAINT_THRESHOLD = 5
# phase3_v4 (2026-12-30): each signal is scored on a FIXED scale, not stretched across the batch.
# The old min-max scaling gave the busiest account in any file 100 points, so in a small file an
# account with 2 complaints could score 80. Now a value at or above its cap earns the full points,
# and the same account gets the same score whatever else is in the file.
FAN_IN_CAP = 20               # unique senders for full fan-in points
COMPLAINT_CAP = 20            # distinct complaints for full complaint points
SPEED_CAP_SECONDS = 7 * 86400 # a pass-through slower than 7 days earns no speed points

# phase3_v3 = Phase 5 change set, shipped as ONE version bump (not two):
#   (a) only APPROVED batches enter a run (maker-checker now gates scoring);
#   (b) "fastest drain" pairs a credit with a debit of the SAME complaint
#       (the old method paired it with any later debit of the account, in any
#       complaint, so on hourly timestamps a busy hub got a coincidental 0 seconds).
# phase3_v4 = fixed-scale signals (see FAN_IN_CAP above); weights, cut-offs and drain rule unchanged.
METHOD_VERSION = "phase3_v4"
DRAIN_SCOPE = "same_complaint"


def get_connection():
    return psycopg2.connect(**DB_CONFIG)


def fetch_approved_batch_ids(conn):
    cur = conn.cursor()
    cur.execute(
        "SELECT batch_id FROM ingestion_batches WHERE checker_status = 'approved' ORDER BY loaded_at, batch_id"
    )
    rows = cur.fetchall()
    cur.close()
    return [r[0] for r in rows]


def fetch_accounts(conn, batch_ids):
    # Accounts first seen in an approved batch, PLUS any account named by an approved
    # hop (an account first seen in a still-pending batch can be referenced by an
    # approved hop; leaving it out would silently drop it from the run).
    cur = conn.cursor()
    cur.execute(
        """
        SELECT account_id FROM accounts WHERE first_seen_batch_id = ANY(%s)
        UNION
        SELECT from_account_id FROM complaint_hops WHERE batch_id = ANY(%s) AND from_account_id IS NOT NULL
        UNION
        SELECT to_account_id FROM complaint_hops WHERE batch_id = ANY(%s) AND to_account_id IS NOT NULL
        ORDER BY 1
        """,
        (batch_ids, batch_ids, batch_ids),
    )
    rows = cur.fetchall()
    cur.close()
    return [r[0] for r in rows]


def fetch_complaint_hops(conn, batch_ids):
    cur = conn.cursor()
    cur.execute(
        """
        SELECT hop_id, complaint_id, from_account_id, to_account_id,
               amount, channel, txn_timestamp, device_fingerprint, ip_address_hash
        FROM complaint_hops
        WHERE batch_id = ANY(%s)
        """,
        (batch_ids,),
    )
    rows = cur.fetchall()
    cur.close()
    return rows
def build_money_graph(account_ids, hops):
    G = nx.MultiDiGraph()
    G.add_node("EXTERNAL_SOURCE")
    G.add_node("EXTERNAL_SINK")
    for account_id in account_ids:
        G.add_node(account_id)

    for hop in hops:
        hop_id, complaint_id, from_id, to_id, amount, channel, ts, device, ip = hop
        source = from_id if from_id is not None else "EXTERNAL_SOURCE"
        target = to_id if to_id is not None else "EXTERNAL_SINK"
        G.add_edge(
            source, target,
            hop_id=hop_id, complaint_id=complaint_id,
            amount=amount, channel=channel, txn_timestamp=ts,
        )
    return G
def compute_fan_in_metrics(account_ids, hops, G):
    fan_in_total_hops = defaultdict(int)
    complaints_touched = defaultdict(set)

    for hop in hops:
        hop_id, complaint_id, from_id, to_id, amount, channel, ts, device, ip = hop
        if to_id is not None:
            fan_in_total_hops[to_id] += 1
            complaints_touched[to_id].add(complaint_id)
        if from_id is not None:
            complaints_touched[from_id].add(complaint_id)

    fan_in_unique_count = {}
    for account_id in account_ids:
        fan_in_unique_count[account_id] = len(list(G.predecessors(account_id)))

    distinct_complaint_count = {
        account_id: len(complaints_touched.get(account_id, set()))
        for account_id in account_ids
    }

    return fan_in_total_hops, fan_in_unique_count, distinct_complaint_count
def compute_velocity_metrics(account_ids, hops):
    """Fastest drain per account = the smallest gap between money arriving in an
    account and the SAME complaint's money leaving it.

    Phase 5 fix (phase3_v3). The Phase 3 version paired each credit with the next
    debit of the account in ANY complaint. Timestamps in this data are mostly on
    the hour, so a busy hub (64 complaints) regularly had a credit from one
    complaint and a debit from a different, unrelated complaint at the same
    instant: a 0-second "drain" that no single victim's money ever made. Pairing
    inside one complaint removes those coincidences and measures what the signal
    is meant to measure: pass-through of the same money trail.
    """
    credits_by_complaint = defaultdict(lambda: defaultdict(list))   # complaint -> account -> [ts]
    debits_by_complaint = defaultdict(lambda: defaultdict(list))
    for hop in hops:
        hop_id, complaint_id, from_id, to_id, amount, channel, ts, device, ip = hop
        if to_id is not None:
            credits_by_complaint[complaint_id][to_id].append(ts)
        if from_id is not None:
            debits_by_complaint[complaint_id][from_id].append(ts)

    best = {}
    for complaint_id, per_account in credits_by_complaint.items():
        for account_id, credit_times in per_account.items():
            debit_times = sorted(debits_by_complaint[complaint_id].get(account_id, []))
            if not debit_times:
                continue
            for c in credit_times:
                # first debit at or after this credit (binary search on a sorted list)
                i = bisect_left(debit_times, c)
                if i < len(debit_times):
                    gap = (debit_times[i] - c).total_seconds()
                    if account_id not in best or gap < best[account_id]:
                        best[account_id] = gap

    return {account_id: best.get(account_id) for account_id in account_ids}


def compute_velocity_metrics_any_complaint(account_ids, hops):
    """The Phase 3 method, kept ONLY to measure what the fix changed. Not scored."""
    credit_times = defaultdict(list)
    debit_times = defaultdict(list)
    for hop in hops:
        hop_id, complaint_id, from_id, to_id, amount, channel, ts, device, ip = hop
        if to_id is not None:
            credit_times[to_id].append(ts)
        if from_id is not None:
            debit_times[from_id].append(ts)

    out = {}
    for account_id in account_ids:
        credits = sorted(credit_times.get(account_id, []))
        debits = sorted(debit_times.get(account_id, []))
        best_gap = None
        if credits and debits:
            d_idx = 0
            for c in credits:
                while d_idx < len(debits) and debits[d_idx] < c:
                    d_idx += 1
                if d_idx < len(debits):
                    gap = (debits[d_idx] - c).total_seconds()
                    if best_gap is None or gap < best_gap:
                        best_gap = gap
        out[account_id] = best_gap
    return out
import pandas as pd


def compute_scores(account_ids, fan_in_unique_count, distinct_complaint_count, min_drain_seconds):
    df = pd.DataFrame({
        "account_id": account_ids,
        "fan_in_unique_count": [fan_in_unique_count[a] for a in account_ids],
        "distinct_complaint_count": [distinct_complaint_count[a] for a in account_ids],
        "min_drain_seconds": [min_drain_seconds[a] for a in account_ids],
    })

    # no measured pass-through = no speed evidence = 0 speed points (fixed scale, not the batch's slowest)
    df["min_drain_seconds_filled"] = df["min_drain_seconds"].fillna(SPEED_CAP_SECONDS)

    def log1p_fixed(series, cap, invert=False):
        """0 to 100 on a fixed log scale: log1p(x) / log1p(cap), capped at 100. Does not depend on the batch."""
        top = math.log1p(cap)
        scaled = series.apply(lambda x: min(math.log1p(max(float(x), 0.0)) / top, 1.0) * 100)
        return (100 - scaled) if invert else scaled

    df["fan_in_percentile"] = log1p_fixed(df["fan_in_unique_count"], FAN_IN_CAP)
    df["distinct_complaint_percentile"] = log1p_fixed(df["distinct_complaint_count"], COMPLAINT_CAP)
    # velocity: SMALL min_drain_seconds = fast drain = should score HIGH, so invert
    df["velocity_percentile"] = log1p_fixed(df["min_drain_seconds_filled"], SPEED_CAP_SECONDS, invert=True)

    df["mule_hub_score"] = (
        FAN_IN_WEIGHT * df["fan_in_percentile"]
        + COMPLAINT_WEIGHT * df["distinct_complaint_percentile"]
        + VELOCITY_WEIGHT * df["velocity_percentile"]
    )

    df["is_hub"] = (
        (df["mule_hub_score"] >= HUB_SCORE_THRESHOLD)
        | (df["distinct_complaint_count"] >= HUB_COMPLAINT_THRESHOLD)
    )

    return df
def build_device_graph(account_ids, hops):
    device_groups = defaultdict(set)
    ip_groups = defaultdict(set)
    device_complaints = defaultdict(set)
    ip_complaints = defaultdict(set)

    for hop in hops:
        hop_id, complaint_id, from_id, to_id, amount, channel, ts, device, ip = hop
        accounts_on_hop = [a for a in (from_id, to_id) if a is not None]
        if device is not None:
            device_groups[device].update(accounts_on_hop)
            device_complaints[device].add(complaint_id)
        if ip is not None:
            ip_groups[ip].update(accounts_on_hop)
            ip_complaints[ip].add(complaint_id)

    G = nx.Graph()
    for account_id in account_ids:
        G.add_node(account_id)

    for group_dict, complaint_dict in (
        (device_groups, device_complaints),
        (ip_groups, ip_complaints),
    ):
        for key, accounts in group_dict.items():
            if len(complaint_dict[key]) < MIN_COMPLAINTS_FOR_DEVICE_LINK:
                continue
            accounts = list(accounts)
            if len(accounts) < 2:
                continue
            first = accounts[0]
            for other in accounts[1:]:
                G.add_edge(first, other)

    return G


def compute_device_clusters(account_ids, G_device):
    device_cluster_id = {}
    device_cluster_size = {}

    cluster_counter = 0
    for component in nx.connected_components(G_device):
        if len(component) < 2:
            continue  # a lone account isn't a "cluster"
        cluster_counter += 1
        cluster_id = f"DEVCLUST_{cluster_counter:04d}"
        for account_id in component:
            device_cluster_id[account_id] = cluster_id
            device_cluster_size[account_id] = len(component)

    for account_id in account_ids:
        device_cluster_id.setdefault(account_id, None)
        device_cluster_size.setdefault(account_id, 0)

    return device_cluster_id, device_cluster_size
def benford_check(hops):
    amounts = [hop[4] for hop in hops if hop[4] is not None and hop[4] > 0]

    observed_counts = defaultdict(int)
    for amount in amounts:
        first_digit = int(str(amount).lstrip("0.")[0])
        observed_counts[first_digit] += 1

    n = len(amounts)
    chi_square_stat = 0.0
    mad_total = 0.0

    for d in range(1, 10):
        expected_pct = math.log10(1 + 1 / d)
        expected_count = expected_pct * n
        observed_count = observed_counts.get(d, 0)
        observed_pct = observed_count / n

        chi_square_stat += ((observed_count - expected_count) ** 2) / expected_count
        mad_total += abs(observed_pct - expected_pct)

    mad_score = mad_total / 9

    if mad_score <= 0.006:
        conformity_level = "close"
    elif mad_score <= 0.012:
        conformity_level = "acceptable"
    elif mad_score <= 0.015:
        conformity_level = "marginal"
    else:
        conformity_level = "nonconformity"

    return {
        "sample_size": n,
        "chi_square_stat": chi_square_stat,
        "mad_score": mad_score,
        "conformity_level": conformity_level,
        "flagged": conformity_level == "nonconformity",
    }
def run_parameters(batch_ids):
    """Everything that shaped this run, stored on run_manifest.params so the run can
    be reproduced and a report can quote it without hardcoding numbers."""
    with open(__file__, "rb") as f:
        code_sha256 = hashlib.sha256(f.read()).hexdigest()
    return {
        "method_version": METHOD_VERSION,
        "drain_scope": DRAIN_SCOPE,
        "fan_in_weight": FAN_IN_WEIGHT,
        "complaint_weight": COMPLAINT_WEIGHT,
        "velocity_weight": VELOCITY_WEIGHT,
        "fan_in_cap": FAN_IN_CAP,
        "complaint_cap": COMPLAINT_CAP,
        "speed_cap_seconds": SPEED_CAP_SECONDS,
        "hub_score_threshold": HUB_SCORE_THRESHOLD,
        "hub_complaint_threshold": HUB_COMPLAINT_THRESHOLD,
        "min_complaints_for_device_link": MIN_COMPLAINTS_FOR_DEVICE_LINK,
        "approved_batches": batch_ids,
        "scorer_code_sha256": code_sha256,
    }


def main():
    conn = get_connection()
    cur = conn.cursor()

    # Phase 5 gate: only batches a checker has APPROVED enter a run.
    approved_batches = fetch_approved_batch_ids(conn)
    if not approved_batches:
        conn.rollback()
        conn.close()
        print("No approved batches: nothing to score.")
        print("Approve a batch first:   python governance/review_batch.py list")
        sys.exit(1)
    print(f"Approved batches in this run: {len(approved_batches)}")

    cur.execute(
        """
        INSERT INTO run_manifest (run_timestamp, batches_included, accounts_scored, hubs_identified, method_version, params)
        VALUES (%s, %s, %s, %s, %s, %s)
        RETURNING run_id
        """,
        (datetime.now(), approved_batches, 0, 0, METHOD_VERSION, Json(run_parameters(approved_batches))),
    )
    run_id = cur.fetchone()[0]
    print(f"Opened run {run_id}")

    account_ids = fetch_accounts(conn, approved_batches)
    hops = fetch_complaint_hops(conn, approved_batches)

    G_money = build_money_graph(account_ids, hops)
    fan_in_total_hops, fan_in_unique_count, distinct_complaint_count = compute_fan_in_metrics(account_ids, hops, G_money)
    min_drain_seconds = compute_velocity_metrics(account_ids, hops)

    # Evidence for the Phase 3 Q6 finding: how many accounts' fastest drain the
    # same-complaint rule changed compared with the old any-complaint pairing.
    legacy_drain = compute_velocity_metrics_any_complaint(account_ids, hops)
    changed = [a for a in account_ids if legacy_drain[a] != min_drain_seconds[a]]
    print(f"Fastest-drain accounts changed by the same-complaint rule: {len(changed)} "
          f"{changed[:6]}")
    scores_df = compute_scores(account_ids, fan_in_unique_count, distinct_complaint_count, min_drain_seconds)

    G_device = build_device_graph(account_ids, hops)
    device_cluster_id, device_cluster_size = compute_device_clusters(account_ids, G_device)

    for row in scores_df.itertuples():
        cur.execute(
            """
            INSERT INTO account_scores
                (run_id, account_id, fan_in_unique_count, fan_in_total_hops, distinct_complaint_count,
                 min_drain_seconds, mule_hub_score, is_hub, device_cluster_id, device_cluster_size)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                run_id, row.account_id, row.fan_in_unique_count,
                fan_in_total_hops.get(row.account_id, 0), row.distinct_complaint_count,
                row.min_drain_seconds, row.mule_hub_score, bool(row.is_hub),
                device_cluster_id.get(row.account_id), device_cluster_size.get(row.account_id, 0),
            ),
        )

    benford = benford_check(hops)
    cur.execute(
        """
        INSERT INTO benford_results (run_id, scope, sample_size, chi_square_stat, mad_score, conformity_level, flagged)
        VALUES (%s, %s, %s, %s, %s, %s, %s)
        """,
        (run_id, "all_hop_amounts_first_digit", benford["sample_size"], benford["chi_square_stat"],
         benford["mad_score"], benford["conformity_level"], benford["flagged"]),
    )

    accounts_scored = len(account_ids)
    hubs_identified = int(scores_df["is_hub"].sum())

    cur.execute(
        "UPDATE run_manifest SET accounts_scored = %s, hubs_identified = %s WHERE run_id = %s",
        (accounts_scored, hubs_identified, run_id),
    )

    # Phase 5: the recompute is itself an audit event, committed with the run.
    event = audit_chain.append_event(
        cur, "recompute", run_id=run_id, actor="score_network",
        detail=f"method={METHOD_VERSION}; batches={len(approved_batches)}; hubs={hubs_identified}",
        row_count=accounts_scored,
    )
    print(f"audit_log #{event['log_id']}: recompute recorded for run {run_id}")

    conn.commit()
    cur.close()
    conn.close()

    print(f"accounts_scored: {accounts_scored}, hubs_identified: {hubs_identified}")
    print(f"Benford: {benford['conformity_level']} (MAD={benford['mad_score']:.5f}, n={benford['sample_size']})")
    debug_accounts = ["HUB000001", "HUB000002", "HUB000003", "HUB000004", "HUB000011"]
    debug_df = scores_df[scores_df["account_id"].isin(debug_accounts)]
    print(debug_df[["account_id", "fan_in_unique_count", "distinct_complaint_count", "min_drain_seconds",
                     "fan_in_percentile", "distinct_complaint_percentile", "velocity_percentile", "mule_hub_score"]])
    top10 = scores_df.sort_values("mule_hub_score", ascending=False).head(10)
    print(top10[["account_id", "fan_in_unique_count", "distinct_complaint_count", "mule_hub_score", "is_hub"]])


if __name__ == "__main__":
    main()