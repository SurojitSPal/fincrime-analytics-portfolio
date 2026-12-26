# Map file used by the Command Center heatmap

## india_states_light.geojson

- One outline per state, made by joining the district outlines below (`build_state_geojson.py`, needs shapely once; the app does not). Used by the state heatmaps and the corridor map, with each state's name and a point inside it for labels.
- Outer rings run clockwise. Plotly draws an anticlockwise outer ring as "the whole world except this shape", which floods the map, so both builders fix the direction.

## india_districts_light.geojson

- **What it is:** outlines of India's districts as at the 2011 Census, one shape per district, labelled with `state` and `district`. Used by the district hotspot map on the Cyber fraud and mules screen.
- **Source:** DataMeet India community, `maps` repository, folder `Districts/Census_2011`. https://github.com/datameet/maps (the same file Argus Phase 6 uses in `argus/app/geo/`).
- **Licence:** Creative Commons Attribution 2.5 India (CC BY 2.5 IN). The Command Center shows the credit under the map.
- **Changes made:** outlines thinned further (points closer than about 4 km dropped, coordinates rounded to 2 decimals) so the page loads fast. See `build_light_geojson.py`.
- **Limits:** for orientation only, not an official Survey of India map. Telangana and districts created after 2011 sit inside their 2011 parent.
