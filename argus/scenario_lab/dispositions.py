"""Alert disposition loop for the Scenario lab.

An investigator looks at each alert and records one decision:

  True positive   the activity stays suspicious after review (escalate, consider an STR)
  False positive  the activity has an innocent explanation

with a reason code from a fixed list and a short note. Every decision is
written to an append-only file in which each line carries the SHA-256 of the
line before it (a hash chain), so a later edit or a deleted line shows up when
the chain is checked. A changed decision is a new line; the old line stays.

Why this matters for tuning: in a bank the answer key is not known. What the
bank has is the investigators' dispositions. They show, for each rule, how
many alerts turned out to be real (precision, which THEMIS calls yield) and
what the false alerts have in common (the reason codes). They do NOT show the
mules a rule never alerted on. That is what below-the-line testing (btl.py)
is for, so the two features work as a pair.

Simulated investigator: on synthetic data the lab can fill in decisions from
the answer key with a chosen error rate, so the loop can be shown end to end.
Those lines are marked simulated=True and can be left out of every figure.

Store: dispositions/dispositions.jsonl beside this file, or the file named by
the SCENARIO_LAB_DISPOSITIONS setting. Export for THEMIS:
dispositions/themis_feed.csv (read by themis/tuning/disposition_feed.py).
Synthetic data only.
"""
from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

import rules as R

HERE = Path(__file__).resolve().parent
STORE = HERE / "dispositions" / "dispositions.jsonl"
GENESIS = "0" * 64

DECISIONS = {
    "true_positive": "True positive: still suspicious after review",
    "false_positive": "False positive: innocent explanation found",
}
REASONS = {
    "true_positive": {
        "TP_MULE_PATTERN": "Mule pattern confirmed on review",
        "TP_NO_RATIONALE": "Customer could not explain the activity",
        "TP_NETWORK_LINK": "Linked to other flagged accounts",
        "TP_FRAUD_REPORT": "Linked to a fraud report (fictional)",
    },
    "false_positive": {
        "FP_BUSINESS": "Genuine business takings",
        "FP_FAMILY": "Family or salary transfers",
        "FP_ONE_OFF": "Documented one-off event (property sale, refund)",
        "FP_KNOWN_PROFILE": "Matches the known customer profile",
        "FP_DATA": "Data quality problem",
    },
}
ALL_REASONS = {k: v for d in REASONS.values() for k, v in d.items()}
MIN_NOTE = 10          # characters; a real decision needs a short rationale
SIM_PREFIX = "sim:"    # actor name of the simulated investigator


class DispositionError(ValueError):
    pass


# ----------------------------------------------------------------- helpers
def store_path(path=None) -> Path:
    return Path(path or os.environ.get("SCENARIO_LAB_DISPOSITIONS") or STORE)


def feed_path(path=None) -> Path:
    return store_path(path).with_name("themis_feed.csv")


def _canonical(obj) -> str:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"), default=str)


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def now_utc() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def dataset_key(ds) -> str:
    """Short fingerprint of the test data settings, so an alert id means the same alert on the same data."""
    core = {k: ds.settings[k] for k in sorted(ds.settings) if k != "typologies"}
    return _sha(_canonical(core))[:10]


def setting_fp(setting: dict) -> str:
    core = {"params": setting["params"], "overrides": setting["overrides"], "population": sorted(setting["population"])}
    return _sha(_canonical(core))[:12]


def alert_id(dkey: str, sid: str, account_id: str, alert_t, btl: bool = False) -> str:
    raw = f"{dkey}|{sid}|{account_id}|{int(alert_t)}|{'btl' if btl else 'live'}"
    return ("BTL-" if btl else "AL-") + _sha(raw)[:12]


def _num(v):
    if isinstance(v, (np.integer,)):
        return int(v)
    if isinstance(v, (np.floating, float)):
        return round(float(v), 4)
    return v


# ----------------------------------------------------------------- queue
def alert_queue(lab, sid: str, setting: dict, path=None) -> pd.DataFrame:
    """The current alerts of one rule, each with its id, the measures that fired it and its latest decision."""
    res = lab.run(sid, setting)
    al = res["alerts"].copy()
    dkey = dataset_key(lab.ds)
    cols = [c[0] for c in R.RULES[sid]["conditions"]]
    m = lab.measures(sid, setting)[["account_id", "anchor_t"] + cols]
    al = al.merge(m.rename(columns={"anchor_t": "alert_t"}), on=["account_id", "alert_t"], how="left")
    al["alert_id"] = [alert_id(dkey, sid, a, t) for a, t in zip(al["account_id"], al["alert_t"])]
    al["scenario_id"] = sid
    al["dataset_key"] = dkey
    al["setting_fp"] = setting_fp(setting)
    last = latest(path)
    status = last.set_index("alert_id")["decision"].to_dict() if len(last) else {}
    al["status"] = al["alert_id"].map(status).fillna("pending")
    keep = ["alert_id", "scenario_id", "account_id", "segment", "alert_time", "alert_t", "status", "reason", "dataset_key", "setting_fp"] + cols
    return al[keep + [c for c in ("role", "typology", "lookalike_of") if c in al.columns]]


# ----------------------------------------------------------------- store
def load(path=None) -> list[dict]:
    p = store_path(path)
    if not p.exists():
        return []
    out = []
    for line in p.read_text(encoding="utf-8").splitlines():
        if line.strip():
            out.append(json.loads(line))
    return out


def verify(path=None) -> dict:
    """Walk the hash chain. ok=False names the first line that does not match."""
    prev = GENESIS
    rows = load(path)
    for i, e in enumerate(rows, 1):
        body = {k: v for k, v in e.items() if k != "hash"}
        if e.get("prev_hash") != prev:
            return dict(ok=False, lines=len(rows), first_bad=i, problem="line does not point to the line before it")
        if _sha(prev + _canonical(body)) != e.get("hash"):
            return dict(ok=False, lines=len(rows), first_bad=i, problem="line was changed after it was written")
        prev = e["hash"]
    return dict(ok=True, lines=len(rows), first_bad=None, problem=None, head=prev)


def record(*, alert: dict, decision: str, reason_code: str, note: str, actor: str, path=None,
           simulated: bool = False, btl_sample: bool = False, level: str | None = None, ts: str | None = None) -> dict:
    """Append one decision. alert: a row of alert_queue() or btl.sample() as a dict."""
    actor = (actor or "").strip()
    note = (note or "").strip()
    if decision not in DECISIONS:
        raise DispositionError(f"Decision must be one of {', '.join(DECISIONS)}.")
    if reason_code not in REASONS[decision]:
        raise DispositionError(f"Reason {reason_code} does not fit a {decision.replace('_', ' ')} decision.")
    if not actor:
        raise DispositionError("Write who made the decision.")
    if actor.startswith("agent:"):
        raise DispositionError("An agent cannot disposition an alert. A named investigator must.")
    if simulated != actor.startswith(SIM_PREFIX):
        raise DispositionError("Only the simulated investigator (name starting 'sim:') may write simulated decisions.")
    if not simulated and len(note) < MIN_NOTE:
        raise DispositionError(f"Write a short note on why (at least {MIN_NOTE} characters).")
    sid = alert["scenario_id"]
    cols = [c[0] for c in R.RULES[sid]["conditions"]]
    p = store_path(path)
    rows = load(p)
    chk = verify(p)
    if not chk["ok"]:
        raise DispositionError(f"The disposition file fails its check at line {chk['first_bad']} ({chk['problem']}). Nothing written.")
    prev = rows[-1]["hash"] if rows else GENESIS
    body = dict(
        seq=len(rows) + 1, ts=ts or now_utc(), actor=actor, alert_id=alert["alert_id"], scenario_id=sid,
        account_id=alert["account_id"], segment=alert.get("segment"), dataset_key=alert.get("dataset_key"),
        alert_time=str(alert.get("alert_time")), alert_t=_num(alert.get("alert_t")), setting_fp=alert.get("setting_fp"),
        decision=decision, reason_code=reason_code, note=note, simulated=bool(simulated),
        btl_sample=bool(btl_sample), level=level,
        measures={c: _num(alert[c]) for c in cols if c in alert and pd.notna(alert[c])},
        prev_hash=prev,
    )
    body["hash"] = _sha(prev + _canonical({k: v for k, v in body.items()}))
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "a", encoding="utf-8") as fh:
        fh.write(_canonical(body) + "\n")
    return body


def frame(path=None, include_simulated: bool = True) -> pd.DataFrame:
    rows = load(path)
    cols = ["seq", "ts", "actor", "alert_id", "scenario_id", "account_id", "segment", "dataset_key", "alert_time", "alert_t",
            "setting_fp", "decision", "reason_code", "note", "simulated", "btl_sample", "level", "measures"]
    df = pd.DataFrame(rows, columns=cols) if rows else pd.DataFrame(columns=cols)
    if not include_simulated and len(df):
        df = df[~df["simulated"].astype(bool)]
    return df


def latest(path=None, include_simulated: bool = True) -> pd.DataFrame:
    """One row per alert: the most recent decision (earlier ones stay in the file as history)."""
    df = frame(path, include_simulated)
    if df.empty:
        return df
    return df.sort_values("seq").groupby("alert_id", sort=False).tail(1).reset_index(drop=True)


# ------------------------------------------------------------- simulation
def simulate(lab, queue: pd.DataFrame, accuracy: float = 0.95, limit: int | None = None, seed: int = 1, path=None,
             btl_sample: bool = False, level: str | None = None) -> int:
    """Fill in decisions from the answer key, wrong on (1 - accuracy) of alerts. Skips alerts already decided."""
    rng = np.random.default_rng(seed)
    done = set(latest(path)["alert_id"]) if len(latest(path)) else set()
    todo = queue[~queue["alert_id"].isin(done)]
    if limit:
        todo = todo.head(int(limit))
    n = 0
    for _, a in todo.iterrows():
        role = lab.role.get(a["account_id"])
        truth = role == "mule"
        call = truth if rng.random() < accuracy else not truth
        if call:
            dec, rc = "true_positive", "TP_MULE_PATTERN"
        else:
            dec = "false_positive"
            seg = a.get("segment")
            rc = "FP_BUSINESS" if seg in ("merchant", "self_employed") else "FP_ONE_OFF" if role == "look-alike" else "FP_KNOWN_PROFILE"
        record(alert=a.to_dict(), decision=dec, reason_code=rc, note="simulated from the synthetic answer key",
               actor=f"{SIM_PREFIX}investigator", simulated=True, btl_sample=btl_sample, level=level, path=path)
        n += 1
    return n


# ----------------------------------------------------------- performance
def performance(path=None, include_simulated: bool = True, tier_fn=None, scenario_id: str | None = None) -> pd.DataFrame:
    """Per rule, from dispositions of live (above-the-line) alerts: reviewed, true and false positives, precision
    (THEMIS yield), the THEMIS tier on yield alone, and the most common false-positive reason.
    BTL sample reviews are reported separately as the below-the-line hit rate."""
    df = latest(path, include_simulated)
    cols = ["scenario_id", "reviewed", "true_positive", "false_positive", "precision_pct", "tier_on_yield",
            "top_fp_reason", "btl_reviewed", "btl_true_positive", "btl_hit_rate_pct"]
    if df.empty:
        return pd.DataFrame(columns=cols)
    if scenario_id:
        df = df[df["scenario_id"] == scenario_id]
    rows = []
    for sid, g in df.groupby("scenario_id"):
        live, btl = g[~g["btl_sample"].astype(bool)], g[g["btl_sample"].astype(bool)]
        tp, fp = int((live["decision"] == "true_positive").sum()), int((live["decision"] == "false_positive").sum())
        prec = round(100 * tp / (tp + fp), 1) if tp + fp else None
        fps = live.loc[live["decision"] == "false_positive", "reason_code"]
        btp = int((btl["decision"] == "true_positive").sum())
        rows.append(dict(scenario_id=sid, reviewed=tp + fp, true_positive=tp, false_positive=fp, precision_pct=prec,
                         tier_on_yield=(tier_fn(prec, None, None) if tier_fn and prec is not None else None),
                         top_fp_reason=(ALL_REASONS.get(fps.mode().iloc[0]) if len(fps) else None),
                         btl_reviewed=len(btl), btl_true_positive=btp,
                         btl_hit_rate_pct=round(100 * btp / len(btl), 1) if len(btl) else None))
    return pd.DataFrame(rows, columns=cols)


def reason_mix(path=None, scenario_id: str | None = None, include_simulated: bool = True) -> pd.DataFrame:
    df = latest(path, include_simulated)
    if df.empty:
        return pd.DataFrame(columns=["reason_code", "reason", "decision", "alerts"])
    df = df[~df["btl_sample"].astype(bool)]
    if scenario_id:
        df = df[df["scenario_id"] == scenario_id]
    out = df.groupby(["reason_code", "decision"]).size().reset_index(name="alerts")
    out["reason"] = out["reason_code"].map(ALL_REASONS)
    return out[["reason_code", "reason", "decision", "alerts"]].sort_values("alerts", ascending=False)


def above_line_tuning(path, sid: str, setting: dict, steps=(1.0, 1.1, 1.2, 1.3, 1.5), include_simulated: bool = True,
                      alert_ids=None) -> pd.DataFrame:
    """What raising one threshold would do to the alerts already reviewed: true positives kept, false ones removed.
    Uses the measures stored with each decision, so no data is re-read. Pass alert_ids (the ids in the current
    alert queue) so only alerts the current settings still raise are counted."""
    cols = ["parameter", "label", "current", "tested_value", "step", "tp_kept", "tp_lost", "fp_removed", "fp_left",
            "precision_after_pct"]
    df = latest(path, include_simulated)
    rows = []
    if not df.empty:
        df = df[(df["scenario_id"] == sid) & ~df["btl_sample"].astype(bool)]
        if alert_ids is not None:
            df = df[df["alert_id"].isin(set(alert_ids))]
    if df.empty:
        return pd.DataFrame(columns=cols)
    tp_all = int((df["decision"] == "true_positive").sum())
    fp_all = int((df["decision"] == "false_positive").sum())
    for meas, op, par, _words, _fmt in R.RULES[sid]["conditions"]:
        base = float(setting["params"][par])
        label = setting["meta"].get(par, {}).get("label", par)
        vals = df["measures"].map(lambda m: (m or {}).get(meas))
        segs = df["segment"]
        for s in steps:
            def thr(seg):
                b = float(setting["overrides"].get(par, {}).get(seg, base))
                return b * s if op == ">=" else b / s
            keep = [(v is not None) and ((v >= thr(sg) - 1e-9) if op == ">=" else (v <= thr(sg) + 1e-9)) for v, sg in zip(vals, segs)]
            keep = pd.Series(keep, index=df.index)
            tpk = int(((df["decision"] == "true_positive") & keep).sum())
            fpl = int(((df["decision"] == "false_positive") & keep).sum())
            rows.append(dict(parameter=par, label=label, current=base, tested_value=round(base * s if op == ">=" else base / s, 4),
                             step=f"{int(round(s * 100))}%", tp_kept=tpk, tp_lost=tp_all - tpk, fp_removed=fp_all - fpl,
                             fp_left=fpl, precision_after_pct=round(100 * tpk / (tpk + fpl), 1) if tpk + fpl else None))
    return pd.DataFrame(rows, columns=cols)


# ---------------------------------------------------------------- THEMIS
FEED_COLS = ["scenario_id", "alert_id", "account_id", "segment", "alert_time", "is_true_positive", "reason_code",
             "disposed_by", "disposed_at", "simulated", "btl_sample", "level", "target_scenario", "pattern_start"]


def themis_feed(path=None) -> pd.DataFrame:
    """Latest decisions in the shape THEMIS reads (themis/tuning/disposition_feed.py).
    target_scenario and pattern_start mirror THEMIS's labels table, so THEMIS can score on dispositions."""
    df = latest(path)
    if df.empty:
        return pd.DataFrame(columns=FEED_COLS)
    out = pd.DataFrame(dict(
        scenario_id=df["scenario_id"], alert_id=df["alert_id"], account_id=df["account_id"], segment=df["segment"],
        alert_time=df["alert_time"], is_true_positive=(df["decision"] == "true_positive").astype(int),
        reason_code=df["reason_code"], disposed_by=df["actor"], disposed_at=df["ts"], simulated=df["simulated"].astype(bool),
        btl_sample=df["btl_sample"].astype(bool), level=df["level"], target_scenario=df["scenario_id"],
        pattern_start=df["alert_time"]))
    return out[FEED_COLS]


def export_for_themis(path=None, out=None) -> Path:
    out = Path(out or os.environ.get("THEMIS_DISPOSITIONS") or feed_path(path))
    out.parent.mkdir(parents=True, exist_ok=True)
    themis_feed(path).to_csv(out, index=False)
    return out
