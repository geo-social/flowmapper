# flowmapper.org

Flow maps in Python: migration, trade, commuting, or any other data about movement between places. It is the official
package of [FlowMapper.org](https://flowmapper.org). Maps made in Python open on the web site, and maps made on the web
site open in Python.

```python
import flowmapper_org as fm

m = fm.FlowMap("flows.csv", nodes="nodes.csv", template="Atlas")
m.update({"flows": {"style": "swept arrow", "top": 150},
          "map":   {"title": "Moves between states"}})
m.save("map.html")   # interactive map; or .png, .svg, .pdf, and .json for FlowMapper.org
```

![Flow map of family-tree migration, 1857–1872](https://raw.githubusercontent.com/geo-social/flowmapper/main/python/docs/examples/historical_1857_1872.png)

- **One object.** `FlowMap` holds the data, the settings and the output.
- **Settings are plain JSON.** The same names work as a dictionary, as keyword arguments, in a file and on the command line.
  A wrong name or value is reported at once, with a suggestion.
- **Fifteen ready-made designs**, and your own.
- **Eight arrow styles**, undirected and net flows, edge bundling, maps of regions, dark maps.
- **Analysis:** normalized flows with 13 models, network measures, regions found from the flows.

## Install

```bash
pip install flowmapper.org
pip install "flowmapper.org[interactive]"   # + the interactive map in notebooks (anywidget)
pip install "flowmapper.org[basemap]"       # + base map tiles in images (contextily)
```

Python ≥ 3.10. The import name is `flowmapper_org`, and the command is `flowmapper-org`. If you used a version before 1.0,
see [From version 0.x to 1.0](https://github.com/geo-social/flowmapper/blob/main/python/docs/migration.md): old code still runs, with a warning that names what to use.

| Next | For whom |
|---|---|
| [Quick start](#quick-start) | How the package works, in five minutes |
| [Tutorial](#tutorial-build-a-flow-map-in-python) | From a flow table to a finished map, step by step. Also as a [notebook](https://github.com/geo-social/flowmapper/blob/main/python/notebooks/tutorial_build_a_flow_map.ipynb) |
| [Guide](#guide) | Data, templates, styles, images, analysis, project files, command line |
| [All settings](https://github.com/geo-social/flowmapper/blob/main/python/docs/settings.md) | What each setting does and the values it takes |
| [Example notebooks](https://github.com/geo-social/flowmapper/tree/main/python/notebooks) | More maps, with data |

## Quick start

**The data** are two tables: the flows (origin, destination, value) and the places (name, longitude, latitude). Give files,
DataFrames or lists of records. The columns are found automatically; if the guess is wrong, name them.

```python
m = fm.FlowMap(flows, nodes)
m = fm.FlowMap(flows, nodes, flows_origin="from", flows_destination="to", flows_value="people")
```

**The settings** are in six groups: `flows`, `nodes`, `regions`, `map`, `legend` and `labels`. Write them as a dictionary or
as keyword arguments. Settings that you do not name stay as they are.

```python
m.update({
    "flows": {
        "style":   "straight half arrow",
        "width":   [1, 12],
        "color":   "Reds",                                    # a scheme, a color, or [low, high]
        "classes": {"method": "natural breaks", "count": 5},  # or a list of breaks: [0, 100, 500, 2000]
    },
    "nodes": {"size": {"by": "net flow", "range": [3, 18]}, "color": "RdBu"},
    "map":   {"projection": "Albers USA"},
})
m.update(flows_opacity=0.8, map_title="Moves, 2024")          # the same, with underscores between the levels
```

`fm.options()` lists all settings, and `fm.options("flows.color")` a part of them. A mistake gives an error that helps:

```text
SpecError: flows.stile: unknown setting. Did you mean 'flows.style'?
```

**The output** is an interactive map or a file. In a notebook, write `m` at the end of a cell to see the map.
`m.update(...)` gives the map back, so it is shown too if it ends the cell; a `;` at the end prevents that.

```python
m.show()                                    # interactive map in the notebook or the browser
m.save("map.html")                          # the same as a file
m.save("map.png", size=(1600, 1000))        # an image; .svg and .pdf for papers and slides
m.save("map.json")                          # a project: open it on FlowMapper.org
```

**The map as JSON.** `to_spec()` gives the settings that differ from the defaults. Keep them in a file, share them, or use
them again with other data.

```python
m.save("map.spec.json")                     # settings and the names of the data files
m = fm.FlowMap.load("map.spec.json")        # also opens project files
next_year = m.with_data(flows="flows_2025.csv")
```

```json
{
  "data": {"flows": "flows.csv", "nodes": "nodes.csv"},
  "template": "Atlas",
  "flows": {"style": "swept arrow", "top": 150},
  "map": {"title": "Moves between states"}
}
```

Editors such as VS Code check these files and suggest names, because they refer to a [JSON Schema](https://github.com/geo-social/flowmapper/blob/main/python/docs/flowmap.schema.json).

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
import pandas as pd
import flowmapper_org as fm

data = fm.tutorial_data("tutorial")
flows = pd.read_csv(data / "flows_1857_1872.csv")  # orgState, destState, flows
nodes = pd.read_csv(data / "nodes_1857_1872.csv")  # rootsid, x, y, average moves
flows.head()
```

Both tables use the same state codes: 100 plus the FIPS code, so Illinois is 117 and Kansas is 120.

**Your own data may need a step first.** If you have polygons but no node table, `centroids` makes one. If
your flows are in a matrix, `matrix_to_flows` turns it into a flow table.

```python
fm.centroids(data / "states.geojson").head()  # x, y: the center of every state

# rows are origins; the path of a CSV file works too
matrix = """,Iowa,Kansas
Illinois,2816,1618
Ohio,1919,563
"""
fm.matrix_to_flows(matrix)
```

### 2. Node measures

What do the flows say about each state? `network_measures` computes 15 measures for every state.

```python
measures = fm.network_measures(flows)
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

A `FlowMap` holds the data and the settings of a map. Start with the regions: join the measures to the state boundaries,
and map the net flow ratio. Breaks centered on zero give gains and losses different colors. A lower opacity and a thin
white outline keep the regions in the background.

```python
m = fm.FlowMap(regions=data / "states.geojson", region_table=measures, name="family_tree_1857_1872")
m.update({
    "regions": {
        "color": {"by": "NetflowRatio", "scheme": "RdBu"},
        "classes": [-1, -0.66, -0.33, 0, 0.33, 0.66, 1],
        "opacity": 0.6,
        "outline": {"color": "#ffffff", "width": 0.3},
        "hide_missing": True,
        "legend": {"title": "Migration Efficiency", "decimals": 2},
    },
    "map": {"extent": [-124.8, 24.4, -66.9, 49.4],  # the lower 48 states
            "size": [1200, 900], "dpi": 144},
})
m.save("regions.png")
```

![Net flow ratio of the states, 1857 to 1872](https://raw.githubusercontent.com/geo-social/flowmapper/main/python/docs/examples/tutorial_regions.png)

Blue states gained people and red states lost them. Kansas, Nebraska and Texas had some of the strongest gains.
Virginia and New York had the strongest losses.

### 4. Nodes, title and labels

Now add the flows, the nodes and the labels to the same map. The area of a circle is proportional to the moves of the state. A gray fill at 30 percent opacity keeps the flows
readable, and a small maximum radius leaves room for the arrows between neighbors. The labels use the names of the
time, such as Dakota Territory.

```python
m = m.with_data(flows, nodes, labels=data / "labels_1880.geojson")
m.update({
    "nodes": {
        "size": {"by": "avgTotal_1857_1872", "range": [3, 14]},
        "color": "#7a7a7a",
        "opacity": 0.3,
        "legend": "Gross Flow per Year",
    },
    "labels": {"field": "STATE_ABBR", "size": 12, "color": "#292929", "dot": 0, "on_top": True},
    "map": {"title": {"text": "1857 - 1872", "size": 36},
            "top_layer": "nodes"},  # circles on top of the flows
})
```

### 5. Raw flows

Start with the raw flows: the number of moves over the fifteen years. Show the top 150. In the style
`"tapered fading arrow"`, a flow starts thin and faint at its origin and ends in a dark arrowhead at its destination.

```python
m.update({
    "flows": {
        "style": "tapered fading arrow",
        "top": 150,
        "classes": [0, 500, 1000, 2000, 7000],
        "color": ["#5c5c5c", "#000000"],
        "legend": "Moves, 1857-1872",
    },
})
m.save("raw_flows.png")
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
normalized = fm.normalize_flows(flows, model="gravity_doubly", nodes=nodes)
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
accounts for how much each state sends and receives, but not for distance: `fm.normalize_flows(flows)`.

### 7. Map the normalized flows

`with_data` gives a copy of the map with other data and the same design. Lower the breaks, because the values are smaller
now.

```python
n = m.with_data(normalized)
n.update({"flows": {"classes": [0, 250, 500, 1000, 4000],
                    "legend": "Moves above expected, 1857-1872"}})
n.save("normalized_flows.png")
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
n.save("family_tree_1857_1872.html")  # interactive map for the browser
n.save("family_tree_1857_1872.json")  # opens on FlowMapper.org
n.save("family_tree_1857_1872.pdf")   # or .svg, .png, .jpg, .tif
```
<!-- tutorial:end -->

## Guide

### Data

| | Input |
|---|---|
| `flows`, `nodes`, `region_table` | a CSV file, a DataFrame, or a list of records |
| `nodes` | also a GeoDataFrame of points |
| `regions` | GeoJSON, TopoJSON or a shapefile (`.zip` or `.shp`), a GeoDataFrame, or `"us-states"` |
| `labels` | GeoJSON of points, or a GeoDataFrame |

A flow table with the longitude and latitude of both ends needs no nodes: `fm.FlowMap("trips.csv")`. `m.flows` and
`m.nodes` give the tables back, `m.shown_flows()` the flows on the map, and `m.notices` what you should know about the
data, such as flows with an unknown place.

### Templates

A template is a design: colors of flows, nodes and regions, widths, symbols, base map. It never changes your data, titles or projection, and it keeps
the number of flows, the node measure and the flow type that you have chosen.

```python
fm.list_templates()                                   # names, descriptions and tags
m = fm.FlowMap(flows, nodes, template="Night lights")
m.update(template="Atlas", flows_top=80)              # another design, then your own settings
```

![The fifteen templates, drawn with the data of the tutorial](https://raw.githubusercontent.com/geo-social/flowmapper/main/python/docs/examples/templates.png)

Save your own design and use it for other data, or share it. The file also works on FlowMapper.org (*Templates › Import*),
and a template saved there works here.

```python
m.save("house_style.fmtemplate.json")
fm.FlowMap(other_flows, other_nodes, template="house_style.fmtemplate.json")
```

### Flow styles

```python
m.update(flows_style="curved half arrow")
```

| ![Flow map in the style tapered fading arrow](https://raw.githubusercontent.com/geo-social/flowmapper/main/python/docs/examples/style_nyt.png) | ![Flow map in the style curved half arrow](https://raw.githubusercontent.com/geo-social/flowmapper/main/python/docs/examples/style_curve.png) |
|---|---|
| `"tapered fading arrow"` (default) | `"curved half arrow"` |
| ![Flow map in the style straight half arrow](https://raw.githubusercontent.com/geo-social/flowmapper/main/python/docs/examples/style_strtHfArw.png) | ![Flow map in the style curved arrow](https://raw.githubusercontent.com/geo-social/flowmapper/main/python/docs/examples/style_curveFull.png) |
| `"straight half arrow"` | `"curved arrow"` |
| ![Flow map in the style straight arrow](https://raw.githubusercontent.com/geo-social/flowmapper/main/python/docs/examples/style_strtFull.png) | ![Flow map in the style swept arrow](https://raw.githubusercontent.com/geo-social/flowmapper/main/python/docs/examples/style_swept.png) |
| `"straight arrow"` | `"swept arrow"` |
| ![Flow map in the style teardrop](https://raw.githubusercontent.com/geo-social/flowmapper/main/python/docs/examples/style_tearDrop.png) | ![Flow map in the style tapered](https://raw.githubusercontent.com/geo-social/flowmapper/main/python/docs/examples/style_tapered.png) |
| `"teardrop"` | `"tapered"` |

The maps show the same six flows of state-to-state migration in the United States in 2024 (American Community
Survey), chosen so that the symbols are easy to compare. The half arrows, the teardrop and the tapered flows are drawn
wider, and the tapered fading arrow with `flows.contrast` 0.8. The names of the menu on FlowMapper.org, such as "Tapered
Fading Full Arrow", and its short names, such as "TAF", work too.

The tapered fading arrow follows the New York Times map by Gregor Aisch and Josh Keller, "How Gun Traffickers Get Around
State Gun Laws" (2015). The swept arrow follows the hand-drawn migration maps in Poncet & Zhu (2005), *China
Perspectives* 62.

### Undirected and net flows

The same flow table can be drawn in three ways. The data do not change:

| `flows.type` | Lines | Value |
|---|---|---|
| `"directed"` (default) | one per row of the table | as in the table |
| `"undirected"` | one per pair of places, without arrowheads | both directions added |
| `"net"` | one per pair, toward the place that receives more | the difference between the two directions |

```python
m.update({"flows": {"type": "undirected", "color": {"by": "imbalance"}}})   # net ÷ total of each pair
```

![Undirected flow map of state-to-state migration in the United States in 2024, colored by imbalance](https://raw.githubusercontent.com/geo-social/flowmapper/main/python/docs/examples/undirected_us_2024.png)

Color shows how unequal the two directions are: 65% of the moves between California and Arizona go to Arizona, while
Texas and Georgia exchange almost the same number of people. The net flow map of the same table shows who gains:

```python
m.update({"flows": {"type": "net", "color": {"by": "value"}}})
```

![Net flow map of state-to-state migration in the United States in 2024](https://raw.githubusercontent.com/geo-social/flowmapper/main/python/docs/examples/net_us_2024.png)

Every line gets its own curve, so that lines cross less, do not run through other places and stay apart where they
meet. Up to 200 lines are arranged automatically; `m.arrange_lines()` arranges up to 500. `flows.layout` has other
layouts: `"uniform"`, `"straight"` and `"bundled"`.

If every pair is listed twice with the same value, the file is undirected already and each pair is counted once.
`flows.pair_rows` changes this. `m.flow_pairs()` gives the pairs as a table, with both directions, total, net flow and
imbalance.

### Images

```python
m.save("map.png", size=(1200, 800), dpi=300, extent=(-125, 24, -66, 50))   # settings for this file only
r = m.draw(ax=ax)                                                          # in axes of matplotlib
r.fig, r.ax
```

`save`, `draw` and `to_html` take the same settings as `update`, as keyword arguments or as a dictionary
(`m.save("slide.png", {"flows": {"top": 50}})`), and use them for that output only.

Each layer is one matplotlib collection, so drawing is fast: 1,000 flows and 3,000 nodes take about 1 to 1.5 seconds.

**Make the flows stand out.** Use dark flow colors at full opacity, pale regions (`regions.opacity` 0.25 to 0.45), and nodes
on top (`"map": {"top_layer": "nodes"}`). Two settings for images go further:

```python
m.update(flows_contrast=0.5, flows_halo=True)   # fading arrows more opaque; a thin light edge around every flow
```

**Base map.** Images have no base map by default. `m.save("map.png", basemap=True)` draws it (needs `flowmapper.org[basemap]` and a connection). Credit the provider of the tiles when you publish the map.

**Edge bundling, with normalized flows.** State-to-state migration in 2024: the 40 flows that exceed the
expected flow the most, as bundled curved half arrows.

![Bundled flow map of normalized state-to-state migration in the United States, 2024](https://raw.githubusercontent.com/geo-social/flowmapper/main/python/docs/examples/bundled_normalized_us_2024.png)

```python
n = m.with_data(fm.normalize_flows(m.flows, model="gravity_doubly", nodes=m.nodes))
n.update({"flows": {"top": 40, "style": "curved half arrow", "bundle": 0.5}})
```

**Node measures and regions.** Banana trade in South America in 2019 (FAOSTAT), with total flow on the nodes
and net flow ratio on the countries.

![Flow map of the banana trade in South America, 2019](https://raw.githubusercontent.com/geo-social/flowmapper/main/python/docs/examples/bananas_tapered_fading.png)

**Dark maps.** `m.update(map_dark=True)`, or a dark template. An image of a map with the dark gray base map gets a dark
page too; `map_dark=False` gives a white one. Refugees from Ukraine at the end of 2024 (UNHCR).

![Dark flow map of refugees from Ukraine, 2024](https://raw.githubusercontent.com/geo-social/flowmapper/main/python/docs/examples/dark_mode_ukraine_2024.png)

### Interactive maps

`m.save("map.html")` writes one file that works without a server (the base map needs a connection). In a notebook, `m`
shows the same map, and `m.update(...)` changes it in place. Hover over a flow or a node for its values; click a node to
show only its outgoing, incoming or all flows. The map uses the drawing code of FlowMapper.org, in all its projections.

For very large data (10,000 to a million flows), reduce the data first (top flows, regions) or use a renderer for the
graphics card such as [lonboard](https://developmentseed.org/lonboard/) or pydeck (deck.gl).

### Analysis

These functions take tables and return DataFrames. They find the columns themselves.

```python
fm.network_measures(flows)               # 15 measures of each place: flows, entropy, Gini, degree
fm.flow_pairs(flows)                     # both directions, total and net flow of each pair

n = fm.normalize_flows(flows, model="gravity_doubly", nodes=nodes)    # observed against expected flows; 13 models
n.sort_values("std_residual").tail()     # ties stronger than size and distance suggest
n.attrs["stats"]                         # fitted beta, convergence, overlap, rows left out

r = m.communities(resolution=1.0, seed=1)   # groups of places with strong flows between them
r.membership, r.modularity
r.to_map().save("regions.json")             # regions, their centers and the flows between them as a new map
```

With the same seed, `communities` returns the same regions as FlowMapper.org: it uses the same random numbers and
the same order of operations.

To make the tables: `matrix_to_flows(matrix)`, `coordinates_to_flows(trips)` and `centroids(regions)`.

### Project files

A project file (`.json`) keeps the map for FlowMapper.org. There are two types:

| | With the data | Linked to data files |
|---|---|---|
| In Python | `m.save("map.json")` | `m.save("map.json", linked=True)` |
| On FlowMapper.org | *Save Project (data included)* | *Save Project (linked to data files)* |
| Contents | settings and a copy of every table | settings and the *names* of the data files |
| Needs the data files to open | no | yes, next to the project file or in a subfolder |
| Best for | sharing, archiving, a single file to submit | data that you update, large data, several maps of the same data |

[Project files](https://github.com/geo-social/flowmapper/blob/main/python/docs/project_files.md) explains when to choose which, and how data files are found.

### Command line

```bash
flowmapper-org map flows.csv --nodes nodes.csv --template Atlas -o map.html -o map.json
flowmapper-org map flows.csv --nodes nodes.csv --set flows.top=150 --set flows.style="swept arrow" -o map.png
flowmapper-org map projectfile.json --set map.dark=true -o map.pdf
flowmapper-org options flows.color                                # what can be set
flowmapper-org templates                                          # ready-made designs

flowmapper-org info projectfile.json                              # layers, counts, notices
flowmapper-org check map.json --search D:/downloads               # found, missing and changed data files
flowmapper-org bundle map.json -o map_to_send.json --embed        # a copy with the data; --link for the other way
flowmapper-org extract projectfile.json                           # the tables of a project as files

flowmapper-org tools normalize flows.csv --model radiation --nodes nodes.csv --size population -o normalized.csv
flowmapper-org tools network-measures flows.csv -o measures.csv
flowmapper-org tools pairs flows.csv -o pairs.csv
flowmapper-org tools matrix-to-list matrix.csv -o flows.csv
flowmapper-org tools coords-to-nodes trips.csv --precision 4
flowmapper-org tools communities projectfile.json --resolution 1.0 --seed 1 --project-out regions.json
```

Run `flowmapper-org COMMAND --help` for every option.

## The same results as FlowMapper.org

FlowMapper.org is the reference. Every computation in this package (classes, colors, node measures, the choice of the
largest flows, flow symbols, edge bundling, regions, shapefiles, projections, templates) is checked by *parity tests* that
run FlowMapper's own JavaScript and require the same results. In most cases they are bit-identical.

Names in `flowmapper_org.__all__`, the settings and the file formats are stable within version 1.x. The submodules that
follow the code of the web app (`classify`, `colors`, `geometry`, `measures`, `render` and others) can be used, but can
change with it.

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

> GeoSocial Lab, University of Iowa. (2027). *flowmapper.org: Python package of FlowMapper.org*
> (Version 1.0.0) [Computer software]. https://pypi.org/project/flowmapper.org/

```bibtex
@software{flowmapper_python,
  author  = {{GeoSocial Lab, University of Iowa}},
  title   = {flowmapper.org: Python package of FlowMapper.org},
  year    = {2027},
  version = {1.0.0},
  url     = {https://pypi.org/project/flowmapper.org/}
}
```
