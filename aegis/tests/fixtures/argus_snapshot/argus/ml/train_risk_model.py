"""
ARGUS Phase 8 - train the AI mule risk score.

Run from the argus/ml folder:
    python train_risk_model.py                      (approved batches in the database)
    python train_risk_model.py --feedback           (also learn from analyst decisions)
    python train_risk_model.py --files a.xlsx b.xlsx --profiles accounts.xlsx
                                                    (files only, nothing stored)

What it does, step by step:
1. Reads the NCRP rows (approved batches only, unless --include-pending) and,
   in version 2, the approved account profiles (opening date, contact
   changes, dormant reactivation, shared device / mobile / IP).
2. Applies YOUR label rule (config/ai_risk_settings.csv) to mark confirmed mules.
   With --feedback, an analyst's decision overrides the rule for that account:
   "Deeper investigation" counts as a mule, "Closed at analyst review" as genuine.
3. Works out the signals for every account.
4. Fits a logistic regression: it learns how much each signal separates the
   confirmed mules from the rest.
5. Saves the model as a plain JSON file you can open in Notepad
   (ml/models/<version>.json), with a picture of the training data inside it
   for the drift check.
   - If there is no current model yet, it becomes the current model.
   - Otherwise it is saved as the CHALLENGER (ml/models/challenger.json).
     It is used only after compare_models.py shows it is better and a second
     person approves the switch.
6. Writes a run record (who, when, which data, which settings) to
   ml/models/run_log.csv and, in database mode, to ai_model_runs plus a link
   in the AI hash chain.

It prints the weights in plain words, so you can check that each one makes
sense before you use the model.
"""
import argparse
import json
import shutil
import warnings

import pandas as pd

import ml_common as mc
from ml_common import ai

warnings.filterwarnings("ignore", category=FutureWarning)
CHALLENGER = mc.MODELS_DIR / "challenger.json"


def main():
    p = argparse.ArgumentParser(description="Train the ARGUS AI mule risk score.")
    p.add_argument("--files", nargs="*", help="Dump files to train on instead of the database")
    p.add_argument("--profiles", help="Account profile file (with --files)")
    p.add_argument("--no-profiles", action="store_true", help="Train on money behaviour only (version 1)")
    p.add_argument("--feedback", action="store_true",
                   help="Also learn from the analysts' recorded decisions (database)")
    p.add_argument("--feedback-files", nargs="*",
                   help="Analyst outcome CSVs (ai_review_outcomes_*.csv) to learn from, in file mode")
    p.add_argument("--include-pending", action="store_true",
                   help="Also use batches not yet approved (never for a model you will use)")
    p.add_argument("--hold-back-days", type=int, default=0,
                   help="Leave out the newest N days so compare_models.py can test on them "
                        "(the monthly routine uses 84)")
    p.add_argument("--run-by", default="surojit")
    args = p.parse_args()

    s = ai.load_settings()
    rows, source, conn = mc.get_rows(args)
    if args.hold_back_days:
        cut = rows["complaint_date"].max() - pd.Timedelta(days=args.hold_back_days)
        rows = rows[rows["complaint_date"] <= cut]
        source += f" (held back the {args.hold_back_days} days after {cut.date()})"
        print(f"Held back complaints after {cut.date()} for testing.")
    profiles, prof_source = mc.get_profiles(args, conn)
    feedback = None
    if args.feedback_files:
        feedback = mc.feedback_from_files(args.feedback_files)
    elif args.feedback and conn is not None:
        feedback = mc.feedback_from_db(conn)
    feat, y, info = ai.training_set(rows, s, profiles, feedback)
    info["profiles"] = prof_source
    print(f"Training data: {info['accounts']} accounts, {info['data_from']} to {info['data_to']}, "
          f"from {source}")
    print(f"Account profiles: {prof_source} ({info['with_profile']} of the accounts have one)")
    print(f"Your label rule confirms {info['confirmed_by_rule']} of them as mules "
          f"({info['confirmed_by_rule'] / max(info['accounts'], 1) * 100:.1f}%).")
    if "feedback_used" in info:
        print(f"Analyst decisions used: {info['feedback_used']} "
              f"({info['feedback_mules']} deeper investigation, "
              f"{info['feedback_used'] - info['feedback_mules']} closed)")
    if int(y.sum()) < 30 or len(y) - int(y.sum()) < 30:
        raise SystemExit("Stopped: fewer than 30 accounts on one side. The model would learn noise. "
                         "Load more weeks of data first.")

    model = ai.train(feat, y)
    version = ai.model_version(model)
    run_id = mc.new_run_id("train")
    train_scores = ai.score(model, feat)["score"]
    model.update({"model_version": version, "trained_run_id": run_id,
                  "training_source": source, "profiles_source": prof_source,
                  "data_from": info["data_from"], "data_to": info["data_to"],
                  "feedback_used": info.get("feedback_used", 0),
                  "label_rule": {k: s[k] for k in ("label_hub_min_complaints",
                                                   "label_layer1_min_complaints",
                                                   "label_min_hubs_linked")},
                  "intended_use": "Lead generation for human review of accounts not yet confirmed "
                                  "by the label rule. Never to freeze, debit-freeze or exit an "
                                  "account on its own.",
                  "data": "Synthetic data only in the repository.",
                  "reference": ai.drift_reference(model, feat[y == 0], train_scores[y == 0],
                                                  rows["fraud_type"].dropna().unique())})
    mc.MODELS_DIR.mkdir(exist_ok=True)
    path = mc.MODELS_DIR / f"{version}.json"
    path.write_text(json.dumps(model, indent=2), encoding="utf-8")
    sha = mc.sha256_file(path)

    if mc.CURRENT_MODEL.exists():
        shutil.copyfile(path, CHALLENGER)
        role = "challenger"
        print(f"\nModel {version} saved as the CHALLENGER (challenger.json).")
        print("The current model is unchanged. Next: python compare_models.py")
    else:
        shutil.copyfile(path, mc.CURRENT_MODEL)
        role = "current"
        print(f"\nModel {version} saved as the current model (current_model.json): "
              "there was none before.")
    print("\nWhat the model learned (biggest effect first):")
    for r in ai.weights_table(model).itertuples():
        print(f"  {r.weight:+.2f}  {r.direction:17}  {r.meaning}")
    print("A positive weight means: the more of this, the higher the score.")

    info["saved_as"] = role
    record = {"run_id": run_id, "run_kind": "train", "model_version": version,
              "model_file_sha256": sha, "source": source, "data_from": info["data_from"],
              "data_to": info["data_to"], "settings": s, "results": info, "run_by": args.run_by}
    mc.append_local_log(record)
    if conn is not None:
        mc.write_run(conn, record, sha)
        conn.commit()
        conn.close()
        print(f"Run {run_id} recorded in ai_model_runs.")
    else:
        print(f"Run {run_id} recorded in ml/models/run_log.csv (file mode: no database).")


if __name__ == "__main__":
    main()
