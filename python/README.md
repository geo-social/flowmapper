# flowmapper.org

The official Python package of [FlowMapper.org](https://flowmapper.org), and its companion in code. Use it to analyse
and map origin–destination flows, and to read and write FlowMapper project files.

```bash
pip install flowmapper.org
```
```python
import flowmapper_org as fm
```

The import name is `flowmapper_org`, and the command line is `flowmapper-org`.

![Flow map of family-tree migration, 1857–1872](https://raw.githubusercontent.com/geo-social/flowmapper/main/python/docs/examples/historical_1857_1872.png)

This page has two parts:

| Part | For whom | What you find |
|---|---|---|
| **Tutorial: build a flow map in Python** | You start from data and want to learn flow mapping in Python | From a flow table to a finished map in eight steps, the same as the video tutorial of FlowMapper.org. Also as a [notebook](https://github.com/geo-social/flowmapper/blob/main/python/notebooks/tutorial_build_a_flow_map.ipynb). |
| **Companion to FlowMapper.org** | You already use FlowMapper.org, or look for a setting or function | Opening and saving projects, flow styles, static and interactive maps, analysis tools, command line |

## Install

```bash
pip install flowmapper.org
pip install "flowmapper.org[interactive]"   # + notebook widget (anywidget)
pip install "flowmapper.org[basemap]"       # + base map tiles in static maps (contextily)
```

Python ≥ 3.10. Core dependencies: numpy, pandas, matplotlib, shapely, pyproj.

## Tutorial: build a flow map in Python

This is the video tutorial of FlowMapper.org (*Help › Video Tutorials › Build a flow map*) in code: the same data,
the same steps and the same maps. You will calculate measures for each state, map the raw flows, and then
normalize them to find the ties that stand out. The data come with the package. To run it yourself, open the
[tutorial notebook](https://github.com/geo-social/flowmapper/blob/main/python/notebooks/tutorial_build_a_flow_map.ipynb).

<!-- tutorial:start -->
### 1. The data

The data are moves between U.S. states from 1857 to 1872, traced in family trees. `tutorial_data` copies four files
to a folder: a flow table, a node table, the state boundaries and the map labels.

```python
import flowmapper_org as fm
from flowmapper_org.tools import network_node_measures, normalize_flows

data = fm.tutorial_data("tutorial")
flows = fm.read_csv(data / "flows_1857_1872.csv")  # orgState, destState, flows
nodes = fm.read_csv(data / "nodes_1857_1872.csv")  # rootsid, x, y, average moves
flows.head()
```

Both tables use the same state codes: 100 plus the FIPS code, so Illinois is 117 and Kansas is 120.

**Your own data may need a step first.** If you have polygons but no node table, `polygon_centroids` makes one. If
your flows are in a matrix, `convert_flow_matrix_to_flow_list` turns it into a flow table.

```python
from flowmapper_org.tools import convert_flow_matrix_to_flow_list, polygon_centroids

polygon_centroids(data / "states.geojson").head()  # x, y: the center of every state

# rows are origins; the path of a CSV file works too
matrix = """,Iowa,Kansas
Illinois,2816,1618
Ohio,1919,563
"""
convert_flow_matrix_to_flow_list(matrix, as_frame=True)
```

### 2. Node measures

What do the flows say about each state? `network_node_measures` computes 15 measures for every state.

```python
measures = network_node_measures(flows)
columns = ["Inflow", "Outflow", "Netflow", "TotalFlow", "NetflowRatio"]
measures.set_index("id").loc[["120", "131", "148", "117", "136", "152"], columns]
```

| | Inflow | Outflow | Netflow | TotalFlow | NetflowRatio |
|---|--:|--:|--:|--:|--:|
| Kansas (120) | 7,318 | 2,301 | 5,017 | 9,619 | 0.52 |
| Nebraska (131) | 2,627 | 983 | 1,644 | 3,610 | 0.46 |
| Texas (148) | 7,061 | 2,690 | 4,371 | 9,751 | 0.45 |
| Illinois (117) | 12,093 | 13,168 | −1,075 | 25,261 | −0.04 |
| New York (136) | 2,858 | 6,318 | −3,460 | 9,176 | −0.38 |
| Virginia (152) | 4,153 | 10,121 | −5,968 | 14,274 | −0.42 |

Net flow is inflow minus outflow: Kansas gained about five thousand people. Net flow ratio divides net flow by
total flow, so that large and small states can be compared. It runs from −1 (only losses) to +1 (only gains). The
other measures describe how many partners a state has, and how evenly its flows are spread over them.

### 3. Regions

Put the tables together in a project, join the measures to the state boundaries, and map the net flow ratio. Manual
breaks centered on zero give gains and losses different colors. A lower opacity and a thin white outline keep the
regions in the background.

```python
p = fm.Project.from_data(nodes, flows, node_value="avgTotal_1857_1872",
                         regions=data / "states.geojson", region_table=measures,
                         references=data / "labels_1880.geojson",
                         name="family_tree_1857_1872")

p.region_join.update(geoId="rootsid", CSVId="id", value="NetflowRatio")
p.region_settings.update(ifMapRegionAttribute=True, ifHideNull=True,
                         cfMethod="ManualBreak", clrScheme="RdBu",
                         breakInput="-1 -0.66 -0.33 0 0.33 0.66 1",
                         fillOpacity=60, strokeColor="#ffffff", strokeWidth=0.3,
                         decimalPlaces=2, legendTitle="Migration Efficiency")

# the lower 48 states
view = dict(extent=(-124.8, 24.4, -66.9, 49.4), width=1200, height=900, dpi=144)

regions = p.copy()
regions.nodes = regions.flows = None  # only the regions, for now
regions.save_map("regions.png", **view)
```

![Net flow ratio of the states, 1857 to 1872](https://raw.githubusercontent.com/geo-social/flowmapper/main/python/docs/examples/tutorial_regions.png)

Blue states gained people and red states lost them. Kansas, Nebraska and Texas had some of the strongest gains.
Virginia and New York had the strongest losses.

### 4. Nodes, title and labels

The area of a circle is proportional to the moves of the state. A gray fill at 30 percent opacity keeps the flows
readable, and a small maximum radius leaves room for the arrows between neighbors. The labels use the names of the
time, such as Dakota Territory.

```python
p.node_settings.update(cfMethod="Proportional", radiusMin=3, radiusMax=14,
                       clrScheme="Custom", minCustomColor="#7a7a7a",
                       fillOpacity=30, legendTitle="Gross Flow per Year")
p.view_settings["drawingOrder"] = "nodes"  # circles on top of the flows

p.basemap_settings.update(ifAddTitle=True, title="1857 - 1872", titleSize=36,
                          ifUploadReferences=True, referenceField="STATE_ABBR",
                          ifRefTop=True, labelFontSize=12, refRadius=0,
                          refColor="#292929")
```

### 5. Raw flows

Start with the raw flows: the number of moves over the fifteen years. Show the top 150. In the Tapered Fading Full
Arrow style (`"TAF"`), a flow starts thin and faint at its origin and ends in a dark arrowhead at its destination.

```python
p.flow_settings.update(flowStyleName="TAF", numTopFlows=150, cfMethod="ManualBreak",
                       breakInput="0 500 1000 2000 7000", clrScheme="Custom",
                       minCustomColor="#5c5c5c", legendTitle="Moves, 1857-1872")
p.save_map("raw_flows.png", **view)
```

![Raw flows between the states, 1857 to 1872](https://raw.githubusercontent.com/geo-social/flowmapper/main/python/docs/examples/tutorial_raw_flows.png)

The largest flows run between neighbors: Virginia and West Virginia, Illinois to Iowa, Ohio to Indiana. Illinois to
Missouri has 2,704 moves, the third largest on the map.

### 6. Normalize the flows

Is that a special tie? Big places exchange big flows because they are big, and near places because they are near.
Raw flows show where most people moved, but they can hide the ties that are unusual. That is why flows often need
to be normalized: each flow is compared with the flow a model expects.

**normalized flow = observed flow − expected flow**

The result is called `modularity`. It is positive when there are more moves than expected, and negative when there
are fewer. Here the model is a doubly constrained gravity model. It keeps the total outflow and inflow of every
state, and adds the effect of distance.

```python
normalized = normalize_flows(flows, model="gravity_doubly", nodes=nodes)
stats = normalized.attrs["stats"]
print(f"distance exponent: {stats['beta']:.2f}")
print(f"overlap with the observed flows: {stats['cpc']:.2f}")
print(f"places without coordinates, left out: {stats['missing_nodes']}")
```
```text
distance exponent: 2.06
overlap with the observed flows: 0.68
places without coordinates, left out: 6
```

Why this model for 1857 to 1872?

1. **Distance mattered.** Rail did not reach the Pacific until 1869. 82% of the moves were under 1,000 km, although
   only 30% of the state pairs are that close.
2. **The states were uneven.** Kansas and Texas were gaining settlers, Virginia and New York were losing people.
   Keeping both totals means that this growth and loss is not mistaken for a tie between two states.
3. **Family trees are a sample, not a census.** The model takes the size of each state from the flows, so it needs
   no population table.

If you are not sure how to normalize, we recommend adjusted flow, the default. It needs only the flow table, and it
accounts for how much each state sends and receives, but not for distance: `normalize_flows(flows)`.

### 7. Map the normalized flows

Copy the project, replace its flows, and lower the breaks, because the values are smaller now.

```python
q = p.copy()
q.flows = normalized
q.flow_settings.update(origin="origin", destination="destination",
                       volume="modularity", breakInput="0 250 500 1000 4000",
                       legendTitle="Moves above expected, 1857-1872")
q.save_map("normalized_flows.png", **view)
```

![Flows above the expected flow, 1857 to 1872](https://raw.githubusercontent.com/geo-social/flowmapper/main/python/docs/examples/tutorial_normalized_flows.png)

The map changes. Illinois to Missouri is gone: it had fewer moves than size and distance would predict. Longer moves
to the west stand out instead, such as Ohio to Iowa, and New York to Michigan.

### 8. Explore, save and export

Which states sent more people to Kansas than expected?

```python
to_kansas = normalized[normalized["destination"] == "120"]
columns = ["origin", "rawvolume", "expectation", "modularity"]
to_kansas.nlargest(3, "modularity")[columns].round()
```

Illinois (117) comes first, with almost one thousand more moves than expected, then Indiana (118) and Ohio (139).
Virginia's largest flow went to West Virginia, which became a separate state in 1863, so read that flow with care.

The interactive map answers such questions with the mouse: hover over a flow to read its value, and click a state to
see only its flows. The project file opens on FlowMapper.org with *File › Project › Load Project*, where you can go
on with the design. SVG and PDF files are for papers and slides.

```python
q.to_html("family_tree_1857_1872.html")          # interactive map for the browser
q.save("family_tree_1857_1872.json")             # opens on FlowMapper.org
q.save_map("family_tree_1857_1872.pdf", **view)  # or .svg, .png, .jpg, .tif
```
<!-- tutorial:end -->

## Companion to FlowMapper.org

A project built in Python opens on FlowMapper.org, and every project saved on FlowMapper.org loads in Python, without
loss. FlowMapper.org is the reference implementation. Every computation in this package (classification,
colours, node measures, top-flow selection, flow-symbol geometry, edge bundling, community
detection, shapefile reading, projections) is checked by *parity tests* that run FlowMapper's own
JavaScript in a V8 engine and require the same results. In most cases they are bit-identical.

### Open, change and save a project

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

The [example notebooks](https://github.com/geo-social/flowmapper/tree/main/python/notebooks) start with a guide to every setting (`00_parameters_guide`).

### Self-contained and linked projects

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

```python
p = fm.Project.from_data("data/nodes.csv", "data/flows.csv", regions="data/counties.shp")
p.save("map.json", data="linked")        # settings + the names of the data files
p = fm.Project.load("map.json")          # reads the data files again: update the data, keep the map
p.embed().save("map_to_send.json")       # self-contained copy, to send to someone
```

[Project files](https://github.com/geo-social/flowmapper/blob/main/python/docs/project_files.md) explains when to choose which, how data files are found, and how to extract
the data of a project into files.

### Flow styles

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

**Figure-ground contrast.** Flows should stand out from the regions and base map. Use dark flow
colours at full opacity (`clrScheme="Custom"` with a mid-tone `minCustomColor` and a dark
`maxCustomColor`), pale regions (`region_settings["fillOpacity"]` 25–45), and nodes on top
(`view_settings["drawingOrder"] = "nodes"`). Two drawing options of the static renderer go further.
They exist only in Python and are not saved in the project file:

```python
p.save_map("map.png", flow_contrast=0.5,               # Tapered Fading Full Arrows more opaque (0-1)
           flow_halo=("#ffffff", 0.7))                 # thin white casing around every flow
```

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
> (Version 0.8.0) [Computer software]. https://pypi.org/project/flowmapper.org/

```bibtex
@software{flowmapper_python,
  author  = {{GeoSocial Lab, University of Iowa}},
  title   = {flowmapper.org: Python package of FlowMapper.org},
  year    = {2026},
  version = {0.8.0},
  url     = {https://pypi.org/project/flowmapper.org/}
}
```
