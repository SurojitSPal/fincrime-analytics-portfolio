"""
ARGUS Phase 8 - self-checks for the AI risk score. No database, no files.

Run from the argus/ml folder:
    python check_ai_risk_score.py

Builds a few hand-made complaint rows, checks that your label rule, the
bands, the analyst rating and the scoring behave as the settings say, and
ends with ALL CHECKS PASSED. If any line says FAILED, stop and send the output.
"""
import json
import warnings

import numpy as np
import pandas as pd

import ml_common as mc
from ml_common import ai, na

warnings.filterwarnings("ignore")
failures = []


def check(name, ok):
    print(("ok      " if ok else "FAILED  ") + name)
    if not ok:
        failures.append(name)


def row(ack, layer, acct, action, to=None, amount=10000, day="2026-02-02", to_amount=None):
    return {"ack_no": ack, "fraud_type": "Test", "transaction_date": day, "complaint_date": day,
            "layer": layer, "account_key": acct, "account_last4": acct[-4:], "utr_key": None,
            "transaction_amount": amount, "disputed_amount": amount, "action": action,
            "to_account_key": to, "to_utr_key": None, "to_amount": to_amount or amount,
            "ifsc": "TEST0000001"}


s = ai.load_settings()
groups = na.load_action_groups(na.DEFAULT_GROUPS_FILE)
MOVE, HOLD = "Money transfer TO", "Transaction put on hold"

# 1. Settings file holds the figures agreed for Argus
check("bands are 40 / 60 / 80", (s["band_watch_from"], s["band_analyst_from"],
                                  s["band_priority_from"]) == (40, 60, 80))
check("false flags: 2% cap, 1% target", (s["pass_max_false_flag_pct"],
                                         s["target_false_flag_pct"]) == (2, 1))
check("recall pass mark 85%, alert precision 33.3%",
      (s["pass_min_recall_pct"], s["pass_min_alert_precision_pct"]) == (85, 33.3))

# 2. Label rule, one part at a time
rows = []
for i in range(3):                       # HUB: 3 complaints at layer 2
    rows.append(row(f"H{i}", 2, "HUB0000000000001", MOVE, to=f"OUT000000000000{i}"))
for i in range(2):                       # L1: 2 layer-1 complaints
    rows.append(row(f"L{i}", 1, "LAYER10000000001", HOLD))
for i in range(3):                       # second hub, 3 complaints
    rows.append(row(f"G{i}", 2, "HUB0000000000002", HOLD))
rows.append(row("X1", 3, "LINK000000000001", MOVE, to="HUB0000000000001"))   # links to 2 hubs
rows.append(row("X2", 3, "LINK000000000001", MOVE, to="HUB0000000000002"))
rows.append(row("Q1", 1, "QUIET00000000001", HOLD))                         # one complaint only
r = ai.prepare(pd.DataFrame(rows), groups)
rule = ai.label_rule(r, s).set_index("account_key")
check("3 complaints -> confirmed (hub)", bool(rule.loc["HUB0000000000001", "confirmed"]))
check("2 layer-1 complaints -> confirmed", bool(rule.loc["LAYER10000000001", "confirmed"]))
check("money links with 2 hubs -> confirmed", bool(rule.loc["LINK000000000001", "confirmed"]))
check("1 complaint, no links -> not confirmed", not bool(rule.loc["QUIET00000000001", "confirmed"]))
check("every confirmed account has a reason",
      rule.loc[rule["confirmed"], "rule_reasons"].fillna("").str.len().gt(0).all())

# 3. Bands and the analyst stage
check("band edges", [ai.band(v, s) for v in (39, 40, 59, 60, 79, 80)] ==
      ["Cleared", "Watchlist", "Watchlist", "Analyst review", "Analyst review",
       "Priority (same day)"])
cl = ai.load_checklist()
check("checklist points add up to 100", float(cl["points"].sum()) == 100)
check("3 of 5 checks = 60% -> deeper investigation",
      ai.analyst_rating({"C1": True, "C2": True, "C3": True}, cl, s) == (60.0, "Deeper investigation"))
check("2 of 5 checks = 40% -> closed",
      ai.analyst_rating({"C1": True, "C5": True}, cl, s) == (40.0, "Closed at analyst review"))

# 4. Training and scoring on a small made-up set
rng = np.random.default_rng(5)
n = 200
feat = pd.DataFrame({"account_key": [f"A{i:015d}" for i in range(n)],
                     "account_last4": [f"{i:04d}" for i in range(n)]})
y = pd.Series(rng.integers(0, 2, n))
for name in ai.FEATURE_NAMES:
    feat[name] = rng.random(n)
feat["pass_through"] = np.where(y == 1, 0.9, 0.1) + rng.normal(0, 0.05, n)
model = ai.train(feat, y)
check("model learns that passing money straight on raises the score",
      dict(zip(model["features"], model["weights"]))["pass_through"] > 0)
again = json.loads(json.dumps(model))
check("model saved as plain text gives the same version", ai.model_version(again) ==
      ai.model_version(model))
sc = ai.score(model, feat)
check("scores are whole numbers 0-100", sc["score"].between(0, 100).all())
top = sc.sort_values("score", ascending=False).iloc[0]
check("a high score comes with reasons", isinstance(top["raised_by"], str) and len(top["raised_by"]) > 0)
truth = pd.DataFrame({"account_key": feat["account_key"], "true_mule": y})
res = ai.evaluate(sc, truth, s)
check("clear-cut made-up data: recall and precision both above 90%",
      res["recall_pct"] > 90 and res["precision_pct"] > 90)

# 5. Signals that must never be used
banned = {"name", "gender", "age", "religion", "caste", "language", "occupation", "pincode",
          "state", "district", "policestation", "ifsc", "bank"}
used = {f[0] for f in ai.FEATURES}
check("no name, gender, region, IFSC or similar among the signals",
      not any(b in u for u in used for b in banned))

# 6. Version 2: account profile signals, on hand-made accounts
P = ["PROFA0000000001", "PROFB0000000002", "PROFC0000000003", "PROFD0000000004"]
rows2 = [row("P1", 1, P[0], HOLD, day="2026-03-01"), row("P2", 1, P[1], HOLD, day="2026-03-01"),
         row("P3", 2, P[2], HOLD, day="2026-03-01"), row("P4", 2, P[3], HOLD, day="2026-03-01")]
r2 = ai.prepare(pd.DataFrame(rows2), groups)
prof = pd.DataFrame({
    "account_key": P[:3],
    "open_date": ["2026-02-09", "2020-01-01", "2026-02-09"],         # 20 days, years, 20 days
    "mobile_change_date": ["2026-02-19", None, None],                # 10 days before
    "email_change_date": [None, None, None],
    "reactivated_date": [None, "2026-01-30", None],                  # 30 days before
    "device_key": ["dev1", "dev9", "dev1"],                          # A and C share a device
    "phone_key": ["ph1", "ph2", "ph3"], "ip_key": [None, None, None]})
f2 = ai.build_features(r2, prof, confirmed={P[2]}, s=s).set_index("account_key")
check("days open at first complaint", f2.loc[P[0], "days_open"] == 20)
check("mobile changed 10 days before -> recent contact change", f2.loc[P[0], "recent_contact_change"] == 1)
check("woken from dormant 30 days before -> dormant reactivated", f2.loc[P[1], "dormant_reactivated"] == 1)
check("two accounts opened the same day are counted", f2.loc[P[0], "opened_same_day"] == 1)
check("shared device found, and that it links to a confirmed mule",
      f2.loc[P[0], "shared_links"] == 1 and f2.loc[P[0], "shared_with_confirmed"] == 1)
check("no profile -> profile signals left blank (neutral)", pd.isna(f2.loc[P[3], "days_open"]))
big = prof.copy()
extra = pd.DataFrame({"account_key": [f"WIFI{i:011d}" for i in range(30)], "device_key": None,
                      "phone_key": None, "ip_key": "public-wifi"})
big = pd.concat([big.assign(ip_key="public-wifi"), extra], ignore_index=True)
f3 = ai.build_features(r2, big, confirmed=set(), s=s).set_index("account_key")
check(f"an IP shared by more than {s['link_max_group_size']:g} accounts is ignored",
      f3.loc[P[1], "shared_links"] == 0)

# 7. Missing profile counts as neutral when scoring
rng2 = np.random.default_rng(9)
fm = pd.DataFrame({"account_key": [f"M{i:015d}" for i in range(200)],
                   "account_last4": ["0000"] * 200})
for name in ai.FEATURE_NAMES:
    fm[name] = rng2.random(200)
ym = pd.Series((fm["days_open"] < 0.5).astype(int))
mm = ai.train(fm, ym)
blank = fm.head(1).copy()
blank["days_open"] = np.nan
avg = blank.copy()
avg["days_open"] = np.expm1(mm["mean"][mm["features"].index("days_open")])   # stored after log
check("blank days_open scores the same as an average one",
      abs(ai.score(mm, blank)["probability"].iloc[0] - ai.score(mm, avg)["probability"].iloc[0]) < 1e-9)

# 8. Analyst feedback overrides the rule's label
fb = pd.DataFrame({"account_key": ["HUB0000000000001", "QUIET00000000001"],
                   "decision": ["Closed at analyst review", "Deeper investigation"]})
fx, yx, ix = ai.training_set(r, s, feedback=fb)
lab = dict(zip(fx["account_key"], yx))
check("analyst 'closed' turns a rule-confirmed account into genuine for training",
      lab["HUB0000000000001"] == 0)
check("analyst 'deeper investigation' turns an unconfirmed account into a mule for training",
      lab["QUIET00000000001"] == 1)

# 9. Drift check
mm["reference"] = ai.drift_reference(mm, fm, ai.score(mm, fm)["score"], ["Test"])
same = ai.drift_check(mm, fm, ai.score(mm, fm)["score"], {"Test": 100}, s)
check("same data -> every drift line Stable", (same["status"] == "Stable").all())
moved = fm.copy()
moved["pass_through"] = moved["pass_through"] + 0.5
shifted = ai.drift_check(mm, moved, ai.score(mm, moved)["score"], {"Test": 100}, s).set_index("what")
check("a shifted signal -> Act", shifted.loc["pass_through", "status"] == "Act")
newtype = ai.drift_check(mm, fm, ai.score(mm, fm)["score"], {"Test": 90, "Brand-new scam": 10}, s)
check("a new fraud type at 10% of complaints -> Act", (newtype["status"] == "Act").any())

# 10. Champion / challenger rule
base = {"recall_pct": 50.0, "false_flag_pct": 1.0, "precision_pct": 90.0}
check("challenger with 4 points more caught wins",
      ai.challenger_wins(base, dict(base, recall_pct=54.0), s)[0])
check("challenger that breaks the 2% false-flag cap loses",
      not ai.challenger_wins(base, dict(base, recall_pct=70.0, false_flag_pct=2.5), s)[0])
check("challenger only 0.5 points better loses",
      not ai.challenger_wins(base, dict(base, recall_pct=50.5), s)[0])

# 11. Profile file loader keeps only the columns it needs
import load_account_profile as lap
import tempfile, os
tmp = os.path.join(tempfile.mkdtemp(), "p.csv")
pd.DataFrame({h: ["1"] for h in lap.HEADERS} | {"Customer Name": ["X"], "Gender": ["X"]}).to_csv(tmp, index=False)
kept, dropped = lap.read_profiles(tmp)
check("profile loader drops name, gender and other extra columns",
      set(dropped) == {"Customer Name", "Gender"} and "Customer Name" not in kept.columns)

# 12. Your link rule: 2+ confirmed mules on the same device, mobile or IP -> analyst
lk_feat = pd.DataFrame({"account_key": ["L1", "L2", "L3"], "account_last4": ["0001", "0002", "0003"],
                        "shared_with_confirmed": [2, 1, 0]})
lk_sc = pd.DataFrame({"account_key": ["L1", "L2", "L3"], "account_last4": ["0001", "0002", "0003"],
                      "probability": [0.1, 0.1, 0.9], "score": [10, 10, 90],
                      "raised_by": ["", "", ""], "lowered_by": ["", "", ""]})
routed = ai.apply_link_rule(lk_sc, lk_feat, s)
check("link rule setting is 2 confirmed mules", s["link_rule_min_confirmed"] == 2)
check("score 10 + 2 confirmed mules on its device -> analyst", bool(ai.sent_to_analyst(routed, s)[0]))
check("score 10 + 1 confirmed mule -> not sent by the link rule", not bool(ai.sent_to_analyst(routed, s)[1]))
check("the link rule gives its reason first and leaves the score alone",
      routed.loc[0, "raised_by"].startswith("LINK RULE") and routed.loc[0, "score"] == 10)
check("link rule setting 0 switches it off",
      not ai.apply_link_rule(lk_sc, lk_feat, dict(s, link_rule_min_confirmed=0))["link_rule"].any())

print()
if failures:
    print(f"{len(failures)} CHECK(S) FAILED: " + "; ".join(failures))
    raise SystemExit(1)
print("ALL CHECKS PASSED")
