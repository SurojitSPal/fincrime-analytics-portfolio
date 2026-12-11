"""
ARGUS Phase 8 - the AI mule risk score: the rules behind it, in one place.

No Streamlit and no database code here: plain tables in, plain tables out,
so ml/check_ai_risk_score.py can test every step on hand-made rows.

The idea in one paragraph
-------------------------
Your label rule confirms an account as a mule once enough complaints pile up
(a hub named in 3+ complaints, 2+ complaints as the layer-1 account, or money
links to 2+ hubs). The model studies what the confirmed accounts DO with money
- how much of it they pass straight on, whether they cash it out, where they
sit in the trail - and gives every account the rule has NOT confirmed yet a
0-100 score for how closely it behaves like them. So an account can be flagged
at its first complaint, before the rule would fire.

The model never sees complaint counts or hub links: those are what the rule
counts, and using them would only teach the model to repeat the rule.

Version 2 adds what the bank's own records show about each account (an
account profile file: opening date, mobile or email change, reactivation from
dormant, and which accounts share a device, mobile number or IP address) and
the kind of scam behind its complaints. Accounts with no profile get a
neutral value for those signals, so they are scored on behaviour alone.
Version 2 also adds: retraining with analyst decisions (feedback), a drift
check, and a champion / challenger comparison before any new model is used.

The model is a logistic regression: a weighted sum of the signals, turned into
a 0-100 score. Every weight can be read in the saved model file, and every
score comes with the (up to) three signals that pushed it up most and the one
that pulled it down most.

What is in here:
- load_settings() / load_checklist(): read config/ai_risk_settings.csv and
  config/ai_analyst_checklist.csv (you edit those, not this code).
- label_rule(): your confirmed-mule rule.
- build_features(): the signals the model may use, one row per account.
- training_set() / unconfirmed(): who the model learns from and who it scores.
- train() / score(): fit the model, then score accounts with reasons.
- band(), qa_sample(): route each score (cleared / watchlist / analyst / priority).
- analyst_rating(): stage 2, the analyst's checklist turned into a % and a decision.
- evaluate() / passes() / threshold_table(): measure against an answer key
  (synthetic data only; real data has no answer key).
- drift_reference() / drift_check(): has the data moved away from what the
  model learned on?
- challenger_wins(): the rule for replacing the current model.

Investigative leads, never verdicts. A score opens a review; it never freezes
an account.
"""
import hashlib
import json
import math
import random
from pathlib import Path

import numpy as np
import pandas as pd

import ncrp_analysis as na

HERE = Path(__file__).resolve().parent
SETTINGS_FILE = HERE / "config" / "ai_risk_settings.csv"
CHECKLIST_FILE = HERE / "config" / "ai_analyst_checklist.csv"
FRAUD_TYPES_FILE = HERE / "config" / "ai_fraud_type_groups.csv"
MODEL_KIND = "logistic regression"

# ---------------------------------------------------------------------------
# Signals. Each one: (column, how it is turned into a number for the model,
# plain-words meaning, sentence used in a reason).
# "log" means log(1 + value): it stops one account with 40 complaints from
# swamping everything, while keeping 0 < 1 < 2 < 5 in order.
# ---------------------------------------------------------------------------
FEATURES = [
    ("first_layer", "raw", "Lowest layer at which the account appears (1 = first account the victim paid)",
     "first appears at layer {v:.0f} of the money trail"),
    ("share_cashed", "raw", "Share where money was cashed out (ATM or AePS)",
     "cashed out by ATM or AePS in {p:.0f}% of its trail entries"),
    ("same_day_share", "raw", "Of its traced onward transfers, the share made the same day money arrived",
     "{p:.0f}% of its traced onward transfers left the same day"),
    ("slow_share", "raw", "Of its traced onward transfers, the share made 2 or more days later",
     "{p:.0f}% of its traced onward transfers left 2 or more days later"),
    ("pass_through", "raw", "Typical share of what came in that was sent straight on",
     "sent on a typical {p:.0f}% of what came in"),
    ("linked_per_complaint", "raw", "Other accounts in the same complaints, per complaint",
     "{v:.1f} other account(s) in the same trail per complaint"),
    ("median_amount", "log", "Typical amount arriving per trail entry (rupees)",
     "typical amount arriving is Rs {v:,.0f}"),
]
FEATURE_NAMES_V1 = [f[0] for f in FEATURES]

# Version 2 signals. A sentence given as a pair is (when yes, when no).
FEATURES_V2 = [
    ("days_open", "log", "Days the account had been open at its first complaint",
     "account was {v:.0f} days old at its first complaint"),
    ("recent_contact_change", "raw",
     "Mobile or email changed in the 30 days before its first complaint (1 = yes)",
     ("mobile or email changed in the 30 days before its first complaint",
      "no mobile or email change just before its first complaint")),
    ("dormant_reactivated", "raw",
     "Woken up from dormant in the 90 days before its first complaint (1 = yes)",
     ("woken up from dormant shortly before its first complaint",
      "not recently woken up from dormant")),
    ("opened_same_day", "log", "Other accounts in the complaints opened on the same day",
     "{v:.0f} other account(s) in the complaints opened the same day"),
    ("shared_links", "log", "Other accounts sharing its device, mobile number or IP address",
     "shares a device, mobile or IP with {v:.0f} other account(s)"),
    ("shared_with_confirmed", "log",
     "Confirmed mules sharing its device, mobile number or IP address",
     "shares a device, mobile or IP with {v:.0f} confirmed mule(s)"),
    ("organised_scam_share", "raw",
     "Share of its complaints that are organised scams (see ai_fraud_type_groups.csv)",
     "{p:.0f}% of its complaints are organised scams"),
]
FEATURES = FEATURES + FEATURES_V2
SPEC = {f[0]: f for f in FEATURES}
FEATURE_NAMES = [f[0] for f in FEATURES]          # version 2: all signals
PROFILE_SIGNALS = ["days_open", "recent_contact_change", "dormant_reactivated",
                   "opened_same_day", "shared_links", "shared_with_confirmed"]

# Columns in the NCRP dump the model is NOT allowed to use, and why.
EXCLUDED = [
    ("State, District, Policestation", "Region. Where victims live says nothing about the account "
     "holder's conduct, and would teach the model to favour or target regions."),
    ("IFSC Code (branch)", "Geography proxy for the account holder. It stays on the Branch "
     "hotspots tab for review, but the model never sees it."),
    ("Money transfer TO Bank (name)", "Institution identity. Could teach the model to distrust "
     "customers of small banks. Only the count of onward accounts is used."),
    ("Action Taken by (API / Manual)", "Describes the bank's own process speed, not the account."),
    ("Account last 4 digits, acknowledgement and UTR numbers", "Identifiers, no behaviour in them."),
    ("Card Number", "Dropped by the loader; never stored."),
    ("Name, gender, age, religion, caste, language, occupation, pincode",
     "Not in the NCRP dump. Banned if KYC data is ever joined in: protected traits or close proxies."),
    ("pmodus_operandi_name, Mode of Payment", "Allowed, but not used: free text and payment "
     "channel overlap with the scam type, which version 2 uses through "
     "config/ai_fraud_type_groups.csv."),
    ("Account profile: any column other than the 8 the profile loader reads",
     "Dropped by ingest/load_account_profile.py before anything is stored. Device, mobile and "
     "IP are kept only as fingerprints, used only to see which accounts share them."),
]


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------
def load_settings(path=SETTINGS_FILE):
    """config/ai_risk_settings.csv -> {setting: number}."""
    t = pd.read_csv(path)
    out = {}
    for name, value in zip(t["setting"], t["value"]):
        v = float(value)
        out[str(name).strip()] = int(v) if v.is_integer() else v
    return out


def load_checklist(path=CHECKLIST_FILE):
    return pd.read_csv(path)


def load_organised_types(path=FRAUD_TYPES_FILE):
    """Fraud types (Sub Category of Complaint) you count as organised scams."""
    if not Path(path).exists():
        return set()
    t = pd.read_csv(path)
    yes = t["organised"].astype(str).str.strip().str.upper().isin(["Y", "YES", "1", "TRUE"])
    return set(t.loc[yes, "fraud_type"].astype(str).str.strip())


# ---------------------------------------------------------------------------
# Rows up to a date
# ---------------------------------------------------------------------------
def prepare(rows, groups):
    """Add the action group and make dates proper dates. Rows without a
    readable complaint date are dropped here and counted by the caller."""
    r = na.add_groups(rows, groups)
    r["complaint_date"] = pd.to_datetime(r["complaint_date"], errors="coerce")
    r["transaction_date"] = pd.to_datetime(r["transaction_date"], errors="coerce")
    return r


def up_to(rows, day):
    return rows[rows["complaint_date"] <= pd.Timestamp(day)]


def money_links(rows):
    """Pairs of accounts that exchanged money (a 'Money transfer TO' row), both directions."""
    m = rows[(rows["group"] == na.MOVED) & rows["account_key"].notna() & rows["to_account_key"].notna()]
    a = m[["account_key", "to_account_key"]].rename(columns={"to_account_key": "other"})
    b = m[["to_account_key", "account_key"]].rename(columns={"to_account_key": "account_key",
                                                              "account_key": "other"})
    pairs = pd.concat([a, b]).drop_duplicates()
    return pairs[pairs["account_key"] != pairs["other"]]


# ---------------------------------------------------------------------------
# Your label rule
# ---------------------------------------------------------------------------
def label_rule(rows, s):
    """
    One row per account with: complaints, layer1_complaints, hubs_linked,
    confirmed (True/False) and rule_reasons. Uses only the rows passed in, so
    passing the rows up to a date gives the rule's view on that date.
      part 1  complaints >= label_hub_min_complaints          (a hub)
      part 2  layer-1 complaints >= label_layer1_min_complaints
      part 3  money exchanged with >= label_min_hubs_linked different hubs
    """
    r = rows[rows["account_key"].notna()]
    if r.empty:
        return pd.DataFrame(columns=["account_key", "complaints", "layer1_complaints",
                                     "hubs_linked", "confirmed", "rule_reasons"])
    out = r.groupby("account_key").agg(complaints=("ack_no", "nunique")).reset_index()
    l1 = r[r["layer"] == 1].groupby("account_key")["ack_no"].nunique()
    out["layer1_complaints"] = out["account_key"].map(l1).fillna(0).astype(int)
    hubs = set(out.loc[out["complaints"] >= s["label_hub_min_complaints"], "account_key"])
    links = money_links(r)
    hl = links[links["other"].isin(hubs)].groupby("account_key")["other"].nunique()
    out["hubs_linked"] = out["account_key"].map(hl).fillna(0).astype(int)
    p1 = out["complaints"] >= s["label_hub_min_complaints"]
    p2 = out["layer1_complaints"] >= s["label_layer1_min_complaints"]
    p3 = out["hubs_linked"] >= s["label_min_hubs_linked"]
    out["confirmed"] = p1 | p2 | p3

    def why(i):
        parts = []
        if p1[i]:
            parts.append(f"hub: {out.at[i, 'complaints']} complaints")
        if p2[i]:
            parts.append(f"{out.at[i, 'layer1_complaints']} layer-1 complaints")
        if p3[i]:
            parts.append(f"linked to {out.at[i, 'hubs_linked']} hubs")
        return "; ".join(parts)

    out["rule_reasons"] = [why(i) for i in out.index]
    return out


# ---------------------------------------------------------------------------
# Signals per account
# ---------------------------------------------------------------------------
def build_features(rows, profiles=None, confirmed=None, s=None, organised=None):
    """
    One row per account: every signal in FEATURES, plus complaints and
    layer1_complaints for display (the model does not use those two: they
    are what your label rule counts, so using them would only teach the
    model to repeat the rule).
    """
    r = rows[rows["account_key"].notna()].copy()
    if r.empty:
        return pd.DataFrame(columns=["account_key", "account_last4", "complaints",
                                     "layer1_complaints"] + FEATURE_NAMES)

    def mode(x):
        x = x.dropna()
        return x.mode().iloc[0] if len(x) else None

    r["is_moved"] = r["group"] == na.MOVED
    r["is_cashed"] = r["group"] == na.CASHED
    r["is_held"] = r["group"] == na.HELD
    f = (r.groupby("account_key")
         .agg(account_last4=("account_last4", mode),
              complaints=("ack_no", "nunique"),
              first_layer=("layer", "min"),
              share_moved=("is_moved", "mean"), share_cashed=("is_cashed", "mean"),
              share_held=("is_held", "mean"),
              median_amount=("transaction_amount", "median"))
         .reset_index())
    l1 = r[r["layer"] == 1].groupby("account_key")["ack_no"].nunique()
    f["layer1_complaints"] = f["account_key"].map(l1).fillna(0).astype(int)

    links = na.onward_links(r)
    g = links.groupby("account_key")["gap_days"]
    f["same_day_share"] = f["account_key"].map(g.apply(lambda d: (d <= 0).mean())).fillna(0)
    f["slow_share"] = f["account_key"].map(g.apply(lambda d: (d >= 2).mean())).fillna(0)

    moved = r[r["is_moved"] & (r["transaction_amount"] > 0)]
    ratio = (moved["to_amount"] / moved["transaction_amount"]).clip(0, 1.5)
    f["pass_through"] = f["account_key"].map(
        ratio.groupby(moved["account_key"]).median()).fillna(0)
    onward = moved.groupby("account_key")["to_account_key"].nunique()
    f["onward_per_complaint"] = f["account_key"].map(onward).fillna(0) / f["complaints"]

    pairs = r[["ack_no", "account_key"]].drop_duplicates()
    both = pairs.merge(pairs, on="ack_no", suffixes=("", "_o"))
    both = both[both["account_key"] != both["account_key_o"]]
    linked = both.groupby("account_key")["account_key_o"].nunique()
    f["linked_per_complaint"] = f["account_key"].map(linked).fillna(0) / f["complaints"]

    f["median_amount"] = f["median_amount"].fillna(0)
    f["first_layer"] = f["first_layer"].fillna(1)

    # Version 2: kind of scam
    organised = load_organised_types() if organised is None else organised
    comp = r[["account_key", "ack_no", "fraud_type"]].drop_duplicates(["account_key", "ack_no"])
    comp = comp.assign(org=comp["fraud_type"].astype(str).str.strip().isin(organised))
    f["organised_scam_share"] = f["account_key"].map(comp.groupby("account_key")["org"].mean()).fillna(0)

    # Version 2: account profile signals (neutral / missing when no profile)
    for c in PROFILE_SIGNALS:
        f[c] = np.nan
    if profiles is not None and len(profiles):
        f = _profile_signals(f, r, profiles, confirmed or set(),
                             (s or {}).get("link_max_group_size", 25))
    return f[["account_key", "account_last4", "complaints", "layer1_complaints"] + FEATURE_NAMES]


def _profile_signals(f, r, profiles, confirmed, max_group):
    """Signals from the account profile, each as of the account's first complaint."""
    p = profiles.drop_duplicates("account_key", keep="last").set_index("account_key")
    first = r.groupby("account_key")["complaint_date"].min()
    has = f["account_key"].isin(p.index)
    k = f.loc[has, "account_key"]
    day0 = pd.to_datetime(k.map(first))

    def days_before(col):
        d = pd.to_datetime(k.map(p[col]), errors="coerce")
        return (day0 - d).dt.days

    age = days_before("open_date")
    f.loc[has, "days_open"] = age.clip(lower=0)
    mob, em = days_before("mobile_change_date"), days_before("email_change_date")
    recent = ((mob >= 0) & (mob <= 30)) | ((em >= 0) & (em <= 30))
    f.loc[has, "recent_contact_change"] = recent.astype(float)
    react = days_before("reactivated_date")
    f.loc[has, "dormant_reactivated"] = ((react >= 0) & (react <= 90)).astype(float)

    # Opened on the same day as other accounts that appear in the complaints.
    od = pd.to_datetime(k.map(p["open_date"]), errors="coerce")
    same = od.map(od.value_counts()).fillna(1) - 1
    f.loc[has, "opened_same_day"] = same.where(od.notna(), 0)

    # Shared device, mobile or IP. A value shared by very many accounts (a
    # public Wi-Fi or an office IP) says nothing, so it is ignored.
    links = []
    for col in ("device_key", "phone_key", "ip_key"):
        if col in p.columns:
            x = p[col].dropna().reset_index()
            x.columns = ["account_key", "link"]
            x["link"] = col + ":" + x["link"].astype(str)
            links.append(x)
    shared = pd.Series(0.0, index=k.index)
    with_conf = pd.Series(0.0, index=k.index)
    if links:
        lk = pd.concat(links)
        size = lk.groupby("link")["account_key"].transform("nunique")
        lk = lk[(size > 1) & (size <= max_group)]
        pairs = lk.merge(lk, on="link", suffixes=("", "_o"))
        pairs = pairs[pairs["account_key"] != pairs["account_key_o"]].drop_duplicates(
            ["account_key", "account_key_o"])
        n = pairs.groupby("account_key")["account_key_o"].nunique()
        nc = pairs[pairs["account_key_o"].isin(confirmed)].groupby("account_key")["account_key_o"].nunique()
        shared = k.map(n).fillna(0)
        with_conf = k.map(nc).fillna(0)
    f.loc[has, "shared_links"] = shared
    f.loc[has, "shared_with_confirmed"] = with_conf
    return f


def _matrix(feat, names=None):
    """Signals as numbers for the model. Missing values stay missing (NaN)."""
    cols = []
    for name in (names or FEATURE_NAMES):
        x = feat[name].astype(float).clip(lower=0)
        cols.append(np.log1p(x) if SPEC[name][1] == "log" else x)
    return np.column_stack(cols)


# ---------------------------------------------------------------------------
# Training set: every account seen so far, labelled by your rule
# ---------------------------------------------------------------------------
def training_set(rows, s, profiles=None, feedback=None):
    """
    Every account in `rows`. y = 1 if your label rule confirms it as a mule.
    The model learns what confirmed mules DO with money (speed, pass-through,
    cash-out, position in the trail), not how many complaints they have.
    Returns (features, y, info).
    """
    rule = label_rule(rows, s)
    confirmed = set(rule.loc[rule["confirmed"], "account_key"])
    feat = build_features(rows, profiles, confirmed, s)
    y = feat["account_key"].isin(confirmed).astype(int)
    info = {"data_from": str(rows["complaint_date"].min().date()),
            "data_to": str(rows["complaint_date"].max().date()),
            "accounts": int(len(feat)), "confirmed_by_rule": int(y.sum()),
            "with_profile": int(feat["days_open"].notna().sum())}
    # Feedback: an analyst's decision overrides the rule's label for that account.
    if feedback is not None and len(feedback):
        fb = feedback.drop_duplicates("account_key", keep="last").set_index("account_key")["decision"]
        d = feat["account_key"].map(fb)
        y = np.where(d == "Deeper investigation", 1, np.where(d == "Closed at analyst review", 0, y))
        info["feedback_used"] = int(d.notna().sum())
        info["feedback_mules"] = int((d == "Deeper investigation").sum())
    return feat, np.asarray(y).astype(int), info


def unconfirmed(rows, s, profiles=None):
    """The accounts the model is for: seen in `rows`, not (yet) confirmed by
    your rule. Returns (features of those accounts, rule table for all)."""
    rule = label_rule(rows, s)
    confirmed = set(rule.loc[rule["confirmed"], "account_key"])
    feat = build_features(rows, profiles, confirmed, s)
    return feat[~feat["account_key"].isin(confirmed)].reset_index(drop=True), rule


# ---------------------------------------------------------------------------
# Train and score
# ---------------------------------------------------------------------------
def train(feat, y, c=1.0, balanced=False, names=None):
    """Fit a logistic regression on standardised signals. Returns a plain dict
    (saved as JSON) holding every number needed to score: no hidden parts.
    A missing value (no profile) is set to the average, so it neither raises
    nor lowers the score."""
    from sklearn.linear_model import LogisticRegression

    names = list(names or FEATURE_NAMES)
    if all(feat[n].isna().all() for n in PROFILE_SIGNALS if n in names):
        names = [n for n in names if n not in PROFILE_SIGNALS]      # no profile file given
    x = _matrix(feat, names)
    mean = np.nan_to_num(np.nanmean(x, axis=0))
    x = np.where(np.isnan(x), mean, x)
    std = x.std(axis=0)
    std[std == 0] = 1.0
    z = (x - mean) / std
    lr = LogisticRegression(C=c, max_iter=5000, class_weight="balanced" if balanced else None)
    lr.fit(z, y)
    return {
        "model_kind": MODEL_KIND, "c": c, "balanced": balanced,
        "features": names,
        "transform": [SPEC[n][1] for n in names],
        "mean": mean.round(6).tolist(), "std": std.round(6).tolist(),
        "weights": lr.coef_[0].round(6).tolist(),
        "intercept": round(float(lr.intercept_[0]), 6),
        "trained_on_accounts": int(len(y)), "trained_on_positives": int(y.sum()),
    }


def model_version(model):
    body = json.dumps({k: model[k] for k in ("features", "mean", "std", "weights", "intercept")},
                      sort_keys=True).encode()
    return "risk-lr-" + hashlib.sha256(body).hexdigest()[:10]


def score(model, feat):
    """Score each account 0-100 with its reasons. Uses only numbers in `model`."""
    names = list(model["features"])
    unknown = [n for n in names if n not in SPEC]
    if unknown:
        raise ValueError(f"The model file uses signals this code does not know: {unknown}")
    x = _matrix(feat, names)
    mean = np.array(model["mean"])
    missing = np.isnan(x)
    x = np.where(missing, mean, x)
    z = (x - mean) / np.array(model["std"])
    contrib = z * np.array(model["weights"])
    logit = contrib.sum(axis=1) + model["intercept"]
    prob = 1 / (1 + np.exp(-logit))
    out = feat[["account_key", "account_last4"]].copy()
    out["probability"] = prob.round(4)
    out["score"] = np.floor(prob * 100).astype(int)
    up, down = [], []
    for i in range(len(feat)):
        order = np.argsort(-contrib[i])
        up.append("; ".join(_say(feat.iloc[i], names[j]) for j in order[:3] if contrib[i, j] > 0.05))
        low = np.argmin(contrib[i])
        down.append(_say(feat.iloc[i], names[low]) if contrib[i, low] < -0.05 else "")
    out["raised_by"] = up
    out["lowered_by"] = down
    return out


def apply_link_rule(scored, feat, s):
    """
    Your link rule (version 2, added 11 Dec 2026 at your choice): an account
    that shares a device, mobile number or IP with link_rule_min_confirmed or
    more confirmed mules goes to an analyst whatever its score. Adds a
    link_rule column (True/False) and puts the reason first in raised_by.
    The score itself is not changed. Setting 0 switches the rule off.
    """
    out = scored.copy()
    k = s.get("link_rule_min_confirmed", 0)
    n = out["account_key"].map(feat.set_index("account_key")["shared_with_confirmed"]) \
        if "shared_with_confirmed" in feat.columns else pd.Series(0, index=out.index)
    n = n.fillna(0)
    out["link_rule"] = (k > 0) & (n >= k)
    hit = out["link_rule"]
    out.loc[hit, "raised_by"] = [
        f"LINK RULE: shares a device, mobile or IP with {int(v)} confirmed mule(s)"
        + (f"; {r}" if r else "") for v, r in zip(n[hit], out.loc[hit, "raised_by"])]
    return out


def sent_to_analyst(scored, s, line=None):
    """True where the account goes to an analyst: score at the line, or the link rule."""
    line = s["band_analyst_from"] if line is None else line
    flag = scored["score"] >= line
    if "link_rule" in scored.columns:
        flag = flag | scored["link_rule"].astype(bool)
    return flag


def _say(row, name):
    _, _, _, sentence = SPEC[name]
    v = float(row[name])
    if isinstance(sentence, tuple):
        return sentence[0] if v >= 0.5 else sentence[1]
    return sentence.format(v=v, p=v * 100)


def weights_table(model):
    """The model's weights in plain words, biggest effect first."""
    t = pd.DataFrame({"signal": model["features"],
                      "meaning": [SPEC[n][2] for n in model["features"]],
                      "weight": model["weights"]})
    t["direction"] = np.where(t["weight"] > 0, "raises the score", "lowers the score")
    return t.reindex(t["weight"].abs().sort_values(ascending=False).index).reset_index(drop=True)


# ---------------------------------------------------------------------------
# Routing
# ---------------------------------------------------------------------------
def band(score_value, s):
    if score_value >= s["band_priority_from"]:
        return "Priority (same day)"
    if score_value >= s["band_analyst_from"]:
        return "Analyst review"
    if score_value >= s["band_watch_from"]:
        return "Watchlist"
    return "Cleared"


BAND_ORDER = ["Priority (same day)", "Analyst review", "Watchlist", "Cleared"]


def qa_sample(scored, s, seed):
    """Pick qa_sample_pct of the cleared accounts at random (at least 1 if any)."""
    cleared = scored.index[scored["band"] == "Cleared"].tolist()
    if not cleared:
        return set()
    n = max(1, math.ceil(len(cleared) * s["qa_sample_pct"] / 100))
    return set(random.Random(seed).sample(cleared, min(n, len(cleared))))


def analyst_rating(ticks, checklist, s):
    """Stage 2. ticks = {check_id: True/False}. Rating = points ticked / all
    points, as a %. At or above analyst_escalate_from -> Deeper investigation."""
    total = float(checklist["points"].sum())
    got = float(sum(p for c, p in zip(checklist["check_id"], checklist["points"]) if ticks.get(c)))
    pct = round(got / total * 100, 1) if total else 0.0
    decision = ("Deeper investigation" if pct >= s["analyst_escalate_from"]
                else "Closed at analyst review")
    return pct, decision


# ---------------------------------------------------------------------------
# Measuring (synthetic answer key only)
# ---------------------------------------------------------------------------
def evaluate(scored, truth, s, line=None):
    """
    scored: account_key, score. truth: account_key, true_mule (0/1).
    At the line (default band_analyst_from), plus any account the link rule
    sends to an analyst (when scored has a link_rule column):
      recall          = mules at or above the line / all mules scored
      false_flag_pct  = genuine accounts at or above the line / all genuine scored
      precision       = mules at or above the line / all accounts at or above the line
    """
    line = s["band_analyst_from"] if line is None else line
    m = scored.merge(truth, on="account_key", how="inner")
    flag = sent_to_analyst(m, s, line)
    mules, clean = m["true_mule"] == 1, m["true_mule"] == 0
    tp, fp = int((flag & mules).sum()), int((flag & clean).sum())
    return {
        "line": line, "accounts": int(len(m)), "mules": int(mules.sum()),
        "genuine": int(clean.sum()), "flagged": int(flag.sum()),
        "mules_caught": tp, "genuine_flagged": fp,
        "recall_pct": round(tp / mules.sum() * 100, 1) if mules.sum() else None,
        "false_flag_pct": round(fp / clean.sum() * 100, 1) if clean.sum() else None,
        "precision_pct": round(tp / flag.sum() * 100, 1) if flag.sum() else None,
    }


def passes(result, s):
    """Pass/fail against the pass marks in the settings file."""
    return {
        "recall": result["recall_pct"] is not None and result["recall_pct"] >= s["pass_min_recall_pct"],
        "false_flags": result["false_flag_pct"] is not None
        and result["false_flag_pct"] <= s["pass_max_false_flag_pct"],
        "precision": result["precision_pct"] is not None
        and result["precision_pct"] >= s["pass_min_alert_precision_pct"],
    }


def threshold_table(scored, truth, s, lines=(20, 30, 40, 50, 60, 70, 80, 90)):
    return pd.DataFrame([evaluate(scored, truth, s, ln) for ln in lines])


# ---------------------------------------------------------------------------
# Version 2: drift check
# ---------------------------------------------------------------------------
def _bins(values, edges):
    idx = np.searchsorted(edges, values, side="right")
    return np.bincount(idx, minlength=len(edges) + 1) / max(len(values), 1)


def drift_reference(model, feat, scores, fraud_types):
    """What the training data looked like, saved inside the model file so a
    later drift check can compare new data with it."""
    names = model["features"]
    x = _matrix(feat, names)
    ref = {"features": {}, "fraud_types": sorted(set(map(str, fraud_types))),
           "accounts": int(len(feat))}
    for j, n in enumerate(names):
        v = x[:, j][~np.isnan(x[:, j])]
        edges = np.unique(np.quantile(v, np.linspace(0.1, 0.9, 9))) if len(v) else np.array([0.0])
        ref["features"][n] = {"edges": edges.round(6).tolist(),
                              "shares": _bins(v, edges).round(6).tolist()}
    edges = [20, 40, 60, 80]
    ref["score"] = {"edges": edges, "shares": _bins(np.asarray(scores), edges).round(6).tolist()}
    return ref


def psi(expected, actual):
    """Population stability index: 0 = same mix; 0.1 = small shift; 0.25+ = big shift."""
    e = np.clip(np.asarray(expected, float), 1e-4, None)
    a = np.clip(np.asarray(actual, float), 1e-4, None)
    return float(np.sum((a - e) * np.log(a / e)))


def drift_check(model, feat, scores, fraud_type_counts, s):
    """
    Compare new data with the training data saved in the model file.
    Returns a table: what, PSI, status (Stable / Watch / Act) and a plain note.
    fraud_type_counts: {fraud type: complaints} in the new data.
    """
    ref = model.get("reference")
    if not ref:
        raise ValueError("This model file has no reference data. Retrain it with version 2.")
    names = model["features"]
    x = _matrix(feat, names)
    out = []

    def status(v):
        return ("Act" if v >= s["drift_psi_act"] else "Watch" if v >= s["drift_psi_watch"]
                else "Stable")

    for j, n in enumerate(names):
        r = ref["features"][n]
        v = x[:, j][~np.isnan(x[:, j])]
        if not len(v):
            continue
        p = round(psi(r["shares"], _bins(v, np.array(r["edges"]))), 3)
        out.append({"what": n, "meaning": SPEC[n][2], "psi": p, "status": status(p)})
    p = round(psi(ref["score"]["shares"], _bins(np.asarray(scores), ref["score"]["edges"])), 3)
    out.append({"what": "score", "meaning": "Mix of scores across the bands", "psi": p,
                "status": status(p)})
    total = max(sum(fraud_type_counts.values()), 1)
    for t, n in sorted(fraud_type_counts.items(), key=lambda kv: -kv[1]):
        if str(t) not in ref["fraud_types"]:
            share = 100 * n / total
            out.append({"what": f"new fraud type: {t}",
                        "meaning": f"{n} complaints ({share:.1f}%) of a type the model never saw",
                        "psi": None,
                        "status": "Act" if share >= s["drift_new_type_pct"] else "Watch"})
    return pd.DataFrame(out)


# ---------------------------------------------------------------------------
# Version 2: champion and challenger
# ---------------------------------------------------------------------------
def challenger_wins(champ, chall, s):
    """
    The rule for replacing the current model (the champion) with a new one
    (the challenger), both measured on the same accounts:
      1. the challenger must meet the false-flag cap and the precision mark;
      2. it must not fail any pass mark the champion meets;
      3. it must catch at least challenger_min_gain_pts more mules (percentage
         points), or catch as many with at least that many points fewer
         false flags.
    Returns (True/False, reason in plain words).
    """
    pc, ph = passes(champ, s), passes(chall, s)
    if not (ph["false_flags"] and ph["precision"]):
        return False, "the challenger breaks the false-flag cap or the precision mark"
    lost = [k for k in pc if pc[k] and not ph[k]]
    if lost:
        return False, "the challenger fails a pass mark the current model meets: " + ", ".join(lost)
    gain = (chall["recall_pct"] or 0) - (champ["recall_pct"] or 0)
    ff_cut = (champ["false_flag_pct"] or 0) - (chall["false_flag_pct"] or 0)
    g = s["challenger_min_gain_pts"]
    if gain >= g:
        return True, f"the challenger catches {gain:.1f} points more mules"
    if gain >= 0 and ff_cut >= g:
        return True, f"the challenger catches as many mules with {ff_cut:.1f} points fewer false flags"
    return False, (f"not better enough: {gain:+.1f} points catch rate, {-ff_cut:+.1f} points "
                   f"false flags (needs {g:g} points)")
