# Map file used by the Command Center heatmap

## india_states_light.geojson

- One outline per state, made by joining the full-detail 2011 district outlines in `argus/app/geo/india_districts_2011.geojson` (same DataMeet source and licence as below) with `build_state_geojson.py` (needs shapely once; the app does not). Light thinning only (about 300 m) and coordinates rounded to 3 decimals (about 110 m), so the outlines stay sharp when the page is zoomed; gaps under about 25 km2 between source districts are closed, so no stray lines show inside a state; about 270 KB. Used by the state heatmaps and the corridor map, with each state's name and the point deepest inside its main shape, for centred labels.
- State names are drawn as map text (vector, with a text shadow), so they stay crisp at any zoom. The maps are fixed on India: Plotly's geo maps cannot limit zooming to a region, so zoom and pan are turned off on them.
- Outer rings run clockwise. Plotly draws an anticlockwise outer ring as "the whole world except this shape", which floods the map, so both builders fix the direction.

## india_districts_light.geojson

- **What it is:** outlines of India's districts as at the 2011 Census, one shape per district, labelled with `state` and `district`. Used by the district hotspot map on the Cyber fraud and mules screen.
- **Source:** DataMeet India community, `maps` repository, folder `Districts/Census_2011`. https://github.com/datameet/maps (the same file Argus Phase 6 uses in `argus/app/geo/`).
- **Licence:** Creative Commons Attribution 2.5 India (CC BY 2.5 IN). The Command Center shows the credit under the map.
- **Changes made:** outlines thinned further (points closer than about 4 km dropped, coordinates rounded to 2 decimals) so the page loads fast. See `build_light_geojson.py`.
- **Limits:** for orientation only, not an official Survey of India map. Telangana and districts created after 2011 sit inside their 2011 parent.
