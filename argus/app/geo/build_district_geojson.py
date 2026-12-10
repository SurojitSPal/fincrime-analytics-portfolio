"""
ARGUS Phase 6 - one-off helper that made india_districts_2011.geojson.

You do NOT need to run this. The finished map file is already in this folder.
It is kept so anyone can see exactly how the map file was produced.

What it does, in plain words:
1. Reads the DataMeet "Census 2011 districts of India" shapefile
   (https://github.com/datameet/maps, folder Districts/Census_2011,
   licence: Creative Commons Attribution 2.5 India).
2. Smooths each district outline a little (fewer corner points) so the file
   is small enough for a web page. Borders move by roughly 1 km at most,
   which is fine for a district heat map and NOT fine for anything legal.
3. Rounds coordinates to 4 decimal places and writes a GeoJSON file with
   three labels per district: district, state, censuscode.

Needs two extra libraries (only for this helper): pyshp and shapely.
    python build_district_geojson.py <path to 2011_Dist.shp> <output .geojson>
"""
import json
import sys

import shapefile                      # pyshp: reads .shp files
from shapely.geometry import shape, mapping

TOLERANCE_DEGREES = 0.01              # about 1 km; bigger = smaller file, rougher borders
DECIMALS = 4


def round_coords(obj):
    if isinstance(obj, (list, tuple)):
        if obj and isinstance(obj[0], (int, float)):
            return [round(v, DECIMALS) for v in obj]
        return [round_coords(o) for o in obj]
    return obj


def main(src, dst):
    reader = shapefile.Reader(src)
    features = []
    for sr in reader.shapeRecords():
        rec = sr.record.as_dict()
        geom = shape(sr.shape.__geo_interface__)
        if not geom.is_valid:
            geom = geom.buffer(0)       # repairs self-crossing outlines
        geom = geom.simplify(TOLERANCE_DEGREES, preserve_topology=True)
        gj = mapping(geom)
        features.append({
            "type": "Feature",
            "properties": {
                "district": rec["DISTRICT"].strip(),
                "state": rec["ST_NM"].strip(),
                "censuscode": int(rec["censuscode"]),
            },
            "geometry": {"type": gj["type"], "coordinates": round_coords(gj["coordinates"])},
        })
    out = {
        "type": "FeatureCollection",
        "name": "india_districts_2011",
        "attribution": "District boundaries: DataMeet India community, "
                       "https://github.com/datameet/maps, CC BY 2.5 India. "
                       "Simplified for ARGUS. Not an official map.",
        "features": features,
    }
    with open(dst, "w", encoding="utf-8") as f:
        json.dump(out, f, separators=(",", ":"))
    print(f"Wrote {len(features)} districts to {dst}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
