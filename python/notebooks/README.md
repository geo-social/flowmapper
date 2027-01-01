# Example notebooks

Notebooks that try the `flowmapper.org` package (`import flowmapper_org as fm`) on the example data
of the FlowMapper repository (<https://github.com/geo-social/flowmapper>, folder `Data`).

| Notebook | What it shows | Data |
|---|---|---|
| `tutorial_build_a_flow_map` | **Start here.** The video tutorial of FlowMapper.org in Python: from a flow table to a finished map, with node measures and normalized flows. Needs only the installed package | in the package (`tutorial_data`) |
| `00_parameters_guide` | The settings of flows, nodes, regions and the map, each shown with side-by-side maps; map templates; saving; a reference table of all settings and defaults | FamilyTree |
| `01_open_flowmapper_projects` | Open every `flowmapper_*.json` saved on FlowMapper.org, draw it next to the web site's picture, check that it is the same after saving and loading, restyle one | all project files |
| `02_build_maps_from_csv` | Make maps from flow, node and region files and style them step by step; small multiples over years; node measures; interactive widget and HTML map | Refugees/Ukraine, DisasterMigration/Katrina |
| `03_flow_styles_and_classification` | Three flow styles, shape and bundling, classification, colors that stand out, projections, dark mode | Bananas, FamilyTree |
| `04_migration_network_analysis` | Node maps of total flow and net flow (diverging scheme with a white middle class), network measures, normalized flows, largest flows, regionalization, flow matrix to flow list | Migration/Mexico, China, Rwanda |
| `05_recreate_flowmapper_org_maps` | The repository's FlowMapper.org maps rebuilt from CSV with *recipes* (the files and settings of a map in one dictionary), each zoomed and drawn with more contrast | Ukraine, Katrina, Syria, Bananas, FamilyTree |

Only notebook 01 draws the bike-share data: station-to-station trip flows need locational clustering
(as in flowmap.gl) to be readable; that is a TODO for FlowMapper.

**U.S. maps** are zoomed to the lower 48 states with the setting `map.extent` (`LOWER48` in the setup
cell), without Alaska and Hawaii.

## The look

A map is a `fm.FlowMap`, and its settings are nested dictionaries. The setup cell of each notebook defines two
of them:

- `LOOK` is used with `m.update(LOOK)`: tapered fading arrows at full opacity, pale regions (opacity 0.35), and
  nodes on top of the flows with a white outline. These are ordinary FlowMapper settings, so the projects still
  open on FlowMapper.org.
- `CONTRAST` is used with `m.draw(**CONTRAST)`: `flows.contrast` and `flows.halo`, two settings for images only.
  Leave it out to draw the map as FlowMapper.org does.

## Running

```powershell
cd D:\labgeosocial\python\flowmapper
.venv\Scripts\python.exe -m pip install -e ".[interactive]" jupyterlab
.venv\Scripts\python.exe -m jupyter lab notebooks
```

Choose the kernel **Python (flowmapper.org)**. The notebooks find the example data in the
repository they live in (`python/notebooks` → `Data`). Elsewhere, set `FLOWMAPPER_DATA` to the
`Data` folder of a clone of <https://github.com/geo-social/flowmapper> before starting Jupyter.

With the package installed from PyPI:

```powershell
git clone https://github.com/geo-social/flowmapper
cd flowmapper\python
python -m pip install "flowmapper.org[interactive]" jupyterlab
python -m jupyter lab notebooks
```

Maps, project files and HTML pages are written to `notebooks/output/` (not tracked).

The tutorial notebook is made from the package's README (`python -m devtools.gen_tutorial`). The other notebooks
are made by `_build_notebooks.py`. Edit that script, then run this in the folder `notebooks` to write them and to
run them all at the same time:

```powershell
..\.venv\Scripts\python.exe _build_notebooks.py --run          # all
..\.venv\Scripts\python.exe _build_notebooks.py --run 00 04    # some
```
