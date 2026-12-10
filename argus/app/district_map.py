"""
ARGUS Phase 6 - district map: the counting and name-matching logic.

This file has no Streamlit and no database code in it. It takes plain
tables (pandas DataFrames) and returns plain tables, so it can be checked
on its own with check_district_map.py. The page file
(pages/2_District_map.py) fetches the data and draws the map.

Plain-language summary of what is in here:
- normalise(): makes names comparable ("Bengaluru  Urban " -> "bengaluru urban").
- load_map() / load_aliases(): read the map file and the renamed-district list.
- match_to_map(): finds, for each state + district name in ARGUS, the
  matching outline on the 2011 map. Anything it cannot match is reported,
  never silently dropped.
- filter_complaints(): applies the date, state and payment-channel filters.
- district_summary(): per district, counts complaints, adds up the
  reported amount, and counts distinct flagged accounts.
- hub_reach(): per flagged account, how many districts and states its
  complaints come from.

Wording rule for everything this feeds: investigative leads, never verdicts.
"""
import json
import re

import pandas as pd

NOT_RECORDED = "(not recorded)"

MATCH_EXACT = "matched"
MATCH_RENAMED = "matched via renamed-district list"
MATCH_DISTRICT_ONLY = "matched on district name only (state differs)"
MATCH_NONE = "no outline on the 2011 map"
MATCH_BLANK = "district not recorded"


# ---------------------------------------------------------------------------
# Names
# ---------------------------------------------------------------------------
def normalise(text):
    """Lower-case, '&' -> 'and', drop dots, squeeze spaces. None/NaN -> ''."""
    if text is None or (isinstance(text, float) and pd.isna(text)):
        return ""
    text = str(text).lower().replace("&", " and ").replace(".", " ")
    return re.sub(r"\s+", " ", text).strip()


def load_map(path):
    """Read the district GeoJSON. Each outline gets an 'id' = its census code."""
    with open(path, encoding="utf-8") as f:
        geo = json.load(f)
    for feature in geo["features"]:
        feature["id"] = str(feature["properties"]["censuscode"])
    return geo


def load_aliases(path):
    """Read the renamed-district list into two look-ups (state, district)."""
    table = pd.read_csv(path)
    state_alias, district_alias = {}, {}
    for row in table.itertuples(index=False):
        target = state_alias if row.kind == "state" else district_alias
        target[normalise(row.argus_name)] = normalise(row.map_name)
    return state_alias, district_alias


def match_to_map(places, geo, state_alias, district_alias):
    """
    places: DataFrame with columns victim_state, victim_district (one row each).
    Returns the same rows plus map_id, map_state, map_district, match_status.
    """
    by_state_district = {}
    by_district = {}
    for feature in geo["features"]:
        p = feature["properties"]
        key = (normalise(p["state"]), normalise(p["district"]))
        by_state_district[key] = feature
        by_district.setdefault(normalise(p["district"]), []).append(feature)

    out = []
    for row in places.itertuples(index=False):
        state_raw, district_raw = row.victim_state, row.victim_district
        d = normalise(district_raw)
        result = {"victim_state": state_raw, "victim_district": district_raw,
                  "map_id": None, "map_state": None, "map_district": None}
        if not d or d == normalise(NOT_RECORDED):
            result["match_status"] = MATCH_BLANK
            out.append(result)
            continue

        s = normalise(state_raw)
        s_map = state_alias.get(s, s)
        d_map = district_alias.get(d, d)
        used_alias = (s_map != s) or (d_map != d)

        feature = by_state_district.get((s_map, d_map))
        status = MATCH_RENAMED if used_alias else MATCH_EXACT
        if feature is None:
            candidates = by_district.get(d_map, [])
            if len(candidates) == 1:          # unique name across India: safe
                feature, status = candidates[0], MATCH_DISTRICT_ONLY
            else:                             # missing, or same name in two states
                status = MATCH_NONE

        if feature is not None:
            result["map_id"] = feature["id"]
            result["map_state"] = feature["properties"]["state"]
            result["map_district"] = feature["properties"]["district"]
        result["match_status"] = status
        out.append(result)
    return pd.DataFrame(out)


# ---------------------------------------------------------------------------
# Filters and counts
# ---------------------------------------------------------------------------
def clean_places(complaints):
    """Blank state/district become '(not recorded)' so they stay visible."""
    c = complaints.copy()
    for col in ("victim_state", "victim_district"):
        c[col] = c[col].where(c[col].notna() & (c[col].astype(str).str.strip() != ""),
                              NOT_RECORDED)
        c[col] = c[col].astype(str).str.replace(r"\s+", " ", regex=True).str.strip()
        # "chennai" and "Chennai" are the same place: show both under the
        # spelling used most often, so one district is one row.
        key = c[col].map(normalise)
        most_common = (c.assign(_k=key).groupby("_k")[col]
                       .agg(lambda s: s.value_counts().index[0]))
        c[col] = key.map(most_common)
    c["reported_date"] = pd.to_datetime(c["reported_date"]).dt.date
    c["total_amount_lost"] = pd.to_numeric(c["total_amount_lost"]).astype(float)
    return c


def filter_complaints(complaints, channels, date_from=None, date_to=None,
                      states=None, chosen_channels=None):
    """
    complaints: cleaned complaints. channels: complaint_id, channel (one row
    per channel a complaint's money trail used).
    A complaint passes the channel filter if ANY of its hops used a chosen
    channel. Empty or None filter = no filter.
    """
    c = complaints
    if date_from is not None:
        c = c[c["reported_date"] >= date_from]
    if date_to is not None:
        c = c[c["reported_date"] <= date_to]
    if states:
        c = c[c["victim_state"].isin(states)]
    if chosen_channels:
        keep = channels.loc[channels["channel"].isin(chosen_channels), "complaint_id"]
        c = c[c["complaint_id"].isin(set(keep))]
    return c


def district_summary(complaints, hub_links, by=("victim_state", "victim_district")):
    """
    One row per place in `by` with:
      complaints        - number of complaints
      reported_amount   - sum of total_amount_lost
      flagged_accounts  - distinct flagged accounts seen in those complaints
      complaints_linked - complaints whose trail touches a flagged account
    A flagged account seen in two districts counts once in EACH district,
    so the column does not add up to the run's hub total. That is deliberate.
    """
    by = list(by)
    if complaints.empty:
        return pd.DataFrame(columns=by + ["complaints", "reported_amount",
                                          "flagged_accounts", "complaints_linked"])
    base = (complaints.groupby(by, dropna=False)
            .agg(complaints=("complaint_id", "nunique"),
                 reported_amount=("total_amount_lost", "sum"))
            .reset_index())

    links = hub_links.merge(complaints[["complaint_id"] + by], on="complaint_id")
    if links.empty:
        base["flagged_accounts"] = 0
        base["complaints_linked"] = 0
        return base
    flagged = (links.groupby(by, dropna=False)
               .agg(flagged_accounts=("account_id", "nunique"),
                    complaints_linked=("complaint_id", "nunique"))
               .reset_index())
    out = base.merge(flagged, on=by, how="left")
    out[["flagged_accounts", "complaints_linked"]] = (
        out[["flagged_accounts", "complaints_linked"]].fillna(0).astype(int))
    return out.sort_values(["complaints", "reported_amount"], ascending=False,
                           ignore_index=True)


def hub_reach(complaints, hub_links):
    """Per flagged account: how many complaints, districts and states it touches."""
    links = hub_links.merge(
        complaints[["complaint_id", "victim_state", "victim_district"]], on="complaint_id")
    if links.empty:
        return pd.DataFrame(columns=["account_id", "complaints", "districts", "states"])
    links["place"] = links["victim_state"] + " / " + links["victim_district"]
    return (links.groupby("account_id")
            .agg(complaints=("complaint_id", "nunique"),
                 districts=("place", "nunique"),
                 states=("victim_state", "nunique"))
            .reset_index()
            .sort_values(["districts", "complaints", "account_id"],
                         ascending=[False, False, True], ignore_index=True))
