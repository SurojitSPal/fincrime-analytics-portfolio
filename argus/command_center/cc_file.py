"""Command Center page inside the ARGUS dashboard, filled from the file uploaded there.

The dashboard has already read, cleaned and scored the file (engine.prepare, score_accounts, apply_hub_rule,
build_view). This module only turns those results into the Command Center tiles. Nothing is saved, cached
to disk or sent anywhere. Account and complaint IDs stay masked (Hub01, Acct0001, Cmp0001) unless the
dashboard's "Show real account IDs" switch is on.

How file data becomes tiles (stated on the page too):
- One "alert" = one complaint in the dashboard's current filters.
- Its risk score = the highest mule hub score (0-100) among the accounts that received its money.
- Risk level: High = money reached a hub account (the dashboard's hub rule); Medium = score 40 or more; Low = the rest.
"""
from __future__ import annotations

from datetime import datetime

import numpy as np
import pandas as pd

import cc_charts as C
import cc_data as D
import cc_theme as T
import cc_views as V

# dashboard state names (engine reference list) -> names in the Command Center map file (2011 outlines)
TO_MAP = {"Delhi": "NCT of Delhi", "Andaman and Nicobar Islands": "Andaman & Nicobar Island", "Arunachal Pradesh": "Arunanchal Pradesh",
          "Jammu and Kashmir": "Jammu & Kashmir", "Ladakh": "Jammu & Kashmir", "Telangana": "Andhra Pradesh",
          "Dadra and Nagar Haveli and Daman and Diu": "Dadara & Nagar Havelli"}
SHOW = {"NCT of Delhi": "Delhi", "Andaman & Nicobar Island": "Andaman & Nicobar", "Arunanchal Pradesh": "Arunachal Pradesh",
        "Andhra Pradesh": "Andhra Pradesh / Telangana", "Dadara & Nagar Havelli": "Dadra, Daman & Diu"}
MED = 40


def _band(score: float, hub: bool) -> str:
    return "High" if hub else ("Medium" if score >= MED else "Low")


def levels_html(counts: dict, cuts: tuple | None = None) -> str:
    """The rule behind High / Medium / Low, as a line on screen and a pop-up (mouse over it or click it). It only
    describes _band and the dashboard's hub rule; nothing is changed here."""
    hub = (f"hub score {cuts[0]} or more, or linked to {cuts[1]} or more complaints (set in the sidebar)"
           if cuts else "by the hub rule set in the sidebar")
    rows = [("High", f"A hub account is on the complaint's money trail: {hub}."),
            ("Medium", f"No hub reached, but a receiving account has a hub score of {MED} or more."),
            ("Low", "Everything else.")]
    body = "".join(f'<span class="rl-r"><b style="color:{T.BAND[n]}">{n} · {counts.get(n, 0):,}</b><span>{V.E(t)}</span></span>'
                   for n, t in rows)
    return (f'{LEVELS_CSS}<div class="rl" tabindex="0"><span class="rl-h">How High, Medium and Low are decided ▾</span>'
            f'<div class="rl-p">{body}<span class="rl-n">Checked in this order. A complaint\'s score is the highest hub score among '
            'the accounts that received its money. The Risk column under Latest transfers uses the same rule on the receiving '
            'account.</span></div></div>'
            '<div class="rl-s">These are complaint levels, not account tiers (the dashboard\'s hub tiers are 75+, 50 to 74 and '
            'under 50).</div>')


LEVELS_CSS = (
    "<style>"
    ".rl{position:relative;cursor:pointer;outline:none;font-size:14px}"
    ".rl .rl-h{color:#F5C451;font-weight:700}"
    ".rl .rl-p{display:none;position:absolute;left:0;right:0;top:100%;z-index:1000;cursor:default;background:#111E42;"
    "border:1px solid #F5C451;border-radius:10px;padding:8px 12px;box-shadow:0 14px 34px rgba(0,0,0,.6)}"
    ".rl:hover .rl-p,.rl:focus .rl-p,.rl:focus-within .rl-p{display:block}"
    ".rl .rl-r{display:grid;grid-template-columns:7.5rem minmax(0,1fr);gap:10px;padding:5px 0;color:#EAF0FF;"
    "border-bottom:1px solid rgba(160,180,230,.18);line-height:1.4}"
    ".rl .rl-n{display:block;color:#9FB1DD;font-size:12.5px;padding-top:6px;line-height:1.4}"
    ".rl-s{color:#9FB1DD;font-size:12.5px;line-height:1.4;margin-top:2px}"
    "</style>")


def build(ds, scores: pd.DataFrame, alias: dict, v: dict, show_ids: bool = False, cuts: tuple | None = None) -> dict:
    """Everything the page needs, from the dashboard's own objects. Pure pandas, no I/O."""
    comp = v["complaints"].copy()
    ids = set(comp["complaint_id"])
    h = ds.hops[ds.hops["complaint_id"].isin(ids)].copy()
    sc = scores.set_index("account_id")
    acc_score = sc["mule_hub_score"]
    hubs = set(alias)

    cmask = {c: f"Cmp{i:04d}" for i, c in enumerate(sorted(ids, key=str), 1)}
    amask: dict = {}

    def acct(a):
        if a is None or (isinstance(a, float) and np.isnan(a)):
            return "Victim / external"
        if show_ids:
            return str(a)
        return alias.get(a) or amask.setdefault(a, f"Acct{len(amask) + 1:04d}")

    h["to_score"] = h["to_id"].map(acc_score).fillna(0.0)
    h["to_hub"] = h["to_id"].isin(hubs)
    top = h.sort_values("to_score", ascending=False).drop_duplicates("complaint_id").set_index("complaint_id")
    comp["score"] = comp["complaint_id"].map(top["to_score"]).fillna(0.0).round()
    comp["customer"] = comp["complaint_id"].map(top["to_id"]).map(acct)
    comp["band"] = [_band(s, bool(hl)) for s, hl in zip(comp["score"], comp["hub_linked"])]

    # typology: what the file records about the fraud, best field first
    def pick(col):
        return comp[col] if col in comp.columns and comp[col].notna().any() else None
    first_ch = h.sort_values("seq").drop_duplicates("complaint_id").set_index("complaint_id")["channel"]
    typ = pick("subcategory")
    if typ is None:
        typ = pick("modus")
    if typ is None:
        typ = comp["complaint_id"].map(first_ch)
    comp["typology"] = typ.fillna("Not recorded").astype(str).str.strip().replace("", "Not recorded")
    comp["type"] = comp["typology"].str.slice(0, 26)
    comp["ts"] = pd.to_datetime(comp["reported"]).fillna(pd.to_datetime(comp.get("first_ts")))
    comp["state"] = comp["state"].map(lambda s: TO_MAP.get(s, s) if isinstance(s, str) else "Not given")
    comp["state_show"] = comp["state"].map(lambda s: SHOW.get(s, s))
    comp["alert_id"] = comp["complaint_id"].map(lambda c: str(c) if show_ids else cmask[c])
    comp["amount"] = pd.to_numeric(comp["loss"], errors="coerce").fillna(0.0)

    # account risk (all accounts in the file)
    sall = scores.copy()
    sall["band"] = [_band(s, bool(hb)) for s, hb in zip(sall["mule_hub_score"], sall["is_hub"])]

    # latest transfers
    tr = h.dropna(subset=["ts"]).sort_values("ts", ascending=False).head(6)
    trans = [dict(when=t.ts, frm=acct(t.from_id), to=acct(t.to_id), channel=str(t.channel), amount=float(t.amount or 0),
                  band=_band(t.to_score, t.to_hub)) for t in tr.itertuples()]

    # explainable hub cards: the three named parts of the governed hub score
    cards = []
    hs = sall[sall["is_hub"]].sort_values("mule_hub_score", ascending=False).head(5)
    for r in hs.itertuples():
        drain = r.min_drain_seconds
        speed = "no onward transfer timed" if pd.isna(drain) else f"fastest pass-through {_dur(drain)}"
        recv = float(h.loc[h["to_id"] == r.account_id, "amount"].sum())
        cards.append(dict(id=acct(r.account_id), score=float(r.mule_hub_score), recv=recv,
                          reasons=[("Fan-in", f"money in from {int(r.fan_in_unique_count)} different senders", float(r.sig_fan_in)),
                                   ("Complaints", f"linked to {int(r.distinct_complaint_count)} complaints", float(r.sig_complaints)),
                                   ("Speed", speed, float(r.sig_velocity))]))
    span = (comp["ts"].min(), comp["ts"].max()) if comp["ts"].notna().any() else (None, None)
    return dict(comp=comp, hops=h, scores=sall, trans=trans, cards=cards, span=span, health=ds.health, cuts=cuts,
                drain=v.get("drain"), ncrp=ds.ncrp, n_records=len(v["rows"]) if v.get("rows") is not None else len(h))


def _dur(sec: float) -> str:
    if sec < 3600:
        return f"{sec / 60:.0f} min"
    if sec < 86400:
        return f"{sec / 3600:.1f} hrs"
    return f"{sec / 86400:.1f} days"


def _freq(span) -> str:
    a, b = span
    if a is None or pd.isna(a):
        return "D"
    days = (b - a).days
    return "D" if days <= 45 else ("W-MON" if days <= 400 else "MS")


def state_table(comp: pd.DataFrame) -> pd.DataFrame:
    g = comp[comp["state"] != "Not given"].groupby("state")
    t = pd.DataFrame({"alerts": g.size(), "high": g["band"].apply(lambda s: int((s == "High").sum())),
                      "amount": g["amount"].sum(), "score": g["score"].mean()}).reset_index()
    t["show"] = t["state"].map(lambda s: SHOW.get(s, s))
    return t


def overview(ui, fd: dict, status: dict, source: str = "", query: str | None = None):
    """The Command Center page drawn from the uploaded file (dashboard filters already applied)."""
    comp, sall = fd["comp"], fd["scores"]
    ctx = V.Ctx(w=None, days=0, bands=[], status=status)
    now = datetime.now()
    a, b = fd["span"]
    when = f"{a:%d %b %Y} – {b:%d %b %Y}" if a is not None and not pd.isna(a) else "no dates in the file"
    freq = _freq(fd["span"])

    top = ui.columns([1.25, 1])
    top[0].html(f'<div class="hd-t">ARGUS Command Center<span class="file-badge">from your file</span></div>'
                f'<div class="hd-s">{V.E(source)} · {when} · dashboard filters applied · leads, never verdicts</div>')
    q = top[1].text("Search", "ccf_q", "Search complaint, account, category or state, then press Enter") if query is None else query
    if q.strip():
        V.search_panel(ui, comp, q, now, "in this file view", n=8)

    hl = comp["band"] == "High"
    n_hubs = int(sall["is_hub"].sum())
    # no small trend lines on these cards: they had no axis and each was stretched to its own range
    kp = [
        dict(key="alerts", label="Complaints", value=f"{len(comp):,}", delta=None),
        dict(key="high", label="Hub-linked complaints", value=f"{int(hl.sum()):,}", delta=None),
        dict(key="str", label="Hub accounts", value=f"{n_hubs:,}", delta=None),
        dict(key="txns", label="Records" if fd["ncrp"] else "Transfers", value=D.fmt_count(fd["n_records"]), delta=None),
        dict(key="score", label="Avg. risk score", value=f"{comp['score'].mean():.0f}" if len(comp) else "0", delta=None),
    ]
    V.kpi_row(ui, ctx, kp, unit="in this view")

    r2 = ui.columns([1.2, 1], gap="medium")
    p = r2[0].panel("f_map")
    mlbl = p.radio("Map shows", ["Complaints", "Hub-linked", "Loss reported"], "ccf_map")
    metric = {"Complaints": "alerts", "Hub-linked": "high", "Loss reported": "amount"}[mlbl]
    st_ = state_table(comp).sort_values(metric, ascending=False).reset_index(drop=True)
    p.html(V.head("India risk heatmap (victim states)", "map"))
    if len(st_):
        p.chart(C.state_map(st_, metric, mlbl, h=680, labels=10, label_size=14, fmt=D.fmt_inr if metric == "amount" else None), "f_map")
        p.html(f'<div class="hd-s">Brightest: <b style="color:#fff">{V.E(st_.iloc[0]["show"])}</b> · '
               f'{int((comp["state"] == "Not given").sum()):,} complaints have no state.</div>')
    else:
        p.html('<div class="sr-none">The file has no victim state, so the map is empty.</div>')

    bc = D.band_counts(comp)
    p = r2[1].panel("f_donut")
    p.html(V.head("Complaints by risk level"))
    p.html(levels_html(bc, fd.get("cuts")))
    c1, c2 = p.columns([1, 1], vertical_alignment="center")
    c1.chart(C.donut(["High", "Medium", "Low"], [bc["High"], bc["Medium"], bc["Low"]], [T.BAND["High"], T.BAND["Medium"], T.BAND["Low"]],
                     f"{len(comp):,}", "Complaints", h=230), "f_donut")
    c2.html(V.legend([("High", bc["High"], T.BAND["High"]), ("Medium", bc["Medium"], T.BAND["Medium"]), ("Low", bc["Low"], T.BAND["Low"])]))
    p = r2[1].panel("f_aot")
    s = comp.dropna(subset=["ts"]).set_index("ts").resample(freq).size()
    p.html(V.head("Complaints over time") + f'<div class="th"><b>{len(comp):,}</b>{V.E(when)}</div>')
    if len(s):
        p.chart(C.area(s.index, s.values, T.TEAL, h=270), "f_aot")

    r3 = ui.columns([1, 1], gap="medium")
    p = r3[0].panel("f_typ")
    g = comp.groupby("typology")
    tt = pd.DataFrame({"n": g.size(), "score": g["score"].mean(), "hs": g["band"].apply(lambda x: (x == "High").mean() * 100)})
    tt = tt[tt["n"] >= max(2, len(comp) // 200)].sort_values("score", ascending=False).head(8)
    p.html(V.head("Top risky categories", "list"))
    p.html('<div class="hd-s" style="margin-bottom:4px">Average risk score, and the share of complaints whose money reached a hub</div>')
    p.html(V.bars_html([(n, r.score, T.BAND["High" if r.hs >= 30 else ("Medium" if r.hs >= 12 else "Low")], f"{r.hs:.0f}% hub")
                        for n, r in tt.iterrows()], maxv=100, suffix="") if len(tt) else '<div class="hd-s">No category in the file.</div>')

    r4 = ui.columns([1, 1], gap="medium")
    p = r4[0].panel("f_recent")
    rec = comp.dropna(subset=["ts"]).sort_values("ts", ascending=False).head(8)
    p.html(V.head("Latest complaints", "alert"))
    rows = [(V.E(r.alert_id), f'<span title="{V.E(r.typology)}">{V.E(r.type)}</span>', V.E(r.customer),
             f'<span class="dotsc" style="--c:{T.BAND[r.band]}">{r.score:.0f}</span>', f'<span class="m">{r.ts:%d %b}</span>')
            for r in rec.itertuples()]
    p.html(V.table(["Complaint", "Category", "Top account", "Risk", "Date"], rows, right=(3, 4), wrap=(1, 2)) if rows
           else '<div class="hd-s">No complaint dates in the file.</div>')

    p = r4[1].panel("f_trans")
    p.html(V.head("Latest transfers in the file", "card"))
    rows = [(f'<span class="m">{t["when"]:%d %b %H:%M}</span>', V.E(t["frm"]), V.E(t["to"]), V.E(t["channel"]), D.fmt_inr(t["amount"]),
             V.pill(t["band"])) for t in fd["trans"]]
    p.html(V.table(["When", "From", "To", "Channel", "Amount", "Risk"], rows, right=(4,), wrap=(1, 2)) if rows
           else '<div class="hd-s">No transfer times in the file.</div>')

    p = r3[1].panel("f_ai")
    p.html(V.head("AI risk intelligence: top hubs", "eye"))
    if fd["cards"]:
        cs = fd["cards"]
        i = p.select("Hub", list(range(len(cs))), "ccf_hub", fmt=lambda k: f"{cs[k]['id']} · score {cs[k]['score']:.0f}")
        c = cs[i]
        reasons = "".join(f'<div class="r"><b>+{pts:.1f}</b><span>{V.E(n)}</span><span class="why">{V.E(t)}</span></div>' for n, t, pts in c["reasons"])
        parts = " + ".join(f"{pts:.1f}" for *_, pts in c["reasons"])
        p.html(f'<div class="ai"><div><div class="tt">Mule hub pattern</div><div class="tx">{V.E(c["id"])} received {D.fmt_inr(c["recv"])} '
               f'in this view.</div><div class="cs"><span>Hub score</span><span style="color:#fff;font-weight:600">{c["score"]:.1f} / 100</span></div>'
               f'<div class="bar"><i style="width:{min(c["score"], 100):.0f}%"></i></div></div><div>{T.CUBE}</div></div>'
               f'<div class="rs">{reasons}<div class="sum">Why {c["score"]:.1f}: {parts}. The same three parts as the governed hub scorer. '
               f'A lead for review, not a verdict.</div></div>')
    else:
        p.html('<div class="hd-s">No account meets the hub rule in this file. Lower the cut-off in the sidebar to see more.</div>')

    r5 = ui.columns([1, 1], gap="medium")
    p = r5[0].panel("f_acc")
    ab = D.band_counts(sall)
    p.html(V.head("Account risk distribution", "user"))
    c1, c2 = p.columns([1, 1], vertical_alignment="center")
    c1.chart(C.donut(["Hub", "Medium", "Low"], [ab["High"], ab["Medium"], ab["Low"]], [T.BAND["High"], T.BAND["Medium"], T.BAND["Low"]],
                     f"{len(sall):,}", "Accounts", h=240), "f_acc")
    c2.html(V.legend([("Hub", ab["High"], T.BAND["High"]), ("Medium", ab["Medium"], T.BAND["Medium"]), ("Low", ab["Low"], T.BAND["Low"])]))

    p = r5[1].panel("f_trend")
    tr = comp.dropna(subset=["ts"]).set_index("ts").resample(freq)["score"].mean().dropna()
    p.html(V.head("Risk score trend", "pulse") + f'<div class="th">Average complaint score · <b>{comp["score"].mean():.0f}</b></div>')
    if len(tr) > 1:
        p.chart(C.area(tr.index, tr.round(1).values, T.TEAL, h=250, marker_last=True), "f_trend")   # real dates: Plotly spaces the ticks

    r6 = ui.columns([1, 1], gap="medium")
    p = r6[0].panel("f_dq")
    hh = fd["health"] or {}
    items = [("State recorded", hh.get("state_known_pct")), ("Date and time recorded", hh.get("time_known_pct")),
             ("Channel recorded", hh.get("channel_known_pct")), ("Account recorded", hh.get("account_known_pct"))]
    items = [(n, float(x)) for n, x in items if x is not None]
    icons = ["map", "pulse", "card", "user"]
    p.html(V.head("Data completeness", "check") + (f'<div class="hd-s">File health score {hh["score"]:.0f} / 100</div>' if "score" in hh else ""))
    p.html("".join(f'<div class="cb"><span class="ic">{T.icon(icons[i % 4], 18)}</span><div><div class="nm">{V.E(n)}</div>'
                   f'<div class="bar"><i style="width:{x:.0f}%"></i></div></div><span class="v">{x:.1f}%</span><span class="d"></span></div>'
                   for i, (n, x) in enumerate(items)))

    p = r6[1].panel("f_drain")
    dd = fd["drain"]
    p.html(V.head("How fast hubs pass money on", "pulse"))
    if dd is not None and len(dd) and dd["hubs"].sum():
        p.chart(C.vbars(dd["speed"].astype(str), dd["hubs"], [T.RED, T.ORANGE, T.AMBER, T.TEAL, T.BLUE, T.VIOLET][:len(dd)], h=250,
                        text=[str(int(x)) for x in dd["hubs"]]), "f_drain")
    else:
        p.html('<div class="hd-s">No timed onward transfers from hubs in this file.</div>')
    ui.html('<div class="ccfoot">From your uploaded file, on this computer only: nothing is saved or sent. One complaint = one alert; its score is '
            'the highest hub score among the accounts that received its money; High = money reached a hub. Leads, never verdicts. '
            'The theme screens (TM, sanctions, KYC and others) stay in the separate Command Center app on synthetic data.</div>')
