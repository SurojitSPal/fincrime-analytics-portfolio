"""Builds india_states_light.geojson (one outline per state) from india_districts_light.geojson.

Run once when the district file changes:  python geo/build_state_geojson.py   (needs shapely; the app itself does not)
"""
import json
from pathlib import Path

from shapely.geometry import mapping, shape
from shapely.ops import unary_union

HERE = Path(__file__).resolve().parent


def area(r):
    return sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(r, r[1:])) / 2

g = json.loads((HERE / "india_districts_light.geojson").read_text(encoding="utf-8"))
by = {}
for f in g["features"]:
    by.setdefault(f["properties"]["state"], []).append(shape(f["geometry"]).buffer(0))
feats = []
for s, polys in sorted(by.items()):
    geom = unary_union(polys).buffer(0.01).buffer(-0.01).simplify(0.02, preserve_topology=True)
    m = mapping(geom)
    if m["type"] == "Polygon":
        m = {"type": "MultiPolygon", "coordinates": [m["coordinates"]]}
    polys = []
    for poly in m["coordinates"]:
        rings = [[[round(x, 2), round(y, 2)] for x, y in ring] for ring in poly]
        rings = [r for r in rings if abs(area(r)) > 1e-4]          # rounding can flatten a sliver to nothing
        if rings and area(rings[0]) != 0:
            # outer ring clockwise, holes anticlockwise (Plotly floods the map otherwise)
            polys.append([r if (area(r) < 0) == (i == 0) else r[::-1] for i, r in enumerate(rings)])
    m["coordinates"] = polys
    c = geom.representative_point()
    feats.append({"type": "Feature", "id": s, "properties": {"state": s, "lon": round(c.x, 2), "lat": round(c.y, 2)}, "geometry": m})
(HERE / "india_states_light.geojson").write_text(json.dumps({"type": "FeatureCollection", "features": feats}, separators=(",", ":")), encoding="utf-8")
print(len(feats), "states")
