"""Generate the example notebooks in this folder.

    ..\\.venv\\Scripts\\python.exe _build_notebooks.py           # write the .ipynb files
    ..\\.venv\\Scripts\\python.exe _build_notebooks.py --run     # ...and execute them, all at the same time

Numbers choose some of the notebooks: ``_build_notebooks.py --run 00 04``.

The notebooks use the example data of the public FlowMapper repository
(https://github.com/geo-social/flowmapper, folder ``Data``). Set the environment
variable ``FLOWMAPPER_DATA`` to that folder if your clone is not at
``D:\\GitHub\\flowmapper\\Data``.
"""
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import nbformat as nbf

HERE = Path(__file__).resolve().parent
KERNEL = {"name": "flowmapper-org", "display_name": "Python (flowmapper.org)", "language": "python"}

SETUP = r'''%matplotlib inline
import io
import os
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import flowmapper_org as fm

# Example data of the FlowMapper GitHub repository (folder "Data"): FLOWMAPPER_DATA, else the
# repository these notebooks live in (python/notebooks -> ../../Data), else a local clone.
_candidates = [os.environ.get("FLOWMAPPER_DATA"), Path.cwd().parent.parent / "Data", r"D:\GitHub\flowmapper\Data"]
DATA = next((Path(c) for c in _candidates if c and Path(c).is_dir()), None)
assert DATA is not None, ("FlowMapper example data not found: clone https://github.com/geo-social/flowmapper "
                          "and set FLOWMAPPER_DATA to its Data folder")
OUT = Path("output")
OUT.mkdir(exist_ok=True)
pd.set_option("display.width", 160)
pd.set_option("display.max_columns", 20)
print("flowmapper.org", fm.__version__, "- mirrors FlowMapper.org", fm.FLOWMAPPER_WEB_VERSION)

# The look used in these notebooks: dark flows over pale regions, nodes on top with a white edge.
# It is a dictionary of ordinary settings: m.update(LOOK).
LOOK = {
    "flows":   {"style": "tapered fading arrow", "opacity": 1},
    "nodes":   {"color": "#3d3d3d", "opacity": 1, "outline": ["#ffffff", 0.8]},
    "regions": {"opacity": 0.35, "outline": ["#9e9e9e", 0.4]},
    "map":     {"top_layer": "nodes"},
}

# Two settings for images only, given when a map is drawn or saved: m.draw(**CONTRAST).
# Contrast makes faint flows stronger; the halo is a thin white edge around each flow.
CONTRAST = {"flows_contrast": 0.5, "flows_halo": ["#ffffff", 0.7]}

# Flow colors for low and high values. The light end is a mid-tone, so the smallest flows
# are still visible; a ColorBrewer scheme such as "Blues" starts almost white.
RAMPS = {
    "navy":   ["#4a6fa5", "#0b1f4b"],
    "orange": ["#f16913", "#7f2704"],
    "purple": ["#807dba", "#3f007d"],
    "teal":   ["#3a9e8f", "#00332b"],
}

# Areas to show, for map.extent: [west, south, east, north]
LOWER48 = [-125, 24, -66.5, 49.5]      # U.S. maps show the lower 48, not Alaska and Hawaii
EUROPE = [-12, 34, 58, 68]


def map_image(m, contrast=True, **settings):
    """A map as a picture, to put it next to others. Text and legends keep their size this way."""
    buf = io.BytesIO()
    m.draw(**{"dpi": 96, **(CONTRAST if contrast else {}), **settings}).save(buf, format="png")
    buf.seek(0)
    return plt.imread(buf)


def show_grid(images, titles=None, ncols=3, width=22):
    """Pictures (from map_image or plt.imread) in rows and columns."""
    nrows = -(-len(images) // ncols)
    h, w = images[0].shape[:2]
    fig, axes = plt.subplots(nrows, ncols, figsize=(width, width / ncols * h / w * nrows + 0.4 * nrows), squeeze=False)
    for ax in axes.flat:
        ax.axis("off")
    for ax, im, t in zip(axes.flat, images, titles or [""] * len(images)):
        ax.imshow(im)
        ax.set_title(t)
    plt.tight_layout()
    plt.show()


def compare_settings(m, variants, ncols=3, size=(900, 600), **settings):
    """The same map with different settings: variants = {"title of the picture": {settings}, ...}"""
    show_grid([map_image(m.copy().update(change), size=size, **settings) for change in variants.values()],
              list(variants), ncols=ncols)'''


def md(s):
    return nbf.v4.new_markdown_cell(s.strip("\n"))


def code(s):
    return nbf.v4.new_code_cell(s.strip("\n"))


SETUP_MD = md("""
### Setup

Imports, the data folder, the settings that the notebooks share (`LOOK`, `CONTRAST`, `RAMPS`) and
three helpers that put maps side by side: `map_image()`, `show_grid()` and `compare_settings()`.
""")

NB = {}

# =============================================================================================
NB["00_parameters_guide.ipynb"] = [
    md("""
# 0. How to change the map: a guide to the settings

A flow map is one object, `fm.FlowMap`. It holds the **data** (flows, nodes, regions, a region table)
and the **settings**. The settings are a nested dictionary with six sections:

| Section | What it sets | On FlowMapper.org |
|---|---|---|
| `flows` | flow lines, and the columns of the flow table | Flows tab |
| `nodes` | circles, and the columns of the node table | Nodes tab |
| `regions` | polygons under the flows | Regions tab |
| `map` | projection, base map, title, size, dark mode | Base Map tab, View menu |
| `legend` | the legend box | View menu |
| `labels` | your own map labels | Base Map tab |

`m.update(...)` changes settings. All others stay as they are. These two lines do the same:

```python
m.update({"flows": {"top": 50, "width": [4, 20]}})
m.update(flows_top=50, flows_width=[4, 20])
```

A wrong name or value raises an error that says what to use. `m.draw()` draws the map and
`m.save("map.png")` writes it to a file.

This notebook goes through the sections, each time drawing the same map with different settings.
Run a cell, change a value, run it again.
"""),
    SETUP_MD,
    code(SETUP),
    md("""
## The example map

Family-tree migration between U.S. states, 1887–1924 (Koylu et al., 2020): 49 states, 2,326 flows and
state polygons. `fm.FlowMap` reads the same files that you upload on FlowMapper.org and finds the
columns as the web site does.
"""),
    code(r'''
F = DATA / "FamilyTree"
base = fm.FlowMap(
    F / "flows_1887_1924.csv",                            # flows: origin, destination, value
    F / "nodes_states_1789_1924.csv",                     # nodes: id, longitude, latitude
    regions=F / "regions_states_latlon(base map input).json",
    region_table=F / "nodes_states_1789_1924.csv",        # values for the colors of the regions
    name="Family-tree migration 1887-1924",
    map_extent=LOWER48)
print(base)
base.to_spec(full=True)["flows"]'''),
    md("""
`to_spec()` gives the settings as a dictionary. With `full=True` it holds every setting that has an
effect, here with FlowMapper.org's defaults and the columns that were found. This is the map with the
defaults:
"""),
    code(r'''base.draw(size=(1000, 700))'''),
    md("""
`m.notices` holds what FlowMapper.org would tell you about the data and the map.
"""),
    code(r'''base.notices'''),
    md("""
### The look used in these notebooks

`LOOK`, defined in the setup cell, is a small dictionary of settings: flows at full opacity, pale
regions, and nodes on top with a white outline. The second `update` adds what belongs to this map.
`CONTRAST` holds two settings for images only. They are given to `draw()`, so they change this drawing
and not the map.
"""),
    code(r'''
base.update(LOOK)
base.update({
    "flows":   {"color": RAMPS["purple"], "top": 100, "legend": "Migrants 1887-1924"},
    "nodes":   {"size": {"by": "gross flow", "range": [2, 16]}, "legend": "Total flow (in + out)"},
    "regions": {"color": {"by": "Netflow_1887_1924", "scheme": "RdBu", "reverse": True},
                "classes": [-4700, -2000, -500, 500, 2000, 12300],
                "legend": "Net migration 1887-1924"},
})
base.draw(size=(1000, 700), **CONTRAST)'''),
    md("""
## 1. Flows

| Setting | What it does | Values |
|---|---|---|
| `origin`, `destination`, `value` | columns of the flow table (found automatically) | names of columns |
| `style` | flow symbol | `"tapered fading arrow"`, `"curved half arrow"`, `"straight half arrow"`, `"swept arrow"`, ... |
| `top` | show only the largest flows | a number, or `"all"` |
| `width` | thinnest and thickest flow, in pixels | `[4, 14]` |
| `color` | one color, a color for low and for high values, a scheme, or a gradient from origin to destination | `"navy"`, `["#807dba", "#3f007d"]`, `"Blues"`, `{"origin": ..., "destination": ...}` |
| `classes` | how values become widths and colors | `"proportional"`, `"quantile"`, `"equal interval"`, `"natural breaks"`, or a list of class limits |
| `opacity` | 0 is invisible, 1 is solid | 0 to 1 |
| `outline` | outline (the tapered fading arrow has none) | color, width, or `[color, width]` |
| `shape` | shape of the symbols | `curvature`, `bend`, `head_length`, `head_width` |
| `bundle` | draw flows that run the same way together | `True`, or a strength from 0 to 1 |
| `type` | directed flows, one line for each pair, or net flows | `"directed"`, `"undirected"`, `"net"` |
| `legend` | title of the legend, or `False` | text |

The reference at the end of this notebook lists all settings.
"""),
    md("### Flow style: `flows.style`"),
    code(r'''
compare_settings(base, {
    "tapered fading arrow": {"flows": {"style": "tapered fading arrow"}},
    "curved half arrow": {"flows": {"style": "curved half arrow"}},
    "straight half arrow": {"flows": {"style": "straight half arrow"}},
}, legend=False)'''),
    md("""
### How many flows: `flows.top`

The best way to make a flow map readable is to show fewer flows.
"""),
    code(r'''
compare_settings(base, {f"top = {n}": {"flows": {"top": n}} for n in (30, 100, 300)}, legend=False)'''),
    md("""
### Classification: `flows.classes`

Classes group the values of the flows. Each class has one color and one width. A list gives your own
class limits, from the smallest to the largest value.
"""),
    code(r'''
compare_settings(base, {
    "proportional (no classes)": {"flows": {"classes": "proportional"}},
    "natural breaks, 5 classes": {"flows": {"classes": {"method": "natural breaks", "count": 5}}},
    "[1, 100, 250, 500, 1000, 8000]": {"flows": {"classes": [1, 100, 250, 500, 1000, 8000]}},
}, nodes_legend=False, regions_legend=False)'''),
    md("""
### Color: `flows.color`, `flows.opacity`

Light ColorBrewer schemes start almost white, so the smallest flows nearly disappear over pale
regions. Two colors of your own, from a mid-tone to a dark color, keep every flow visible. With an
opacity below 1, flows fade into the regions.
"""),
    code(r'''
compare_settings(base, {
    '"Blues" (fades out)': {"flows": {"color": "Blues", "classes": "natural breaks"}},
    '["#f16913", "#7f2704"]': {"flows": {"color": ["#f16913", "#7f2704"], "classes": "natural breaks"}},
    "opacity = 0.5 (too faint)": {"flows": {"opacity": 0.5}},
}, nodes_legend=False, regions_legend=False)'''),
    md("""
### Width: `flows.width`
"""),
    code(r'''
compare_settings(base, {
    "width = [1, 8]": {"flows": {"width": [1, 8]}},
    "width = [4, 14] (default)": {"flows": {"width": [4, 14]}},
    "width = [3, 24]": {"flows": {"width": [3, 24]}},
}, nodes_legend=False, regions_legend=False)'''),
    md("""
### Shape: `flows.shape`, `flows.bundle`

In `shape`, 1 is the normal shape of the style. `bundle` draws flows with similar directions together
(edge bundling, up to 1,500 flows).
"""),
    code(r'''
curved = base.copy().update({"flows": {"style": "curved half arrow"}})
compare_settings(curved, {
    "curvature 2": {"flows": {"shape": {"curvature": 2}}},
    "large heads": {"flows": {"shape": {"head_length": 2, "head_width": 2}}},
    "bundle = 0.7": {"flows": {"bundle": 0.7}},
}, legend=False)'''),
    md("""
## 2. Nodes

| Setting | What it does | Values |
|---|---|---|
| `id`, `longitude`, `latitude` | columns of the node table (found automatically) | names of columns |
| `size` | one radius, or what the size shows | `4`, `"gross flow"`, `{"by": "inflow", "range": [2, 16]}` |
| `color`, `classes`, `opacity`, `outline`, `legend` | as for flows | |
| `show_unconnected` | also draw places without a flow on the map | `True` / `False` |

`size.by` takes a column of the node table, or a measure that is calculated from the flows:
`"inflow"`, `"outflow"`, `"gross flow"` (the total), `"net flow"` or `"net flow ratio"`. Size and color
show the same value.

**Gross flow** shows where movement concentrates. **Net flow** (in − out) needs a diverging color
scheme. With an odd number of classes and limits symmetric around 0, the middle class is white. Places
that gain and lose about equally then stand out from those that gain (blue) and lose (red). The size of
the circle shows the absolute value.
"""),
    code(r'''
net = base.node_measures()["Netflow"]
M = float(np.ceil(net.abs().max() / 100) * 100)
a, b = round(M / 4, -2), round(M / 20, -2)
net_classes = [-M, -a, -b, b, a, M]
print("symmetric class limits:", net_classes)

plain = base.copy().update({"regions": {"color": {"by": None}}})      # plain regions: the nodes show the net flow
compare_settings(plain, {
    "gross flow, one color": {"nodes": {"size": {"by": "gross flow"}}},
    "net flow, RdBu, white middle class": {"nodes": {
        "size": {"by": "net flow"}, "color": "RdBu", "classes": net_classes,
        "outline": "#555555", "legend": "Net migration (in - out)"}},
}, ncols=2, size=(1000, 650), flows_legend=False, regions_legend=False)'''),
    code(r'''
compare_settings(base, {
    "range = [2, 10]": {"nodes": {"size": {"range": [2, 10]}}},
    "range = [3, 24]": {"nodes": {"size": {"range": [3, 24]}}},
    "size = 4 (all the same)": {"nodes": {"size": 4}},
}, flows_legend=False, regions_legend=False)'''),
    md("""
## 3. Regions

| Setting | What it does | Values |
|---|---|---|
| `join` | columns with the code of the region, in the region table and in the polygons (found automatically) | `"rootsid"`, or `[table column, region property]` |
| `color` | one color, or a column and its colors | `"#f2f2f2"`, `{"by": "Netflow_1887_1924", "scheme": "RdBu"}` |
| `classes` | as for flows; also `"linear"` and `"categories"` | |
| `opacity` | keep it low (0.25 to 0.45), so that the regions stay in the background | 0 to 1 |
| `outline`, `legend` | as for flows | |
| `hide_missing` | do not draw regions without a value | `True` / `False` |
"""),
    code(r'''
print("properties of the polygons:", list(base.regions["features"][0]["properties"]))
base.region_table.iloc[:3, :8]'''),
    code(r'''
compare_settings(base, {
    "opacity = 0.8 (regions compete with flows)": {"regions": {"opacity": 0.8}},
    "opacity = 0.35 (pale)": {"regions": {"opacity": 0.35}},
    "one color": {"regions": {"color": {"by": None}}},
}, flows_legend=False, nodes_legend=False)'''),
    md("""
## 4. Map

| Setting | What it does | Values |
|---|---|---|
| `projection` | map projection | `"Albers USA"`, `"Equal Earth"`, `"Web Mercator"`, ... |
| `title`, `description` | title, and text under the map | text, or `{"text": ..., "size": 24}` |
| `north_arrow` | north arrow | `True`, or a style such as `"compass"` |
| `projection_label` | name of the projection in the corner | `True` / `False` |
| `basemap` | online base map. Images have it only with `True` (needs `flowmapper.org[basemap]` and a connection) | `"light gray"`, `"satellite"`, `True`, `False`, ... |
| `top_layer` | which layer is on top | `"flows"`, `"nodes"` |
| `dark` | dark map | `True` / `False` |

`fm.options()` lists settings and the values they take. These are the projections:
"""),
    code(r'''print(fm.options("map.projection")["values"].iloc[0])'''),
    code(r'''
compare_settings(base, {
    "Albers USA, title, north arrow": {"map": {"projection": "Albers USA", "north_arrow": True,
                                               "title": {"text": "Family-tree migration, 1887-1924", "size": 24}}},
    "Lambert North America, projection label": {"map": {"projection": "Lambert North America", "projection_label": True}},
    "flows on top of nodes": {"map": {"top_layer": "flows"}},
}, legend=False)'''),
    md("""
## 5. Settings for one drawing

Settings given to `draw()` or `save()` are used for that image only. The map does not change. Settings of
the section `map` need no prefix: `m.draw(size=(900, 600), dark=True)`.

Some settings have an effect on images only. A project file for FlowMapper.org does not keep them:

| Setting | What it does |
|---|---|
| `map.size` | width and height in screen pixels, like the browser window (the interactive map uses it too) |
| `map.dpi` | resolution: 96 gives one dot for each pixel of the size, the default is 192 |
| `map.extent` | the area to show: `[west, south, east, north]` |
| `map.center`, `map.scale`, `map.padding` | other ways to set the view |
| `map.scale_bar`, `map.background` | scale bar, color of the page |
| `legend.position`, `legend.avoid_data` | corner of the legend; make room so that it covers no data |
| `flows.contrast` | 0 to 1, makes the faint flows of the tapered fading arrow stronger |
| `flows.halo` | a light edge around flows: `True`, a color, or `[color, width]` |
"""),
    code(r'''
images = [map_image(base, contrast=False, size=(900, 600), legend=False),
          map_image(base, contrast=False, size=(900, 600), legend=False, flows_contrast=0.5),
          map_image(base, contrast=False, size=(900, 600), legend=False, flows_contrast=0.5, flows_halo=["#ffffff", 0.7])]
show_grid(images, ["as FlowMapper.org", "flows_contrast=0.5", "flows_contrast=0.5 and flows_halo"], ncols=3)'''),
    code(r'''
show_grid([map_image(base, size=(900, 600), legend=False, extent=None),
           map_image(base, size=(900, 600), legend=False, extent=[-106, 28, -82, 43]),
           map_image(base, size=(900, 600), legend=False, dark=True, flows_halo=False)],
          ["extent=None (fit to the data)", "extent=[-106, 28, -82, 43]", "dark=True"], ncols=3)'''),
    md("""
## 6. Map templates

A template is a ready-made design: colors, widths, flow style and node symbols. It holds no data,
columns, titles or projection, so it works with any flow map. `fm.list_templates()` lists the built-in
templates. They are the same as on FlowMapper.org.
"""),
    code(r'''
with pd.option_context("display.max_colwidth", None):
    display(fm.list_templates())'''),
    md("""
The same data with six of them. `template="Atlas"` also works in `fm.FlowMap(...)`.
"""),
    code(r'''
states = fm.FlowMap(
    F / "flows_1887_1924.csv", F / "nodes_states_1789_1924.csv",
    regions=F / "regions_states_latlon(base map input).json", map_extent=LOWER48)
names = ["Atlas", "Headline", "Ink", "Origin to destination", "Night lights", "Balance"]
compare_settings(states, {name: {"template": name} for name in names}, contrast=False, legend=False)'''),
    md("""
### A template and your own settings

A template sets the color of the regions too, here a medium gray that is made for a base map. Your
settings go on top of the template: here paler regions, other flow colors, fewer flows and a title.
`to_spec()` writes the map as the name of the template and what you changed.
"""),
    code(r'''
mine = states.copy().update({
    "template": "Atlas",
    "flows": {"top": 60, "width": [2, 20], "color": RAMPS["teal"], "legend": "Migrants 1887-1924"},
    "nodes": {"legend": "Total flow (in + out)"},
    "regions": {"color": "#eeeeee", "outline": "#bdbdbd"},
    "map":   {"title": {"text": "Family-tree migration, 1887-1924", "size": 24}},
})
mine.to_spec(data=False)'''),
    code(r'''
show_grid([map_image(states.copy().update(template="Atlas"), contrast=False, size=(1000, 700)),
           map_image(mine, contrast=False, size=(1000, 700))],
          ["Atlas", "Atlas and own settings"], ncols=2)'''),
    md("""
## 7. Save

The ending of the file name says what is written:

* `.png`, `.jpg`, `.tif`, `.svg`, `.pdf`: an image;
* `.html`: an interactive map in one file;
* `.json`: a project. Open it on FlowMapper.org with File > Project > Load Project;
* `.spec.json`: the settings and the names of the data files, as JSON that is easy to read;
* `.fmtemplate.json`: the design as a template, for other data or for FlowMapper.org.

`fm.FlowMap.load()` opens projects and `.spec.json` files again.
"""),
    code(r'''
base.save(OUT / "guide_map.png", size=(1100, 750), **CONTRAST)
base.save(OUT / "guide_map.svg", size=(1100, 750), **CONTRAST)
base.save(OUT / "guide_map.html")
base.save(OUT / "guide_project.json")
base.save(OUT / "guide_map.spec.json")
mine.save(OUT / "guide_design.fmtemplate.json")
print(sorted(f.name for f in OUT.glob("guide_*")))'''),
    md("""
## Reference: every setting and its default

`fm.options()` returns this table. `fm.options("flows")` and `fm.options("flows.color")` return parts of it.
"""),
    code(r'''
with pd.option_context("display.max_rows", None, "display.max_colwidth", None):
    for section in ("flows", "nodes", "regions", "map", "legend", "labels"):
        display(fm.options(section).drop(columns="choices").set_index("name"))'''),
]

# =============================================================================================
NB["01_open_flowmapper_projects.ipynb"] = [
    md("""
# 1. Open FlowMapper.org project files in Python

Every dataset folder in the FlowMapper repository has a `flowmapper_*.json` project, saved on
FlowMapper.org with **File > Project > Save Project**, and a `flowmapper_*.png` picture of that map.
This notebook

1. opens every project file with `fm.FlowMap.load`,
2. draws it as saved, next to the web site's picture,
3. checks that a project saved by Python reads back unchanged,
4. gives one project a look with more contrast.
"""),
    SETUP_MD,
    code(SETUP),
    md("""
## Every project file in the repository

`to_spec(full=True)` gives the settings of a map as a nested dictionary.
"""),
    code(r'''
projects = {}
rows = []
for f in sorted(DATA.rglob("flowmapper_*.json")):
    m = fm.FlowMap.load(f)
    projects[f.stem] = (f, m)
    s = m.to_spec(full=True, data=False)
    rows.append({
        "project file": f.relative_to(DATA).as_posix(),
        "regions": len(m.regions["features"]) if m.regions else 0,
        "nodes": len(m.nodes),
        "flows": len(m.flows),
        "flow style": s["flows"]["style"],
        "classes": s["flows"]["classes"],
        "top flows": s["flows"]["top"],
        "projection": s["map"]["projection"],
    })
pd.DataFrame(rows)'''),
    md("""
## Python map next to the FlowMapper.org picture

The web pictures have a base map from the internet; the Python maps are drawn without it here. The web
pictures were exported at twice the screen resolution, so their symbols look smaller. U.S. maps with
regions are zoomed to the lower 48 states. A project with the dark gray base map is drawn on a dark page.
Two of them have it, Bananas and Bikeshare; the web picture of Bananas was made with the light one.
"""),
    code(r'''
def compare(stem):
    f, m = projects[stem]
    web = plt.imread(f.with_suffix(".png"))
    h, w = web.shape[:2]
    us = m.regions is not None and m.to_spec(full=True, data=False)["map"]["projection"] == "Albers USA"
    py = map_image(m, contrast=False, size=(1000, 1000 * h / w), extent=LOWER48 if us else None)
    show_grid([web, py], ["FlowMapper.org: " + f.with_suffix(".png").name, "Python: flowmapper.org " + fm.__version__],
              ncols=2, width=20)
    for n in m.notices:
        print("notice:", n)

for stem in projects:
    print("=" * 20, stem)
    compare(stem)'''),
    md("""
## Round trip: Python → project file → Python
"""),
    code(r'''
for stem, (f, m) in projects.items():
    again = fm.FlowMap.load(m.save(OUT / f"{stem}_roundtrip.json"))
    same = (again.to_spec(full=True, data=False) == m.to_spec(full=True, data=False)
            and again.flows.equals(m.flows) and again.nodes.equals(m.nodes) and again.regions == m.regions)
    print(f"{stem:45s} identical after reload: {same}")'''),
    md("""
## Restyle a saved project

The Katrina project as saved (left) and with more contrast: pale regions, dark-red flows at full
opacity, and nodes sized by total flow and drawn on top (right). Only settings change, so the restyled
project opens on FlowMapper.org too.
"""),
    code(r'''
_, saved = projects["flowmapper_katrina_out_2005_06"]
m = saved.copy().update(LOOK).update({
    "flows": {"color": ["#e34a33", "#67000d"], "top": 80, "width": [1, 12]},
    "nodes": {"size": {"by": "gross flow", "range": [1.5, 14]}, "legend": "Persons moved (in + out)"},
})
show_grid([map_image(saved, contrast=False, size=(1100, 750), extent=LOWER48), map_image(m, size=(1100, 750), extent=LOWER48)],
          ["as saved on FlowMapper.org", "with more contrast"], ncols=2)
m.save(OUT / "katrina_2005_06_contrast.json")'''),
    md("""
Without `full=True`, `to_spec()` holds only what differs from FlowMapper's defaults. It is a short
description of the map, and `fm.FlowMap.from_spec()` reads it.
"""),
    code(r'''m.to_spec(data=False)'''),
]

# =============================================================================================
NB["02_build_maps_from_csv.ipynb"] = [
    md("""
# 2. Build flow maps from CSV files

`fm.FlowMap` makes a map from the same files that you upload on FlowMapper.org: flows, nodes, region
polygons and a table with values of the regions.

Data: refugees from Ukraine by country of asylum (UNHCR) and county-to-county migration around
Hurricane Katrina (IRS), from the FlowMapper repository.
"""),
    SETUP_MD,
    code(SETUP),
    md("## Ukraine refugees, 2022"),
    code(r'''
U = DATA / "Refugees" / "Ukraine"
display(pd.read_csv(U / "flows_ukraine_refugees_2022.csv").head())
display(pd.read_csv(U / "nodes_countries.csv").head(3))'''),
    md("""
The flow file has two columns with numbers, so `flows_value` names the right one. The other columns are
found automatically.
"""),
    code(r'''
m = fm.FlowMap(
    U / "flows_ukraine_refugees_2022.csv", U / "nodes_countries.csv",
    regions=U / "regions_europe.geojson",
    region_table=U / "nodes_countries.csv",
    name="Ukraine refugees 2022 (built in Python)",
    flows_value="refugees")
print(m)
s = m.to_spec(full=True)
print("nodes      :", {k: s["nodes"][k] for k in ("id", "longitude", "latitude")})
print("flows      :", {k: s["flows"][k] for k in ("origin", "destination", "value")})
print("projection :", s["map"]["projection"])'''),
    md("""
FlowMapper.org's defaults: tapered fading arrows with proportional widths, the 100 largest flows, and
regions and nodes in one color.
"""),
    code(r'''m.draw(size=(1000, 700))'''),
    md("""
### Style it step by step

**Regions**: color them by GDP per capita. The table and the polygons are joined by the code of the
country, which is found automatically.
"""),
    code(r'''
m.update(LOOK)          # pale regions, dark nodes on top (see the setup cell)
m.update({
    "map":     {"projection": "Lambert Europe", "title": {"text": "Refugees from Ukraine, 2022", "size": 22}},
    "regions": {"color": {"by": "gdp_per_capita_usd_2024", "scheme": "Greens"},
                "classes": {"method": "quantile", "count": 5},
                "legend": "GDP per capita (USD), 2024"},
});'''),
    md("""
**Flows**: the 40 largest, in five classes from natural breaks, in dark navy.
**Nodes**: sized by in-flow (refugees received), calculated from the flows.
"""),
    code(r'''
m.update({
    "flows": {"top": 40, "classes": {"method": "natural breaks", "count": 5}, "width": [1.5, 16],
              "color": RAMPS["navy"], "legend": "Refugees, 2022"},
    "nodes": {"size": {"by": "inflow", "range": [2, 16]}, "legend": "Refugees received"},
})
m.draw(size=(1100, 800), **CONTRAST)'''),
    md("""
The two flows to North America stretch the map. `map.extent` zooms the image to Europe; those two flows
then leave the picture. The legend and the title stay outside the extent.
"""),
    code(r'''
m.update({"map": {"extent": EUROPE, "size": [1100, 800]}})
m.draw(**CONTRAST)'''),
    md("""
Try it: change `flows.top`, `flows.color` or `regions.opacity` above and run the cells again.
"""),
    code(r'''
m.save(OUT / "ukraine_2022_python.json")       # open on FlowMapper.org: File > Project > Load Project
m.save(OUT / "ukraine_2022_python.png", **CONTRAST)'''),
    md("""
### Compare years

`with_data()` makes a copy of the map with another flow table and the same design. Class limits of your
own keep the classes the same in every year.
"""),
    code(r'''
images = []
for year in (2022, 2023, 2024):
    y = m.with_data(flows=U / f"flows_ukraine_refugees_{year}.csv")
    y.update({"map": {"title": {"text": f"Refugees from Ukraine, {year}"}},
              "flows": {"classes": [0, 50000, 100000, 250000, 500000, 1500000], "legend": f"Refugees, {year}"}})
    images.append(map_image(y, size=(1000, 800)))
show_grid(images, ncols=3)'''),
    md("""
## Hurricane Katrina: county-to-county migration, four periods

Flows out of the affected counties in each IRS year. States are shaded (pale) by the persons they
received, and county nodes are sized by total flow.
"""),
    code(r'''
K = DATA / "DisasterMigration" / "Katrina"
katrina = fm.FlowMap(
    K / "flows_katrina_out_2005_06.csv", K / "nodes_counties.csv",
    regions=K / "regions_us_states.geojson", region_table=K / "regions_states_katrina_totals.csv")
katrina.update(LOOK).update({
    "flows":   {"top": 80, "classes": [10, 100, 500, 2000, 10000, 30000], "width": [1, 12],
                "color": ["#e34a33", "#67000d"], "legend": "Persons"},
    "nodes":   {"size": {"by": "gross flow", "range": [1.5, 14]}, "legend": "Persons moved (in + out)"},
    "regions": {"color": {"by": "persons_from_katrina_area_2005_06", "scheme": "Purples"},
                "classes": [0, 250, 1000, 5000, 20000, 100000], "legend": "Persons received"},
    "map":     {"extent": LOWER48, "title": {"size": 22}},
})

images = []
for period in ("2004_05", "2005_06", "2006_07", "2007_08"):
    k = katrina.with_data(flows=K / f"flows_katrina_out_{period}.csv")
    k.update({"regions": {"color": {"by": f"persons_from_katrina_area_{period}"}},
              "map": {"title": {"text": f"Out-migration from Katrina-affected counties, {period.replace('_', '-')}"}}})
    images.append(map_image(k, size=(1100, 750)))
show_grid(images, ncols=2)'''),
    md("""
### Node measures

`fm.network_measures` calculates in-flow, out-flow, total flow, net flow and 11 more measures of each
place from a flow table. `m.node_measures()` does the same for the flows of a map.
"""),
    code(r'''
counties = pd.read_csv(K / "nodes_counties.csv", dtype=str)
for period in ("2004_05", "2005_06"):
    measures = fm.network_measures(K / f"flows_katrina_out_{period}.csv")
    measures = measures.merge(counties, left_on="id", right_on="fips", how="left")
    print(f"Largest receiving counties, {period}")
    display(measures.sort_values("Inflow", ascending=False)[["county", "state", "Inflow", "TotalFlow"]].head(8))'''),
    md("""
## Interactive map

`m.widget()` shows the map as a widget in Jupyter Lab, Jupyter Notebook and VS Code. Pan and zoom, hover
a flow or a node for its values, click a node to keep only its flows. A later `m.update(...)` also
changes the widget. The settings for images only, such as `flows.contrast` and `flows.halo`, have no
effect on it.
"""),
    code(r'''
live = m.copy()
live.update({"map": {"size": [1000, 650]}})
live.widget()'''),
    code(r'''live.update({"flows": {"style": "curved half arrow", "top": 30}});      # changes the map above'''),
    md("""
`save()` with the ending `.html` writes one file that works in every browser, without Python.
"""),
    code(r'''
html = m.save(OUT / "ukraine_2022.html")
print("open in a browser:", html)'''),
]

# =============================================================================================
NB["03_flow_styles_and_classification.ipynb"] = [
    md("""
# 3. Flow styles, classification, colors and projections

FlowMapper's three main flow styles with their shape settings, classification methods, colors,
projections and dark mode. Data: banana trade in South America (22 flows) and family-tree migration
between U.S. states, 1887–1924 (2,326 flows).
"""),
    SETUP_MD,
    code(SETUP),
    code(r'''
bananas = fm.FlowMap.load(DATA / "Bananas" / "flowmapper_bananas_SA_2019.json")
bananas.update(LOOK).update(flows_color=RAMPS["navy"], flows_width=[2, 14],
                            map_basemap="light gray")      # the project has the dark one, which gives a dark page

family = fm.FlowMap.load(DATA / "FamilyTree" / "flowmapper_1887_1924.json")
family.update(LOOK).update(flows_color=RAMPS["purple"], flows_top=150, flows_legend="Migrants 1887-1924",
                           map_extent=LOWER48)
print(bananas, family, sep="\n")'''),
    md("""
## The three flow styles

| `flows.style` | Name on FlowMapper.org |
|---|---|
| `"tapered fading arrow"` | Tapered Fading Full Arrow (TAF) |
| `"curved half arrow"` | Curve Half Arrow (CHA) |
| `"straight half arrow"` | Straight Half Arrow (SHA) |

The short names `"TAF"`, `"CHA"` and `"SHA"` work too. `fm.options("flows.style")` lists all styles.
"""),
    code(r'''
styles = ["tapered fading arrow", "curved half arrow", "straight half arrow"]
compare_settings(bananas, {s: {"flows": {"style": s}} for s in styles}, size=(600, 700), legend=False)
compare_settings(family, {s: {"flows": {"style": s}} for s in styles}, legend=False)'''),
    md("""
## Shape: curvature, bend, arrowheads, bundling

`flows.shape` holds the shape sliders of the Flows tab, and `flows.bundle` the bundling.
"""),
    code(r'''
curved = family.copy().update(flows_style="curved half arrow")
images = [map_image(curved.copy().update({"flows": change}), size=(900, 600), legend=False) for change in (
              {}, {"shape": {"curvature": 2}}, {"shape": {"bend": 0.5}},
              {"shape": {"head_length": 2, "head_width": 2}}, {"bundle": 0.5},
              {"style": "tapered fading arrow", "bundle": 0.8})]
show_grid(images, ["curved half arrow", "curvature 2", "bend 0.5", "large heads", "bundle 0.5",
                   "tapered fading arrow, bundle 0.8"])'''),
    md("""
## Classification methods

`flowmapper_org.classify` holds FlowMapper's classification, with the same class limits as the web site.
This module uses the names of the methods in project files.
"""),
    code(r'''
from flowmapper_org.classify import classify

values = family.flows["flows"]
rows = []
for method, name, kw in [("quantile", "Quantile", {}), ("equal interval", "EqualInterval", {}),
                         ("natural breaks", "NaturalBreak", {}),
                         ("manual", "ManualBreak", {"breaks": "1 100 250 500 1000 8000"})]:
    c = classify(values, name, 5, **kw)
    counts = pd.Series(c.classes).value_counts().sort_index()
    rows.append({"method": method,
                 "classes": ",  ".join(f"{lo:g}–{hi:g}" for lo, hi in c.bounds),
                 "flows per class": counts.tolist()})
pd.DataFrame(rows)'''),
    code(r'''
methods = ["proportional", "quantile", "equal interval", "natural breaks"]
compare_settings(family, {**{method: {"flows": {"classes": method}} for method in methods},
                          "manual: [1, 100, 250, 500, 1000, 8000]": {"flows": {"classes": [1, 100, 250, 500, 1000, 8000]}}},
                 size=(1000, 650), nodes_legend=False, regions_legend=False)'''),
    md("""
## Colors that stand out

Two dark colors whose light end is a mid-tone (`RAMPS` in the setup cell) keep small flows visible. A
ColorBrewer scheme such as `"Blues"` starts almost white, so its smallest class fades into the
background. Choose a flow color that differs from the colors of the regions: these regions are red and
blue, so purple, orange or teal flows separate best.
"""),
    code(r'''
variants = {name: {"flows": {"color": ramp, "classes": "natural breaks"}} for name, ramp in RAMPS.items()}
variants['"Blues" (fades out)'] = {"flows": {"color": "Blues", "classes": "natural breaks"}}
variants["gradient: origin blue, destination red"] = {"flows": {"color": {"origin": "#2166ac", "destination": "#b2182b"}}}
compare_settings(family, variants, nodes_legend=False, regions_legend=False)'''),
    md("## Projections"),
    code(r'''
print(fm.options("map.projection")["values"].iloc[0])
names = ["Albers USA", "Lambert North America", "Lambert Canada", "Equal Earth", "Robinson", "Web Mercator"]
show_grid([map_image(family, size=(900, 600), projection=p, legend=False) for p in names], names)'''),
    md("""
## Dark mode, north arrow, projection label

On a dark background the halo takes the color of the background. Light flow colors give the contrast.
"""),
    code(r'''
show_grid([map_image(family, size=(1100, 700), dark=True, north_arrow=True, flows_halo=True, flows_color=["#f16913", "#fdd49e"]),
           map_image(family, size=(1100, 700), projection_label=True, north_arrow=True)],
          ["dark, north arrow", "light, north arrow, projection label"], ncols=2)'''),
]

# =============================================================================================
NB["04_migration_network_analysis.ipynb"] = [
    md("""
# 4. Internal migration: network measures and regionalization

Five-year internal migration flows, 2005–2010, between first-level administrative units
(Data/Migration). Mexico (32 states, 992 flows, with state polygons) and China, with the *Tools*
menu of FlowMapper.org in Python:

* network measures of the places (**Tools > Node Measures**),
* flows compared with a gravity model (**Tools > Normalize Flows**),
* the largest flows,
* regions of places with strong flows between them (**Tools > Regionalization**: ScLeiden, Leiden,
  ScLouvain, Louvain) and a flow map of these regions.
"""),
    SETUP_MD,
    code(SETUP),
    code(r'''
M = DATA / "Migration" / "Americas" / "latin_america" / "MEXICO"
mexico = fm.FlowMap(
    M / "MEX_5yrs_InternalMigFlows_2010.csv", M / "MEX_AdminUnit_Centroids.csv",
    regions=M / "mex_admbnda_adm1_govmex_20210618.json",
    region_table=M / "mex_admpop_adm1_2021_v2.csv",
    name="Mexico internal migration 2005-2010")
mexico.update(LOOK).update({
    "flows":   {"top": 80, "classes": "natural breaks", "color": RAMPS["navy"], "legend": "Migrants, 2005-2010"},
    "nodes":   {"size": {"by": "gross flow", "range": [3, 18]}, "legend": "Migrants in + out"},
    "regions": {"color": {"by": "PopDensity_sqkm", "scheme": "Greens"}, "classes": "quantile",
                "legend": "Population per km², 2021"},
    "map":     {"projection": "Lambert North America", "size": [1100, 750]},
})
print(mexico)
mexico.draw(**CONTRAST)'''),
    md("""
## Node measures

`node_measures()` calculates 15 measures of each place from the flows of the map, as **Tools > Node
Measures** does. `fm.network_measures(flows)` does the same for a flow table.
"""),
    code(r'''
measures = mexico.node_measures()
measures.sort_values("Netflow").head(5)'''),
    md("""
The data folder has network measures that were computed earlier (`MEX_AdminUnit_networkmeasures.csv`), so
we can compare them. `InflowEntropy` and `OutflowEntropy` differ: the file was made before FlowMapper.org
2.4, which corrected these two.
"""),
    code(r'''
earlier = pd.read_csv(M / "MEX_AdminUnit_networkmeasures.csv", dtype={"id": str}).set_index("id")
now = measures.set_index("id")
both = [c for c in now.columns if c in earlier.columns]
diff = (now[both] - earlier[both]).abs()
pd.DataFrame({"max abs diff": diff.max(), "max rel diff": (diff / earlier[both].abs().clip(lower=1e-12)).max()})'''),
    md("""
## Net migration with a diverging scheme

The same flows with nodes colored by **net flow** (in − out). Five classes of the scheme RdBu with
limits symmetric around 0 put a white class in the middle: states that gain and lose about equally are
white, those that lose are red, and those that gain are blue. The size of the circle is the absolute
net flow.
"""),
    code(r'''
largest = float(np.ceil(measures["Netflow"].abs().max() / 1000) * 1000)
a, b = round(largest / 4, -3), round(largest / 20, -3)
net_classes = [-largest, -a, -b, b, a, largest]
print("class limits:", net_classes)

net = mexico.copy().update({
    "nodes":   {"size": {"by": "net flow"}, "color": "RdBu", "classes": net_classes, "outline": "#555555",
                "legend": "Net migration (in - out)"},
    "regions": {"color": {"by": None}},
})
net.draw(**CONTRAST)'''),
    md("""
## Normalized flows

`fm.normalize_flows` compares every flow with the flow that a model expects (**Tools > Normalize
Flows**). The doubly constrained gravity model keeps the out- and in-flow of every place and fits the
effect of distance. What stands out are ties that neither size nor distance explains.
"""),
    code(r'''
norm = fm.normalize_flows(mexico.flows, "gravity_doubly", nodes=mexico.nodes)
stats = norm.attrs["stats"]
print({k: round(stats[k], 3) for k in ("beta", "cpc", "observed", "expected")}, "converged:", stats["converged"])
norm.sort_values("std_residual", ascending=False).head(10)'''),
    md("""
## The largest flows

`shown_flows()` returns the flows on the map, largest first.
"""),
    code(r'''
state = pd.read_csv(M / "mex_admpop_adm1_2021_v2.csv", dtype=str).set_index("id")["ADM1_EN"]
top = mexico.shown_flows().head(10)
top.assign(origin=top["origin"].map(state), destination=top["destination"].map(state))'''),
    md("""
## Regionalization (community detection)

`communities()` runs the regionalization of FlowMapper.org. With the same seed it returns the same
regions as the web site. The spatially constrained methods (`scleiden`, `sclouvain`) make connected
regions; they use the state polygons to find neighbors.

Mexican migration is dominated by flows to and from Mexico City, so at resolution 1.0 every method finds
only two regions (see the resolution table below). Resolution 1.5 is used here.
"""),
    code(r'''
results = {}
for method in ("scleiden", "leiden", "sclouvain", "louvain"):
    res = mexico.communities(method, resolution=1.5, runs=10, seed=1)
    results[method] = res
    print(f"{method:10s} regions: {res.n_regions:3d}   modularity: {res.modularity:.4f}")'''),
    code(r'''
res = results["scleiden"]
print(res.summary())
members = res.membership          # the node table with the region of each node
(members.assign(state=members["IPUMSID"].map(state))
    .groupby("region")["state"].apply(", ".join).to_frame("states"))'''),
    md("""
`res.to_map()` gives the region map of FlowMapper.org: the outlines of the regions, one node for each
region and the flows between regions. The regions are categories; the scheme `"Paired"` has 12 colors. A
scheme with many colors leaves no color free for the flows, so the flows are charcoal.
"""),
    code(r'''
images, titles = [], []
for method in ("scleiden", "leiden"):
    r = results[method].to_map().update(LOOK).update({
        "flows":   {"top": 50, "classes": "natural breaks", "color": ["#737373", "#000000"]},
        "nodes":   {"size": {"by": "gross flow", "range": [4, 18]}, "color": "#b2182b", "legend": "Total flow (in + out)"},
        "regions": {"color": "Paired", "opacity": 0.4},
    })
    images.append(map_image(r, size=(1000, 700)))
    titles.append(f"{method}: {results[method].n_regions} regions, Q = {results[method].modularity:.3f}")
show_grid(images, titles, ncols=2)
results["scleiden"].to_map().save(OUT / "mexico_regions_scleiden.json")   # open on FlowMapper.org'''),
    md("""
### Resolution

Higher resolution gives more, smaller regions.
"""),
    code(r'''
rows = []
for resolution in (0.5, 1.0, 1.5, 2.0, 3.0):
    r = mexico.communities("scleiden", resolution=resolution, runs=10, seed=1)
    rows.append({"resolution": resolution, "regions": r.n_regions, "modularity": r.modularity})
pd.DataFrame(rows)'''),
    md("""
## China

The 2010 flow folder has no polygons next to it, so the spatial methods find neighbors with Voronoi cells
around the centers of the provinces.
"""),
    code(r'''
C = DATA / "Migration" / "ASIA" / "CHINA"
china = fm.FlowMap(C / "CHN_5yrs_InternalMigFlows_2010.csv", C / "CHN_AdminUnit_Centroids.csv", name="China 2005-2010")
china.update(LOOK).update({
    "flows": {"top": 100, "classes": "natural breaks", "color": RAMPS["orange"]},
    "nodes": {"size": {"by": "gross flow", "range": [2, 16]}, "legend": "Total flow (in + out)"},
    "map":   {"projection": "Albers China"},
})
res = china.communities("scleiden", resolution=1.0, runs=10, seed=1, boundary="voronoi")
print(f"regions: {res.n_regions}, modularity: {res.modularity:.4f}")
regions = res.to_map().update(LOOK).update({
    "flows":   {"color": RAMPS["orange"]},
    "nodes":   {"size": {"by": "gross flow", "range": [4, 18]}, "legend": "Total flow (in + out)"},
    "regions": {"opacity": 0.4},
})
show_grid([map_image(china, size=(1000, 750)), map_image(regions, size=(1000, 750))],
          ["province flows (top 100)", f"{res.n_regions} regions (ScLeiden, Voronoi boundaries)"], ncols=2)'''),
    md("""
## Flow matrix → flow list

Migration data often comes as an origin × destination matrix. `fm.matrix_to_flows` (**Tools > Flow Matrix
to Flow List**) turns it into a flow table. It takes a DataFrame or a CSV file. Here a matrix is made from
the Rwanda migration flows and converted back.
"""),
    code(r'''
rwanda = pd.read_csv(DATA / "Migration" / "AFRICA" / "RWANDA" / "RWA_5yrs_InternalMigFlows_2010.csv")
matrix = rwanda.pivot_table(index=rwanda.columns[0], columns=rwanda.columns[1], values=rwanda.columns[2], fill_value=0)
display(matrix.round(0))
fm.matrix_to_flows(matrix).head()'''),
]

# =============================================================================================
NB["05_recreate_flowmapper_org_maps.ipynb"] = [
    md("""
# 5. Recreate the FlowMapper.org example maps from CSV

The FlowMapper repository shares maps made on FlowMapper.org (`flowmapper_*.png`) with the project files
that produced them. Here each map is **rebuilt from the CSV and GeoJSON files** with a *recipe*: a
dictionary with the names of the files and the settings that differ from FlowMapper.org's defaults.
`fm.FlowMap.from_spec(recipe, folder=...)` makes the map. A recipe is plain JSON, so you can copy it,
change it or keep it in a file.

Each map is then drawn with more contrast (`LOOK`: pale regions, nodes sized by flow and drawn on top) and
zoomed to where the flows are. To see a recipe as FlowMapper.org draws it, call `draw()` on the map before
`update(LOOK)`. Notebook 01 compares the saved projects with the web site's pictures.
"""),
    SETUP_MD,
    code(SETUP),
    md("""
## Refugees from Ukraine, end of 2022

The node file is also the region table.
"""),
    code(r'''
ukraine_recipe = {
    "name": "Ukraine refugees 2022",
    "data": {"flows": "flows_ukraine_refugees_2022.csv", "nodes": "nodes_countries.csv",
             "regions": "regions_europe.geojson", "region_table": "nodes_countries.csv"},
    "flows": {"value": "refugees", "top": 40, "width": [1, 20], "color": ["#1d4f7a", "#08203a"], "opacity": 0.9,
              "legend": "Refugees from Ukraine, end of 2022 (UNHCR)"},
    "nodes": {"size": 3, "color": "#333333", "outline": False},
    "regions": {"color": {"by": "refugees_2022", "scheme": "Oranges", "fill": "#e0e0e0"}, "classes": "natural breaks",
                "opacity": 0.85, "outline": ["#ffffff", 0.4], "legend": "Ukraine refugees (2022)"},
    "map": {"projection": "Lambert Europe", "projection_label": True, "extent": EUROPE, "size": [1100, 800],
            "title": {"text": "Refugees from Ukraine, end of 2022", "size": 24}},
}
ukraine = fm.FlowMap.from_spec(ukraine_recipe, folder=DATA / "Refugees" / "Ukraine")

# more contrast: pale regions, navy flows, nodes sized by refugees received
# (with one origin, the total flow would make Ukraine the only large circle)
CONTRAST_REFUGEES = {
    "flows": {"color": RAMPS["navy"]},
    "nodes": {"size": {"by": "inflow", "range": [2, 14]}, "legend": "Refugees received"},
    "regions": {"color": {"scheme": "YlOrBr"}},
}
ukraine.update(LOOK).update(CONTRAST_REFUGEES)
ukraine.draw(**CONTRAST)'''),
    md("""
## Hurricane Katrina: out-migration 2005–06
"""),
    code(r'''
katrina_recipe = {
    "name": "Out-migration from Katrina-affected counties, 2005-06",
    "data": {"flows": "flows_katrina_out_2005_06.csv", "nodes": "nodes_counties.csv",
             "regions": "regions_us_states.geojson", "region_table": "regions_states_katrina_totals.csv"},
    "flows": {"top": 150, "width": [1, 16], "color": ["#f4a259", "#9b2226"], "opacity": 0.9,
              "classes": [10, 100, 500, 2000, 10000, 30000], "legend": "Persons (tax exemptions), 2005-06"},
    "nodes": {"size": 2, "color": "#333333", "outline": False},
    "regions": {"color": {"by": "persons_from_katrina_area_2005_06", "scheme": "Purples"},
                "classes": [0, 250, 1000, 5000, 20000, 100000], "opacity": 0.75, "outline": "#ffffff",
                "legend": "Persons received from affected area, 2005-06"},
    "map": {"projection": "Albers USA", "extent": LOWER48, "size": [1100, 800],
            "title": {"text": "Out-migration from Katrina-affected counties, 2005-06", "size": 22}},
}
katrina = fm.FlowMap.from_spec(katrina_recipe, folder=DATA / "DisasterMigration" / "Katrina")
katrina.update(LOOK).update({
    "flows": {"top": 80, "width": [1, 12], "color": ["#e34a33", "#67000d"]},
    "nodes": {"size": {"by": "gross flow", "range": [1.5, 14]}, "legend": "Persons moved (in + out)"},
})
katrina.draw(**CONTRAST)'''),
    md("""
## Refugees from Syria, end of 2024

The same recipe as Ukraine with other files. The regions show refugees per 1,000 residents, with class
limits of their own.
"""),
    code(r'''
syria_recipe = {
    **ukraine_recipe,
    "name": "Syria refugees 2024",
    "data": {"flows": "flows_syria_refugees_2024.csv", "nodes": "nodes_countries.csv",
             "regions": "regions_europe_mena.geojson", "region_table": "nodes_countries.csv"},
    "flows": {**ukraine_recipe["flows"], "legend": "Refugees from Syria, end of 2024 (UNHCR)"},
    "regions": {**ukraine_recipe["regions"],
                "color": {"by": "refugees_per_1000_pop_2024", "scheme": "Oranges", "fill": "#e0e0e0"},
                "classes": [0, 1, 5, 10, 50, 100, 200],
                "legend": {"title": "Syria refugees per 1,000 residents (2024)", "decimals": 1}},
    "map": {"projection": "Albers Europe", "projection_label": True, "size": [1100, 800],
            "extent": [-12, 24, 60, 64],                     # Europe, Turkey and the Middle East
            "title": {"text": "Refugees from Syria, end of 2024", "size": 24}},
}
syria = fm.FlowMap.from_spec(syria_recipe, folder=DATA / "Refugees" / "Syria")
syria.update(LOOK).update(CONTRAST_REFUGEES)
syria.draw(**CONTRAST)'''),
    md("""
## Banana trade in South America, 2019

This map uses the teardrop style; the version with more contrast uses the tapered fading arrow. The files
have columns with the names and with the codes of the countries, so the recipe says which to use.
"""),
    code(r'''
bananas_recipe = {
    "name": "Bananas 2019",
    "data": {"flows": "flows_bananas_SA_2019.csv", "nodes": "nodes_bananas_SA_2019.csv",
             "regions": "regions_SA.geojson", "region_table": "regions_bananas_SA_2019.csv"},
    "flows": {"origin": "From_Country_ID", "destination": "To Country_ID", "value": "Value",
              "style": "teardrop", "top": 22, "width": [7, 25], "color": ["#82a9f2", "#003985"],
              "outline": "#464444", "legend": "Banana Flows"},
    "nodes": {"id": "Country_ID", "size": {"by": "Total_Flow", "range": [5, 16]}, "legend": "Total Flow"},
    "regions": {"color": {"by": "Net_Flow_Ratio", "scheme": "PRGn"}, "classes": [-1, -0.5, 0, 0.5, 1],
                "opacity": 0.6, "legend": {"title": "Net Flow", "decimals": 4}},
    "map": {"projection": "Albers South America", "extent": [-82, -56, -34, 13], "size": [1000, 1000]},
}
bananas = fm.FlowMap.from_spec(bananas_recipe, folder=DATA / "Bananas")
bananas.update(LOOK).update({
    "flows": {"color": ["#e6550d", "#7f2704"], "width": [2, 14]},
    "nodes": {"size": {"by": "gross flow", "range": [4, 16]}},
})
bananas.draw(**CONTRAST)'''),
    md("""
## Family-tree migration, 1887–1924

Curved half arrows over regions colored by net migration.
"""),
    code(r'''
family_recipe = {
    "name": "Family trees 1887-1924",
    "data": {"flows": "flows_1887_1924.csv", "nodes": "nodes_states_1789_1924.csv",
             "regions": "regions_states_latlon(base map input).json", "region_table": "nodes_states_1789_1924.csv"},
    "flows": {"style": "curved half arrow", "width": [4, 18], "color": "black", "outline": "#ababab",
              "legend": "Flows (1887-1924)"},
    "nodes": {"size": "TotalFlow_1887_1924", "outline": ["#dedede", 1], "legend": "Total Flow 1887-1924"},
    "regions": {"color": {"by": "Netflow_1887_1924", "scheme": "RdBu", "reverse": True},
                "classes": [-4619, -3000, -2000, -1000, 0, 1000, 2000, 3000, 4000, 12204],
                "opacity": 0.6, "outline": "black", "legend": "Net Flow (1887-1924)"},
    "map": {"extent": LOWER48, "size": [1100, 750]},
}
family = fm.FlowMap.from_spec(family_recipe, folder=DATA / "FamilyTree")
family.update(LOOK).update({
    "flows": {"style": "curved half arrow", "color": RAMPS["purple"]},
    "nodes": {"size": {"by": "gross flow", "range": [2, 16]}},
})
family.draw(**CONTRAST)'''),
    md("""
## Save the maps as FlowMapper.org projects

Every map can be opened, edited and shared on FlowMapper.org. The `.spec.json` files hold the recipes
after the changes; `fm.FlowMap.load()` opens them.
"""),
    code(r'''
maps = {"ukraine_2022": ukraine, "katrina_2005_06": katrina, "syria_2024": syria,
        "bananas_2019": bananas, "family_1887_1924": family}
for name, m in maps.items():
    m.save(OUT / f"recipe_{name}.json")
    m.save(OUT / f"recipe_{name}.spec.json")
    m.save(OUT / f"recipe_{name}.png", **CONTRAST)
print(sorted(f.name for f in OUT.glob("recipe_*")))'''),
]


def build_one(name, run=False):
    """Write one notebook, with its outputs if ``run``. Returns an error message, or None."""
    nb = nbf.v4.new_notebook()
    nb.cells = NB[name]
    nb.metadata["kernelspec"] = KERNEL
    nb.metadata["language_info"] = {"name": "python"}
    error = None
    if run:
        from nbclient import NotebookClient
        try:
            NotebookClient(nb, timeout=900, kernel_name=KERNEL["name"],
                           resources={"metadata": {"path": str(HERE)}}).execute()
        except Exception as e:  # the output of the failing cell is saved in the notebook
            error = str(e)[-1500:]
    with open(HERE / name, "w", encoding="utf-8", newline="\n") as f:
        f.write(nbf.writes(nb) + "\n")
    return error


def build(run=False, only=None):
    names = [n for n in NB if not only or any(o in n for o in only)]
    with ProcessPoolExecutor(max_workers=max(1, len(names))) as pool:
        for name, error in zip(names, pool.map(build_one, names, [run] * len(names))):
            print("FAILED" if error else "wrote", HERE / name, error or "", flush=True)


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    build(run="--run" in sys.argv, only=args or None)
