"""ARGUS district view (Phase 6).

Where do VICTIMS of hub-linked complaints sit? Victim-side district geography only:
the data holds no location for mule accounts, so this is NOT where mules operate.
Read-only (database role argus_app). Synthetic data only.
Outputs are investigative leads, never verdicts.
"""

import json
from pathlib import Path

import pandas as pd
import pydeck as pdk
import streamlit as st

from db import run_query  # app/ is on sys.path, same as the other pages
from district_logic import (
    HUB_NODE,
    ONWARD_NODE,
    SMALL_CELL_MIN,
    arrow_parts,
    blocking_flags,
    build_district_table,
    display_table,
    flow_rows,
    hub_aliases,
    lakh_str,
    map_points,
    reconcile,
    split_suppressed,
)

REF = Path(__file__).resolve().parents[2] / "data" / "reference"
CENTROIDS = REF / "district_centroids.csv"
# State borders plus India's outer outline as depicted by the Survey of India (includes
# PoK, Gilgit-Baltistan and Aksai Chin), simplified for display. No third-party basemap is drawn, so no other
# boundary line can appear on the map.
BOUNDARY = REF / "india_boundary.geojson"

st.set_page_config(page_title="ARGUS district view", layout="wide")

st.title("ARGUS district view")
st.caption(
    "Victim-side geography only (district names, no finer location). The data holds no location for "
    "mule accounts, so this shows where complaints linked to probable hubs were REPORTED FROM, "
    "not where hubs or offenders operate. A statistical association and an investigative lead, never a verdict. "
    "Synthetic data."
)

# ---- Read what Phase 5 already stores; say plainly if it is not there --------
try:
    runs = run_query(
        "SELECT run_id, run_timestamp, hubs_identified, method_version, batches_included "
        "FROM run_manifest ORDER BY run_id DESC"
    )
    ann = run_query("SELECT run_id, flag FROM run_annotations")
except Exception as exc:
    st.error(
        "Cannot read run_manifest / run_annotations as the app role. Phase 5 migration or grants are missing. "
        f"(Database said: {str(exc).strip().splitlines()[0]})"
    )
    st.stop()

flags = {}
for rid, fl in zip(ann["run_id"], ann["flag"]):
    flags.setdefault(int(rid), set()).add(fl)

usable = [int(r) for r in runs["run_id"] if not blocking_flags(flags.get(int(r), set()))]
if not usable:
    st.error("No run is usable for the map: every run carries a blocking flag (obsolete method or pre-gating).")
    st.stop()


def label(run_id):
    b = blocking_flags(flags.get(int(run_id), set()))
    return f"Run {run_id}" + (f" (blocked: {', '.join(b)})" if b else "")


run_id = st.sidebar.selectbox("Analysis run", [int(r) for r in runs["run_id"]], format_func=label, index=[int(r) for r in runs["run_id"]].index(usable[0]))
blocked = blocking_flags(flags.get(run_id, set()))
if blocked:
    st.error(
        f"Run {run_id} is flagged ({', '.join(blocked)}): its hub set is unreliable, so no map is drawn. "
        "Choose a run without these flags."
    )
    st.stop()

run = runs[runs["run_id"] == run_id].iloc[0]
batches = list(run["batches_included"])

n_min = st.sidebar.number_input(
    "Small-cell minimum", min_value=1, max_value=20, value=SMALL_CELL_MIN,
    help="Districts with fewer hub-linked complaints than this are shown as '<N' and not plotted.",
)

hub_rows = run_query(
    "SELECT account_id, distinct_complaint_count FROM account_scores "
    "WHERE run_id = %s AND is_hub ORDER BY mule_hub_score DESC, account_id ASC",
    (run_id,),
)
if hub_rows.empty:
    st.info("This run has no probable hubs, so there is nothing to map.")
    st.stop()

all_hubs = hub_rows["account_id"].tolist()
stored_counts = dict(zip(hub_rows["account_id"], hub_rows["distinct_complaint_count"].astype(int)))
# Hub01, Hub02 ... = rank by hub score in THIS run (Hub01 is highest). The lookup table at the
# bottom of the page maps each label back to its account ID.
alias = hub_aliases(all_hubs)
ALL = "All probable hubs"
choice = st.sidebar.selectbox("Hub filter", [ALL] + all_hubs, format_func=lambda a: a if a == ALL else alias[a])
selected = all_hubs if choice == ALL else [choice]
sel_label = f"All {len(all_hubs)} probable hubs" if choice == ALL else alias[choice]
show_flow = st.sidebar.checkbox("Show flow of funds (thin lines)", value=False)

# ---- Queries (all scoped to THIS run's batches, same gating as the report) ----
LINKED = (
    "WITH linked AS ("
    " SELECT DISTINCT h.complaint_id, s.account_id AS hub_id"
    " FROM complaint_hops h"
    " JOIN account_scores s ON s.run_id = %s AND s.is_hub"
    "  AND s.account_id IN (h.from_account_id, h.to_account_id)"
    " WHERE h.batch_id = ANY(%s) AND s.account_id = ANY(%s)"
    ") "
)
P = (run_id, batches, selected)

linked_by_district = run_query(
    LINKED
    + "SELECT c.victim_state, c.victim_district, COUNT(*) AS hub_linked, SUM(c.total_amount_lost) AS total_loss "
      "FROM complaints c WHERE c.batch_id = ANY(%s) "
      "AND c.complaint_id IN (SELECT complaint_id FROM linked) "
      "GROUP BY 1, 2",
    P + (batches,),
)
hubs_by_district = run_query(
    LINKED
    + "SELECT c.victim_state, c.victim_district, COUNT(DISTINCT l.hub_id) AS hubs_reaching "
      "FROM linked l JOIN complaints c ON c.complaint_id = l.complaint_id AND c.batch_id = ANY(%s) "
      "GROUP BY 1, 2",
    P + (batches,),
)
scoped_by_district = run_query(
    "SELECT victim_state, victim_district, COUNT(*) AS scoped_total "
    "FROM complaints WHERE batch_id = ANY(%s) GROUP BY 1, 2",
    (batches,),
)
per_hub = run_query(
    LINKED
    + "SELECT l.hub_id, COUNT(*) AS n FROM linked l "
      "JOIN complaints c ON c.complaint_id = l.complaint_id AND c.batch_id = ANY(%s) GROUP BY 1",
    P + (batches,),
)
independent = int(
    run_query(
        "SELECT COUNT(DISTINCT h.complaint_id) AS n FROM complaint_hops h "
        "JOIN complaints c ON c.complaint_id = h.complaint_id AND c.batch_id = ANY(%s) "
        "WHERE h.batch_id = ANY(%s) AND (h.from_account_id = ANY(%s) OR h.to_account_id = ANY(%s))",
        (batches, batches, selected, selected),
    ).iloc[0]["n"]
)

# ---- Flow of funds: money received by the selected hub(s) from OUTSIDE the selected set,
# grouped by the district the complaint was reported from; and money sent on to accounts
# outside the set. Hub-to-hub transfers inside the selection are excluded from both so they
# are not counted twice.
inflow_by_district = run_query(
    "SELECT c.victim_state, c.victim_district, SUM(h.amount) AS inflow "
    "FROM complaint_hops h JOIN complaints c ON c.complaint_id = h.complaint_id AND c.batch_id = ANY(%s) "
    "WHERE h.batch_id = ANY(%s) AND h.to_account_id = ANY(%s) "
    "AND (h.from_account_id IS NULL OR NOT (h.from_account_id = ANY(%s))) GROUP BY 1, 2",
    (batches, batches, selected, selected),
)
inflow_by_district["inflow"] = inflow_by_district["inflow"].astype(float)
outflow_total = float(
    run_query(
        "SELECT COALESCE(SUM(h.amount), 0) AS n "
        "FROM complaint_hops h JOIN complaints c ON c.complaint_id = h.complaint_id AND c.batch_id = ANY(%s) "
        "WHERE h.batch_id = ANY(%s) AND h.from_account_id = ANY(%s) AND NOT (h.to_account_id = ANY(%s))",
        (batches, batches, selected, selected),
    ).iloc[0]["n"]
)
independent_inflow = float(
    run_query(
        "SELECT COALESCE(SUM(h.amount), 0) AS n FROM complaint_hops h "
        "WHERE h.batch_id = ANY(%s) AND h.to_account_id = ANY(%s) "
        "AND (h.from_account_id IS NULL OR NOT (h.from_account_id = ANY(%s)))",
        (batches, selected, selected),
    ).iloc[0]["n"]
)

for df in (linked_by_district, hubs_by_district, scoped_by_district, inflow_by_district):
    df["victim_state"] = df["victim_state"].fillna("Unknown")
    df["victim_district"] = df["victim_district"].fillna("Unknown")
for df in (linked_by_district,):
    df["total_loss"] = df["total_loss"].astype(float)

centroids = pd.read_csv(CENTROIDS)
table = build_district_table(linked_by_district, scoped_by_district, hubs_by_district, centroids, inflow_by_district)
tbl = split_suppressed(table, int(n_min))

total_linked = int(table["hub_linked"].sum())
total_scoped = int(table["scoped_total"].sum())
suppressed_n = int(tbl["suppressed"].sum())

# ---- Map ------------------------------------------------------------------
pts = map_points(table, int(n_min))
if pts.empty:
    st.info("No district reaches the small-cell minimum for this selection. Lower the minimum or choose all hubs.")
else:
    with open(BOUNDARY, encoding="utf-8") as fh:
        shapes = json.load(fh)["features"]
    states = [f for f in shapes if f["properties"]["kind"] == "state"]
    country = [f for f in shapes if f["properties"]["kind"] == "country"]
    pts["label"] = pts["hub_linked"].astype(str)
    pts["tip"] = pts["victim_district"] + ": " + pts["hub_linked"].astype(str) + " hub-linked complaints"

    flow_layers = []
    rows = flow_rows(table, sel_label, outflow_total, float(table["inflow"].sum()), int(n_min)) if show_flow else []
    if rows:
        shafts, heads = arrow_parts(rows)
        amber = [255, 176, 40]
        nodes = [{"lon": HUB_NODE[0], "lat": HUB_NODE[1], "label": sel_label,
                  "tip": f"{sel_label}: schematic position only (accounts have no location in the data)"}]
        if outflow_total > 0:
            nodes.append({"lon": ONWARD_NODE[0], "lat": ONWARD_NODE[1], "label": "Onward accounts",
                          "tip": "Onward accounts: schematic position only"})
        nodes = pd.DataFrame(nodes)
        flow_layers = [
            pdk.Layer("LineLayer", shafts, get_source_position=["src_lon", "src_lat"],
                      get_target_position=["dst_lon", "dst_lat"], get_width="width",
                      width_units="pixels", get_color=amber + [190], pickable=True),
            pdk.Layer("LineLayer", heads, get_source_position=["src_lon", "src_lat"],
                      get_target_position=["dst_lon", "dst_lat"], get_width="width",
                      width_units="pixels", get_color=amber + [255], pickable=False),
            pdk.Layer("ScatterplotLayer", nodes, get_position=["lon", "lat"], get_radius=26000,
                      get_fill_color=amber + [240], stroked=True, get_line_color=[255, 255, 255, 255],
                      line_width_min_pixels=2, pickable=True),
            pdk.Layer("TextLayer", nodes, get_position=["lon", "lat"], get_text="label", get_size=15,
                      get_color=[255, 255, 255, 255], get_pixel_offset=[0, -24],
                      font_weight=700, outline_width=3, outline_color=[15, 15, 25, 255],
                      font_settings={"sdf": True}),
        ]
    deck = pdk.Deck(
        map_style=None,
        initial_view_state=pdk.ViewState(latitude=20.5, longitude=82.0, zoom=3.9, min_zoom=3.2, max_zoom=9, pitch=0, bearing=0),
        views=[pdk.View("MapView", controller={"scrollZoom": True, "dragPan": True, "doubleClickZoom": True, "dragRotate": False, "touchRotate": False, "keyboard": False})],
        layers=[
            # State borders: thin lines, light fill.
            pdk.Layer(
                "GeoJsonLayer", {"type": "FeatureCollection", "features": states},
                stroked=True, filled=True, pickable=False,
                get_fill_color=[128, 140, 160, 40], get_line_color=[150, 160, 180, 200],
                get_line_width=1, line_width_min_pixels=1,
            ),
            # Outer outline of India: heavier line, no fill.
            pdk.Layer(
                "GeoJsonLayer", {"type": "FeatureCollection", "features": country},
                stroked=True, filled=False, pickable=False,
                get_line_color=[235, 235, 245, 255], get_line_width=2, line_width_min_pixels=2,
            ),
            *flow_layers,
            pdk.Layer(
                "ScatterplotLayer", pts, get_position=["longitude", "latitude"],
                get_radius="size_m", get_fill_color=[220, 70, 50, 170],
                pickable=True, stroked=True, get_line_color=[255, 255, 255, 220], line_width_min_pixels=1,
            ),
            # The number beside each dot = hub-linked complaints in that district.
            pdk.Layer(
                "TextLayer", pts, get_position=["longitude", "latitude"], get_text="label",
                get_size=15, get_color=[255, 255, 255, 255], get_text_anchor='"start"',
                get_alignment_baseline='"center"', get_pixel_offset=[12, 0],
                font_weight=700, outline_width=3, outline_color=[15, 15, 25, 255],
                font_settings={"sdf": True},
            ),
        ],
        tooltip={"text": "{tip}"},
    )
    st.pydeck_chart(deck, height=780)
    if show_flow:
        st.caption(
            "Arrows = funds received by the selected hub(s), by the district the complaint was reported from "
            "(thicker = more money); the last arrow shows money sent on to other accounts. The orange hub and "
            "'Onward accounts' circles sit off the coast on purpose: accounts have no location in the data, so their "
            "position means nothing. Hover an arrow for the amount in \u20b9 lakh."
        )
    st.caption("Bubble area follows the hub-linked complaint count. Position = district centroid, not a precise location. Number beside each dot = hub-linked complaints in that district. State borders and outline: India as depicted by the Survey of India (via udit-001/india-maps-data), simplified for display.")


c1, c2, c3, c4, c5, c6 = st.columns(6)
c1.metric("Run", run_id)
c2.metric("Hubs in view", len(selected))
c3.metric("Hub-linked complaints", total_linked, help=f"of {total_scoped} complaints in this run's approved batches")
c5.metric("Loss in linked complaints (\u20b9 lakh)", lakh_str(table["total_loss"].sum()))
c6.metric("Funds received by hub(s) (\u20b9 lakh)", lakh_str(table["inflow"].sum()), help="From outside the selected set; hub-to-hub transfers excluded.")
c4.metric("Districts with a link", int((table["hub_linked"] > 0).sum()), help=f"{suppressed_n} shown as '<{int(n_min)}'")

st.caption(
    f"Run {run_id} | method {run['method_version']} | {len(batches)} approved batch(es) | "
    f"hub filter: {sel_label} | districts below {int(n_min)} are suppressed ({suppressed_n}). "
    "A complaint counts once per district even if several hubs touched it."
)


# ---- Table ----------------------------------------------------------------
st.subheader("District table")
st.dataframe(display_table(table, int(n_min)), hide_index=True)
st.caption(
    "Share = hub-linked complaints as a percentage of ALL complaints reported from that district in this run's batches. "
    "No per-capita measure: population is meaningless on synthetic data."
)

if choice != ALL:
    reach = int((table["hub_linked"] > 0).sum())
    st.markdown(
        f"**{sel_label}** is linked to complaints from **{reach}** district(s). "
        "A wide spread is consistent with a hub collecting from many places; it does not show where the hub operates."
    )

# ---- Reconciliation -------------------------------------------------------
st.subheader("Reconciliation")
checks = reconcile(
    table,
    independent,
    {alias[h]: int(n) for h, n in zip(per_hub["hub_id"], per_hub["n"])},
    {alias[h]: stored_counts[h] for h in selected},
    flow_check=(float(table["inflow"].sum()), independent_inflow),
)
for ok, msg in checks:
    (st.success if ok else st.warning)(msg)

# ---- Hub label lookup -----------------------------------------------------
with st.expander("Hub labels and account IDs"):
    lookup = hub_rows.copy()
    lookup.insert(0, "Hub", [alias[a] for a in lookup["account_id"]])
    lookup = lookup.rename(columns={"account_id": "Account ID", "distinct_complaint_count": "Complaints"})
    st.dataframe(lookup, hide_index=True)
    st.caption("Hub numbers are ranks by hub score in this run (Hub01 = highest). They can change between runs; the account ID does not.")
