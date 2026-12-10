#!/usr/bin/env python3
"""
ARGUS synthetic dataset generator.

Produces a complaint-centric synthetic cybercrime-complaint dataset —
complaints, accounts, and hop-by-hop money trails — matching the schema at
../sql/schema.sql and the Phase 1 design spec (project doc
"argus-phase1-design-spec.md", Sections 1, 2 and 4).

The defining feature this generator must produce is a FAN-IN TAIL: a small
number of "hub" accounts linked to disproportionately many complaints, with
most accounts touching exactly one. That shape — not the raw row counts —
is the entire analytical point of ARGUS (an account touching thirty
unrelated complaints isn't thirty coincidences; it's a hub).

Five typology patterns are injected, generalized from FATF/Europol-documented
mule behaviour (see the design spec, Section 2, for why these are safe to
cite publicly and where they came from):
    1. fan_in_hub               - same account recurs across many complaints
    2. rapid_passthrough         - credit followed by fast drainage
    3. dormant_reactivation       - old, quiet account suddenly active
    4. structuring                 - several sub-threshold amounts, one window
    5. device_ip_reuse               - same device/IP across unrelated accounts

NO REAL DATA. Every complaint, account, and hop here is synthetically
generated. No real complaint data or bank scenario rulebook is reproduced
here in any form — see ../../docs/DATA-GOVERNANCE.md and the design spec's Section 0.

Usage:
    python generate_dataset.py                  # writes CSVs to ../data/
    python generate_dataset.py --load-db         # also loads into Postgres
    python generate_dataset.py --seed 7          # change the reproducible seed

Domain calls below (complaint count, account pool size, hub count and
weighting, injection rates, chain-length distribution) are build-default
choices made to match the design spec and keep the output at a believable-
but-tractable demo scale. They are flagged here for the author's review/
sign-off per the project's division of labour — change the CONFIG block
and re-run to adjust any of them.
"""

import argparse
import hashlib
import os
import random
import string
from datetime import datetime, timedelta

import numpy as np
import pandas as pd

# ---------------------------------------------------------------------------
# CONFIG — the domain calls. Review and adjust before treating this as final.
# ---------------------------------------------------------------------------

N_COMPLAINTS = 800
REGULAR_ACCOUNT_POOL_SIZE = 3500     # large relative to hop volume so incidental
                                       # collisions stay rare — sharing should come
                                       # from the hub mechanic below, not pool luck
HUB_POOL_SIZE = 20                     # reserved "mule hub" accounts

# Hub accounts are drawn with Zipf-like weighting, not uniformly, so a
# handful of hubs dominate (a long-tail fan-in pattern: one hub linked to a
# small but outsized share of all complaints) while the rest of the hub pool sees
# moderate reuse. Zipf exponent: higher = more skew toward the top few hubs.
HUB_ZIPF_EXPONENT = 1.1

# Probability that a hop beyond the first routes through the hub pool
# rather than a fresh/regular account. This is what creates the fan-in
# tail — set to 0, and every complaint's chain is an isolated, disconnected
# path, which defeats the entire premise of network reconstruction.
HUB_ROUTING_RATE = 0.15

# Hop-chain length per complaint: NCRP-style cases are realistically short
# (victim -> first receiving account -> one or two layering hops -> exit).
CHAIN_LENGTH_MIN = 2
CHAIN_LENGTH_MAX = 5

# Share of REGULAR (non-hub) accounts carrying one of the four non-hub
# typologies. Spec Section 2 suggests ~15-20% combined; split evenly here.
NON_HUB_TYPOLOGY_RATE = 0.18
NON_HUB_TYPOLOGIES = [
    "rapid_passthrough",
    "dormant_reactivation",
    "structuring",
    "device_ip_reuse",
]

CHANNELS_LAYERING = ["upi", "imps", "neft"]       # mid-chain layering hops
CHANNELS_EXIT = ["card", "cash", "upi"]             # final/exit hop — cash-out leaning
CHANNEL_WEIGHTS_LAYERING = [0.5, 0.35, 0.15]
CHANNEL_WEIGHTS_EXIT = [0.4, 0.35, 0.25]

INDIAN_DISTRICTS = [
    # District-level only, per data governance — no finer geography anywhere.
    ("Tamil Nadu", "Chennai"), ("Tamil Nadu", "Coimbatore"), ("Tamil Nadu", "Madurai"),
    ("Karnataka", "Bengaluru Urban"), ("Karnataka", "Mysuru"),
    ("Telangana", "Hyderabad"), ("Andhra Pradesh", "Visakhapatnam"),
    ("Maharashtra", "Mumbai Suburban"), ("Maharashtra", "Pune"),
    ("Delhi", "New Delhi"), ("West Bengal", "Kolkata"),
    ("Gujarat", "Ahmedabad"), ("Rajasthan", "Jaipur"),
    ("Uttar Pradesh", "Lucknow"), ("Bihar", "Patna"),
    ("Kerala", "Ernakulam"), ("Assam", "Kamrup Metropolitan"),
    ("Punjab", "Ludhiana"), ("Odisha", "Khordha"), ("Madhya Pradesh", "Indore"),
]

DATE_WINDOW_DAYS = 365
WINDOW_END = datetime(2026, 10, 1)
WINDOW_START = WINDOW_END - timedelta(days=DATE_WINDOW_DAYS)

SOURCE_LABEL = "synthetic_generator_v1"
BATCH_ID = "SEED_BATCH_001"

# ---------------------------------------------------------------------------


def make_ids(prefix, n, width=6):
    return [f"{prefix}{str(i).zfill(width)}" for i in range(1, n + 1)]


def zipf_weights(n, exponent):
    ranks = np.arange(1, n + 1)
    weights = 1.0 / np.power(ranks, exponent)
    return weights / weights.sum()


def build_accounts(rng):
    """Regular pool + hub pool, each with an open_date and a bank_name mix.

    Hub accounts skew slightly older (mule infrastructure tends to be
    pre-existing, not freshly opened the same week it's used) but this is
    a soft lean, not a hard rule, so the account-age feature stays honest
    noise rather than a leak of the label.
    """
    regular_ids = make_ids("ACC", REGULAR_ACCOUNT_POOL_SIZE)
    hub_ids = make_ids("HUB", HUB_POOL_SIZE)
    all_ids = regular_ids + hub_ids

    bank_names = ["Bank A", "Bank B", "Bank C", "Bank D", "Bank E"]

    rows = []
    for acc_id in all_ids:
        is_hub = acc_id.startswith("HUB")
        if is_hub:
            open_date = WINDOW_START - timedelta(days=int(rng.integers(200, 1500)))
        else:
            open_date = WINDOW_START - timedelta(days=int(rng.integers(5, 1200)))
        rows.append({
            "account_id": acc_id,
            "bank_name": rng.choice(bank_names),
            "account_type": rng.choice(["savings", "current"], p=[0.8, 0.2]),
            "open_date": open_date.date(),
            "is_dormant_flag": False,   # recomputed by the analysis layer, not generator-set
            "risk_flags": "{}",          # recomputed by the analysis layer, not generator-set
            "first_seen_batch_id": BATCH_ID,
        })

    accounts_df = pd.DataFrame(rows)
    return accounts_df, regular_ids, hub_ids


def assign_non_hub_typologies(regular_ids, rng):
    """A subset of regular (non-hub) accounts each carry one of the four
    non-hub typologies, round-robin'd so every typology gets a usable
    demonstration sample rather than a token handful."""
    n_injected = int(round(len(regular_ids) * NON_HUB_TYPOLOGY_RATE))
    injected = rng.choice(regular_ids, size=n_injected, replace=False)
    typology_map = {}
    for i, acc_id in enumerate(injected):
        typology_map[acc_id] = NON_HUB_TYPOLOGIES[i % len(NON_HUB_TYPOLOGIES)]
    return typology_map


def random_hash(rng, n_bytes=8):
    return hashlib.sha256(bytes(rng.integers(0, 256, n_bytes).tolist())).hexdigest()[:32]


def pick_next_account(rng, regular_ids, hub_ids, hub_weights, exclude_id=None):
    if rng.random() < HUB_ROUTING_RATE:
        pool, weights = hub_ids, hub_weights
    else:
        pool, weights = regular_ids, None
    choice = rng.choice(pool, p=weights)
    # avoid a self-loop (from == to) on the same hop
    tries = 0
    while choice == exclude_id and tries < 5:
        choice = rng.choice(pool, p=weights)
        tries += 1
    return choice


STRUCTURING_CEILING = 50_000   # synthetic reporting-style ceiling; fictional, not any bank's figure
STRUCTURING_SPLIT_RANGE = (2, 3)  # sub-hops a structured hop breaks into


def build_complaints_and_hops(rng, regular_ids, hub_ids, typology_map):
    hub_weights = zipf_weights(len(hub_ids), HUB_ZIPF_EXPONENT)

    complaint_rows = []
    hop_rows = []
    device_pool = {acc: random_hash(rng) for acc in
                    rng.choice(regular_ids, size=max(1, len(regular_ids) // 12), replace=False)}

    hop_id_counter = 1
    complaint_ids = make_ids("CMP", N_COMPLAINTS)

    for complaint_id in complaint_ids:
        reported_date = WINDOW_START + timedelta(days=int(rng.integers(0, DATE_WINDOW_DAYS)))
        state, district = INDIAN_DISTRICTS[rng.integers(0, len(INDIAN_DISTRICTS))]
        chain_len = int(rng.integers(CHAIN_LENGTH_MIN, CHAIN_LENGTH_MAX + 1))

        total_lost = float(rng.uniform(5_000, 300_000))
        complaint_rows.append({
            "complaint_id": complaint_id,
            "reported_date": reported_date.date(),
            "victim_state": state,
            "victim_district": district,
            "total_amount_lost": round(total_lost, 2),
            "batch_id": BATCH_ID,
        })

        # Split total_lost unevenly across hops: a declining share at each
        # hop approximates real fund fragmentation across a mule chain.
        hop_shares = rng.dirichlet(np.ones(chain_len) * 1.5)

        prev_account = None  # hop 1's "from" is external/victim -> NULL
        txn_time = datetime.combine(reported_date.date(), datetime.min.time()) \
            + timedelta(hours=int(rng.integers(0, 20)))

        # Built unordered (no fixed hop_sequence yet) so a structured hop can
        # expand into several sub-hops without clashing with the schema's
        # UNIQUE(complaint_id, hop_sequence) constraint — sequence is assigned
        # once the full chain, sub-hops included, is known.
        local_hops = []

        for seq in range(1, chain_len + 1):
            is_last = (seq == chain_len)
            to_account = pick_next_account(rng, regular_ids, hub_ids, hub_weights,
                                            exclude_id=prev_account)
            amount = round(total_lost * hop_shares[seq - 1], 2)
            channel = (rng.choice(CHANNELS_EXIT, p=CHANNEL_WEIGHTS_EXIT) if is_last
                       else rng.choice(CHANNELS_LAYERING, p=CHANNEL_WEIGHTS_LAYERING))

            # --- non-hub typology effects on this hop ---
            # Every path advances time by at least a default delta; typology
            # cases layer their own override on top (an earlier draft let
            # device_ip_reuse/structuring skip the advance entirely, which
            # produced duplicate timestamps across consecutive hops).
            device_fp = None
            typ = typology_map.get(to_account)
            time_delta = timedelta(hours=int(rng.integers(1, 48)))   # default

            if typ == "rapid_passthrough":
                time_delta = timedelta(minutes=int(rng.integers(5, 90)))
                txn_time = txn_time + time_delta
                local_hops.append(dict(from_account_id=prev_account, to_account_id=to_account,
                                        amount=amount, channel=channel, txn_timestamp=txn_time,
                                        device_fingerprint=device_fp))

            elif typ == "dormant_reactivation":
                time_delta = timedelta(hours=int(rng.integers(1, 6)))
                txn_time = txn_time + time_delta
                local_hops.append(dict(from_account_id=prev_account, to_account_id=to_account,
                                        amount=amount, channel=channel, txn_timestamp=txn_time,
                                        device_fingerprint=device_fp))

            elif typ == "device_ip_reuse":
                device_fp = device_pool.get(to_account, random_hash(rng))
                txn_time = txn_time + time_delta
                local_hops.append(dict(from_account_id=prev_account, to_account_id=to_account,
                                        amount=amount, channel=channel, txn_timestamp=txn_time,
                                        device_fingerprint=device_fp))

            elif typ == "structuring" and not is_last:
                # Break this single hop into several sub-threshold pieces,
                # same from/to pair, minutes apart, each under the synthetic
                # ceiling, summing to the original planned amount.
                n_splits = int(rng.integers(*STRUCTURING_SPLIT_RANGE) + 1)
                raw_shares = rng.dirichlet(np.ones(n_splits))
                split_amounts = np.minimum(raw_shares * amount, STRUCTURING_CEILING * 0.97)
                # redistribute any shortfall from capping back across splits
                shortfall = amount - split_amounts.sum()
                split_amounts[-1] = max(0.0, split_amounts[-1] + shortfall)
                for s_amt in split_amounts:
                    time_delta = timedelta(minutes=int(rng.integers(10, 45)))
                    txn_time = txn_time + time_delta
                    local_hops.append(dict(from_account_id=prev_account, to_account_id=to_account,
                                            amount=round(float(s_amt), 2), channel=channel,
                                            txn_timestamp=txn_time, device_fingerprint=None))

            else:
                txn_time = txn_time + time_delta
                local_hops.append(dict(from_account_id=prev_account, to_account_id=to_account,
                                        amount=amount, channel=channel, txn_timestamp=txn_time,
                                        device_fingerprint=device_fp))

            prev_account = to_account

        for seq, h in enumerate(local_hops, start=1):
            hop_rows.append({
                "hop_id": hop_id_counter,
                "complaint_id": complaint_id,
                "hop_sequence": seq,
                "from_account_id": h["from_account_id"],
                "to_account_id": h["to_account_id"],
                "amount": h["amount"],
                "channel": h["channel"],
                "txn_timestamp": h["txn_timestamp"],
                "device_fingerprint": h["device_fingerprint"],
                "ip_address_hash": random_hash(rng),
                "batch_id": BATCH_ID,
            })
            hop_id_counter += 1

    complaints_df = pd.DataFrame(complaint_rows)
    hops_df = pd.DataFrame(hop_rows)
    return complaints_df, hops_df


def build_ingestion_batch_row(n_complaints, n_hops):
    return pd.DataFrame([{
        "batch_id": BATCH_ID,
        "loaded_at": datetime.now(),
        "source_label": SOURCE_LABEL,
        "row_count": n_complaints + n_hops,
        "dq_score": 97.5,            # placeholder — real scoring logic belongs to the analysis layer
        "maker_id": "generator",
        "checker_id": None,
        "checker_status": "pending",
        "notes": "Synthetic seed batch — generator v1",
    }])


def validate_fanin_tail(hops_df):
    """Print the top-10 accounts by distinct-complaint touch count. If the
    tail is flat (no account stands out), HUB_ROUTING_RATE or
    HUB_ZIPF_EXPONENT need adjusting before building anything downstream —
    this shape is the entire premise of ARGUS (spec Section 1)."""
    touches = pd.concat([
        hops_df[["to_account_id", "complaint_id"]].rename(columns={"to_account_id": "account_id"}),
        hops_df.dropna(subset=["from_account_id"])[["from_account_id", "complaint_id"]]
            .rename(columns={"from_account_id": "account_id"}),
    ])
    fanin = touches.groupby("account_id")["complaint_id"].nunique().sort_values(ascending=False)
    print("\nTop 10 accounts by distinct-complaint fan-in (expect a long tail, not a flat line):")
    print(fanin.head(10).to_string())
    print(f"\nAccounts touching exactly 1 complaint: {(fanin == 1).sum()} / {len(fanin)}")
    print(f"Accounts touching 2+ complaints (shared/mule-hub candidates): {(fanin >= 2).sum()}")


def load_to_postgres(accounts_df, complaints_df, hops_df, batch_df):
    try:
        import psycopg2
        from psycopg2.extras import execute_values
    except ImportError:
        print("psycopg2 not installed — skipping --load-db. "
              "pip install psycopg2-binary --break-system-packages, then re-run.")
        return

    conn = psycopg2.connect(dbname=os.environ.get("ARGUS_DB", "argus"),
                             user=os.environ.get("ARGUS_DB_USER", "postgres"))
    cur = conn.cursor()

    def insert_df(df, table, cols):
        rows = [tuple(r) for r in df[cols].itertuples(index=False, name=None)]
        execute_values(cur, f"INSERT INTO {table} ({', '.join(cols)}) VALUES %s", rows)

    insert_df(batch_df, "ingestion_batches",
              ["batch_id", "loaded_at", "source_label", "row_count", "dq_score",
               "maker_id", "checker_id", "checker_status", "notes"])
    insert_df(accounts_df, "accounts",
              ["account_id", "bank_name", "account_type", "open_date",
               "is_dormant_flag", "risk_flags", "first_seen_batch_id"])
    insert_df(complaints_df, "complaints",
              ["complaint_id", "reported_date", "victim_state", "victim_district",
               "total_amount_lost", "batch_id"])
    insert_df(hops_df.drop(columns=["hop_id"]), "complaint_hops",
              ["complaint_id", "hop_sequence", "from_account_id", "to_account_id",
               "amount", "channel", "txn_timestamp", "device_fingerprint",
               "ip_address_hash", "batch_id"])

    conn.commit()
    cur.close()
    conn.close()
    print("Loaded into Postgres.")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--load-db", action="store_true")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    rng = np.random.default_rng(args.seed)
    random.seed(args.seed)

    accounts_df, regular_ids, hub_ids = build_accounts(rng)
    typology_map = assign_non_hub_typologies(regular_ids, rng)
    complaints_df, hops_df = build_complaints_and_hops(rng, regular_ids, hub_ids, typology_map)
    batch_df = build_ingestion_batch_row(len(complaints_df), len(hops_df))

    out_dir = os.path.join(os.path.dirname(__file__), "..", "data")
    os.makedirs(out_dir, exist_ok=True)
    accounts_df.to_csv(os.path.join(out_dir, "accounts.csv"), index=False)
    complaints_df.to_csv(os.path.join(out_dir, "complaints.csv"), index=False)
    hops_df.to_csv(os.path.join(out_dir, "complaint_hops.csv"), index=False)
    batch_df.to_csv(os.path.join(out_dir, "ingestion_batches.csv"), index=False)

    print(f"Wrote {len(accounts_df)} accounts, {len(complaints_df)} complaints, "
          f"{len(hops_df)} hops to {os.path.abspath(out_dir)}")

    validate_fanin_tail(hops_df)

    if args.load_db:
        load_to_postgres(accounts_df, complaints_df, hops_df, batch_df)


if __name__ == "__main__":
    main()
