"""
ARGUS Phase 8 v2 - monthly drift check: is new data still like the data the model learned from?

Run from the argus/ml folder, once a month (after that month's dumps are approved):
    python drift_check.py                     (database: complaints of the last 30 days)
    python drift_check.py --days 60
    python drift_check.py --files new.xlsx --profiles accounts.xlsx   (nothing stored)

For each signal, and for the score itself, it compares the new accounts with
the training accounts your rule had not confirmed, saved inside the current model file, using the Population
Stability Index (PSI), the usual measure in model risk management:
    under 0.10           Stable
    0.10 to under 0.25   Watch: note it, check again next month
    0.25 and above       Act:   retrain with the latest data and run
                                compare_models.py
It also flags any fraud type that was not in the training data and now makes
up 5% or more of complaints. The lines come from config/ai_risk_settings.csv.

Writes reports/ai_drift_<run>.md and .csv; in database mode also a 'drift'
run in ai_model_runs and a link in ai_audit_chain.
"""
import argparse
import json
import warnings
from datetime import timedelta

import ml_common as mc
from ml_common import ai

warnings.filterwarnings("ignore", category=UserWarning)


def main():
    p = argparse.ArgumentParser(description="Monthly drift check for the AI risk score.")
    p.add_argument("--files", nargs="*", help="Dump files instead of the database")
    p.add_argument("--profiles", help="Account profile file (with --files)")
    p.add_argument("--no-profiles", action="store_true")
    p.add_argument("--days", type=int, default=30, help="How many recent days to check")
    p.add_argument("--model", default=str(mc.CURRENT_MODEL))
    p.add_argument("--run-by", default="surojit")
    args = p.parse_args()

    s = ai.load_settings()
    model, model_path = mc.load_model(args.model)
    rows, source, conn = mc.get_rows(args)
    profiles, prof_source = mc.get_profiles(args, conn)
    start = rows["complaint_date"].max() - timedelta(days=args.days)
    last = rows.groupby("account_key")["complaint_date"].max()
    recent = set(last[last > start].index)       # accounts with a complaint in the window
    feat, _ = ai.unconfirmed(rows, s, profiles)
    feat = feat[feat["account_key"].isin(recent)].reset_index(drop=True)
    if len(feat) < 30:
        raise SystemExit(f"Only {len(feat)} account(s) in the last {args.days} days: too few "
                         "for a fair check. Try --days 60.")
    scores = ai.score(model, feat)["score"]
    new_rows = rows[rows["complaint_date"] > start]
    types = new_rows.drop_duplicates("ack_no")["fraud_type"].value_counts().to_dict()
    table = ai.drift_check(model, feat, scores, types, s)

    run_id = mc.new_run_id("drift")
    worst = "Act" if (table["status"] == "Act").any() else (
        "Watch" if (table["status"] == "Watch").any() else "Stable")
    advice = {"Stable": "Nothing to do. Check again next month.",
              "Watch": "Note the Watch items and check again next month.",
              "Act": "Retrain with the latest data (train_risk_model.py --feedback), then run "
                     "compare_models.py. Until then, keep using the current model."}[worst]
    report = f"""# Drift check {run_id}

Model: {model['model_version']} (trained on {model.get('data_from')} to {model.get('data_to')}).
Accounts checked: {len(feat)} with a complaint in the last {args.days} days, not confirmed by your rule. Data: {source}. Profiles: {prof_source}.

**Overall: {worst}.** {advice}

{table.to_markdown(index=False)}

PSI under {s['drift_psi_watch']:g} = Stable; {s['drift_psi_watch']:g} to {s['drift_psi_act']:g} = Watch; {s['drift_psi_act']:g} and above = Act.
A shift in the score or a signal is not a fault by itself: new accounts are often earlier in their story than the training accounts. It is a prompt to retrain and compare.
"""
    print(report)
    mc.REPORTS_DIR.mkdir(exist_ok=True)
    (mc.REPORTS_DIR / f"ai_drift_{run_id}.md").write_text(report, encoding="utf-8")
    table.to_csv(mc.REPORTS_DIR / f"ai_drift_{run_id}.csv", index=False)
    print(f"Wrote ai_drift_{run_id}.md and .csv")

    results = {"overall": worst, "accounts": len(feat), "days": args.days,
               "items": table[["what", "psi", "status"]].to_dict("records")}
    record = {"run_id": run_id, "run_kind": "drift", "model_version": model["model_version"],
              "model_file_sha256": mc.sha256_file(model_path), "source": source,
              "data_from": str(start.date()), "data_to": str(rows["complaint_date"].max().date()),
              "settings": s, "results": results, "run_by": args.run_by}
    mc.append_local_log(record)
    if conn is not None:
        mc.write_run(conn, record, mc.sha256_text(json.dumps(results, sort_keys=True, default=str)))
        conn.commit()
        conn.close()


if __name__ == "__main__":
    main()
