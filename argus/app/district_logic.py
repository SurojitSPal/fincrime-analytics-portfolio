"""ARGUS Phase 6 - pure helper functions for the district view.

No database and no Streamlit in this file, so it can be tested on its own.
Synthetic data only. Geography is VICTIM-side district names only.
"""

import math

import pandas as pd

# DOMAIN CALL 5: a district with fewer than this many hub-linked complaints is
# shown as "<N" and is not plotted. One number, one place.
SMALL_CELL_MIN = 5

# Schematic positions (lon, lat) for the money-flow arrows. Accounts have NO location in the
# data, so the hub and the "onward" node are drawn in open sea off the coast, not on land.
# Their position means nothing; only the arrows into and out of them do.
HUB_NODE = (84.0, 5.0)
ONWARD_NODE = (91.5, 5.0)

# Runs carrying these annotation flags have an unreliable HUB SET, so a map built
# on them would mislead. Other flags (device_unreliable, stale_label) concern
# device clustering or a label, not hubs or geography.
BLOCKING_FLAGS = {"obsolete_method", "pre_gating"}


def blocking_flags(run_flags):
    """Return the blocking flags present in a set of flag names (sorted list)."""
    return sorted(set(run_flags) & BLOCKING_FLAGS)


def build_district_table(linked_by_district, scoped_by_district, hubs_by_district, centroids, inflow_by_district=None):
    """Combine the three per-district query results and the centroid reference.

    linked_by_district : columns victim_state, victim_district, hub_linked, total_loss
    scoped_by_district : columns victim_state, victim_district, scoped_total
    hubs_by_district   : columns victim_state, victim_district, hubs_reaching
    centroids          : columns victim_state, victim_district, latitude, longitude

    Returns one row per district that has ANY complaint in scope (including
    districts with zero hub-linked complaints) plus a has_centroid flag.
    Nothing is silently dropped.
    """
    key = ["victim_state", "victim_district"]
    t = scoped_by_district.merge(linked_by_district, on=key, how="left")
    t = t.merge(hubs_by_district, on=key, how="left")
    t = t.merge(centroids, on=key, how="left")
    if inflow_by_district is not None:
        t = t.merge(inflow_by_district, on=key, how="left")
        t["inflow"] = t["inflow"].fillna(0).astype(float)
    t["hub_linked"] = t["hub_linked"].fillna(0).astype(int)
    t["hubs_reaching"] = t["hubs_reaching"].fillna(0).astype(int)
    t["total_loss"] = t["total_loss"].fillna(0).astype(float)
    t["scoped_total"] = t["scoped_total"].astype(int)
    t["has_centroid"] = t["latitude"].notna() & t["longitude"].notna()
    t["hub_linked_share_pct"] = (t["hub_linked"] / t["scoped_total"] * 100).round(1)
    return t.sort_values(["hub_linked", "victim_district"], ascending=[False, True]).reset_index(drop=True)


def split_suppressed(table, n_min=SMALL_CELL_MIN):
    """Mark districts whose hub-linked count is below the small-cell minimum.

    A district with ZERO hub-linked complaints is not 'suppressed': zero is a
    plain, safe fact. Suppression applies to counts of 1 .. n_min-1.
    """
    t = table.copy()
    t["suppressed"] = (t["hub_linked"] > 0) & (t["hub_linked"] < n_min)
    return t


LAKH = 100_000


def lakh_str(rupees):
    """Rupees -> lakh, two decimals, comma-separated thousands (e.g. 1,234.56)."""
    return f"{float(rupees) / LAKH:,.2f}"


def display_table(table, n_min=SMALL_CELL_MIN):
    """Presentation copy: suppressed rows show '<N' and hide loss, share and hub count."""
    t = split_suppressed(table, n_min)
    out = pd.DataFrame(
        {
            "State": t["victim_state"],
            "District": t["victim_district"],
            "Hub-linked complaints": [
                f"<{n_min}" if s else str(int(v)) for v, s in zip(t["hub_linked"], t["suppressed"])
            ],
            "Distinct hubs": [
                "-" if s else str(int(v)) for v, s in zip(t["hubs_reaching"], t["suppressed"])
            ],
            "Total loss (\u20b9 lakh)": [
                None if s else lakh_str(v) for v, s in zip(t["total_loss"], t["suppressed"])
            ],
            "Share of district's complaints (%)": [
                None if s else float(v) for v, s in zip(t["hub_linked_share_pct"], t["suppressed"])
            ],
        }
    )
    if "inflow" in t.columns:
        out.insert(
            5,
            "Funds received by hub(s) (\u20b9 lakh)",
            [None if sup else lakh_str(v) for v, sup in zip(t["inflow"], t["suppressed"])],
        )
    return out


def map_points(table, n_min=SMALL_CELL_MIN):
    """Rows to draw on the map: not suppressed, has a centroid, at least one linked complaint."""
    t = split_suppressed(table, n_min)
    t = t[(~t["suppressed"]) & t["has_centroid"] & (t["hub_linked"] > 0)].copy()
    # Bubble radius in metres. Area, not radius, should track the count, so use sqrt.
    t["size_m"] = (t["hub_linked"] ** 0.5) * 12000
    return t[["victim_district", "latitude", "longitude", "size_m", "hub_linked"]].reset_index(drop=True)


def reconcile(table, independent_total, per_hub_counts, stored_counts, flow_check=None):
    """Return a list of (ok: bool, message: str) checks.

    table             : output of build_district_table (ALL districts, pre-suppression)
    independent_total : distinct complaints touching the selected hubs, counted by a
                        different query straight from complaint_hops
    per_hub_counts    : dict hub_id -> distinct complaints, from the map's own query
    stored_counts     : dict hub_id -> distinct_complaint_count stored by the scorer
    """
    checks = []
    district_sum = int(table["hub_linked"].sum())
    checks.append(
        (
            district_sum == int(independent_total),
            f"District totals add up to {district_sum}; an independent count from the hop table gives {int(independent_total)}.",
        )
    )
    mismatches = [
        h for h, s in stored_counts.items() if int(per_hub_counts.get(h, 0)) != int(s)
    ]
    checks.append(
        (
            not mismatches,
            f"Per-hub complaint counts match the scorer's stored counts for {len(stored_counts) - len(mismatches)} of {len(stored_counts)} hubs."
            + (f" Mismatch: {', '.join(mismatches[:5])}" if mismatches else ""),
        )
    )
    if flow_check is not None:
        district_inflow, independent_inflow = flow_check
        checks.append(
            (
                abs(float(district_inflow) - float(independent_inflow)) < 0.01,
                f"Funds received add up across districts to \u20b9{lakh_str(district_inflow)} lakh; an independent sum from the hop table gives \u20b9{lakh_str(independent_inflow)} lakh.",
            )
        )
    missing = table.loc[~table["has_centroid"] & (table["hub_linked"] > 0), "victim_district"].tolist()
    checks.append(
        (
            not missing,
            "Every district with hub-linked complaints has a map position."
            if not missing
            else f"No map position for: {', '.join(missing)} (listed in the table, not plotted).",
        )
    )
    return checks


# ---------------------------------------------------------------------------
# Hub labels and flow-of-funds arrows
# ---------------------------------------------------------------------------
def hub_aliases(ranked_ids):
    """Hub01, Hub02, ... by rank (best score first). Stable inside a run, may shift between runs."""
    width = max(2, len(str(len(ranked_ids))))
    return {a: f"Hub{i:0{width}d}" for i, a in enumerate(ranked_ids, 1)}


def _merc_y(lat):
    return math.degrees(math.log(math.tan(math.pi / 4 + math.radians(lat) / 2)))


def _inv_merc_y(y):
    return math.degrees(2 * math.atan(math.exp(math.radians(y))) - math.pi / 2)


def arrow_parts(rows, tip_frac=0.8, head_len=0.9, head_deg=28):
    """Turn flow rows into line segments the map can draw.

    rows: dicts with src_lon, src_lat, dst_lon, dst_lat, width, tip.
    Returns (shafts, heads): two DataFrames of line segments. Each arrow is one shaft
    plus two short head strokes at tip_frac of the way along. Angles are computed in
    Mercator space so the heads look right on a web map. Straight lines, no angle
    conventions to get wrong.
    """
    cols = ["src_lon", "src_lat", "dst_lon", "dst_lat", "width", "tip"]
    shafts, heads = [], []
    for r in rows:
        x0, y0 = r["src_lon"], _merc_y(r["src_lat"])
        x1, y1 = r["dst_lon"], _merc_y(r["dst_lat"])
        shafts.append({c: r[c] for c in cols})
        length = math.hypot(x1 - x0, y1 - y0)
        if length == 0:
            continue
        tx, ty = x0 + (x1 - x0) * tip_frac, y0 + (y1 - y0) * tip_frac
        back = math.atan2(y1 - y0, x1 - x0) + math.pi
        hl = min(head_len, 0.3 * length)
        for sign in (1, -1):
            a = back + sign * math.radians(head_deg)
            hx, hy = tx + hl * math.cos(a), ty + hl * math.sin(a)
            heads.append(
                {"src_lon": tx, "src_lat": _inv_merc_y(ty), "dst_lon": hx, "dst_lat": _inv_merc_y(hy),
                 "width": r["width"], "tip": ""}
            )
    return pd.DataFrame(shafts, columns=cols), pd.DataFrame(heads, columns=cols)


def flow_rows(table, hub_label, outflow_total, inflow_total, n_min=SMALL_CELL_MIN):
    """Arrows: each plottable district -> the hub node, and hub node -> onward node.

    Uses the same suppression and centroid rules as the bubbles. Hairline widths (0.7 to 2 px) so the arrows never hide the map. Width follows the
    amount: district arrows scale to the largest district, the onward arrow shows the
    share of received money that was passed on.
    """
    t = split_suppressed(table, n_min)
    t = t[(~t["suppressed"]) & t["has_centroid"] & (t["inflow"] > 0)]
    rows = []
    top = float(t["inflow"].max()) if len(t) else 0.0
    for _, r in t.iterrows():
        rows.append(
            {"src_lon": float(r["longitude"]), "src_lat": float(r["latitude"]),
             "dst_lon": HUB_NODE[0], "dst_lat": HUB_NODE[1],
             "width": 0.7 + 1.3 * float(r["inflow"]) / top if top else 0.7,
             "tip": f"{r['victim_district']} \u2192 {hub_label}: \u20b9{lakh_str(r['inflow'])} lakh received"}
        )
    if outflow_total > 0 and inflow_total > 0:
        share = min(float(outflow_total) / float(inflow_total), 1.0)
        rows.append(
            {"src_lon": HUB_NODE[0], "src_lat": HUB_NODE[1],
             "dst_lon": ONWARD_NODE[0], "dst_lat": ONWARD_NODE[1],
             "width": 0.7 + 1.3 * share,
             "tip": f"{hub_label} \u2192 onward accounts: \u20b9{lakh_str(outflow_total)} lakh sent on"}
        )
    return rows
