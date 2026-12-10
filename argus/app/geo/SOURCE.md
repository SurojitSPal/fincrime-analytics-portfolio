# Map files used by the District map page

## india_districts_2011.geojson

- **What it is:** outlines of India's 641 districts as at the 2011 Census, one shape per district, labelled with `district`, `state` and `censuscode`.
- **Source:** DataMeet India community, `maps` repository, folder `Districts/Census_2011` (shapefile `2011_Dist.shp`). https://github.com/datameet/maps
- **Licence:** Creative Commons Attribution 2.5 India (CC BY 2.5 IN), as stated in that folder's README. You may share and adapt it if you credit DataMeet. The page shows that credit under the map.
- **Changes made for ARGUS:** outlines smoothed (about 1 km tolerance) and coordinates rounded to 4 decimals to cut the file from about 10 MB to about 1.1 MB. See `build_district_geojson.py`.
- **Limits:** for orientation only, not an official Survey of India map. Districts created after 2011 (and all of Telangana) are drawn inside their 2011 parent, which is why `district_name_aliases.csv` exists.

## district_name_aliases.csv

Hand-made list that links today's names (for example Bengaluru Urban, Gurugram, Telangana) to the 2011 names in the map file (Bangalore, Gurgaon, Andhra Pradesh). Add a row when the page lists a district under "could not be placed on the map".

Columns: `kind` (state or district), `argus_name` (as it appears in complaints), `map_name` (as it appears in the map file), `why`.
