# flowmapper.org

The official Python package of [FlowMapper.org](https://flowmapper.org), and its companion in code. It reads, analyses, maps and writes FlowMapper project files. A project built in
Python opens on FlowMapper.org, and every project saved on FlowMapper.org loads in Python, without loss.

```bash
pip install flowmapper.org
```
```python
import flowmapper_org as fm
```

The import name is `flowmapper_org`, and the command line is `flowmapper-org`.

![Flow map of family-tree migration, 1857–1872](https://raw.githubusercontent.com/geo-social/flowmapper/main/python/docs/examples/historical_1857_1872.png)

FlowMapper.org is the reference implementation. Every computation in this package (classification,
colours, node measures, top-flow selection, flow-symbol geometry, edge bundling, community
detection, shapefile reading, projections) is checked by *parity tests* that run FlowMapper's own
JavaScript in a V8 engine and require the same results. In most cases they are bit-identical.

## Install

```bash
pip install flowmapper.org
pip install "flowmapper.org[interactive]"   # + notebook widget (anywidget)
pip install "flowmapper.org[basemap]"       # + base map tiles in static maps (contextily)
```

Python ≥ 3.10. Core dependencies: numpy, pandas, matplotlib, shapely, pyproj.

## Quick start

```python
import flowmapper_org as fm

# Open a project saved on FlowMapper.org (File > Project > Save Project)...
p = fm.Project.load("projectfile.json")

# ...or build one from tables (field names are guessed as on the web site)
p = fm.Project.from_data("nodes.csv", "flows.csv", regions="states.zip")

p.flow_settings["flowStyleName"] = "TAF"          # Tapered Fading Full Arrow (the default; stored as "nyt")
p.flow_settings["cfMethod"] = "NaturalBreak"
p.flow_settings["numTopFlows"] = 200

p.save_map("map.png")                             # static map (PNG, JPG, TIF, SVG, PDF)
p.to_html("map.html")                             # interactive map, standalone HTML
p.save("projectfile.json")                        # open it on FlowMapper.org
```

In a notebook, `p.interactive()` shows the same map as a widget. Pan and zoom recompute the flow
symbols in the browser with FlowMapper's own drawing code.

**Figure-ground contrast.** Flows should stand out from the regions and base map. Use dark flow
colours at full opacity (`clrScheme="Custom"` with a mid-tone `minCustomColor` and a dark
`maxCustomColor`), pale regions (`region_settings["fillOpacity"]` 25–45), and nodes on top
(`view_settings["drawingOrder"] = "nodes"`). Two drawing options of the static renderer go further.
They exist only in Python and are not saved in the project file:

```python
p.save_map("map.png", flow_contrast=0.5,               # Tapered Fading Full Arrows more opaque (0-1)
           flow_halo=("#ffffff", 0.7))                 # thin white casing around every flow
```

The [example notebooks](https://github.com/geo-social/flowmapper/tree/main/python/notebooks) start with a guide to every setting (`00_parameters_guide`).

## Flow styles

Set `flowStyleName` to the value or the short name of a style:

```python
p.flow_settings["flowStyleName"] = "CHA"      # the same as "curve"
```

| ![Flow map in the Tapered Fading Full Arrow style](https://raw.githubusercontent.com/geo-social/flowmapper/main/python/docs/examples/style_nyt.png) | ![Flow map in the Curve Half Arrow style](https://raw.githubusercontent.com/geo-social/flowmapper/main/python/docs/examples/style_curve.png) |
|---|---|
| **Tapered Fading Full Arrow** (default)<br>value `"nyt"`, short name `"TAF"` | **Curve Half Arrow**<br>value `"curve"`, short name `"CHA"` |
| ![Flow map in the Straight Half Arrow style](https://raw.githubusercontent.com/geo-social/flowmapper/main/python/docs/examples/style_strtHfArw.png) | ![Flow map in the Curve Full Arrow style](https://raw.githubusercontent.com/geo-social/flowmapper/main/python/docs/examples/style_curveFull.png) |
| **Straight Half Arrow**<br>value `"strtHfArw"`, short name `"SHA"` | **Curve Full Arrow**<br>value `"curveFull"`, short name `"CFA"` |
| ![Flow map in the Straight Full Arrow style](https://raw.githubusercontent.com/geo-social/flowmapper/main/python/docs/examples/style_strtFull.png) | ![Flow map in the Swept Full Arrow style](https://raw.githubusercontent.com/geo-social/flowmapper/main/python/docs/examples/style_swept.png) |
| **Straight Full Arrow**<br>value `"strtFull"`, short name `"SFA"` | **Swept Full Arrow**<br>value `"swept"`, short name `"SA"` |
| ![Flow map in the Tear Drop style](https://raw.githubusercontent.com/geo-social/flowmapper/main/python/docs/examples/style_tearDrop.png) | ![Flow map in the Tapered style](https://raw.githubusercontent.com/geo-social/flowmapper/main/python/docs/examples/style_tapered.png) |
| **Tear Drop**<br>value `"tearDrop"`, short name `"TD"` | **Tapered**<br>value `"tapered"` |

The maps show the same six flows of state-to-state migration in the United States in 2024 (American Community
Survey), chosen so that the symbols are easy to compare. The half arrows, Tear Drop and Tapered are drawn with a
larger width, and the Tapered Fading Full Arrow with `flow_contrast=0.8`.

The full names and the menu labels of FlowMapper.org work too. The project file always stores the value, so
it opens on the web site. The Tapered Fading Full Arrow follows the New York Times map by Gregor Aisch and Josh
Keller, "How Gun Traffickers Get Around State Gun Laws" (2015). The Swept Full Arrow follows the hand-drawn
migration maps in Poncet & Zhu (2005), *China Perspectives* 62.

## Self-contained and linked projects

A FlowMapper project file comes in two types (FlowMapper.org 2.2 and this package 0.4.0 read and
write both; the shared specification is `docs/PROJECT_FILES.md` in the FlowMapper repository):

| | Self-contained project | Linked project |
|---|---|---|
| On FlowMapper.org | *Save Project (data included)* | *Save Project (linked to data files)* |
| In Python | `p.save("map.json")` | `p.save("map.json", data="linked")` |
| Contents | settings + a copy of every dataset | settings + the *names* of the data files |
| Size | can be many MB | a few KB |
| Data files needed to open it | no | yes – next to the project file (or in a subfolder) |
| Best for | sharing, emailing, archiving, a single file to submit | data that you update, large data, keeping the original files, version control, several maps from the same data |

Project files saved before version 2.2 open as self-contained projects, unchanged.

**Why choose a linked project?**

- **Update the data, keep the map.** Replace `flows.csv` with next year's numbers and reopen the
  project: all styling, classes and layout are kept.
- **Keep your original files.** The data stay in the files you made (a shapefile stays a shapefile,
  a TopoJSON stays TopoJSON); nothing is copied or converted into the project file.
- **Small project files.** A linked project is a few kilobytes even when the data are hundreds of
  megabytes, so it is easy to keep several map designs of the same data.
- **Works with your workflow.** Scripts – such as this package – can regenerate the data files and
  the map picks up the new data; linked projects are friendly to git and shared folders.
- Trade-off: the data files must travel with the project. To send a map to someone, save it with the
  data included, or send the whole folder.

```python
# build from files: each file is recorded as a data source (with its size, rows, columns ...)
p = fm.Project.from_data("data/nodes.csv", "data/flows.csv", regions="data/counties.shp")
p.save("map.json", data="linked")        # "dataSources": {"flowData": {"file": "data/flows.csv", ...}}

p = fm.Project.load("map.json")          # reads data/flows.csv etc. again
p.load_notices                           # e.g. "flows.csv has changed since the project was saved (1,520 → 1,604 rows)."
p.missing_sources                        # [(key, source)] of files that were not found
p = fm.Project.load("map.json", search=["D:/downloads"])   # extra folders to look in
p = fm.Project.load("map.json", missing="error")           # raise MissingDataError listing every missing file
p.relink("flows.csv", "data/flows_2026.csv")                # point a source at another file and read it

p.embed().save("map_to_send.json")       # self-contained copy (all data must be loaded)

# turn any project (also one saved before 2.2) into a linked one: the tables without a data file
# are written next to it as study_flows.csv, study_nodes.csv, study_region_attributes.csv,
# study_regions.geojson, study_references.geojson
p = fm.Project.load("projectfile.json")
p.save("study.json", data="linked", extract=True)                       # FileExistsError if any exist
p.save("study.json", data="linked", extract=True, on_exists="replace")  # the same project, updated
p.save("study.json", data="linked", extract=True, on_exists="rename")   # -> study_2.json + study_2_*
p.link("data", prefix="study")           # or only write the files (default prefix: the project name)

# or convert the project FILE directly, without opening it (FlowMapper.org's Extract data files...):
# projectfile_flows.csv, projectfile_nodes.csv ... + projectfile_linked.json; projectfile.json is not changed
r = fm.extract_project("projectfile.json")                 # folder=..., on_exists="error"|"replace"|"rename"
r.project_file, r.data_files, r.kept, r.notes
```

- **Where the files are looked up:** the path saved in the project, relative to the project file's
  folder; the bare file name in that folder; the name anywhere below it (case-insensitive; with
  several matches the shortest path wins and a notice says so); then the `search` folders. A
  shapefile is found by its `.shp`; its `.shx`, `.dbf`, `.prj` and `.cpg` are taken from the same
  folder. A missing `.dbf` leaves the regions out; a missing `.prj` gives a notice (coordinates are
  read as longitude/latitude).
- **Missing files never stop loading.** The rest of the project opens and each missing dataset gets
  a notice such as "Flows are not shown: flows.csv was not found next to the project file."
- **Saving linked:** paths are written relative to the project file with forward slashes (an
  absolute path, with a notice in `p.save_notices`, when a file is on another drive). Tables that
  have no file – DataFrames, tool output, or a table changed in Python after it was read – are stored
  inside the project file and listed in `p.save_notices`, unless they are extracted first.
  A built-in region set is linked by its id (`{"library": "us-states"}`; `from_data(regions="us-states")`).
- **Extracting data files** (`save(..., extract=True)`, `link()`, FlowMapper.org's *Extract data
  files…*): only datasets without a data file are written, flat next to the project file and named
  after it (`<stem>_flows.csv`...; `link()` uses the project name made into a file name, e.g.
  "My map: 2022/23?" → `My_map_202223`). The files are byte-identical to the web app's: CSV with the
  table's own columns, minimal quoting, UTF-8, `\n` after every row; compact GeoJSON without the
  internal `__fm_id`. Regions come out as GeoJSON even if they were once a shapefile or TopoJSON. If
  `<stem>.json` or one of the files exists, nothing is overwritten silently: `on_exists="error"`
  (default), `"replace"`, or `"rename"` (the project and all its files take the next free `<stem>_N`).
  Afterwards the project points at the new files.
- **Extract data files tool** (`fm.extract_project(path, folder=None, on_exists="error")`, CLI
  `flowmapper-org extract`; FlowMapper.org 2.3 *File › Project › Extract data files…*): converts a
  project *file* into data files plus a linked project `<stem>_linked.json` (`<stem>` = the file's
  name), next to it or in `folder`. The tables go through the loader's checks first; tables already
  linked keep their links; the settings blocks are copied unchanged. Same bytes as the web app; the
  conflict check covers the whole set (`<stem>_linked.json` + data files; `"rename"` gives
  `<stem>_2_linked.json`, `<stem>_2_flows.csv`...). A file with no tables inside gives "There is
  nothing to extract" in `r.notes` and writes nothing.
- **Saving self-contained** also writes `dataSources` for datasets that came from files, as a record
  of where the data came from. A project file saved before version 2.2 and loaded without data sources is
  written back exactly as it was read (no new keys); new projects and linked saves carry the format-2
  header (`formatVersion`, `projectType`, `appVersion`).

## What is included

| Area | Module | FlowMapper counterpart |
|---|---|---|
| Project files, settings, migrations | `project` | `SaveProject.js`, `LoadProject.js` |
| Linked projects: data sources, file lookup, fingerprints | `linked` | `docs/PROJECT_FILES.md` (format 2) |
| CSV and JavaScript value semantics | `data` | `d3.csv`, `+v`, `toFixed` |
| Colour schemes, classification, legends | `colors`, `classify` | `Map.js`, `ColorSchemes.js`, `DrawChoroplethMap.js`, `DrawPoints.js`, `DrawFlows.js`, `NodeCategories.js` |
| Node measures, top flows, what is drawn | `measures` | `Map.js`, `LoadFlows.js` |
| Tools menu | `tools` | `Tools.js`, `FlowCoordinatesToNodes.js`, `FieldGuess.js`, Java servlets |
| Community detection, regionalisation | `community` | `CommunityDetection.js` |
| Shapefiles, regions, joins, references | `shapefile`, `regions` | `ShapefileReader.js`, `RegionData.js`, `LoadChoroplethMap.js` |
| Flow symbols, bundling | `geometry` | `DrawFlows.js`, `FlowSymbology.js`, `FlowBundling.js`, `DrawFlowLegend.js` |
| Projections, scale, north arrow | `projections` | `BaseMapInit.js`, `AddNorthArrow.js` |
| Static maps | `render` | the SVG map and `Export.js` |
| Interactive maps | `interactive` | the web map itself (OpenLayers + FlowMapper geometry) |
| Command line | `cli` | |

### Analysis

```python
fm.node_measures(p.flows, "origin", "destination", "volume")   # in, out, gross, net, net-flow ratio

from flowmapper_org.tools import convert_flow_matrix_to_flow_list, convert_flow_coordinates_to_nodes, \
    polygon_centroids, normalize_flows, network_node_measures

network_node_measures(p.flows)     # 15 measures: flows, entropy, Gini, degree

# observed against expected flows; 13 models, see help(flowmapper_org.tools.expectation)
n = normalize_flows(p.flows, model="gravity_doubly", nodes=p.nodes)
n.sort_values("std_residual").tail()     # ties stronger than size and distance suggest
n.attrs["stats"]                         # fitted beta, convergence, CPC, rows left out

res = fm.detect_communities(p, method="scleiden", resolution=1.0, runs=10, seed=1)
res.modularity, res.membership, res.region_flows
res.to_project().save("regions.json")   # regions, region nodes and region flows as a FlowMapper project
```

With the same seed, community detection returns the same partition as FlowMapper.org: it uses the
same random-number generator and the same order of operations.

### Static maps

```python
r = p.render(width=1200, height=800, dpi=192, projection="laeaNA", dark=False)
r.fig        # matplotlib Figure; r.legends, r.notices, r.view for inspection
r.save("map.svg")
```

All flow styles, gradients (Tapered Fading Full Arrow, 2- and 3-stop linear), categorical and negative
node values, choropleth regions, references, legends, title, north arrow, scale bar and
projection label. Each layer is one matplotlib collection, so rendering is fast: 1000 flows and
3000 nodes take about 1–1.5 s.

**Base maps.** `basemap="auto"` draws the base map of the project, and a name such as `"esriLightGray"`,
`"esriDarkGray"` or `"osm"` draws that one (needs `flowmapper.org[basemap]` and a connection). Credit the
provider of the tiles when you publish the map.

**Edge bundling, with normalized flows.** State-to-state migration in 2024: the 40 flows that exceed the
expected flow the most, as bundled Curve Half Arrows.

![Bundled flow map of normalized state-to-state migration in the United States, 2024](https://raw.githubusercontent.com/geo-social/flowmapper/main/python/docs/examples/bundled_normalized_us_2024.png)

```python
from flowmapper_org.tools import normalize_flows

n = normalize_flows(p.flows, model="gravity_doubly", nodes=p.nodes)
q = fm.Project.from_data(p.nodes, n)  # volume: "modularity" (observed - expected)
q.flow_settings["flowStyleName"] = "CHA"
q.flow_settings["numTopFlows"] = 40
q.flow_settings["symbology"] = {"bundle": True, "bundleStrength": 50}
q.save_map("bundled.png", basemap="esriLightGray")
```

**Tapered Fading Full Arrows.** Banana trade in South America in 2019 (FAOSTAT), with total flow on the nodes
and net flow ratio on the countries.

![Flow map of the banana trade in South America, 2019](https://raw.githubusercontent.com/geo-social/flowmapper/main/python/docs/examples/bananas_tapered_fading.png)

**Dark mode.** Refugees from Ukraine at the end of 2024 (UNHCR).

![Dark flow map of refugees from Ukraine, 2024](https://raw.githubusercontent.com/geo-social/flowmapper/main/python/docs/examples/dark_mode_ukraine_2024.png)

```python
p.save_map("dark.png", dark=True, basemap="esriDarkGray")
```

### Interactive maps

```python
from flowmapper_org.interactive import flowmap, to_html
w = flowmap(p)                    # anywidget for Jupyter / VS Code
w.update(flow_style="curveFull", cf_method="Quantile", num_top_flows=300)
to_html(p, "map.html")            # self-contained file (basemap tiles need a connection)
```

The interactive map uses OpenLayers, proj4 and d3 copied from FlowMapper, plus the flow-outline
functions extracted from FlowMapper's `DrawFlows.js`. It looks the same as flowmapper.org, in all
of FlowMapper's projections. Hover a flow or node for its values; click a node to show only its
outgoing, incoming or all flows.

For very large flow data (10⁴–10⁶ flows), reduce the data in Python (top flows, communities,
regions) and use a GPU renderer such as [lonboard](https://developmentseed.org/lonboard/) or
pydeck (deck.gl).

### Command line

```bash
flowmapper-org info projectfile.json
flowmapper-org render projectfile.json -o map.png --width 1600 --height 1000 --dpi 192
flowmapper-org convert --nodes nodes.csv --flows flows.csv --regions states.zip -o projectfile.json
flowmapper-org convert --nodes nodes.csv --flows flows.csv --linked -o map.json   # linked project
flowmapper-org bundle map.json -o map_to_send.json --embed       # self-contained copy
flowmapper-org bundle projectfile.json -o study.json --link     # + study_flows.csv, study_nodes.csv ...
flowmapper-org bundle projectfile.json -o study.json --link --on-exists rename   # error | replace | rename
flowmapper-org extract projectfile.json [--out DIR] [--on-exists rename]  # projectfile_*.csv + projectfile_linked.json
flowmapper-org check map.json --search D:/downloads              # found / missing / changed files
flowmapper-org measures projectfile.json -o node_measures.csv
flowmapper-org tools matrix-to-list matrix.csv -o flows.csv
flowmapper-org tools coords-to-nodes trips.csv --precision 4
flowmapper-org tools normalize flows.csv --model radiation --nodes nodes.csv --size population -o normalized.csv
flowmapper-org tools network-measures flows.csv -o nodemeasures.csv
flowmapper-org tools communities projectfile.json --resolution 1.0 --seed 1 --project-out regions.json
```

Run `flowmapper-org COMMAND --help` for every option.

## Development

This package is developed together with FlowMapper.org. FlowMapper.org is the reference
implementation: in the development repository, *parity tests* run FlowMapper's own JavaScript in a V8
engine and compare it with the Python port on fixed, random and real data, and a sync check lists
every web-app change that the package has not followed yet. Releases are exported from there into
this folder and published to PyPI by GitHub Actions.

A feature map, with every FlowMapper function and its Python counterpart, is in
[docs/feature_map.md](https://github.com/geo-social/flowmapper/blob/main/python/docs/feature_map.md).

Run the tests of this folder (tests that need the FlowMapper.org sources are skipped):

```bash
git clone https://github.com/geo-social/flowmapper
cd flowmapper/python
python -m pip install -e ".[interactive]" pytest hypothesis
python -m pytest -m "not parity"
```

Please report problems at <https://github.com/geo-social/flowmapper/issues>.

## Known differences from FlowMapper.org

The port mirrors FlowMapper's behaviour, including cases that look like bugs in the web app. These
are listed for the maintainers in [docs/js_behaviour_notes.md](https://github.com/geo-social/flowmapper/blob/main/python/docs/js_behaviour_notes.md).
Deliberate differences:

- The North arrow off the edge of the globe points straight up instead of returning an angle for a
  point that is not on the map.
- Basemap tiles in static maps need the optional `contextily` package and a connection.

## Citation

Please cite the FlowMapper.org article and this package.

**FlowMapper.org**

> Koylu, C., Tian, G., & Windsor, M. (2023). Flowmapper.org: A web-based framework for designing
> origin–destination flow maps. *Journal of Maps*, *19*(1), 1996479. https://doi.org/10.1080/17445647.2021.1996479

```bibtex
@article{koylu2023flowmapper,
  author  = {Koylu, Caglar and Tian, Geng and Windsor, Mary},
  title   = {Flowmapper.org: a web-based framework for designing origin-destination flow maps},
  journal = {Journal of Maps},
  year    = {2023},
  volume  = {19},
  number  = {1},
  pages   = {1996479},
  doi     = {10.1080/17445647.2021.1996479}
}
```

**The Python package**

> GeoSocial Lab, University of Iowa. (2026). *flowmapper.org: Python package of FlowMapper.org*
> (Version 0.7.1) [Computer software]. https://pypi.org/project/flowmapper.org/

```bibtex
@software{flowmapper_python,
  author  = {{GeoSocial Lab, University of Iowa}},
  title   = {flowmapper.org: Python package of FlowMapper.org},
  year    = {2026},
  version = {0.7.1},
  url     = {https://pypi.org/project/flowmapper.org/}
}
```
