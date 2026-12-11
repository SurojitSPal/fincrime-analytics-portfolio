"""
ARGUS Phase 8 v2 - champion / challenger: should the new model replace the current one?

Run from the argus/ml folder, after train_risk_model.py has saved a challenger:
    python compare_models.py                                (database)
    python compare_models.py --promote --approved-by NAME   (replace the current model)
    python compare_models.py --files a.xlsx b.xlsx c.xlsx --profiles accounts.xlsx \
        --truth truth.csv --as-of 2026-05-10                (synthetic test, nothing stored)

The champion is ml/models/current_model.json; the challenger is
ml/models/challenger.json. Both score THE SAME accounts:
  - accounts whose first complaint came after both models' training data ended
    and on or before the --as-of date (default: 6 weeks after training ended,
    and at least 6 weeks before the newest complaint, so every account has had
    6 weeks for its outcome to show). So train the challenger with
    --hold-back-days 84: the newest 12 weeks are left out of its training,
    6 to score in and 6 for outcomes to show;
  - only accounts your label rule had NOT confirmed by the --as-of date
    (the ones the model is there for).
The outcome for each account, best evidence first (an account either model
sends to an analyst that has none of these yet is set aside for both models
and listed in reports/ai_compare_<run>_to_review.xlsx (fill it in like a
review queue and record it with record_reviews.py); if that is more than 1
in 10 of the flagged accounts, there is no decision until analysts review them):
  1. --truth file (synthetic answer key), if given;
  2. the analyst's decision: deeper investigation = mule, closed = genuine;
  3. confirmed by your label rule on all data up to today = mule;
  4. otherwise: genuine, as far as we know so far.
Then the rule in config/ai_risk_settings.csv decides (challenger_min_gain_pts):
the challenger must meet the false-flag cap and the precision mark, must not
fail any pass mark the champion meets, and must catch at least 1 point more
mules (or as many, with at least 1 point fewer false flags).

--promote replaces the current model only if the challenger wins, and only
with --approved-by naming a second person (not the person running it). The old
model is kept as ml/models/retired_<version>.json. Every comparison and every
promotion is stored in ai_model_runs with a link in ai_audit_chain.

Writes reports/ai_compare_<run>.md.
"""
import argparse
import json
import shutil
import sys
import warnings
from datetime import date, timedelta

import pandas as pd

import ml_common as mc
from ml_common import ai

warnings.filterwarnings("ignore", category=UserWarning)
CHALLENGER = mc.MODELS_DIR / "challenger.json"


def outcomes(rows, keys, s, truth=None, feedback=None):
    """account_key, true_mule, evidence: one row per account in keys."""
    out = pd.DataFrame({"account_key": sorted(keys)})
    if truth is not None:
        t = truth.set_index("account_key")["true_mule"]
        out["true_mule"] = out["account_key"].map(t)
        out["evidence"] = "answer key (synthetic)"
        return out.dropna(subset=["true_mule"])
    rule = ai.label_rule(rows, s)
    later = set(rule.loc[rule["confirmed"], "account_key"])
    out["true_mule"] = out["account_key"].isin(later).astype(int)
    out["evidence"] = out["true_mule"].map({1: "confirmed later by the label rule",
                                            0: "no sign of mule activity so far"})
    if feedback is not None and len(feedback):
        fb = feedback.set_index("account_key")["decision"]
        dec = out["account_key"].map(fb)
        deeper = dec.str.startswith("Deeper", na=False)
        closed = dec.str.startswith("Closed", na=False)
        out.loc[deeper, ["true_mule", "evidence"]] = [1, "analyst: deeper investigation"]
        out.loc[closed, ["true_mule", "evidence"]] = [0, "analyst: closed"]
    return out


def line(res, s):
    ok = ai.passes(res, s)
    m = lambda v: "PASS" if v else "FAIL"
    return (f"{res['recall_pct']}% {m(ok['recall'])} | {res['false_flag_pct']}% {m(ok['false_flags'])} "
            f"| {res['precision_pct']}% {m(ok['precision'])} | {res['flagged']}")


def main():
    p = argparse.ArgumentParser(description="Compare the challenger model with the current one.")
    p.add_argument("--files", nargs="*", help="Dump files instead of the database")
    p.add_argument("--profiles", help="Account profile file (with --files)")
    p.add_argument("--no-profiles", action="store_true")
    p.add_argument("--truth", help="Synthetic answer key (account_number,true_mule,...)")
    p.add_argument("--as-of", help="Score as on this date (YYYY-MM-DD)")
    p.add_argument("--champion", default=str(mc.CURRENT_MODEL))
    p.add_argument("--challenger", default=str(CHALLENGER))
    p.add_argument("--promote", action="store_true", help="Replace the current model if it wins")
    p.add_argument("--approved-by", help="Second person approving the promotion")
    p.add_argument("--run-by", default="surojit")
    args = p.parse_args()

    if args.promote and (not args.approved_by or args.approved_by.strip().lower()
                         == args.run_by.strip().lower()):
        sys.exit("Stopped: --promote needs --approved-by with a second person's name "
                 "(not the person running it).")
    s = ai.load_settings()
    champ, champ_path = mc.load_model(args.champion)
    chall, chall_path = mc.load_model(args.challenger)
    rows, source, conn = mc.get_rows(args)
    profiles, prof_source = mc.get_profiles(args, conn)

    newest = rows["complaint_date"].max()
    trained_to = max(pd.Timestamp(champ.get("data_to") or "1900-01-01"),
                     pd.Timestamp(chall.get("data_to") or "1900-01-01"))
    as_of = (pd.Timestamp(args.as_of) if args.as_of
             else min(trained_to + timedelta(days=42), newest - timedelta(days=42)))
    first = rows.groupby("account_key")["complaint_date"].min()
    window = set(first[(first > trained_to) & (first <= as_of)].index)
    then = rows[rows["complaint_date"] <= as_of]
    feat, _ = ai.unconfirmed(then, s, profiles)
    feat = feat[feat["account_key"].isin(window)].reset_index(drop=True)
    if feat.empty:
        sys.exit(f"No accounts to compare on: none first appeared between {trained_to.date()} "
                 f"(end of training) and {as_of.date()}. Train the challenger with "
                 "--hold-back-days 84 so the newest 12 weeks are left for this test.")

    truth = None
    if args.truth:
        import load_ncrp_dump as loader
        key = mc.hash_key()
        t = pd.read_csv(args.truth, dtype={"account_number": str})
        t["account_key"] = [loader.fingerprint(key, a) for a in t["account_number"]]
        truth = t[["account_key", "true_mule"]]
    feedback = mc.feedback_from_db(conn) if conn is not None else None
    out = outcomes(rows, feat["account_key"], s, truth, feedback)

    # Both models are measured as they would run: score plus your link rule.
    sc_champ = ai.apply_link_rule(ai.score(champ, feat), feat, s)
    sc_chall = ai.apply_link_rule(ai.score(chall, feat), feat, s)
    run_id = mc.new_run_id("compare")
    # A flagged account with no outcome yet cannot count as a false flag or a
    # catch: it is set aside, for BOTH models, and listed for analyst review.
    line_ = s["band_analyst_from"]
    flagged = (set(sc_champ.loc[ai.sent_to_analyst(sc_champ, s), "account_key"])
               | set(sc_chall.loc[ai.sent_to_analyst(sc_chall, s), "account_key"]))
    unknown = out[(out["evidence"] == "no sign of mule activity so far")
                  & out["account_key"].isin(flagged)]
    out = out[~out["account_key"].isin(unknown["account_key"])]
    r_champ = ai.evaluate(sc_champ, out, s)
    r_chall = ai.evaluate(sc_chall, out, s)
    wins, why = ai.challenger_wins(r_champ, r_chall, s)
    too_many = len(unknown) > 0.10 * max(len(flagged), 1)
    if too_many:
        wins, why = False, (f"not decided yet: {len(unknown)} of the {len(flagged)} flagged accounts "
                            "have no outcome. Analysts review them first (the _to_review.xlsx file), then run "
                            "this again")
    if len(unknown):
        mc.REPORTS_DIR.mkdir(exist_ok=True)
        todo = feat[feat["account_key"].isin(unknown["account_key"])][["account_key", "account_last4"]]
        todo = todo.merge(sc_champ[["account_key", "score"]].rename(columns={"score": "current_score"}),
                          on="account_key").merge(
            sc_chall[["account_key", "score"]].rename(columns={"score": "challenger_score"}),
            on="account_key")
        # Same layout as a review queue, so record_reviews.py can read it back.
        sheet = pd.DataFrame({"score_run_id": run_id, "account_ref": todo["account_key"].str[:8],
                              "account_last4": todo["account_last4"],
                              "account_key": todo["account_key"],
                              "why_in_queue": "Champion/challenger check: no outcome yet",
                              "current_score": todo["current_score"],
                              "challenger_score": todo["challenger_score"]})
        checklist = ai.load_checklist()
        for c in checklist["check_id"]:
            sheet[c] = ""
        sheet["analyst_id"] = ""
        sheet["note"] = ""
        with pd.ExcelWriter(mc.REPORTS_DIR / f"ai_compare_{run_id}_to_review.xlsx") as xw:
            sheet.to_excel(xw, sheet_name="Queue", index=False)
            checklist.to_excel(xw, sheet_name="Checklist", index=False)
    ev = out["evidence"].value_counts().to_dict()

    report = f"""# Champion / challenger comparison {run_id}

Data: {source}. Profiles: {prof_source}.
Accounts compared: {r_champ['accounts']} not confirmed by your rule, first seen between {trained_to.date()} and {as_of.date()} ({r_champ['mules']} mules, {r_champ['genuine']} genuine by the evidence below).
Evidence used: {', '.join(f'{k}: {v}' for k, v in ev.items())}.
{f"Flagged by either model but no outcome yet: {len(unknown)}, set aside for both and listed in ai_compare_{run_id}_to_review.xlsx." if len(unknown) else "Every flagged account has an outcome."}

| Model | Mules caught (pass {s['pass_min_recall_pct']:g}%) | False flags (cap {s['pass_max_false_flag_pct']:g}%) | Alerts real (pass {s['pass_min_alert_precision_pct']:g}%) | Sent to analyst |
|---|---|---|---|---|
| Current: {champ['model_version']} | {line(r_champ, s)} |
| Challenger: {chall['model_version']} | {line(r_chall, s)} |

**Decision by your rule:** {'the challenger wins' if wins else 'keep the current model'}: {why}.
"""
    if wins and not args.promote:
        report += ("\nTo switch, a second person approves and you run:\n"
                   "    python compare_models.py --promote --approved-by <their name>\n")
    if args.truth is None:
        report += ("\nNote: \"genuine\" means no sign of mule activity so far. Some may still turn "
                   "out to be mules, so treat small differences with care.\n")
    print(report)
    mc.REPORTS_DIR.mkdir(exist_ok=True)
    path = mc.REPORTS_DIR / f"ai_compare_{run_id}.md"
    path.write_text(report, encoding="utf-8")
    print(f"Wrote {path.name}")

    results = {"champion": champ["model_version"], "challenger": chall["model_version"],
               "champion_result": r_champ, "challenger_result": r_chall,
               "challenger_wins": wins, "reason": why, "as_of": str(as_of.date()), "evidence": ev,
               "no_outcome_yet": int(len(unknown))}
    record = {"run_id": run_id, "run_kind": "compare", "model_version": chall["model_version"],
              "model_file_sha256": mc.sha256_file(chall_path), "source": source,
              "data_from": str(rows["complaint_date"].min().date()), "data_to": str(newest.date()),
              "settings": s, "results": results, "run_by": args.run_by}
    if args.truth is None or conn is not None:
        mc.append_local_log(record)
    if conn is not None:
        mc.write_run(conn, record, mc.sha256_text(json.dumps(results, sort_keys=True, default=str)))
        conn.commit()

    if args.promote:
        if not wins:
            print("Not promoted: the challenger does not win by your rule. The current model stays.")
        else:
            retired = mc.MODELS_DIR / f"retired_{champ['model_version']}.json"
            shutil.copyfile(champ_path, retired)
            shutil.copyfile(chall_path, mc.CURRENT_MODEL)
            chall_path.unlink()
            prom = {"run_id": mc.new_run_id("promote"), "run_kind": "promote",
                    "model_version": chall["model_version"],
                    "model_file_sha256": mc.sha256_file(mc.CURRENT_MODEL), "source": run_id,
                    "data_from": None, "data_to": None, "settings": s,
                    "results": {"replaced": champ["model_version"], "approved_by": args.approved_by,
                                "comparison_run": run_id, "reason": why},
                    "run_by": args.run_by}
            mc.append_local_log(prom)
            if conn is not None:
                mc.write_run(conn, prom, prom["model_file_sha256"])
                conn.commit()
            print(f"Promoted {chall['model_version']} to current_model.json, approved by "
                  f"{args.approved_by}. The old model is kept as {retired.name}.")
    if conn is not None:
        conn.close()


if __name__ == "__main__":
    main()
