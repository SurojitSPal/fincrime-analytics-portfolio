"""
ARGUS Phase 8 - record the analysts' reviews (stage 2).

Run from the argus/ml folder, after analysts have filled in a review queue:
    python record_reviews.py "..\\reports\\ai_review_queue_SCORE_20261211193000.xlsx"

How a row is read:
- analyst_id filled in      -> the row is a finished review. Blank -> skipped.
- C1 to C5                  -> Y (or Yes, 1, True) means the check is true.
- rating                    -> points of the ticked checks / all points, as a %.
                               With 5 checks of 20 points: 3 ticks = 60%.
- decision                  -> rating at or above analyst_escalate_from (60)
                               = "Deeper investigation"; below = "Closed at
                               analyst review".
- A closed account must have a note saying why. A row without one is
  listed and not recorded, so nobody closes an account silently.

Writes reports/ai_review_outcomes_<score run>.csv and, in database mode
(when that scoring run is in the database), ai_analyst_reviews plus a link in
the AI hash chain.
"""
import argparse
import json
import sys
from pathlib import Path

import pandas as pd

import ml_common as mc
from ml_common import ai

YES = {"y", "yes", "1", "true", "x", "✓"}


def read_reviews(path, s, checklist):
    q = pd.read_excel(path, sheet_name="Queue", dtype=str).fillna("")
    done, problems = [], []
    for r in q.to_dict("records"):
        if not r["analyst_id"].strip():
            continue
        ticks = {c: r.get(c, "").strip().lower() in YES for c in checklist["check_id"]}
        pct, decision = ai.analyst_rating(ticks, checklist, s)
        if decision.startswith("Closed") and not r["note"].strip():
            problems.append(f"{r['account_ref']}: closed at {pct}% but no note. Add why, then run again.")
            continue
        done.append({"score_run_id": r["score_run_id"], "account_ref": r["account_ref"],
                     "account_key": r["account_key"], "analyst_id": r["analyst_id"].strip(),
                     "checks_ticked": ",".join(c for c, t in ticks.items() if t),
                     "rating_pct": pct, "decision": decision, "note": r["note"].strip()})
    return pd.DataFrame(done), problems


def main():
    p = argparse.ArgumentParser(description="Record stage-2 analyst reviews.")
    p.add_argument("queue_file")
    p.add_argument("--no-db", action="store_true", help="Only write the outcomes CSV")
    p.add_argument("--run-by", default="surojit")
    args = p.parse_args()

    s = ai.load_settings()
    checklist = ai.load_checklist()
    reviews, problems = read_reviews(args.queue_file, s, checklist)
    for msg in problems:
        print("NOT RECORDED -", msg)
    if reviews.empty:
        sys.exit("No finished reviews found (fill analyst_id on each reviewed row).")
    run_ids = reviews["score_run_id"].unique()
    if len(run_ids) != 1:
        sys.exit("The file mixes reviews from more than one scoring run. Use one queue file at a time.")
    score_run = run_ids[0]

    out = mc.REPORTS_DIR / f"ai_review_outcomes_{score_run}.csv"
    reviews.drop(columns=["account_key"]).to_csv(out, index=False)
    print(f"{len(reviews)} review(s): "
          + ", ".join(f"{k} {v}" for k, v in reviews["decision"].value_counts().items()))
    print(f"Wrote {out.name}")

    if args.no_db:
        return
    conn = mc.connect()
    cur = conn.cursor()
    cur.execute("SELECT model_version, model_file_sha256 FROM ai_model_runs WHERE run_id = %s",
                (score_run,))
    found = cur.fetchone()
    if not found:
        print(f"Scoring run {score_run} is not in the database (it was a --files run). "
              "Outcomes kept in the CSV only.")
        return
    new = 0
    for r in reviews.itertuples():
        cur.execute("INSERT INTO ai_analyst_reviews (score_run_id, account_key, analyst_id, "
                    "checks_ticked, rating_pct, decision, note) VALUES (%s, %s, %s, %s, %s, %s, %s) "
                    "ON CONFLICT (score_run_id, account_key) DO NOTHING",
                    (score_run, r.account_key, r.analyst_id, r.checks_ticked, r.rating_pct,
                     r.decision, r.note or None))
        new += cur.rowcount
    if new < len(reviews):
        print(f"{len(reviews) - new} review(s) were already recorded and were not changed.")
    if new == 0:
        conn.rollback()
        conn.close()
        print("Nothing new to store.")
        return
    run_id = mc.new_run_id("review")
    cur.execute("INSERT INTO ai_model_runs (run_id, run_kind, model_version, model_file_sha256, "
                "source, settings_json, results_json, run_by) VALUES (%s, 'review', %s, %s, %s, %s, %s, %s)",
                (run_id, found[0], found[1], f"{Path(args.queue_file).name} (scores {score_run})"[:200],
                 json.dumps({k: s[k] for k in ("analyst_escalate_from",)}),
                 json.dumps({"recorded": new}), args.run_by))
    conn.commit()
    mc.chain_append(cur, "review", run_id, mc.reviews_content_sha(conn, score_run))
    conn.commit()
    conn.close()
    print(f"{new} new review(s) stored in ai_analyst_reviews.")


if __name__ == "__main__":
    main()
