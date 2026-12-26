import json, sys
src, dst = sys.argv[1], sys.argv[2]
g = json.load(open(src))
def ring(r):
    out = []
    for x, y in r:
        p = [round(x, 2), round(y, 2)]
        if not out or (abs(out[-1][0]-p[0]) + abs(out[-1][1]-p[1])) >= 0.04:
            out.append(p)
    if out and out[0] != out[-1]:
        out.append(out[0])
    return out if len(out) >= 4 else None


def area(r):
    return sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(r, r[1:])) / 2


def wind(rings):
    """Plotly draws a ring that runs anticlockwise as 'the whole world except this shape', which floods the map.
    So outer rings run clockwise and holes anticlockwise."""
    return [r if (area(r) < 0) == (i == 0) else r[::-1] for i, r in enumerate(rings)]
feats = []
for f in g["features"]:
    geom = f["geometry"]
    polys = geom["coordinates"] if geom["type"] == "MultiPolygon" else [geom["coordinates"]]
    newp = []
    for poly in polys:
        rings = [r2 for r2 in (ring(r) for r in poly) if r2 and abs(area(r2)) > 1e-4]
        if rings:
            newp.append(wind(rings))
    if not newp:
        continue
    p = f["properties"]
    feats.append({"type": "Feature", "id": f"{p['state']}|{p['district']}",
                  "properties": {"state": p["state"], "district": p["district"]},
                  "geometry": {"type": "MultiPolygon", "coordinates": newp}})
json.dump({"type": "FeatureCollection", "features": feats}, open(dst, "w"), separators=(",", ":"))
print(len(feats))
