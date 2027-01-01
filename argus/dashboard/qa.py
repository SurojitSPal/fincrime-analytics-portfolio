"""Ready-made questions for the ARGUS question box.

Every answer is computed directly from the loaded file (no AI service, nothing leaves the
laptop). Each answer is (headline sentence, optional table). Answers are leads, not verdicts.
"""
from __future__ import annotations

import pandas as pd

UNITS = {"lakh": (1e5, "₹ lakh"), "crore": (1e7, "₹ crore")}

QUESTIONS = {
    "state_loss": "Which state lost the most money?",
    "state_complaints": "Which states have the most complaints?",
    "state_hub": "Which states send the most complaints to hubs?",
    "district": "Which districts have the most complaints?",
    "hub_money": "Which hub received the most money?",
    "hub_complaints": "Which hub touches the most complaints?",
    "hub_fast": "Which hubs pass money on the fastest?",
    "hub_share": "How much of the loss touches a hub?",
    "hub_top5": "How concentrated is the money in the top 5 hubs?",
    "channel": "Which payment channel moved the most money?",
    "month": "Which month had the most complaints?",
    "hours": "At what times of day does money move most?",
    "layers": "How far do the money trails go?",
    "benford": "Do the amounts look unusual (Benford check)?",
    "quality": "How complete are the fields in this file?",
}


def _m(x, unit):
    div, label = UNITS[unit]
    return f"{label.split()[0]} {x / div:,.2f} {label.split()[1]}"


def _pct(a, b):
    return f"{a / b * 100:.0f}%" if b else "n/a"


def _fmt_sec(sec):
    if sec is None or pd.isna(sec):
        return "n/a"
    if sec < 60:
        return f"{sec:.0f} sec"
    if sec < 3600:
        return f"{sec / 60:.0f} min"
    if sec < 86400:
        return f"{sec / 3600:.1f} hrs"
    return f"{sec / 86400:.1f} days"


def _none(msg="The file does not have the columns needed to answer this."):
    return msg, None


def answer(qid: str, v: dict, unit: str = "lakh", show_ids: bool = False, health: dict | None = None):
    k = v["kpi"]
    div = UNITS[unit][0]
    hubs = v["hubs"]
    name = (lambda r: r["account_id"] if show_ids else r["hub_label"])

    if qid in ("state_loss", "state_complaints", "state_hub"):
        s = v["states"]
        if s.empty:
            return _none("No victim state was found in the file, so state questions cannot be answered.")
        key = {"state_loss": "loss", "state_complaints": "complaints", "state_hub": "hub_linked"}[qid]
        s = s.sort_values(key, ascending=False).head(10).reset_index(drop=True)
        top = s.iloc[0]
        tot = v["states"][key].sum()
        what = {"loss": f"lost {_m(top['loss'], unit)}", "complaints": f"has {int(top['complaints']):,} complaints",
                "hub_linked": f"has {int(top['hub_linked']):,} hub-linked complaints"}[key]
        t = pd.DataFrame({"State": s["state"], "Complaints": s["complaints"].astype(int), f"Loss ({UNITS[unit][1]})": (s["loss"] / div).round(2),
                          "Hub-linked complaints": s["hub_linked"].astype(int)})
        return f"{top['state']} {what}, {_pct(top[key], tot)} of the total across states with a known state.", t

    if qid == "district":
        d = v["districts"]
        if d.empty:
            return _none("No victim district was found in the file.")
        d = d.sort_values("complaints", ascending=False).head(10).reset_index(drop=True)
        t = pd.DataFrame({"District": d["district"], "State": d["state"], "Complaints": d["complaints"].astype(int),
                          f"Loss ({UNITS[unit][1]})": (d["loss"] / div).round(2), "Hub-linked": d["hub_linked"].astype(int)})
        return f"{d.iloc[0]['district']} ({d.iloc[0]['state']}) has the most complaints: {int(d.iloc[0]['complaints']):,}.", t

    if qid in ("hub_money", "hub_complaints", "hub_fast", "hub_top5"):
        if hubs.empty:
            return _none("No account met the hub rule at the current cut-offs.")
        if qid == "hub_money":
            h = hubs.sort_values("received", ascending=False).head(10)
            top = h.iloc[0]
            msg = f"{name(top)} received the most money: {_m(top['received'], unit)} across {int(top['complaints'])} complaints."
        elif qid == "hub_complaints":
            h = hubs.sort_values(["complaints", "mule_hub_score"], ascending=False).head(10)
            top = h.iloc[0]
            msg = f"{name(top)} touches the most complaints: {int(top['complaints'])}, with a hub score of {top['mule_hub_score']:.1f}."
        elif qid == "hub_fast":
            h = hubs.dropna(subset=["min_drain_seconds"]).sort_values("min_drain_seconds").head(10)
            if h.empty:
                return _none("The file has no sending-account and time data, so pass-through speed cannot be measured.")
            top = h.iloc[0]
            msg = f"{name(top)} is fastest: money left within {_fmt_sec(top['min_drain_seconds'])} of arriving."
        else:
            h = hubs.sort_values("received", ascending=False).head(5)
            tot = hubs["received"].sum()
            msg = f"The top 5 hubs hold {_pct(h['received'].sum(), tot)} of all money received by hubs ({_m(h['received'].sum(), unit)})."
        t = pd.DataFrame({"Hub": [name(r) for _, r in h.iterrows()], "Hub score": h["mule_hub_score"].round(1).values,
                          "Complaints": h["complaints"].astype(int).values, f"Received ({UNITS[unit][1]})": (h["received"] / div).round(2).values,
                          "Fastest pass-through": [_fmt_sec(x) for x in h["min_drain_seconds"]]})
        return msg, t

    if qid == "hub_share":
        return (f"{k['hub_linked_complaints']:,} of {k['complaints']:,} complaints ({_pct(k['hub_linked_complaints'], k['complaints'])}) touch a probable hub, "
                f"and they account for {k['hub_linked_loss_share']:.0f}% of the loss ({_m(k['loss'] * k['hub_linked_loss_share'] / 100, unit)} of {_m(k['loss'], unit)}). "
                f"This is a pattern match, not proof."), None

    if qid == "channel":
        c = v["channels"]
        if c.empty:
            return _none()
        tot = c["amount"].sum()
        t = pd.DataFrame({"Channel": c["channel"], "Transfers": c["hops"].astype(int), f"Amount ({UNITS[unit][1]})": (c["amount"] / div).round(2),
                          "Share": [f"{x / tot * 100:.0f}%" for x in c["amount"]]})
        return f"{c.iloc[0]['channel']} moved the most money: {_m(c.iloc[0]['amount'], unit)} ({_pct(c.iloc[0]['amount'], tot)} of all transfers).", t

    if qid == "month":
        m = v["monthly"]
        if m.empty:
            return _none("No usable dates were found in the file.")
        top = m.sort_values("complaints", ascending=False).iloc[0]
        t = pd.DataFrame({"Month": m["month"].dt.strftime("%b %Y"), "Complaints": m["complaints"].astype(int),
                          f"Loss ({UNITS[unit][1]})": (m["loss"] / div).round(2)})
        return f"{top['month']:%B %Y} had the most complaints: {int(top['complaints']):,}.", t

    if qid == "hours":
        h = v["heat"]
        if h is None:
            return _none("No usable timestamps were found in the file.")
        if not v["heat_has_hours"]:
            return _none("The file has dates but no times, so time of day cannot be answered.")
        by_h = h.sum(axis=0)
        top = by_h.sort_values(ascending=False).head(3)
        t = pd.DataFrame({"Hour": [f"{i:02d}:00" for i in by_h.index], "Transfers": by_h.values.astype(int)})
        return "Most transfers happen around " + ", ".join(f"{int(i):02d}:00" for i in top.index) + f" ({_pct(top.sum(), by_h.sum())} of all transfers in those three hours).", t

    if qid == "layers":
        d = v["layers"]
        t = pd.DataFrame({"Layer": d["layer"], "Accounts": d["accounts"].astype(int), "Complaints reaching": d["complaints"].astype(int),
                          "% of complaints": d["complaints_pct"].round(0).astype(int).astype(str) + "%",
                          f"Money ({UNITS[unit][1]})": (d["money"] / div).round(2), "% of reported loss": d["money_pct"].round(0).astype(int).astype(str) + "%"})
        deep = d.iloc[3:]["complaints_pct"]
        return (f"Average is {k['avg_layers']:.1f} transfers per complaint. {d.iloc[3]['complaints_pct']:.0f}% of complaints reach Layer 3 and "
                f"{d.iloc[4]['complaints_pct']:.0f}% go beyond it."), t

    if qid == "benford":
        b = v["benford"]
        if not b["n"]:
            return _none()
        t = pd.DataFrame({"First digit": range(1, 10), "Observed %": [round(x, 1) for x in b["observed"]], "Expected %": [round(x, 1) for x in b["expected"]]})
        return (f"The first-digit pattern of {b['n']:,} amounts is rated '{b['level']}' (MAD {b['mad']:.4f}). A departure is a reason to look closer at the amounts, "
                f"not proof of fraud."), t

    if qid == "quality":
        if not health:
            return _none()
        t = pd.DataFrame({"Check": ["Rows used", "State known", "District known", "Time known", "Channel known", "Overall score"],
                          "Result": [f"{health['rows_used']:,} of {health['rows_read']:,}", f"{health['state_known_pct']:.0f}%", f"{health['district_known_pct']:.0f}%",
                                     f"{health['time_known_pct']:.0f}%", f"{health['channel_known_pct']:.0f}%", f"{health['score']:.0f}/100"]})
        return f"Overall field completeness score is {health['score']:.0f} out of 100.", t

    return "Please pick a question from the list.", None
