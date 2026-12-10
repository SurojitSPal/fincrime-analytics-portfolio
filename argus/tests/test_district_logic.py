"""Phase 6 unit tests. Run from the argus folder:  python -m pytest tests -q
No database needed. Synthetic data only."""
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from district_logic import (  # noqa: E402
    arrow_parts, blocking_flags, build_district_table, display_table, hub_aliases, map_points, reconcile, split_suppressed,
)

KEY = ["victim_state", "victim_district"]


def sample():
    linked = pd.DataFrame({"victim_state": ["A", "B", "C"], "victim_district": ["x", "y", "z"],
                           "hub_linked": [9, 3, 5], "total_loss": [90.0, 30.0, 50.0]})
    scoped = pd.DataFrame({"victim_state": ["A", "B", "C", "D"], "victim_district": ["x", "y", "z", "w"],
                           "scoped_total": [10, 10, 10, 4]})
    hubs = pd.DataFrame({"victim_state": ["A", "B", "C"], "victim_district": ["x", "y", "z"],
                         "hubs_reaching": [2, 1, 2]})
    cent = pd.DataFrame({"victim_state": ["A", "B", "D"], "victim_district": ["x", "y", "w"],
                         "latitude": [1.0, 2.0, 3.0], "longitude": [1.0, 2.0, 3.0]})
    return build_district_table(linked, scoped, hubs, cent)


def test_nothing_dropped_and_zero_kept():
    t = sample()
    assert len(t) == 4
    assert int(t.loc[t.victim_district == "w", "hub_linked"].iloc[0]) == 0


def test_suppression_hits_1_to_4_only():
    t = split_suppressed(sample(), 5)
    s = dict(zip(t.victim_district, t.suppressed))
    assert s == {"x": False, "y": True, "z": False, "w": False}


def test_display_hides_suppressed_numbers():
    d = display_table(sample(), 5).set_index("District")
    assert d.loc["y", "Hub-linked complaints"] == "<5"
    assert pd.isna(d.loc["y", "Total loss (\u20b9 lakh)"])
    assert d.loc["w", "Hub-linked complaints"] == "0"


def test_map_excludes_suppressed_zero_and_no_centroid():
    assert list(map_points(sample(), 5).victim_district) == ["x"]


def test_reconcile_flags_mismatch_and_missing_centroid():
    t = sample()
    ok = reconcile(t, 17, {"H1": 5}, {"H1": 5})
    assert ok[0][0] and ok[1][0] and not ok[2][0]  # z has complaints but no centroid
    bad = reconcile(t, 99, {"H1": 4}, {"H1": 5})
    assert not bad[0][0] and not bad[1][0]


def test_lakh_format():
    from district_logic import lakh_str
    assert lakh_str(3209122.03) == "32.09"
    assert lakh_str(123456789) == "1,234.57"
    assert lakh_str(0) == "0.00"


def test_blocking_flags():
    assert blocking_flags({"stale_label", "device_unreliable"}) == []
    assert blocking_flags({"pre_gating", "stale_label"}) == ["pre_gating"]


def test_hub_aliases_rank_order_and_padding():
    a = hub_aliases(["ACC9", "HUB1", "HUB2"])
    assert a == {"ACC9": "Hub01", "HUB1": "Hub02", "HUB2": "Hub03"}
    assert hub_aliases([str(i) for i in range(120)])["5"] == "Hub006"


def test_arrow_heads_point_to_target_and_scale():
    row = {"src_lon": 77.0, "src_lat": 28.0, "dst_lon": 84.0, "dst_lat": 5.0, "width": 3.0, "tip": "x"}
    shafts, heads = arrow_parts([row])
    assert len(shafts) == 1 and len(heads) == 2
    # both head strokes start at the same tip, which lies on the shaft (80% along, Mercator space)
    assert heads.src_lon.nunique() == 1
    tip_lon = float(heads.src_lon.iloc[0])
    assert 77.0 < tip_lon < 84.0
    # head strokes end BEHIND the tip (closer to the source than the tip is)
    assert all(float(la) > float(heads.src_lat.iloc[0]) for la in heads.dst_lat)  # arrow points south, strokes go north


def test_flow_check_in_reconcile():
    t = sample()
    ok = reconcile(t, 17, {"H1": 5}, {"H1": 5}, flow_check=(100.0, 100.0))
    assert [c for c in ok if "Funds received" in c[1]][0][0]
    bad = reconcile(t, 17, {"H1": 5}, {"H1": 5}, flow_check=(100.0, 90.0))
    assert not [c for c in bad if "Funds received" in c[1]][0][0]
