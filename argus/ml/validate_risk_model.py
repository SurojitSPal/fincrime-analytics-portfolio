"""
ARGUS Phase 8 - validate the AI risk score against the synthetic answer key.

Run from the argus/ml folder (synthetic data only: real data has no answer key):
    python validate_risk_model.py

It uses the files from generator/generate_ml_data.py:
    batch A (weeks 1-12)     -> train
    batch B (weeks 13-18)    -> test 1 (held back)
    batch C (weeks 19-24)    -> test 2 (held back)
    synthetic_ml_accounts    -> account profiles (version 2)
    synthetic_ml_truth.csv   -> the answer key (which accounts are really mules)

What it checks, in order:
1. Version 1 (money behaviour only) and version 2 (plus account profiles and
   fraud type), both trained on batch A, on the accounts that FIRST appear
   in each test batch, so no tested account was seen in training.
2. Champion / challenger: does version 2 beat version 1 by your rule?
3. Analyst feedback: analysts review the test-1 queue (simulated from the
   answer key, with 1 in 10 decisions wrong on purpose); the model is
   retrained on A + B with and without those decisions and tested on C.
4. Drift: how far batches B and C have moved from the training data.
Every result is checked against the pass marks in config/ai_risk_settings.csv.
It saves nothing over the models in ml/models/.

Writes ml/validation/validation_report.md, threshold_table.csv, summary.json.
"""
import argparse
import json
import random
import warnings
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

import ml_common as mc
from ml_common import ai, na

warnings.filterwarnings("ignore")
DATA = mc.ARGUS_DIR / "data"
OUT = mc.ML_DIR / "validation"


def load(paths, groups):
    rows, _ = mc.rows_from_files(paths)
    r = ai.prepare(rows, groups)
    return r[r["complaint_date"].notna()]


def pct(a, b):
    return round(a / b * 100, 1) if b else None


def mark(ok):
    return "PASS" if ok else "FAIL"


def overall(flagged, truth_new):
    t = truth_new.assign(flag=truth_new["account_key"].isin(flagged))
    m, c = t["true_mule"] == 1, t["true_mule"] == 0
    return {"recall_pct": pct((t.flag & m).sum(), m.sum()),
            "false_flag_pct": pct((t.flag & c).sum(), c.sum()),
            "precision_pct": pct((t.flag & m).sum(), t.flag.sum())}


class Test:
    """One test batch: its new accounts, the rule's view, and the features."""

    def __init__(self, name, paths, earlier, seen, groups, s, profiles, truth):
        self.name = name
        self.rows = load(earlier + paths, groups)
        rule = ai.label_rule(self.rows, s)
        self.conf = set(rule.loc[rule["confirmed"], "account_key"])
        self.active = set(load(paths, groups)["account_key"].dropna())
        self.new = (self.active
                    - set(load(earlier, groups)["account_key"].dropna()) - seen)
        f_v1, _ = ai.unconfirmed(self.rows, s)
        f_v2, _ = ai.unconfirmed(self.rows, s, profiles)
        self.feat_active = f_v2[f_v2["account_key"].isin(self.active)].reset_index(drop=True)
        self.feat = {"v1": f_v1[f_v1["account_key"].isin(self.new)].reset_index(drop=True),
                     "v2": f_v2[f_v2["account_key"].isin(self.new)].reset_index(drop=True)}
        self.truth_new = truth[truth["account_key"].isin(self.new)]
        self.s, self.truth = s, truth

    def run(self, model, which, link=False):
        sc = ai.score(model, self.feat[which])
        if link:
            sc = ai.apply_link_rule(sc, self.feat[which], self.s)
        res = ai.evaluate(sc, self.truth, self.s)
        whole = overall((self.conf & self.new) | set(sc.loc[ai.sent_to_analyst(sc, self.s), "account_key"]),
                        self.truth_new)
        return sc, res, whole


def results_table(rows, s):
    lines = ["| Version | Mules caught (pass 85%) | False flags (cap 2%) | Alerts real (pass 33.3%) "
             "| Rule + model: caught | Rule + model: false flags |", "|---|---|---|---|---|---|"]
    for label, res, whole in rows:
        ok = ai.passes(res, s)
        lines.append(f"| {label} | {res['recall_pct']}% {mark(ok['recall'])} | "
                     f"{res['false_flag_pct']}% {mark(ok['false_flags'])} | "
                     f"{res['precision_pct']}% {mark(ok['precision'])} | "
                     f"{whole['recall_pct']}% | {whole['false_flag_pct']}% |")
    return "\n".join(lines)


def examples(sc, feat, truth, s, n_good=2):
    m = sc.merge(truth, on="account_key").merge(feat, on=["account_key", "account_last4"])
    out = []
    sent = ai.sent_to_analyst(m, s)
    silent = m[(m.true_mule == 1) & (m.pass_through == 0) & (m.share_cashed == 0) & sent]
    for label, pick in (("Mule sent to analyst", m[(m.true_mule == 1) & sent]
                         .sort_values("score", ascending=False).head(n_good)),
                        ("Mule with no money movement, now caught", silent.head(1)),
                        ("Genuine account sent to analyst (false flag)",
                         m[(m.true_mule == 0) & sent].head(1)),
                        ("Mule still missed", m[(m.true_mule == 1) & ~sent].head(1))):
        for r in pick.itertuples():
            out.append(f"- **{label}** (ref {r.account_key[:8]}, really: {r.true_role}): score "
                       f"{r.score}. Raised by: {r.raised_by or 'nothing'}. "
                       f"Lowered by: {r.lowered_by or 'nothing'}.")
    return "\n".join(out)


def simulate_reviews(sc, truth, s, seed=7, wrong=0.10):
    """Analysts review the queue (score at the analyst line, plus the random
    quality sample). Decisions come from the answer key, with 1 in 10 wrong."""
    rnd = random.Random(seed)
    sc = sc.assign(band=sc["score"].map(lambda v: ai.band(v, s)))
    qa = set(ai.qa_sample(sc, s, seed=f"sim{seed}"))
    q = sc[ai.sent_to_analyst(sc, s) | sc.index.isin(qa)].merge(truth, on="account_key")
    dec = []
    for r in q.itertuples():
        is_mule = bool(r.true_mule) if rnd.random() >= wrong else not bool(r.true_mule)
        dec.append("Deeper investigation" if is_mule else "Closed at analyst review")
    return pd.DataFrame({"account_key": q["account_key"], "decision": dec})


def main():
    p = argparse.ArgumentParser(description="Validate the AI risk score on synthetic data.")
    p.add_argument("--train", nargs="*", default=[str(DATA / "synthetic_ml_batch_A.xlsx")])
    p.add_argument("--test1", nargs="*", default=[str(DATA / "synthetic_ml_batch_B.xlsx")])
    p.add_argument("--test2", nargs="*", default=[str(DATA / "synthetic_ml_batch_C.xlsx")])
    p.add_argument("--profiles", default=str(DATA / "synthetic_ml_accounts.xlsx"))
    p.add_argument("--truth", default=str(DATA / "synthetic_ml_truth.csv"))
    args = p.parse_args()

    s = ai.load_settings()
    groups = na.load_action_groups(na.DEFAULT_GROUPS_FILE)
    key = mc.hash_key()
    import load_ncrp_dump as loader
    truth = pd.read_csv(args.truth, dtype={"account_number": str})
    truth["account_key"] = [loader.fingerprint(key, a) for a in truth["account_number"]]
    truth = truth.drop(columns="account_number")
    profiles = mc.profiles_from_file(args.profiles)

    train_rows = load(args.train, groups)
    feat1, y1, info1 = ai.training_set(train_rows, s)
    feat2, y2, info2 = ai.training_set(train_rows, s, profiles)
    v1, v2 = ai.train(feat1, y1), ai.train(feat2, y2)
    v2["reference"] = ai.drift_reference(v2, feat2[y2 == 0], ai.score(v2, feat2)["score"][y2 == 0],
                                         train_rows["fraud_type"].dropna().unique())
    seen = set(feat1["account_key"])

    t1 = Test("Test 1 (batch B)", args.test1, args.train, seen, groups, s, profiles, truth)
    t2 = Test("Test 2 (batch C)", args.test2, args.train + args.test1, seen, groups, s, profiles, truth)

    sections, table, summary = [], [], {}
    for t in (t1, t2):
        sc1, r1, w1 = t.run(v1, "v1")
        sc2, r2, w2 = t.run(v2, "v2")
        sc3, r3, w3 = t.run(v2, "v2", link=True)
        rule_only = overall(t.conf & t.new, t.truth_new)
        for label, sc in (("version 1", sc1), ("version 2", sc2), ("version 2 + link rule", sc3)):
            tt = ai.threshold_table(sc, truth, s)
            tt.insert(0, "model", label)
            tt.insert(0, "test", t.name)
            table.append(tt)
        m = sc3.merge(truth, on="account_key").merge(t.feat["v2"], on=["account_key", "account_last4"])
        m["sent"] = ai.sent_to_analyst(m, s)
        mules = m[m.true_mule == 1]
        silent = mules[(mules.pass_through == 0) & (mules.share_cashed == 0)]
        line = s["band_analyst_from"]
        roles = (m.assign(flag=m["sent"]).groupby("true_role")
                 .agg(accounts=("flag", "size"), sent_to_analyst=("flag", "sum"),
                      median_score=("score", "median")).reset_index())
        bands = (m.assign(band=[("Analyst review" if (lk and sc_ < line) else ai.band(sc_, s))
                                for sc_, lk in zip(m["score"], m["link_rule"])])
                 .groupby(["band", "true_mule"]).size().unstack(fill_value=0)
                 .reindex(ai.BAND_ORDER).fillna(0).astype(int)
                 .rename(columns={0: "genuine", 1: "mule"}))
        wins, why = ai.challenger_wins(r1, r2, s)
        summary[t.name] = {"v1": r1, "v2": r2, "v2_link": r3, "v1_whole": w1, "v2_whole": w2,
                           "v2_link_whole": w3,
                           "rule_only": rule_only, "challenger_wins": wins}
        sections.append(f"""## {t.name}

New accounts that first appear in this batch: {len(t.new)}. Your rule confirms {len(t.conf & t.new)} of them; the model scores the other {len(t.feat['v2'])} ({int(t.truth_new['true_mule'].sum())} of all {len(t.new)} new accounts are really mules).

{results_table([('Version 1: no account profiles', r1, w1), ('Version 2: + profiles and fraud type', r2, w2), ('Version 2 + your link rule (as delivered)', r3, w3)], s)}

Your rule alone on these new accounts: catches {rule_only['recall_pct']}%, false flags {rule_only['false_flag_pct']}%.

**Champion / challenger (models only, before the link rule):** {'version 2 wins' if wins else 'version 1 stays'}: {why}.

The link rule sends {int((m['link_rule'] & (m['score'] < line)).sum())} accounts to an analyst that the score alone would not ({int((m['link_rule'] & (m['score'] < line) & (m['true_mule'] == 1)).sum())} of them really mules). Caution: the fictional data was built with mule rings sharing devices, so this gain needs real data to confirm.

Mules with no money movement at all (money signals alone cannot see them): {len(silent)}; version 2 with the link rule sends {int(silent['sent'].sum())} of them to an analyst.

### Bands, version 2 + link rule (accounts the model scored)

{bands.to_markdown()}

### By what the account really is, version 2 + link rule

{roles.to_markdown(index=False)}

### Example explanations, version 2 + link rule

{examples(sc3, t.feat['v2'], truth, s)}
""")

    # 3. Feedback loop: review the test-1 queue, retrain on A + B, test on C.
    ab_rows = load(args.train + args.test1, groups)
    sc_q, _, _ = t1.run(v2, "v2", link=True)
    reviews = simulate_reviews(sc_q, truth, s)
    seen_ab = set(ab_rows["account_key"].dropna())
    t3 = Test("Test 2 after feedback", args.test2, args.train + args.test1, seen_ab, groups, s,
              profiles, truth)
    fa, ya, _ = ai.training_set(ab_rows, s, profiles)
    fb, yb, ib = ai.training_set(ab_rows, s, profiles, reviews)
    m_no, m_fb = ai.train(fa, ya), ai.train(fb, yb)
    _, r_no, w_no = t3.run(m_no, "v2", link=True)
    _, r_fb, w_fb = t3.run(m_fb, "v2", link=True)
    fb_wins, fb_why = ai.challenger_wins(r_no, r_fb, s)
    summary["feedback"] = {"without": r_no, "with": r_fb, "with_whole": w_fb, "without_whole": w_no,
                           "reviews": len(reviews), "challenger_wins": fb_wins}
    sections.append(f"""## Analyst feedback loop

Analysts reviewed the version 2 queue (score and link rule) from test 1: {len(reviews)} accounts ({int((reviews.decision == 'Deeper investigation').sum())} sent for deeper investigation). The decisions were simulated from the answer key with 1 in 10 wrong on purpose, as real reviews are not perfect. The model was then retrained on batches A + B, once without and once with those decisions, and both were tested, with the link rule, on the accounts that first appear in batch C. Decisions used in training: {ib.get('feedback_used', 0)}.

{results_table([('Retrained on A + B, no feedback', r_no, w_no), ('Retrained on A + B, with analyst feedback', r_fb, w_fb)], s)}

**Champion / challenger:** {'the feedback model wins' if fb_wins else 'no switch'}: {fb_why}.
""")

    # 4. Drift
    drift_parts = []
    for t in (t1, t2):
        fa = t.feat_active
        in_batch = t.rows[t.rows["account_key"].isin(t.active)]
        counts = in_batch.drop_duplicates("ack_no")["fraud_type"].value_counts().to_dict()
        d = ai.drift_check(v2, fa, ai.score(v2, fa)["score"], counts, s)
        drift_parts.append(f"### {t.name}\n\n" + d[["what", "psi", "status"]].to_markdown(index=False))
    sections.append("## Drift check (version 2 model against its training data)\n\n"
                    "Accounts your rule has not confirmed that had a complaint in the batch, compared "
                    "with the same kind of accounts in the training data. "
                    "PSI under 0.1 = stable; 0.1 to 0.25 = watch; 0.25 and above = act "
                    "(retrain and compare). The synthetic batches come from the same patterns, so "
                    "Stable is the expected answer here; the self-check tests that a real shift is "
                    "caught.\n\n" + "\n\n".join(drift_parts))

    OUT.mkdir(exist_ok=True)
    pd.concat(table).to_csv(OUT / "threshold_table.csv", index=False)
    w1t, w2t = ai.weights_table(v1), ai.weights_table(v2)
    report = f"""# ARGUS AI risk score: validation report

Run {date.today()} on SYNTHETIC data only. Trained on {', '.join(Path(p).name for p in args.train)}: {info2['accounts']} accounts, {info2['confirmed_by_rule']} confirmed by your label rule, {info2['with_profile']} with an account profile.

Label rule: hub with {s['label_hub_min_complaints']}+ complaints, or {s['label_layer1_min_complaints']}+ layer-1 complaints, or money links with {s['label_min_hubs_linked']}+ hubs.
Bands: under {s['band_watch_from']} cleared ({s['qa_sample_pct']}% random quality check), {s['band_watch_from']}-{s['band_analyst_from'] - 1} watchlist, {s['band_analyst_from']}-{s['band_priority_from'] - 1} analyst review, {s['band_priority_from']}+ priority. Analyst rating {s['analyst_escalate_from']}%+ goes for deeper investigation.
"Mules caught", "false flags" and "alerts real" are for the model on the accounts your rule has not confirmed. "Rule + model" is Argus as a whole on all new accounts.

## What version 2 learned

{w2t[['signal', 'meaning', 'weight', 'direction']].round({'weight': 2}).to_markdown(index=False)}

(Version 1, for comparison: {', '.join(f"{r.signal} {r.weight:+.2f}" for r in w1t.itertuples())}.)

""" + "\n".join(sections) + """

## Thresholds

threshold_table.csv shows what each analyst line from 20 to 90 would give, for both versions.

Leads, not verdicts. Synthetic data: these figures show the method works, not how it would do on real data.
"""
    (OUT / "validation_report.md").write_text(report, encoding="utf-8")
    (OUT / "summary.json").write_text(json.dumps(summary, indent=2, default=str), encoding="utf-8")
    print(report)
    print(f"Wrote {OUT / 'validation_report.md'}, threshold_table.csv and summary.json")


if __name__ == "__main__":
    main()
