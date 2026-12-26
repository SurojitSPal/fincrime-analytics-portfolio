"""Builds india_states_light.geojson (one outline per state) from the full-detail 2011 district file.

Source: argus/app/geo/india_districts_2011.geojson (DataMeet, CC BY 2.5 IN; 4 decimals). The districts of each state are
joined, then thinned lightly (Douglas-Peucker, about 300 m) and rounded to 3 decimals (about 110 m), so the outlines stay
sharp when the page is zoomed while the file stays small enough to load fast. Holes under ~25 km2 (gaps between districts
in the source) are dropped, so no stray lines show inside a state.

Run once when the source changes:  python geo/build_state_geojson.py   (needs shapely; the app itself does not)
"""
import json
from pathlib import Path

from shapely.geometry import mapping, shape
from shapely.ops import polylabel, unary_union

HERE = Path(__file__).resolve().parent
SRC = HERE.parents[1] / "app" / "geo" / "india_districts_2011.geojson"
OUT = HERE / "india_states_light.geojson"
SIMPLIFY = 0.003        # degrees (~300 m): light thinning
DECIMALS = 3            # ~110 m
MIN_RING = 2e-6         # square degrees: drops slivers that rounding flattens, keeps small islands (Lakshadweep)
MIN_HOLE = 0.002        # square degrees (~25 km2): smaller holes are gaps between districts, not real enclaves (Chandigarh is kept)
CLOSE = 0.0015          # degrees (~150 m): close-open that joins district edges which do not quite meet


def area(r):
    return sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(r, r[1:])) / 2


def clean(ring):
    out = []
    for x, y in ring:
        p = [round(x, DECIMALS), round(y, DECIMALS)]
        if not out or p != out[-1]:
            out.append(p)
    if out and out[0] != out[-1]:
        out.append(out[0])
    return out if len(out) >= 4 else None


g = json.loads(SRC.read_text(encoding="utf-8"))
by = {}
for f in g["features"]:
    by.setdefault(f["properties"]["state"], []).append(shape(f["geometry"]).buffer(0))
feats = []
for s, polys in sorted(by.items()):
    # a small close-open joins district edges that do not quite meet, without visibly rounding the coast
    geom = unary_union(polys).buffer(CLOSE).buffer(-CLOSE).simplify(SIMPLIFY, preserve_topology=True)
    m = mapping(geom)
    if m["type"] == "Polygon":
        m = {"type": "MultiPolygon", "coordinates": [m["coordinates"]]}
    out = []
    for poly in m["coordinates"]:
        rings = [r for i, r in enumerate(clean(r) for r in poly) if r and abs(area(r)) > (MIN_RING if i == 0 else MIN_HOLE)]
        if rings and abs(area(rings[0])) > MIN_RING:
            # outer ring clockwise, holes anticlockwise (Plotly floods the map otherwise)
            out.append([r if (area(r) < 0) == (i == 0) else r[::-1] for i, r in enumerate(rings)])
    m["coordinates"] = out
    main = max(getattr(geom, "geoms", [geom]), key=lambda p: p.area)
    c = polylabel(main, tolerance=0.01)            # the point deepest inside the main shape, for a centred name
    feats.append({"type": "Feature", "id": s, "properties": {"state": s, "lon": round(c.x, 3), "lat": round(c.y, 3)}, "geometry": m})
OUT.write_text(json.dumps({"type": "FeatureCollection", "features": feats}, separators=(",", ":")), encoding="utf-8")
pts = sum(len(r) for f in feats for p in f["geometry"]["coordinates"] for r in p)
print(f"{len(feats)} states, {pts:,} points, {OUT.stat().st_size / 1024:.0f} KB")
