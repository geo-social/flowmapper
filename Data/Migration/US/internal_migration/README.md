# U.S. internal migration flows, ready for FlowMapper.org

All public U.S. internal (domestic) migration flow tables, from the IRS and the Census Bureau, converted to the
node and flow CSV files FlowMapper reads. Each folder works on its own. It has a node table, one flow file per
year or period, a state totals table for shading regions, and a linked project file you can open straight away.

| Folder | Source | Geography | Periods | Flow volume |
|---|---|---|---|---|
| `irs_state_to_state/` | IRS SOI migration data | 50 states + DC | 13 tax years, 2011–12 to 2023–24 | `persons` (also `households`, `agi_thousand_usd`) |
| `irs_county_to_county/` | IRS SOI migration data | 3,100 counties | 13 tax years, 2011–12 to 2023–24 | `persons` (also `households`, `agi_thousand_usd`) |
| `acs_state_to_state/` | ACS 1-year estimates | 50 states + DC + Puerto Rico | 19 years, 2005–2024 (no 2020 release) | `movers` (with `moe`) |
| `acs_county_to_county/` | ACS 5-year estimates | 3,200 counties (+ Puerto Rico) | 11 periods, 2006–2010 to 2016–2020 | `movers` (with `moe`) |

## Open a map

**Linked project.** On FlowMapper.org, choose **File > Project > Open Project Folder** and pick one of the four
folders, or use **Open Project** and select the `flowmapper_*.json` file together with the CSV files it names.
The four projects are:

* `irs_state_to_state/flowmapper_irs_state_2023_24.json`: top 100 state-to-state flows, states shaded by net migration.
* `irs_county_to_county/flowmapper_irs_county_2023_24.json`: top 300 county flows, states shaded by net migration.
* `acs_state_to_state/flowmapper_acs_state_2024.json`: top 100 state flows, states shaded by net migration.
* `acs_county_to_county/flowmapper_acs_county_2016_2020.json`: top 300 county flows.

The `.png` file next to each project shows what it looks like. Replace the flow file in a project with another
year (same columns) to map that year with the same styling.

**Build your own map.**

1. **Nodes tab:** load `nodes_states.csv` or `nodes_counties.csv`. ID = `fips`, X = `lon`, Y = `lat`.
2. **Flows tab:** load a flow file. Origin = `origin`, Destination = `destination`, Volume = `persons` (IRS) or
   `movers` (ACS).
3. **Regions tab (optional):** choose the built-in *U.S. states*, tick *Map region attribute*, join the folder's
   `regions_states_*_totals.csv` (Polygon ID = `name`, CSV ID = `name`), and map a column such as `net_2023_24`.
4. **Base Map tab:** the projection *Albers Equal Area U.S.* suits all of these files.

## Files and columns

Codes are FIPS codes stored as text with their leading zeros: two digits for states (`06`), five for counties
(`06037`). FlowMapper keeps them as text, so they match between the node and flow files.

**Nodes.** `nodes_states.csv`: `fips`, `abbr`, `name`, `lon`, `lat`. The point is the centroid of the state's
largest polygon in FlowMapper's built-in U.S. states, so the points line up with that region layer.
`nodes_counties.csv`: `fips`, `name`, `state`, `lon`, `lat`, `gazetteer_years`. The points are Census Gazetteer
internal points. The table includes every code that occurs in that folder's flow files, also codes that later
changed (Connecticut's planning regions replaced its counties in 2022; Shannon County SD became Oglala Lakota;
Wade Hampton AK became Kusilvak; Bedford city VA joined Bedford County). `gazetteer_years` says which Gazetteer
files list the code. `72000` is Puerto Rico as a whole, used by the 2006–2010 and 2007–2011 ACS files for
moves from Puerto Rico; its point is the mean of the municipio points.

**IRS flow files** (`flows_irs_state_YYYY_YY.csv`, `flows_irs_county_YYYY_YY.csv`): `origin`, `destination`,
`households` (tax returns), `persons` (exemptions, close to the number of people), `agi_thousand_usd`
(adjusted gross income of the movers, in thousands of dollars). The state files also have `origin_name` and
`destination_name`. A blank value was suppressed by the IRS.

**ACS flow files** (`flows_acs_state_YYYY.csv`, `flows_acs_county_YYYY_YYYY.csv`): `origin`, `destination`,
`movers` (people aged 1 year and over who lived in the origin one year earlier), `moe` (90% margin of error). The
state files also have `origin_name` and `destination_name`. Only flows with at least one mover are listed.

**All years in one table.** `flows_irs_state_all_years_long.csv` (with a `period` column) and
`flows_acs_state_all_years_long.csv` (with a `year` column) are for spreadsheets and change-over-time analysis.

**State totals** (`regions_states_irs_totals.csv`, `regions_states_acs_totals.csv`), one row per state with `name` and `fips`, and
for each year or period: `out_`, `in_`, `net_` (in minus out) and `net_rate_pct_` (net as a percentage of
in + out, the migration efficiency). These are region attributes for the built-in U.S. states. The IRS county
folder has a copy of the IRS state totals for its project.

## What the numbers mean (read before comparing)

* **IRS:** a "year" compares the addresses on tax returns filed in two consecutive years. 2023–24 means moves
  between the 2023 and 2024 filing seasons. Only filers and their dependents are counted, so low-income people
  who do not file, many elderly people and many students are under-counted.
* **IRS county files list only the larger flows.** In 2011–12 and 2012–13 the IRS listed county flows of at
  least 10 returns, and from 2013–14 on at least 20 returns. That is why 2011–12 and 2012–13 have about 90,000
  pairs and later years 36,000–60,000. The rest is reported only as "Other flows", which these files leave out.
  In 2023–24 the listed flows between states add up to a median 37% of each state's interstate persons, so use
  the **state files for state totals**, not sums of the county files.
* **ACS** counts people aged 1 and over by where they lived one year before the survey. The estimates come from a
  sample: always look at `moe`. Many small flows have a margin of error larger than the estimate.
* **ACS 5-year county files** pool five years of surveys; `movers` is an average annual flow for the period.
  Overlapping periods (2015–2019 and 2016–2020) share four years of data, so compare periods that do not overlap
  (for example 2006–2010, 2011–2015 and 2016–2020). The Census Bureau has not published county-to-county files
  after 2016–2020.
* **ACS 2020:** there is no 1-year state-to-state table for 2020 (the 2020 ACS 1-year data were not released).
* **ACS 2024:** the Census table marks 285 small state pairs as "N" (estimate not available). They are missing
  from `flows_acs_state_2024.csv`, which is why 2024 has fewer rows (2,097) than other years (about 2,400).
* **Puerto Rico** is part of the ACS files (moves between Puerto Rico and the states). The IRS files cover the 50
  states and DC only. Leave Puerto Rico out (filter the `72` codes) when comparing the two sources.
* Moves within a county are never in these files. Moves between counties of the same state are in the county
  files but not in the state files.

## How the data were checked

[`build_us_internal_migration.py`](../../../scripts/build_us_internal_migration.py) stops if any of these checks fail (159 checks in the last run):

* IRS state files: 51 × 50 state pairs, no duplicates, and for every state the flows to other states add up
  exactly to the IRS "Total Migration-US" row.
* IRS county files: no duplicate pairs. For every county the listed flows plus the IRS "Other flows" rows equal
  the "Total Migration-US" row: exactly from 2018–19 on, and within 50 returns before that (IRS disclosure
  rounding). The 2013–14 IRS file repeats 1,011 rows word for word; the copies were removed.
* ACS state tables: all 51 × 50 pairs present, no duplicates, and for 2010–2023 the flows into every state equal
  the table's "different state" total exactly (2005–2009 tables have no such total). For 2024 the flows are at
  most 8.3% (median 0.6%) below the published total, because of the "N" cells.
* ACS county tables: for every county the flows from other U.S. counties equal "Movers within United States"
  minus "Movers within Same County". This holds exactly for every county in every period except 38 counties in
  the 2014–2018 table, where the Census flows fall short of the total by 1,758 movers in all (0.01%).
* Every flow code has a node point.

[`check_us_internal_migration.py`](../../../scripts/check_us_internal_migration.py) then reads every file the way FlowMapper does (with the `flowmapper.org` Python
package, which mirrors the web app's code). It checks that all 56 flow files have whole-number volumes, no
self-flows or duplicates, every code matched to a node, that FlowMapper places all of the top 500 flows on the
map, that the totals tables join to all 52 built-in U.S. states, and that the four linked projects open with all
their data files. The four projects were also opened in the FlowMapper web app itself.

## Rebuild or update

From the repository root:

```
pip install pandas python-calamine shapely flowmapper.org
python Data/scripts/build_us_internal_migration.py DOWNLOAD_DIR --download
python Data/scripts/check_us_internal_migration.py
```

`--download` fetches the raw files (about 760 MB) into `DOWNLOAD_DIR`. When the IRS publishes 2024–25, add
`"2425"` to `IRS_YEARS`; when the Census Bureau publishes a new state-to-state table, add it to
`ACS_STATE_FILES`. The script header lists the source addresses.

## Sources

* Internal Revenue Service, Statistics of Income, U.S. Population Migration Data, state-to-state and
  county-to-county outflow files, 2011–12 to 2023–24 (irs.gov/statistics/soi-tax-stats-migration-data).
* U.S. Census Bureau, American Community Survey, State-to-State Migration Flows, 1-year estimates, 2005–2024.
* U.S. Census Bureau, American Community Survey, County-to-County Migration Flows, 5-year estimates, 2006–2010 to
  2016–2020.
* U.S. Census Bureau, Gazetteer county files, 2010, 2015, 2020, 2023 and 2024.

Downloaded December 2026. All sources are U.S. government works in the public domain.
