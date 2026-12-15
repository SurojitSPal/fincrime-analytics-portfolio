"""STR narrative drafter.

Turns one reviewed alert into a draft suspicious transaction report (STR)
narrative in the who / what / when / where / why / how shape that FIU
reporting guidance commonly asks for, and sends it to the AEGIS approval
queue as a pending item. It never files anything: there is no filing code in
ARGUS. Filing is done by the Principal Officer, outside this tool, after the
named people have signed in AEGIS.

How the draft is built (default, no AI, no cost):
  1. Facts are read from the synthetic data for the alert window only: the
     account profile, credits, debits by channel, timing, places, devices.
  2. Each sentence of the narrative is a fixed template filled from those
     facts, so every figure in the text can be traced to a field. The facts
     table travels with the draft for the reviewer to check.
  3. The draft is refused unless an investigator has marked the alert a true
     positive (dispositions.py): no draft without a human decision.

Optional AI polish (off by default): with ARGUS_STR_LLM=1, a model name in
ARGUS_STR_LLM_MODEL and the anthropic package and key on the PC, a language
model may rephrase the template text. A guard then checks that the rewrite
adds no number, date or account id that is not in the template; if it does,
the rewrite is thrown away and the template text is kept.

Synthetic data only. The account ids are fictional.
"""
from __future__ import annotations

import json
import os
import re
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

import dispositions as D
import generator as G
import integrations as I
import rules as R
from typologies import TYPOLOGIES

HERE = Path(__file__).resolve().parent
OUT = HERE / "str_drafts"
KIND, SUBJECT, MAKER = "str_draft", "argus_str_drafter", "agent:str_drafter"
ROLES = ["owner", "reviewer"]     # owner signs as Principal Officer, reviewer as second check
TEMPLATE_VERSION = "STR template v1 (rule-based)"
CHANNEL_WORDS = {"ATM": "card ATM withdrawals", "UPI_ATM": "cardless UPI-ATM withdrawals", "UPI": "UPI transfers",
                 "IMPS": "IMPS transfers", "NEFT": "NEFT transfers", "RTGS": "RTGS transfers", "CASH_DEP": "cash deposits",
                 "POS": "card payments", "CASH_WD": "branch cash withdrawals"}
CPT_WORDS = {"individual": "individuals", "business": "businesses", "vda": "crypto exchanges or P2P sellers",
             "gaming": "gaming or payment collectors", "own_account": "the customer's own accounts", "merchant": "merchants"}


class DraftRefused(Exception):
    pass


# ------------------------------------------------------------------ formats
def inr(x) -> str:
    """Indian digit grouping: 245000 -> ₹2,45,000."""
    x = int(round(float(x)))
    s, neg = str(abs(x)), x < 0
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        head = ",".join([head[max(0, i - 2):i] for i in range(len(head), 0, -2)][::-1])
        s = head + "," + tail
    return ("-₹" if neg else "₹") + s


def when(ts) -> str:
    return pd.Timestamp(ts).strftime("%d %b %Y %H:%M")


def day(ts) -> str:
    return pd.Timestamp(ts).strftime("%d %b %Y")


def _join(items):
    items = [i for i in items if i]
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1] if items else ""


# ------------------------------------------------------------------- facts
def facts(lab, sid: str, setting: dict, alert: dict) -> dict:
    """Everything the narrative may say, read from the synthetic data for the alert window."""
    aid = alert["account_id"]
    t0 = int(alert["alert_t"])
    t1 = t0 + int(R.window_hours(sid, setting) * 3600)
    acc = lab.ds.accounts.set_index("account_id").loc[aid]
    tx = lab.ds.txns[lab.ds.txns["account_id"] == aid]
    w = tx[(tx["t"] >= t0) & (tx["t"] <= t1)]
    before = tx[tx["t"] < t0]
    cr, dr = w[w["direction"] == "CR"], w[w["direction"] == "DR"]
    third = cr[cr["counterparty_type"].isin(["individual", "business", "gaming"])]
    start = G.PERIOD_START + pd.Timedelta(seconds=t0)
    end = G.PERIOD_START + pd.Timedelta(seconds=t1)
    income = float(acc["declared_monthly_income"] or 0)
    by_ch = dr.groupby("channel")["amount"].agg(["count", "sum"]).sort_values("sum", ascending=False)
    cash_ch = dr[dr["channel"].isin(["ATM", "UPI_ATM", "CASH_WD"])]
    out_total = float(dr["amount"].sum())
    in_total = float(cr["amount"].sum())
    gap_days = None
    if len(before):
        gap_days = round((t0 - int(before["t"].max())) / 86400)
    f = dict(
        alert_id=alert["alert_id"], scenario_id=sid, rule_name=R.RULES[sid]["name"], rule_logic=R.logic_text(sid, setting),
        rule_reason=str(alert.get("reason") or ""), account_id=aid, segment=str(acc["segment"]).replace("_", " "),
        open_date=day(acc["open_date"]), account_age_days=int((start - acc["open_date"]).days),
        declared_monthly_income=income, window_start=when(start), window_end=when(end),
        window_hours=round(R.window_hours(sid, setting)),
        credits_count=int(len(cr)), credits_total=in_total, third_party_credits=int(len(third)),
        distinct_senders=int(third["counterparty"].nunique()),
        sender_types=sorted(third["counterparty_type"].dropna().unique().tolist()),
        credit_channels=sorted(cr["channel"].dropna().unique().tolist()),
        first_credit=when(G.PERIOD_START + pd.Timedelta(seconds=int(cr["t"].min()))) if len(cr) else None,
        last_credit=when(G.PERIOD_START + pd.Timedelta(seconds=int(cr["t"].max()))) if len(cr) else None,
        debits_count=int(len(dr)), debits_total=out_total,
        debit_channels=[dict(channel=c, count=int(r["count"]), total=float(r["sum"])) for c, r in by_ch.iterrows()],
        payee_types=sorted(dr["counterparty_type"].dropna().unique().tolist()),
        cash_out_total=float(cash_ch["amount"].sum()), cash_out_places=int(cash_ch["location"].nunique()),
        night_cash_out=int(((pd.to_datetime(cash_ch["timestamp"]).dt.hour < 6) | (pd.to_datetime(cash_ch["timestamp"]).dt.hour >= 22)).sum())
        if len(cash_ch) else 0,
        deposit_branches=int(cr.loc[cr["channel"] == "CASH_DEP", "location"].nunique()),
        share_out=(out_total / in_total) if in_total else None,
        income_multiple=(in_total / income) if income else None,
        devices=int(w["device_id"].nunique()), accounts_on_device=int(lab.P.cluster.get(aid, 1)),
        days_silent_before=gap_days,
        typologies=[dict(id=t, name=TYPOLOGIES[t]["name"], red_flags=TYPOLOGIES[t]["red_flags"], source=TYPOLOGIES[t]["source"])
                    for t in R.RULES[sid]["targets"]],
    )
    return f


# --------------------------------------------------------------- narrative
def narrative(f: dict, disp: dict) -> list[tuple[str, str]]:
    """Sections of the draft, each a fixed template filled from facts. Wording stays neutral: 'appears',
    'is consistent with', never a finding of guilt."""
    inc = inr(f["declared_monthly_income"]) if f["declared_monthly_income"] else "not recorded"
    senders = _join([CPT_WORDS.get(t, t) for t in f["sender_types"]]) or "third parties"
    outs = _join([f"{d['count']} {CHANNEL_WORDS.get(d['channel'], d['channel'])} ({inr(d['total'])})" for d in f["debit_channels"][:4]])
    share = f"{f['share_out']:.0%}" if f["share_out"] is not None else "none"
    mult = f"{f['income_multiple']:.1f}" if f["income_multiple"] is not None else "n/a"
    ty = f["typologies"][0]
    S = []
    S.append(("1. Subject", f"Account {f['account_id']} (fictional), customer segment {f['segment']}, opened on {f['open_date']} "
                            f"({f['account_age_days']} days before the activity), declared monthly income {inc}."))
    S.append(("2. Summary of suspicion",
              f"Between {f['window_start']} and {f['window_end']} the account received {inr(f['credits_total'])} in "
              f"{f['credits_count']} credits and sent out {inr(f['debits_total'])} ({share} of what came in). "
              f"The pattern is consistent with the typology '{ty['name']}' and was raised by rule {f['scenario_id']} "
              f"({f['rule_name']})."))
    S.append(("3. Who", f"{f['distinct_senders']} different senders ({senders}) paid into the account in the window. "
                        + (f"Money left to {_join([CPT_WORDS.get(t, t) for t in f['payee_types']])}." if f["payee_types"] else "")
                        + (f" The account's device is shared with {f['accounts_on_device'] - 1} other account(s)." if f["accounts_on_device"] > 1 else "")))
    S.append(("4. What", f"Credits: {f['credits_count']} totalling {inr(f['credits_total'])}, of which {f['third_party_credits']} from third parties. "
                         f"Debits: {outs or 'none'}. Inflows equal {mult} times the declared monthly income."))
    S.append(("5. When", f"First credit {f['first_credit'] or 'n/a'}, last credit {f['last_credit'] or 'n/a'}; the rule window is "
                         f"{f['window_hours']} hours from the first credit."
                         + (f" Before this the account had been silent for {f['days_silent_before']} days." if (f["days_silent_before"] or 0) >= 30 else "")))
    where = []
    if f["cash_out_total"]:
        where.append(f"{inr(f['cash_out_total'])} was taken out as cash at {f['cash_out_places']} different location(s)"
                     + (f", {f['night_cash_out']} withdrawal(s) at night" if f["night_cash_out"] else ""))
    if f["deposit_branches"]:
        where.append(f"cash was deposited at {f['deposit_branches']} different branch(es)")
    S.append(("6. Where and how", (_join(where).capitalize() + ". " if where else "") +
              f"Credits came in through {_join(f['credit_channels']) or 'n/a'}."))
    flags = [f"rule conditions met: {f['rule_reason']}"] if f["rule_reason"] else []
    S.append(("7. Why it is suspicious",
              "The activity does not fit the customer profile above. " + (flags[0].capitalize() + ". " if flags else "") +
              "Public red flags for this typology: " + "; ".join(ty["red_flags"]) + "."))
    S.append(("8. Review by the investigator",
              f"Reviewed by {disp['actor']} on {str(disp['ts'])[:10]}: {D.ALL_REASONS.get(disp['reason_code'], disp['reason_code'])}. "
              f"Note: {disp['note']}"))
    S.append(("9. Typology and reference", f"{ty['id']} {ty['name']}. Source: {ty['source']}."))
    S.append(("10. Status", "DRAFT for review. Not filed. It needs sign-off by the Principal Officer (owner) and a second reviewer "
                            "in AEGIS; filing, if approved, is done by the Principal Officer outside ARGUS."))
    S.append(("11. Limits", "Built from synthetic data for the alert window only. Facts outside the window, customer contact, "
                            "KYC documents and linked accounts are not covered and must be checked by the investigator."))
    return S


def facts_table(f: dict) -> pd.DataFrame:
    rows = [("Account", f["account_id"]), ("Segment", f["segment"]), ("Opened", f["open_date"]),
            ("Declared monthly income", inr(f["declared_monthly_income"]) if f["declared_monthly_income"] else "not recorded"),
            ("Window", f"{f['window_start']} to {f['window_end']}"), ("Credits", f"{f['credits_count']} · {inr(f['credits_total'])}"),
            ("Different senders", f["distinct_senders"]), ("Debits", f"{f['debits_count']} · {inr(f['debits_total'])}"),
            ("Cash out", f"{inr(f['cash_out_total'])} at {f['cash_out_places']} place(s)"),
            ("Share sent out", f"{f['share_out']:.0%}" if f["share_out"] is not None else "n/a"),
            ("Times monthly income", f"{f['income_multiple']:.1f}" if f["income_multiple"] is not None else "n/a"),
            ("Accounts on the device", f["accounts_on_device"]), ("Rule", f"{f['scenario_id']} {f['rule_name']}"),
            ("Rule result", f["rule_reason"] or "n/a")]
    return pd.DataFrame(rows, columns=["fact", "value"]).astype(str)


def to_text(sections) -> str:
    return "\n\n".join(f"{h}\n{t}" for h, t in sections)


# ------------------------------------------------------------------- draft
def latest_decision(alert_id: str, path=None) -> dict | None:
    last = D.latest(path)
    if last.empty:
        return None
    m = last[last["alert_id"] == alert_id]
    return m.iloc[-1].to_dict() if len(m) else None


def draft(lab, sid: str, setting: dict, alert: dict, path=None, llm=None, allow_simulated: bool = True) -> dict:
    """Build the draft. Refused unless the alert's latest decision is a true positive."""
    disp = latest_decision(alert["alert_id"], path)
    if disp is None:
        raise DraftRefused("No investigator decision on this alert yet. Review it on the Alert review page first.")
    if disp["decision"] != "true_positive":
        raise DraftRefused("The investigator marked this alert a false positive, so there is nothing to report.")
    if disp.get("simulated") and not allow_simulated:
        raise DraftRefused("The only decision on this alert is simulated. A named investigator must review it first.")
    f = facts(lab, sid, setting, alert)
    sections = narrative(f, disp)
    out = dict(alert_id=alert["alert_id"], scenario_id=sid, account_id=alert["account_id"], made_at=D.now_utc(),
               generated_by=TEMPLATE_VERSION, llm_used=False, sections=sections, text=to_text(sections), facts=f,
               disposition={k: disp[k] for k in ("seq", "actor", "ts", "decision", "reason_code", "note", "simulated")},
               warnings=[], auto_file=False,
               filing="Not filed. Filing is done by the Principal Officer outside ARGUS after AEGIS sign-off.")
    if disp.get("simulated"):
        out["warnings"].append("The investigator decision is simulated (synthetic demo). A real draft needs a named reviewer.")
    use_llm = llm is not None or os.environ.get("ARGUS_STR_LLM") == "1"
    if use_llm:
        out = polish(out, llm or anthropic_llm())
    return out


# ---------------------------------------------------------- optional AI step
_NUM = re.compile(r"\d[\d,.:]*\d|\d")
_ACC = re.compile(r"\b[A-Z]{2,4}\d{4,}\b")


def _tokens(text: str) -> tuple[set, set]:
    nums = {n.replace(",", "").rstrip(".") for n in _NUM.findall(text)}
    return nums, set(_ACC.findall(text))


def guard(template: str, rewrite: str) -> list[str]:
    """Problems with an AI rewrite: any number or id not in the template, or a much shorter text."""
    problems = []
    tn, ta = _tokens(template)
    rn, ra = _tokens(rewrite)
    if rn - tn:
        problems.append("new numbers or dates: " + ", ".join(sorted(rn - tn))[:120])
    if ra - ta:
        problems.append("new account ids: " + ", ".join(sorted(ra - ta)))
    if len(rewrite) < 0.6 * len(template):
        problems.append("rewrite drops too much of the template")
    if "not filed" not in rewrite.lower():
        problems.append("rewrite lost the 'not filed' status line")
    return problems


def polish(d: dict, llm) -> dict:
    """llm: a function taking a prompt string and returning text. Keeps the template if the guard objects."""
    if llm is None:
        d["warnings"].append("AI polish asked for but not available; template text kept.")
        return d
    prompt = ("Rewrite this draft suspicious transaction report narrative in clear, formal English for a Principal Officer. "
              "Keep every heading, every figure, date and account id exactly as written. Add no new facts, no figures and no "
              "conclusion of guilt. Keep the line saying it is not filed.\n\n" + d["text"])
    try:
        new = str(llm(prompt)).strip()
    except Exception as exc:   # no key, no network, library missing
        d["warnings"].append(f"AI polish failed ({type(exc).__name__}); template text kept.")
        return d
    problems = guard(d["text"], new)
    if problems:
        d["warnings"].append("AI rewrite rejected by the guard (" + "; ".join(problems) + "); template text kept.")
        return d
    d.update(text=new, llm_used=True, generated_by=TEMPLATE_VERSION + " + AI rephrase (guard passed)")
    return d


def anthropic_llm():
    """Optional: only when ARGUS_STR_LLM=1, ARGUS_STR_LLM_MODEL is set and the anthropic package and key exist."""
    model = os.environ.get("ARGUS_STR_LLM_MODEL")
    if not model or not os.environ.get("ANTHROPIC_API_KEY"):
        return None
    try:
        import anthropic  # noqa: WPS433
    except ImportError:
        return None
    client = anthropic.Anthropic()

    def call(prompt: str) -> str:
        msg = client.messages.create(model=model, max_tokens=2000, messages=[{"role": "user", "content": prompt}])
        return "".join(getattr(b, "text", "") for b in msg.content)
    return call


# ------------------------------------------------------------ save and send
def markdown(d: dict) -> str:
    lines = [f"# Draft STR narrative · {d['account_id']} · {d['scenario_id']}", "",
             f"*{d['generated_by']} · made {d['made_at']} · alert {d['alert_id']} · NOT FILED*", ""]
    for w in d["warnings"]:
        lines.append(f"> Warning: {w}")
    lines.append("")
    if d.get("llm_used"):
        lines += [d["text"], ""]
    else:
        for h, t in d["sections"]:
            lines += [f"## {h}", t, ""]
    lines += ["## Facts used", "", "| Fact | Value |", "|---|---|"]
    lines += [f"| {r.fact} | {r.value} |" for r in facts_table(d["facts"]).itertuples()]
    return "\n".join(lines) + "\n"


def save(d: dict, folder=None) -> Path:
    folder = Path(folder or os.environ.get("SCENARIO_LAB_STR_DRAFTS") or OUT)
    folder.mkdir(parents=True, exist_ok=True)
    p = folder / f"{d['alert_id']}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.md"
    p.write_text(markdown(d), encoding="utf-8")
    return p


def submit(d: dict) -> dict:
    """Send to the AEGIS queue as a pending str_draft item. Approving happens only in AEGIS, by named people."""
    payload = json.loads(json.dumps({k: d[k] for k in ("alert_id", "scenario_id", "account_id", "made_at", "generated_by",
                                                       "llm_used", "text", "disposition", "warnings", "auto_file", "filing")},
                                    default=str))
    payload["facts"] = facts_table(d["facts"]).to_dict("records")
    return I.submit_item(KIND, SUBJECT, f"Draft STR {d['account_id']} ({d['scenario_id']})", payload, MAKER, ROLES,
                         outbox_name=f"STR_{d['alert_id']}")


def queue_items() -> list[dict]:
    return I.aegis_list(KIND, SUBJECT)
