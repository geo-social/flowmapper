# U.S. commodity flows, ready for FlowMapper.org

The public U.S. freight origin–destination data, converted to the node and flow CSV files FlowMapper reads:
the **Freight Analysis Framework (FAF5.7.1)** from BTS/FHWA and the Census Bureau's **Commodity Flow Survey (CFS)**
public use microdata. Each folder works on its own. It has a node table, one flow file per year, a totals table
for shading regions, and a linked project file you can open straight away.

| Folder | Source | Geography | Years | Flow volume |
|---|---|---|---|---|
| `faf5_zone_to_zone/` | FAF5.7.1 regional database | 132 FAF zones (metro areas and rest of state) | 2017–2024, forecasts 2030, 2035, 2040, 2045, 2050 | `tons_k`, `value_musd`, `tonmiles_m`, tons by trade type and mode, tons and value by commodity |
| `faf5_state_to_state/` | FAF5.7.1 state database + reprocessed historical state data | 50 states + DC | 1997, 2002, 2007, 2012, 2017–2024, forecasts 2030–2050 | same as above |
| `cfs_area_to_area/` | CFS public use microdata | 132 CFS areas (134 in 2022) | 2012, 2017, 2022 | `value_musd`, `tons_k`, `tonmiles_gc_m`, `shipments_k`, tons by mode |
| `cfs_state_to_state/` | CFS public use microdata | 50 states + DC | 2012, 2017, 2022 | same as above |

**Which one to use?** FAF is the complete picture of freight: it starts from the CFS and adds farm, fishing,
mining, construction, retail, services, household and imported freight that the survey does not cover, and it has
annual estimates and forecasts. The CFS covers shipments by mining, manufacturing, wholesale and some retail and
warehousing establishments only, but it is the survey itself (no modeling), with current-dollar values.

## Open a map

**Linked project.** On FlowMapper.org, choose **File > Project > Open Project Folder** and pick one of the four
folders, or use **Open Project** and select the `flowmapper_*.json` file together with the files it names.

* `faf5_zone_to_zone/flowmapper_faf5_zone_2024.json`: top 300 zone-to-zone flows in thousand tons, FAF zones
  shaded by net inflow (in minus out).
* `faf5_state_to_state/flowmapper_faf5_state_2024.json`: top 150 state-to-state flows in thousand tons, states
  shaded by net inflow.
* `cfs_area_to_area/flowmapper_cfs_area_2022.json`: top 300 CFS-area flows by shipment value.
* `cfs_state_to_state/flowmapper_cfs_state_2022.json`: top 150 state flows by shipment value, states shaded by
  net inflow of value.

The `.png` file next to each project shows what it looks like. Replace the flow file in a project with another
year (same columns) to map that year with the same styling.

**Build your own map.**

1. **Nodes tab:** load the folder's `nodes_*.csv`. ID = `faf_zone` (FAF zones), `cfs_area` (CFS areas) or `fips`
   (states); X = `lon`, Y = `lat`. CFS area files have their own node table per year (`nodes_cfs_areas_2022.csv`
   for `flows_cfs_area_2022.csv`), because a few areas changed.
2. **Flows tab:** load a flow file. Origin = `origin`, Destination = `destination`, Volume = any value column,
   for example `tons_k`, `value_musd`, `tons_rail_k` or, in a `*_by_commodity.csv` file, one commodity such as
   `sctg02_cereal_grains`.
3. **Regions tab (optional):** for FAF zones, load `regions_faf5_zones.geojson` and join
   `regions_faf5_zone_totals.csv` on `faf_zone` (Polygon ID and CSV ID). For states, choose the built-in
   *U.S. states* and join `regions_states_*_totals.csv` on `name`. Map a column such as `net_2024`.
4. **Base Map tab:** the projection *Albers Equal Area U.S.* suits all of these files.

## Files and columns

Codes are text with their leading zeros: FAF zones are three digits (`011` Birmingham AL, `069` Rest of CA,
`480`-`489` Texas), CFS areas are `state-metro` (`06-348` Los Angeles, `48-99999` Remainder of Texas), states are
two-digit FIPS codes (`06`). FlowMapper keeps them as text, so they match between the node and flow files.

**Units.** `tons_k`: thousand short tons. `value_musd`: million dollars (FAF: constant 2017 dollars for every year,
so years compare without inflation; CFS: dollars of the survey year). `tonmiles_m`: million ton-miles.
`tonmiles_gc_m` (CFS): million ton-miles using the great-circle distance of each shipment, the one distance all
three CFS years publish (the official CFS ton-miles use routed distance; in 2017 routed ton-miles are 36% higher).
`shipments_k` (CFS): thousand shipments. `records` (CFS): sample shipment records behind the estimate; flows from
few records are less reliable.

**Nodes.** `nodes_faf5_zones.csv`: `faf_zone`, `cfs_area` (the 2017 CFS area code of the zone), `state`, `name`,
`long_name`, `lon`, `lat`. The point is the Census internal point of the zone polygon. `nodes_states.csv`: `fips`,
`abbr`, `name`, `lon`, `lat`, the centroid of the state's largest polygon in FlowMapper's built-in U.S. states.
`nodes_cfs_areas_YYYY.csv`: `cfs_area`, `state`, `name`, `lon`, `lat`, `point_source`, `within_value_musd`,
`within_tons_k`. 2012 and 2017 CFS areas are the FAF zones (one code differs: 2012 `22-29340` is FAF zone
`22-324`, Lake Charles). 2022 renamed three areas (Phoenix `04-429`, Knoxville `47-315`, San Antonio `48-484`;
they get the point of the 2017 zone) and added three (Des Moines `19-218`, Toledo `39-534`, Allentown `42-10900`;
they get the internal point of their principal county). `point_source` says which.

**FAF flow files** (`flows_faf5_zone_YYYY.csv`, `flows_faf5_state_YYYY.csv`): `origin`, `destination`,
`origin_name`, `destination_name`, `tons_k`, `value_musd`, `tonmiles_m`, then tons by trade type
(`tons_domestic_k`, `tons_import_k`, `tons_export_k`) and by domestic mode (`tons_truck_k`, `tons_rail_k`,
`tons_water_k`, `tons_air_k`, `tons_multiple_k` (multiple modes and mail), `tons_pipeline_k`, `tons_other_k`,
`tons_no_domestic_mode_k`). Imports are counted from the zone where they enter the U.S., exports to the zone where
they leave it. The trade types add up to `tons_k`, and so do the modes.

**FAF by commodity** (`flows_faf5_*_YYYY_tons_by_commodity.csv`, `..._value_by_commodity.csv`): one column per
SCTG 2-digit commodity class (42 columns, `sctg01_live_animals_fish` to `sctg43_mixed_freight`). They add up to
`tons_k` or `value_musd` of the main file. `commodity_codes.csv` lists the classes.

**CFS flow files** (`flows_cfs_area_YYYY.csv`, `flows_cfs_state_YYYY.csv`): `origin`, `destination`,
`origin_name`, `destination_name`, `value_musd`, `tons_k`, `tonmiles_gc_m`, `shipments_k`, `records`, then tons by
mode group: `truck` (for-hire, private and customer pick-up), `rail`, `water`, `air`, `pipeline`, `parcel` (parcel,
USPS or courier), `multiple` (truck and rail, truck and water, and so on), `other` (other and unknown modes).

**All years in one table.** `flows_faf5_state_all_years_long.csv` and `flows_cfs_state_all_years_long.csv` (with
a `year` column) are for spreadsheets and change-over-time analysis.

**Totals for shading regions.** `regions_faf5_zone_totals.csv` (join on `faf_zone`) and
`regions_states_faf5_totals.csv` (join on `name`) give, for every year in thousand tons, `out_`, `in_`, `within_`
(freight that starts and ends in the same zone or state) and `net_` (in minus out). `regions_states_cfs_totals.csv`
has the same for CFS value and tons (`out_value_2022`, `net_tons_2017`, ...). `regions_faf5_zones.geojson` holds
the 132 zone polygons (simplified to about 1 km; a few Aleutian islands west of the 180th meridian left out).

## What the numbers mean (read before comparing)

* **Flows within a zone, area or state are not in the flow files**, because FlowMapper does not draw them. They are
  the largest part of freight: in FAF 2024, 52% of all tons never leave their zone and 67% never leave their state. They are in the `within_`
  columns of the totals tables (and in `within_*` of the CFS area node tables).
* **FAF forecasts** (2030–2050) are the FAF5 baseline (mid-range) forecasts. FAF5 also publishes high and low
  scenarios, which these files leave out.
* **FAF 1997–2012** are the reprocessed historical state estimates FAF5 publishes; they have no zone detail and no
  distance band, and FAF calls them less reliable than the base year 2017.
* **FAF values** are in 2017 dollars for every year. FAF also publishes current-dollar values for 2018–2024, which
  these files leave out.
* **CFS estimates come from a sample.** The flows are weighted sums of the public use shipment records, so they
  match the Census published national totals (2012: $13.85 trillion and 11.30 billion tons; 2017: $14.52 trillion
  and 12.47 billion tons; 2022: $17.94 trillion and 12.15 billion tons), but flows between small areas rest on few
  records (`records`) and carry large sampling errors.
* **Suppressed CFS areas.** Some shipment records give only the state (code `ST-00000`) or nothing (`00-00000`).
  They are left out of the area files and kept in the state files where the state is known: 2.1% of the
  shipment value in 2012, 1.4% in 2017, under 0.1% in 2022. So area flows summed to states are a little below the
  state files.
* **CFS areas changed in 2022** (see Nodes). Compare 2022 with earlier years at the state level, or leave out the
  areas in Arizona, Iowa, Ohio, Pennsylvania, Tennessee and Texas that changed.
* **CFS exports** are counted to the U.S. port or border crossing where they leave the country; FAF imports and
  exports work the same way. Foreign origins and destinations are not in any of these files.

## How the data were checked

[`build_us_commodity_flows.py`](../scripts/build_us_commodity_flows.py) stops if any of these checks fail:

* FAF regional: every origin and destination is one of the 132 zones, and the zone pairs hold every ton of the
  database for every year (19.79 billion tons in 2017, 20.01 in 2024, 28.89 forecast for 2050).
* FAF, every year and both databases: for every pair the trade types, the modes, and the 42 commodities add up to
  the pair's total tons, and the commodity values add up to its total value.
* FAF state database: the state pairs equal the regional database summed to states (difference 0.0000% in every
  year), and they hold every ton of the database, including 1997–2012.
* CFS, all three years: every mode code falls in a mode group; the weighted national totals match the published
  CFS totals; every area code has a point; area flows summed to states never exceed the state flows.

[`check_us_commodity_flows.py`](../scripts/check_us_commodity_flows.py) then reads every file the way FlowMapper
does (with the `flowmapper.org` Python package, which mirrors the web app's code). It checks that all 96 flow
files have numbers ≥ 0 in every value column with no blanks, no self-flows or duplicates, every code matched to a
node, that FlowMapper places all of the top 500 flows on the map, that the totals tables join to every zone polygon
or built-in U.S. state, and that the four linked projects open with all their data files.

## Rebuild or update

From the repository root:

```
pip install pandas python-calamine shapely pyshp flowmapper.org
python Data/scripts/build_us_commodity_flows.py DOWNLOAD_DIR --download
python Data/scripts/check_us_commodity_flows.py
```

`--download` fetches the raw files (about 1.4 GB, 5.3 GB once extracted) into `DOWNLOAD_DIR`. When FAF publishes
a new year, add it to `FAF_YEARS` and update the file names in `FILES`; when the Census Bureau releases the 2027
CFS public use file, add it to `FILES`, `CFS_YEARS` and, if its areas changed, `CFS_SAME_AREA` / `CFS_NEW_2022`.

## Sources

* Bureau of Transportation Statistics and Federal Highway Administration, Freight Analysis Framework Version 5
  (FAF5.7.1): regional database 2017–2024 and forecasts, state database 2017–2024 and forecasts, reprocessed
  state-level data 1997–2012, FAF zone shapefile (2017 CFS areas) and metadata. https://faf.ornl.gov/faf5/
* U.S. Census Bureau, Commodity Flow Survey Public Use Microdata, 2012, 2017 and 2022.
  https://www.census.gov/programs-surveys/cfs/data/datasets.html
* U.S. Census Bureau, Gazetteer county file, 2023.

Downloaded December 2026. All sources are U.S. government works in the public domain.
