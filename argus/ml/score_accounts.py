"""
ARGUS Phase 8 - score accounts with the AI mule risk score (stage 1).

Run from the argus/ml folder, after each new dump is loaded and approved:
    python score_accounts.py                         (database)
    python score_accounts.py --files a.xlsx b.xlsx   (dump files, nothing stored)

What it does, step by step:
1. Reads the NCRP rows and applies your label rule. Version 2: also reads the
   approved account profiles (or --profiles file) for the profile signals.
2. Accounts the rule already confirms are listed as "Rule-confirmed": they go
   to investigation on the rule alone. The model is not needed for them.
3. Every other account gets a 0-100 score from the current model, with the
   signals that raised it and the one that lowered it, and a band:
       under 40   Cleared   (a small random sample goes to a quality check)
       40 to 59   Watchlist (scored again when new data arrives)
       60 to 79   Analyst review
       80 and up  Priority (same-day review)
   The lines come from config/ai_risk_settings.csv.
   Your link rule: an account that shares a device, mobile number or IP with
   2 or more confirmed mules goes to Analyst review whatever its score
   (setting link_rule_min_confirmed; 0 switches it off).
4. The Phase 7 watchlist (rule) score is worked out with its default cut-offs
   and kept beside the AI score, so the two can be compared.
5. Writes:
     reports/ai_scores_<run>.csv          every account, score, band, reasons
     reports/ai_review_queue_<run>.xlsx   the accounts an analyst must review,
                                          with the stage-2 checklist columns
   and, in database mode, ai_model_runs + ai_risk_scores + a chain link.

A score opens a review. It never freezes an account.
"""
import argparse
import json
import warnings

import pandas as pd

import ml_common as mc
from ml_common import ai, na

warnings.filterwarnings("ignore", category=UserWarning)

RULE_BAND = "Rule-confirmed: investigate"
QUEUE_BANDS = ("Priority (same day)", "Analyst review")


def watchlist_scores(rows):
    """Phase 7 watchlist score with the page's starting values (0-6 points)."""
    sig = na.account_signals(rows)
    wl = na.watchlist(sig, 5, 2, 3, 1, 0, 2, 3, 1)
    return wl.set_index("account_key")["score"]


def build_scores(rows, model, s, run_id, profiles=None):
    feat, rule = ai.unconfirmed(rows, s, profiles)
    scored = ai.apply_link_rule(ai.score(model, feat), feat, s)
    scored = scored.merge(feat[["account_key", "complaints", "layer1_complaints"]], on="account_key")
    scored["band"] = scored["score"].map(lambda v: ai.band(v, s))
    # Your link rule: below the analyst line but sharing a device, mobile or IP
    # with confirmed mules -> analyst review all the same.
    low = scored["link_rule"] & (scored["score"] < s["band_analyst_from"])
    scored.loc[low, "band"] = "Analyst review"
    qa = ai.qa_sample(scored, s, seed=run_id)
    scored["qa_sample"] = scored.index.isin(qa)
    scored["rule_status"] = "Not confirmed"
    scored["rule_reasons"] = ""

    conf = rule[rule["confirmed"]].copy()
    last4 = rows.dropna(subset=["account_key"]).groupby("account_key")["account_last4"].first()
    conf = pd.DataFrame({
        "account_key": conf["account_key"], "account_last4": conf["account_key"].map(last4),
        "probability": None, "score": None, "raised_by": "", "lowered_by": "",
        "complaints": conf["complaints"], "layer1_complaints": conf["layer1_complaints"],
        "band": RULE_BAND, "qa_sample": False, "rule_status": "Confirmed by label rule",
        "rule_reasons": conf["rule_reasons"]})
    out = pd.concat([conf, scored], ignore_index=True)
    out["watchlist_score"] = out["account_key"].map(watchlist_scores(rows)).fillna(0).astype(int)
    out["ref"] = out["account_key"].str[:8]
    order = {b: i for i, b in enumerate([RULE_BAND] + ai.BAND_ORDER)}
    out["_o"] = out["band"].map(order)
    out = out.sort_values(["_o", "score"], ascending=[True, False]).drop(columns="_o")
    return out.reset_index(drop=True)


def write_queue(out, run_id, path):
    checklist = ai.load_checklist()
    q = out[out["band"].isin(QUEUE_BANDS) | out["qa_sample"]].copy()
    q["why_in_queue"] = q["band"].where(~q["qa_sample"], "Quality check of a cleared account")
    by_link = q["link_rule"].fillna(False).astype(bool) & (q["score"] < ai.load_settings()["band_analyst_from"])
    q.loc[by_link, "why_in_queue"] = "Analyst review (link rule: shares device, mobile or IP with confirmed mules)"
    sheet = pd.DataFrame({
        "score_run_id": run_id, "account_ref": q["ref"], "account_last4": q["account_last4"],
        "account_key": q["account_key"], "why_in_queue": q["why_in_queue"], "score": q["score"],
        "raised_by": q["raised_by"], "lowered_by": q["lowered_by"], "complaints": q["complaints"],
        "watchlist_score": q["watchlist_score"]})
    for c in checklist["check_id"]:
        sheet[c] = ""
    sheet["analyst_id"] = ""
    sheet["note"] = ""
    with pd.ExcelWriter(path) as xw:
        sheet.to_excel(xw, sheet_name="Queue", index=False)
        guide = checklist.copy()
        guide.loc[len(guide)] = ["", "", "Put Y in each check column that is true. Fill analyst_id. "
                                 "A note is required when you close an account."]
        guide.to_excel(xw, sheet_name="Checklist", index=False)
    return len(sheet)


def main():
    p = argparse.ArgumentParser(description="Score accounts with the ARGUS AI risk score.")
    p.add_argument("--files", nargs="*", help="Dump files to score instead of the database")
    p.add_argument("--profiles", help="Account profile file (with --files)")
    p.add_argument("--no-profiles", action="store_true")
    p.add_argument("--include-pending", action="store_true")
    p.add_argument("--model", default=str(mc.CURRENT_MODEL))
    p.add_argument("--run-by", default="surojit")
    args = p.parse_args()

    s = ai.load_settings()
    model, model_path = mc.load_model(args.model)
    rows, source, conn = mc.get_rows(args)
    profiles, prof_source = mc.get_profiles(args, conn)
    if profiles is None and any(n in ai.PROFILE_SIGNALS for n in model["features"]):
        print("Note: no account profiles found, so the profile signals count as neutral.")
    run_id = mc.new_run_id("score")
    out = build_scores(rows, model, s, run_id, profiles)

    mc.REPORTS_DIR.mkdir(exist_ok=True)
    csv_path = mc.REPORTS_DIR / f"ai_scores_{run_id}.csv"
    out.drop(columns=["account_key"]).to_csv(csv_path, index=False)
    queue_path = mc.REPORTS_DIR / f"ai_review_queue_{run_id}.xlsx"
    n_queue = write_queue(out, run_id, queue_path)

    counts = out["band"].value_counts()
    print(f"Scored with model {model['model_version']} on {source}; profiles: {prof_source}")
    print(f"Accounts: {len(out)}")
    for b in [RULE_BAND] + ai.BAND_ORDER:
        print(f"  {b:30} {int(counts.get(b, 0))}")
    print(f"  Quality-check sample of cleared accounts: {int(out['qa_sample'].sum())}")
    print(f"Wrote {csv_path.name} and {queue_path.name} ({n_queue} accounts for analysts)")

    results = {b: int(counts.get(b, 0)) for b in [RULE_BAND] + ai.BAND_ORDER}
    results["qa_sample"] = int(out["qa_sample"].sum())
    record = {"run_id": run_id, "run_kind": "score", "model_version": model["model_version"],
              "model_file_sha256": mc.sha256_file(model_path), "source": source,
              "data_from": str(rows["complaint_date"].min().date()),
              "data_to": str(rows["complaint_date"].max().date()),
              "settings": s, "results": results, "run_by": args.run_by}
    mc.append_local_log(record)
    if conn is not None:
        cur = conn.cursor()
        cur.execute(
            "INSERT INTO ai_model_runs (run_id, run_kind, model_version, model_file_sha256, source, "
            "data_from, data_to, settings_json, results_json, run_by) "
            "VALUES (%s, 'score', %s, %s, %s, %s, %s, %s, %s, %s)",
            (run_id, record["model_version"], record["model_file_sha256"], source[:200],
             record["data_from"], record["data_to"], json.dumps(s),
             json.dumps(results), args.run_by))
        from psycopg2.extras import execute_values
        vals = [(run_id, r.account_key, r.account_last4,
                 None if pd.isna(r.complaints) else int(r.complaints),
                 None if pd.isna(r.layer1_complaints) else int(r.layer1_complaints),
                 r.rule_status, r.rule_reasons or None,
                 None if pd.isna(r.score) else int(r.score), r.band, bool(r.qa_sample),
                 r.raised_by or None, r.lowered_by or None, int(r.watchlist_score))
                for r in out.itertuples()]
        execute_values(cur, "INSERT INTO ai_risk_scores (run_id, account_key, account_last4, "
                       "complaints, layer1_complaints, rule_status, rule_reasons, score, band, "
                       "qa_sample, raised_by, lowered_by, watchlist_score) VALUES %s", vals)
        conn.commit()
        mc.chain_append(cur, "score", run_id, mc.scores_content_sha(conn, run_id))
        conn.commit()
        conn.close()
        print(f"Run {run_id} stored in ai_model_runs and ai_risk_scores.")


if __name__ == "__main__":
    main()
