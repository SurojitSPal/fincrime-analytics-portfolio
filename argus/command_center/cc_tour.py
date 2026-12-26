"""Guided walkthrough for the Command Center: spotlights one tile or control at a time and explains it.

Works offline: the script below is written here, with no library. It finds each part of the page by the
key Streamlit puts on it as a class (st-key-...), dims everything else, and shows a callout with Back,
Next and Skip. A part that is not on the screen (for example the search results before a search) is
skipped. The first run is remembered in state/tour_seen.txt (git ignores state/), so it starts by itself once.
"""
from __future__ import annotations

import json
from pathlib import Path

import os

DEFAULT_STATE = Path(__file__).resolve().parent / "state"


def _seen_file() -> Path:
    # ARGUS_CC_STATE lets the tests use a temporary folder instead of state/
    return Path(os.environ.get("ARGUS_CC_STATE") or DEFAULT_STATE) / "tour_seen.txt"


def k(key: str) -> str:
    return f".st-key-{key}"


P = lambda key: k(f"ccp_{key}")                       # noqa: E731  a glass panel
KPIS = k("cc_kpis")
MENU = [(k("screen"), "Screens",
         "Each line opens one screen. Command Center is the overview. The other eight go deeper into one area each: transaction "
         "monitoring, cyber fraud and mules, sanctions, KYC, cases, geography, control testing and the AI score."),
        (k("cc_addons"), "Add-ons and their status",
         "These are the Argus tools behind the tiles. A green dot means it is running and Open takes you there in a new tab. "
         "Start launches it in a small window. THEMIS and AEGIS start from the Hub. The Command Center never sends them data."),
        (k("cc_tour_btn"), "Take the tour again",
         "Press this any time to replay the tour for the screen you are on. Every screen has its own tour.")]

PERIOD_THEME = (k("period_theme"), "Period",
                "Switches every tile on this screen between the last 7 and the last 30 days. Changes are compared with the period before.")

STEPS: dict[str, list[tuple[str, str, str]]] = {
    "Command Center": [
        ("", "Welcome to the ARGUS Command Center",
         "This tour shows what each part of the screen is, what its controls do and how to read it as an AML or TM analyst. "
         "Use Next and Back, or press Skip to close. All figures here are synthetic."),
        *MENU[:2],
        (k("cc_q"), "Search",
         "Type part of an alert ID (ALT-88), a customer (SYN-C0), a typology (structuring, mule hub) or a state, then press Enter. "
         "Matches from the last 60 days appear in a results card right under the header, with the matching words highlighted. "
         "If nothing matches, the card says so."),
        (k("cc_period"), "Period",
         "Last 7 or Last 30 days. Every tile follows it, and the arrows under each number compare it with the period just before."),
        (k("cc_filters"), "Filters",
         "Keep only High, Medium or Low risk alerts. Use it to focus a review: for example only High to see where urgent work sits."),
        (KPIS, "Headline numbers",
         "Total alerts, high-risk alerts, STR drafts, transactions monitored and the average risk score. The small line on the right is "
         "the daily trend. Green arrows are good news, red needs a look. Details opens the add-on that owns the number."),
        (P("map"), "India risk heatmap",
         "Each state is coloured by the figure picked in the switch above it: alerts, high-risk alerts or amount flagged. "
         "Brighter means more. The glowing dots mark the top five states. Hover a state for its exact figure. "
         "Use it to see where victims and mule activity cluster, then open the district map for detail."),
        (P("donut"), "Alerts by risk level",
         "How the alerts split into High (score 80 or more), Medium (55 to 79) and Low. A growing High share means more work that "
         "needs a decision quickly."),
        (P("aot"), "Alerts over time",
         "Alert volume across the period. A sudden step up often means a new fraud wave or a rule change. Check which typology drove it."),
        (P("typ"), "Top risky typologies",
         "Each TM scenario with its average alert score and the share of its alerts that are high risk. A scenario with many alerts but "
         "a low score may be too noisy: test a new threshold in the Scenario lab before changing it."),
        (P("recent"), "Recent alerts",
         "The newest alerts with their score and age. The coloured dot is the risk level. Review in Review desk opens the queue "
         "where you decide them."),
        (P("feed"), "Transaction monitoring feed",
         "A live stream of synthetic transactions with their risk level. Live updates on the toggle adds a row every few seconds; "
         "switch it off to read the list calmly."),
        (P("ai"), "AI risk intelligence",
         "Pick a flagged case from the drop-down. The card names the pattern, shows the risk score out of 100 and lists every reason "
         "with the points it adds. The points add up to the score, so the result can be explained line by line. It is a lead, not a verdict."),
        (P("cust"), "Customer risk distribution",
         "All customers of the fictional bank split by risk level. A rising High share means more enhanced due diligence to do."),
        (P("trend"), "Risk score trend",
         "The average alert score day by day. A steady climb can mean riskier activity or a scenario that has drifted; THEMIS is where "
         "thresholds are tuned with sign-off."),
        (P("comp"), "Compliance status",
         "Four control measures: KYC refresh on time, screening coverage, alerts closed within the turnaround time, and STR drafts with "
         "a second-person check. Below target is a finding to raise."),
        (P("watch"), "Watchlist hits",
         "Sanctions screening hits per day this week. Open screening to review each match side by side with the list entry."),
        MENU[2],
    ],
    "Transaction monitoring": [
        ("", "Transaction monitoring screen", "How the alert engine is performing: volumes, quality and speed. All figures are synthetic."),
        PERIOD_THEME,
        (KPIS, "Headline numbers",
         "Transactions monitored, alerts, alerts escalated to a case, the false positive rate (alerts closed with no suspicion) and SLA "
         "compliance (alerts decided within 48 hours). For false positives a falling number is good news."),
        (P("tm_scen"), "Alerts by scenario", "Which rules produce the alerts. One rule taking most of the volume is worth a tuning review."),
        (P("tm_band"), "Alerts by risk level", "The split of alerts into High, Medium and Low risk. The centre shows the High share."),
        (P("tm_tat"), "Investigation turnaround", "Average hours to decide an alert, day by day, against the 48-hour target."),
        (P("tm_age"), "Open alert ageing", "Open alerts by how long they have waited. Anything past 7 days is a backlog risk."),
        (P("tm_eff"), "Scenario effectiveness",
         "Alerts, cases and the false positive rate per scenario. Red (85% or more) marks a rule that mostly raises noise: "
         "tune it in THEMIS after a below-the-line test."),
    ],
    "Cyber fraud and mules": [
        ("", "Cyber fraud and mule accounts", "Where complaints come from, how money moves and where mule accounts sit. Synthetic figures."),
        PERIOD_THEME,
        (KPIS, "Headline numbers", "Reported loss, money put on hold, mule accounts flagged, complaints received and the share of "
                                   "complaints acted on within the golden hour."),
        (P("mu_ch"), "Fraud by channel and type", "The donut shows the payment channel used; the bars show the fraud types reported."),
        (P("mu_map"), "Mule hotspots by district", "Each district is coloured by mule accounts flagged. The hottest districts are listed below it."),
        (P("mu_net"), "Mule network map",
         "Victims (blue) pay first-layer mules (amber), which feed a hub (red) that cashes out (violet). Hubs sharing accounts are one network."),
        (P("mu_trend"), "Fraud trend", "Complaints and reported loss month by month. The loss is on the right-hand scale."),
    ],
    "Sanctions screening": [
        ("", "Sanctions screening", "How screening against the public UN, OFAC and UAPA lists is performing. Synthetic figures."),
        PERIOD_THEME,
        (KPIS, "Headline numbers", "Coverage, alerts, true matches, the false positive rate and the amount held while matches are reviewed."),
        (P("sa_list"), "Alerts by list and list freshness", "Which list raised the alerts, and when each list was last updated. A stale list is a control gap."),
        (P("sa_match"), "How alerts matched", "Exact, fuzzy spelling, alias or transliteration. Fuzzy matches need the most care. Ageing below shows open matches by days waiting."),
        (P("sa_trend"), "Alert trend", "Sanctions alerts per day, and how many high-score matches are waiting for a decision."),
    ],
    "KYC and customer risk": [
        ("", "KYC and customer risk", "Customer risk on the fictional bank. Synthetic figures."),
        (KPIS, "Headline numbers", "Customers, high-risk customers, EDD overdue, PEP customers and periodic reviews done on time."),
        (P("ky_dist"), "Customer risk distribution", "The split of customers into Low, Medium and High risk."),
        (P("ky_edd"), "EDD status and segments", "Where enhanced due diligence stands for high-risk customers, and which segments carry the most risk."),
        (P("ky_due"), "Reviews falling due", "Periodic KYC reviews due in the coming months, with the points that need attention."),
    ],
    "Investigations and cases": [
        ("", "Investigations and cases", "Escalated alerts worked as cases. Synthetic figures."),
        PERIOD_THEME,
        (KPIS, "Headline numbers", "Open cases, cases overdue (past 15 days), average case time, STR drafts and the second-person check pass rate."),
        (P("cs_age"), "Open case ageing", "Open cases by days open. Long tails here need a supervisor's look."),
        (P("cs_prio"), "Cases by priority", "Critical and high cases should be worked first."),
        (P("cs_flow"), "Workflow and outcomes", "Where open cases sit in the process, and how closed cases ended."),
        (P("cs_trend"), "Weekly trend", "Cases opened against cases closed. Opened above closed means the backlog is growing."),
    ],
    "Geographic risk": [
        ("", "Geographic risk", "Where alerts come from and where layered money moves next. Synthetic figures."),
        PERIOD_THEME,
        (P("ge_map"), "Heatmap and corridors",
         "States coloured by alerts, named where they lead. Orange lines are the made-up corridors money moves along; thicker means a bigger share."),
        (P("ge_top"), "Top states and corridors", "States with the highest average alert score, and the busiest corridors."),
        (P("ge_reg"), "Alerts by region", "The same alerts grouped into six regions of India."),
    ],
    "Control testing": [
        ("", "Control testing and audit", "How well the AML controls work when tested. Synthetic figures."),
        (KPIS, "Headline numbers", "Controls tested, the pass rate, failures, open findings and corrective actions on track."),
        (P("co_heat"), "Control effectiveness heatmap", "Each area by quarter: green passes, amber and red need action. Hover a cell for the figure."),
        (P("co_trend"), "Findings trend and top issues", "Findings opened against closed each month, and the issues to fix first."),
    ],
    "AI risk score": [
        ("", "How well the AI risk score works", "Measured on a labelled synthetic test set of 4,000 accounts, where 8% are mules."),
        (KPIS, "Headline numbers",
         "AUC (1.0 is perfect separation), precision (of the accounts flagged, how many are mules), recall (of all mules, how many are "
         "flagged) and F1, which balances the two, all at threshold 80."),
        (P("mo_roc"), "ROC curve", "The higher the curve sits above the dotted line, the better the score separates mules from genuine accounts."),
        (P("mo_hist"), "Score spread", "Mule and genuine accounts by score. The dashed line is the threshold: genuine accounts to its right are false alarms."),
        (P("mo_thr"), "Precision and recall by threshold", "Raising the threshold cuts false alarms but misses more mules. Pick the trade-off with THEMIS sign-off."),
        (P("mo_fac"), "What drives the score", "The named reasons and their share of the points. Every score can be explained from these."),
        (P("mo_warn"), "Confusion table and warnings", "Mules and genuine accounts flagged or not at threshold 80, and early warning signs."),
    ],
}


def first_run() -> bool:
    return not _seen_file().exists()


def mark_seen() -> None:
    try:
        f = _seen_file()
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text("The Command Center tour has been shown once. Delete this file to see it start by itself again.\n", encoding="utf-8")
    except OSError:
        pass                                    # read-only folder: the tour simply starts again next time


def steps_for(screen: str) -> list[dict]:
    out = [dict(sel=s, title=t, text=x) for s, t, x in STEPS.get(screen, [])]
    if screen != "Command Center" and out:
        out.append(dict(sel=k("screen"), title="Other screens", text="Open any other screen from this menu. Each has its own tour."))
    return out


JS = r"""
(function () {
  var D = %(doc)s;
  var W = D.defaultView || window;
  var steps = %(steps)s, i = 0, alive = true;
  var old = D.getElementById('cc-tour'); if (old) old.remove();
  var root = D.createElement('div'); root.id = 'cc-tour';
  root.innerHTML = '<div class="cct-dim"></div><div class="cct-spot"></div><div class="cct-box" role="dialog" aria-live="polite">' +
    '<div class="cct-n"></div><div class="cct-t"></div><div class="cct-x"></div>' +
    '<div class="cct-b"><button class="cct-skip">Skip tour</button><span></span><button class="cct-back">Back</button><button class="cct-next">Next</button></div></div>';
  var st = D.createElement('style'); st.textContent = %(css)s; root.appendChild(st);
  D.body.appendChild(root);
  var dim = root.querySelector('.cct-dim'), spot = root.querySelector('.cct-spot'), box = root.querySelector('.cct-box');
  function el(s) { if (!s) return null; var e = D.querySelector(s); if (!e) return null; var r = e.getBoundingClientRect(); return (r.width > 4 && r.height > 4) ? e : null; }
  function close() { alive = false; root.remove(); D.removeEventListener('keydown', key, true); }
  function key(ev) { if (ev.key === 'Escape') close(); else if (ev.key === 'ArrowRight') go(1); else if (ev.key === 'ArrowLeft') go(-1); }
  D.addEventListener('keydown', key, true);
  function show() {
    var s = steps[i], e = el(s.sel);
    root.querySelector('.cct-n').textContent = 'Step ' + (i + 1) + ' of ' + steps.length;
    root.querySelector('.cct-t').textContent = s.title;
    root.querySelector('.cct-x').textContent = s.text;
    root.querySelector('.cct-back').disabled = i === 0;
    root.querySelector('.cct-next').textContent = i === steps.length - 1 ? 'Finish' : 'Next';
    if (e) { e.scrollIntoView({block: 'center', behavior: 'smooth'}); }
    place();
  }
  function go(d) {
    var j = i + d;
    while (j >= 0 && j < steps.length && steps[j].sel && !el(steps[j].sel)) j += d;    // skip parts not on screen
    if (j >= steps.length) { close(); return; }
    if (j < 0) return;
    i = j; show();
  }
  function place() {
    if (!alive) return;
    var s = steps[i], e = el(s.sel), vw = W.innerWidth, vh = W.innerHeight, bw = Math.min(380, vw - 24);
    box.style.width = bw + 'px';
    if (!e) {
      spot.style.display = 'none'; dim.style.display = 'block';
      box.style.left = (vw - bw) / 2 + 'px'; box.style.top = Math.max(12, vh / 2 - box.offsetHeight / 2) + 'px';
    } else {
      var r = e.getBoundingClientRect(), pad = 6;
      dim.style.display = 'none'; spot.style.display = 'block';
      spot.style.left = (r.left - pad) + 'px'; spot.style.top = (r.top - pad) + 'px';
      spot.style.width = (r.width + 2 * pad) + 'px'; spot.style.height = (r.height + 2 * pad) + 'px';
      var bh = box.offsetHeight, x, y;
      if (r.right + 16 + bw < vw) { x = r.right + 16; y = r.top; }
      else if (r.left - 16 - bw > 0) { x = r.left - 16 - bw; y = r.top; }
      else if (r.bottom + 16 + bh < vh) { x = r.left; y = r.bottom + 16; }
      else { x = r.left; y = r.top - 16 - bh; }
      box.style.left = Math.max(12, Math.min(x, vw - bw - 12)) + 'px';
      box.style.top = Math.max(12, Math.min(y, vh - bh - 12)) + 'px';
    }
    W.requestAnimationFrame(place);
  }
  root.querySelector('.cct-next').onclick = function () { go(1); };
  root.querySelector('.cct-back').onclick = function () { go(-1); };
  root.querySelector('.cct-skip').onclick = close;
  dim.onclick = close;
  var tries = 0;
  (function start() {                          // wait for the page to finish drawing (up to about 4 seconds)
    if (steps.length && steps[0].sel && !el(steps[0].sel) && tries++ < 20) { setTimeout(start, 200); return; }
    if (steps[0] && steps[0].sel && !el(steps[0].sel)) { i = -1; go(1); } else show();
  })();
})();
"""

CSS = """
#cc-tour { position: fixed; inset: 0; z-index: 999990; pointer-events: none; font-family: Inter, 'Segoe UI', Arial, sans-serif; }
#cc-tour .cct-dim { position: fixed; inset: 0; background: rgba(2,6,10,.72); pointer-events: auto; }
#cc-tour .cct-spot { position: fixed; border: 2px solid #1FD1A5; border-radius: 14px; box-shadow: 0 0 0 9999px rgba(2,6,10,.72), 0 0 24px rgba(31,209,165,.55);
  transition: all .25s ease; pointer-events: none; }
#cc-tour .cct-box { position: fixed; pointer-events: auto; background: #0E1A24; color: #E6EEF2; border: 1px solid rgba(31,209,165,.5); border-radius: 14px;
  padding: 14px 16px 12px; box-shadow: 0 18px 50px rgba(0,0,0,.6); transition: left .25s ease, top .25s ease; }
#cc-tour .cct-n { color: #1FD1A5; font-size: 12px; font-weight: 600; letter-spacing: .3px; }
#cc-tour .cct-t { color: #fff; font-size: 17px; font-weight: 700; margin: 4px 0 6px; }
#cc-tour .cct-x { color: #C9D6DD; font-size: 14px; line-height: 1.5; }
#cc-tour .cct-b { display: flex; align-items: center; gap: 8px; margin-top: 12px; }
#cc-tour .cct-b span { flex: 1; }
#cc-tour button { font: inherit; font-size: 13px; border-radius: 8px; padding: 7px 14px; cursor: pointer; border: 1px solid rgba(120,200,190,.3);
  background: transparent; color: #C9D6DD; min-height: 36px; }
#cc-tour button:focus-visible { outline: 2px solid #1FD1A5; outline-offset: 2px; }
#cc-tour button:disabled { opacity: .35; cursor: default; }
#cc-tour .cct-next { background: #1FD1A5; color: #06231C; border-color: #1FD1A5; font-weight: 700; }
#cc-tour .cct-skip { border: none; padding-left: 0; color: #8396A3; }
@media (prefers-reduced-motion: reduce) { #cc-tour .cct-spot, #cc-tour .cct-box { transition: none; } }
"""


def script(screen: str, in_iframe: bool = False, nonce: str = "") -> str:
    """The tour as one <script>. in_iframe=False: runs in the page itself (st.html with JavaScript allowed, or the preview)."""
    body = JS % {"doc": "window.parent.document" if in_iframe else "document", "steps": json.dumps(steps_for(screen)),
                 "css": json.dumps(CSS)}
    return f"<script>/* cc tour {nonce} */{body}</script>"


def preview_js(screen: str) -> str:
    """For the static preview: defines window.ccTour() and starts it once on the first visit (remembered in the browser)."""
    body = JS % {"doc": "document", "steps": json.dumps(steps_for(screen)), "css": json.dumps(CSS)}
    return ("<script>window.ccTour=function(){" + body + "};"
            "addEventListener('DOMContentLoaded',function(){var k='cc_tour_seen_" + screen.replace("'", "") + "';"
            "try{if(!localStorage.getItem(k)){localStorage.setItem(k,'1');setTimeout(window.ccTour,600);}}catch(e){}});</script>")


def start(screen: str, nonce: str) -> None:
    """Draw the tour on the live Streamlit page (call after the screen has been drawn)."""
    import inspect

    import streamlit as st
    if "unsafe_allow_javascript" in inspect.signature(st.html).parameters:
        st.html(script(screen, nonce=nonce), unsafe_allow_javascript=True)
    else:                                    # Streamlit before st.html JavaScript (e.g. 1.51): same script from a 0-height frame
        import streamlit.components.v1 as components
        components.html(script(screen, in_iframe=True, nonce=nonce), height=0)
