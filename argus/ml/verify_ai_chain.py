"""
ARGUS Phase 8 - check that no AI run record, score or review was changed
or deleted after it was written.

Run from the argus/ml folder:
    python verify_ai_chain.py

Two checks:
1. The chain: every link's hash is recomputed from the one before it.
2. The content: each scoring run's stored scores, and the latest reviews of
   each scoring run, are fingerprinted again and compared with the link.
"""
import json
import sys

import pandas as pd

import ml_common as mc


def main():
    conn = mc.connect()
    ok, msg = mc.chain_verify(conn)
    print(msg)
    links = pd.read_sql("SELECT * FROM ai_audit_chain ORDER BY log_id", conn)
    runs = pd.read_sql("SELECT run_id, run_kind, model_file_sha256, source, results_json "
                       "FROM ai_model_runs", conn)
    bad = []
    for r in links[links["event_type"].isin(["train", "promote"])].itertuples():
        stored = runs.loc[runs["run_id"] == r.run_id, "model_file_sha256"]
        if stored.empty or stored.iloc[0] != r.content_sha:
            bad.append(f"{r.event_type} run {r.run_id}: model fingerprint differs")
    for r in links[links["event_type"].isin(["drift", "compare"])].itertuples():
        stored = runs.loc[runs["run_id"] == r.run_id, "results_json"]
        if stored.empty or mc.sha256_text(json.dumps(json.loads(stored.iloc[0]), sort_keys=True,
                                                     default=str)) != r.content_sha:
            bad.append(f"{r.event_type} run {r.run_id}: stored results changed")
    for r in links[links["event_type"] == "score"].itertuples():
        if mc.scores_content_sha(conn, r.run_id) != r.content_sha:
            bad.append(f"score run {r.run_id}: stored scores changed")
    rev = links[links["event_type"] == "review"].merge(runs, on="run_id")
    rev["score_run"] = rev["source"].str.extract(r"\(scores ([A-Z_0-9]+)\)")[0]
    for r in rev.sort_values("log_id").groupby("score_run").tail(1).itertuples():
        if mc.reviews_content_sha(conn, r.score_run) != r.content_sha:
            bad.append(f"reviews of {r.score_run}: changed after the last recording")
    for b in bad:
        print("PROBLEM -", b)
    conn.close()
    if ok and not bad:
        print("Content checks passed: models, scores, reviews, drift checks and comparisons match "
              "what was recorded.")
    else:
        sys.exit(1)


if __name__ == "__main__":
    main()
