# Changelog

All notable changes to the `flowmapper.org` Python package (import `flowmapper_org`; called `flowmapper`
before 0.3.0). Each release names the FlowMapper.org version it mirrors (`FLOWMAPPER_WEB_VERSION`).

## 1.0.0 — 2027-01-01 (mirrors FlowMapper.org 3.0)

(Version 0.8.1 was not released; its changes are included here.)

**A new interface.** Maps are made with one object and settings in plain words. Code for earlier versions still runs, with a
warning that names what to use; the old names will be removed in 2.0. See `docs/migration.md`.

- **`FlowMap(flows, nodes, ...)`** holds the data, the settings and the output: `update`, `copy`, `with_data`, `draw`, `show`,
  `save` (HTML, PNG, JPG, TIF, SVG, PDF, project file, settings, template: the ending of the file name decides).
- **Settings like JSON:** `m.update({"flows": {"style": "swept arrow", "top": 150}})`, or `m.update(flows_top=150)`. The names are
  the same in Python, in a file (`map.spec.json`, with a JSON Schema for editors) and on the command line. `fm.options()` lists
  all of them, also in `docs/settings.md`.
- **Mistakes are reported at once**, all together and with a suggestion (`SpecError`). Before, a misspelled setting had no effect.
- **Map templates** (FlowMapper N-100): `FlowMap(..., template="Atlas")`, `list_templates()`, `load_template()`, and your own with
  `m.save("name.fmtemplate.json")`. The same 15 templates and the same files as on FlowMapper.org.
- **Functions for tables** with the same arguments everywhere (`origin`, `destination`, `value`, `nodes`), which find the columns
  themselves and return DataFrames: `normalize_flows`, `network_measures`, `flow_pairs`, `matrix_to_flows`,
  `coordinates_to_flows`, `centroids`.
- **Columns are matched by what is in them.** If the columns with the usual names do not fit together (names of places in the
  flow table, codes in the node table), the columns that do are used, and `m.notices` names them. Tables without a
  common place give an error at once.
- `m.get("flows.classes")` reads a setting; `fm.options()` lists the choices of each.
- Data can be DataFrames, files, lists of records, GeoJSON or GeoDataFrames. A table of trips with coordinates needs no nodes.
- **Command line:** `flowmapper-org map flows.csv --nodes nodes.csv --template Atlas --set flows.top=150 -o map.html`,
  `options` and `templates`. `map` replaces `render` and `convert`, which still work.
- Images are 192 dpi by default with `FlowMap` (96 before). Images of maps with a dark base map get a dark page
  (`map_dark=False` gives a white one).
- The package has type hints for editors and type checkers (`py.typed`), and `import flowmapper_org` is fast: parts load when
  they are first used.

**Also new, from FlowMapper.org 3.0:**

- **Undirected and net flow maps** (FlowMapper N-91): `flow_settings["flowDirection"]` is `"directed"` (default),
  `"undirected"` (one line per pair of places, both directions added) or `"net"` (the difference, toward the place that
  receives more). It changes the map, never the data. Static and interactive maps, legends and hover text follow.
- **Automatic line layout** (N-92): every undirected or net flow gets its own curve. `arrange_flows(project)` arranges up
  to 500 lines and keeps the curves in the project (`lineCurves`), as the button *Arrange lines* does. `flowLayout`:
  `"auto"`, `"uniform"`, `"straight"`, `"bundled"`. The curves are the same as in the web app.
- **Colors for imbalance** (N-93): `flowColorBy="imbalance"`. **Line styles** for undirected flows (N-97):
  `lineStyle` `"taperedEnds"` or `"plain"`, with `endWidth` and `taperLength` in `symbology`.
- **The legend says what is shown** (N-94), e.g. "Top 50 of 1,161 pairs: 34.7% of the total": `legendShare`. It is on for
  new projects and off for projects saved before FlowMapper.org 3.0.
- New `pair_table(flows, origin, destination, volume)`: both directions, total, net flow and imbalance of every pair.
- Command line: `--flow-type`, `--line-layout`, `--line-style`, `--color-by`, `--legend-share`, `--arrange` for `render`
  and `convert`, and `tools pairs`.
- `render(drawing_order=...)` replaces `drawing_order_`, which still works.
- Directed maps are drawn as before.
- `detect_communities` reads flow volumes and the `size_field` like the map does (FlowMapper N-90): "1,234" and
  "1 234" are numbers. Before, these flows were left out, so the largest flows were missing from the regions.
- Nodes with a blank coordinate are left out of `detect_communities`; before, they were placed at 0, 0.

## 0.8.0 — 2026-12-30 (mirrors FlowMapper.org 2.6)

- **Tutorial: build a flow map in Python.** The video tutorial of FlowMapper.org in code, on the PyPI page and as a
  notebook (`notebooks/tutorial_build_a_flow_map.ipynb`): node measures, regions, nodes and labels, raw flows,
  flows normalized with the doubly constrained gravity model, saving and exporting. It gives the same project as
  the video.
- New `tutorial_data(folder)`: copies the data of the tutorial to a folder (moves between U.S. states from 1857 to
  1872, traced in family trees; state coordinates, boundaries and labels of 1880). They are part of the package.
- README (the PyPI page) has two parts: the tutorial, and the companion to FlowMapper.org. The details of
  self-contained and linked projects moved to `docs/project_files.md`.

## 0.7.1 — 2026-12-30 (mirrors FlowMapper.org 2.6)

- **Files made by Normalize Flows** (FlowMapper N-85): `tools.guess_flow_fields` and `Project.from_data` select
  `modularity` as the volume; before, they selected `rawvolume`. `tools.normalize_flows` and
  `tools.network_node_measures` read the observed flows (`rawvolume`) of such a table when no volume is given.
- **Base map tiles** in static maps (`render(basemap=...)`) are chosen from the map scale and `dpi`, so they are
  sharp; before, they were often enlarged and blurry. New `render.layers.basemap_zoom`.
- README (the PyPI page): a figure of every flow style with its name and value, new example maps with base maps
  (bundled normalized flows, banana trade, refugees from Ukraine in dark mode), and citations to copy. The
  figures are drawn by `devtools/gen_readme_figures.py`.

## 0.7.0 — 2026-12-30 (mirrors FlowMapper.org 2.5)

(Version 0.6.1 was not released; its changes are included here.)

- **Changed: proportional circles** (FlowMapper N-80). The area of a node is now proportional to its value:
  `radius = max(radiusMin, radiusMax * sqrt(value / largest value))`. Before, the radius was interpolated
  linearly between the two, which exaggerated large values. Maps with `Proportional` nodes, or with manual
  breaks and negative values, look different, saved projects included. New `ProportionalRadiusScale`.
- Legends (FlowMapper N-82): "No data" instead of "Null Value", also for regions with the Linear scale;
  thousands separators in all flow and node labels; negative numbers always with a minus sign (U+2212).
- Interactive map: hover outlines have a dark edge, so they show on light base maps; numbers in the hover box
  have thousands separators, and decimals only when there are any.

- **Esri base maps at large scales** (FlowMapper N-78): the interactive map and `render(basemap=...)` no longer
  request tile levels that Esri does not have, which came back as grey "Map data not yet available" tiles.
  The deepest tiles are enlarged instead (World Imagery and Topographic: level 19, Light and Dark Gray: 16,
  Terrain: 13, World Physical: 8).

## 0.6.0 — 2026-12-24 (mirrors FlowMapper.org 2.4)

(Version 0.5.1 was not released; its changes are included here.)

- **Expectation models for Normalize Flows** (FlowMapper N-74): new `tools.normalize_flows(flows, ...,
  model=, nodes=, size=, deterrence=, bins=, include_zero=)` with 13 models: adjusted flow (default),
  configuration model, quasi-independence, population product, unconstrained, origin-, destination- and
  doubly constrained gravity, distance effect measured from the data, radiation, extended radiation,
  intervening opportunities and population-weighted opportunities. Parameters are fitted by maximum
  likelihood. Returns modularity, expectation, ratio, standardized residual and distance;
  `df.attrs["stats"]` has the fitted parameters, convergence, CPC and the rows left out.
- **Changed: `network_node_measures`** follows FlowMapper.org 2.4 (N-73, N-76). `InflowEntropy` and
  `OutflowEntropy` are the entropy of the inflows and of the outflows alone (before: shares of the flow in
  both directions, which did not add up to 1), so values from earlier versions are not comparable. Repeated
  pairs are added up (before: the last one counted), rows with a negative volume are left out, numbers
  are 64-bit, `"1,234"` is read as a number, degrees are integers, and columns not named are guessed. The
  `java_ids` argument was removed. It is also much faster on large tables.
- **CLI:** `tools normalize` and `tools network-measures` give the results of FlowMapper.org 2.4.
  `tools normalize` has `--model`, `--nodes`, `--node-id`, `--x`, `--y`, `--size`, `--deterrence`, `--bins` and
  `--include-zero`. `--legacy` gives the results of FlowMapper.org up to 2.3.
- `modularity_flows`, `normalize_flows_csv` and `node_measures_csv` are unchanged. They reproduce the server
  tools of FlowMapper.org up to 2.3.
- The interactive widget's copy of d3 no longer builds code from column names (`new Function`), so it
  works on pages with a content security policy that blocks `eval`.
- **Flow field guessing skips uncertainty columns** (FlowMapper N-72): `guess_flow_fields` no longer
  picks a margin of error or bound as the volume. New `FIELD_HINTS["uncertainty"]` (`moe`, `se`, `cv`,
  `ci`, `lb`, `ub` as whole words, or names containing margin, error, stderr, lower, upper); such columns
  are skipped unless every numeric column is one. Census ACS tables `origin,destination,movers,moe` now
  get `movers` (before: `moe`, the last numeric column). `movers` and `commuters` are volume names.
- Tests: the real-project tests that expect format-1 files skip newer format-2 samples; the
  extract parity test accepts more than the 15 original samples.

## 0.5.0 — 2026-12-02 (mirrors FlowMapper.org 2.3)

- **Flow style names follow FlowMapper.org 2.3:** `"nyt"` is now the **Tapered Fading Full Arrow**
  (menu label "Tapered Fading F-Arrow", `geometry.FLOW_STYLES`; full names in the new
  `geometry.FLOW_STYLE_NAMES`), formerly "Tapered Fading Arc"; the new `"swept"` style is the **Swept
  Full Arrow**. Stored values are unchanged. The former names "Tapered Fading Arc" and "Swept Arrow"
  are still accepted wherever a style name is (`flowStyleName`, `flow_style=`, CLI `--flow-style`;
  `geometry.FORMER_FLOW_STYLE_NAMES`), as are `"TAF"` and `"SA"`. Sources: the Tapered Fading Full
  Arrow follows the New York Times map by Gregor Aisch and Josh Keller, "How Gun Traffickers Get Around
  State Gun Laws" (*The New York Times*, 2015); the Swept Full Arrow follows the hand-drawn migration
  maps in Poncet & Zhu (2005), *China Perspectives* 62, figs 9–10.

- **Swept Full Arrow flow style** (`flowStyleName` `"swept"`, label "Swept Full Arrow", short name `"SA"`), new in
  FlowMapper.org 2.3: a strongly bowed arc to the right of travel (curvature 0.45) whose width grows
  quickly from a hairline (`taper` 0.06, `taperPower` 0.5) to a two-sided arrowhead with swept-back
  barbs (`barb` 0.4 of the head length: a notched head), stopping 2 px short of the destination node.
  Plain class colour, normal outline and fill opacity (no gradient, unlike the Tapered Fading Full Arrow).
  `geometry.SWEPT_STYLE`, `swept_path_for` (`pathstyle_swept`), `full_style_options`
  (`fullStyleOptions`); `polyline_flow_shape` kind `"full"` takes `taperPower` and `barb` (without them
  the outline is unchanged); the legend symbol (curvature 0.2), edge bundling (`bundled_flow_path_d`
  uses the style's end gap and shape options), the vectorised renderer outlines (`render.fastgeom`),
  the interactive widget (regenerated `flowgeom.js`), the CLI `--flow-style swept` and the schema
  (`flowStyleName` enum) all support it. Parity tests against the live JS: the `pathstyle_swept` entry
  point, several widths and curvatures, symbology sliders, random `barb`/`taperPower` specs, the legend
  symbols and bundled paths.
- **Extract data files tool** (FlowMapper.org 2.3 *File › Project › Extract data files…*, spec
  "Extract data files tool" in `docs/PROJECT_FILES.md`): `flowmapper_org.extract_project(path,
  folder=None, *, on_exists="error"|"replace"|"rename")` and CLI `flowmapper-org extract PROJECT.json
  [--out DIR] [--on-exists ...]` convert a project *file* into `<stem>_flows.csv` …
  `<stem>_references.geojson` plus a linked project `<stem>_linked.json` (default folder: the project
  file's; the file itself is never changed). Tables pass through `normalize_project_data` on a copy;
  links the file already has are kept unchanged (hybrid); the linked project copies the settings
  blocks unchanged, header `formatVersion` 2 / `projectType` "linked" / `appVersion` / today's date,
  `projectName` (the file's, or `<stem>` when empty or "test project"), keys in `TOP_ORDER` then the
  file's other keys in their original order, written like `JSON.stringify(obj, null, 2)`. Returns an
  `ExtractResult` (`project_file`, `data_files`, `written`, `kept`, `notes`, `stem`, `project`).
  Ports of `planFileExtraction`, `extractionFile`, `fileExtractionFiles`, `fileExtractionNames`,
  `linkedProjectFromFile` in `flowmapper_org.extract`. Parity: the 15 FlowMapper sample projects give
  byte-identical data files, `dataSources` entries and linked-project JSON text in V8 and Python.
- `data.js_json_stringify(value, indent=None)` takes an indent (`JSON.stringify(v, null, indent)`).
- Extracted CSV fingerprints (`rows`, `columns`) are now what FlowMapper's CSV reader reads back from
  the written text, as in `ProjectFiles.js:extractionFile` (also for `link()` / `save(extract=True)`).

## 0.4.0 — 2026-12-01 (mirrors FlowMapper.org 2.2)

- **Self-contained and linked projects** (project file format 2, shared with FlowMapper.org 2.2;
  specification `docs/PROJECT_FILES.md` in the FlowMapper repository). A *linked project* stores the
  settings and the names of the data files (`dataSources`) instead of a copy of the data; the files are
  read again on loading. New top-level keys after `date`: `formatVersion` (2), `projectType`
  (`"self-contained"` / `"linked"`), `appVersion` (`"python-0.4.0"`), `dataSources`; `TOP_ORDER` updated.
  - `Project.load(path, search=None, missing="warn")` resolves linked files (saved relative path, bare
    name next to the project, case-insensitive search below its folder with a notice when ambiguous,
    then the `search` folders; shapefile sets by their `.shp` and siblings, a missing `.dbf` leaves the
    regions out, a missing `.prj` is a notice). Missing files never stop loading: `p.missing_sources`,
    `p.load_notices` ("Flows are not shown: flows.csv was not found next to the project file.");
    `missing="error"` raises the new `MissingDataError` listing every missing file. Changed files are
    reported from their fingerprints ("flows.csv has changed since the project was saved (1,520 → 1,604
    rows).", removed columns used by the settings). A resolved linked project equals the same project
    with the data embedded. `project_dir=` for dicts and JSON text.
  - `p.sources` (same shape as `dataSources`, absolute paths), `p.project_dir`, `p.project_type`,
    `p.format_version`, `p.source_status`, `p.save_notices`. `Project.from_data` records a source with
    fingerprints (size, modified, rows, columns, features) for every dataset given as a path, a built-in
    region id (`regions="us-states"` → `{"library": "us-states"}`), and takes `references=`.
  - `p.save(path, data="embedded" | "linked")`: relative paths with forward slashes (absolute, with a
    notice, across drives); in a linked save, tables without a file (DataFrames, tool output) or changed
    in Python since they were read are embedded and listed in `p.save_notices`.
  - `p.relink(key_or_filename, new_path)`, `p.embed()`.
  - **Extracting data files** (spec section "Extracting data files", same as FlowMapper.org's *Extract
    data files…*): `p.link(folder, write_tables=True, prefix=None, on_exists="error")` and
    `p.save(path, data="linked", extract=True, on_exists=...)` write the datasets without a data file
    flat as `<stem>_flows.csv`, `<stem>_nodes.csv`, `<stem>_region_attributes.csv`,
    `<stem>_regions.geojson`, `<stem>_references.geojson` (`<stem>`: the stem of the saved project file,
    or for `link()` the project name via `project_file_stem`, a port of `projectStem`: "My map:
    2022/23?" → `My_map_202223`; an unnamed project or "test project" → `FlowMapper_project`, as on the
    web site). Checked against the web app's extraction of all 15 example projects: 67 of 67 data files
    byte-identical. Existing `<stem>.json` / data files are never overwritten silently:
    `on_exists="error"` (`FileExistsError` naming them), `"replace"`, `"rename"` (next free `<stem>_N`
    for the project and all its files; `save` returns the new path). Bytes as the web app writes them:
    new `data.csv_format` (port of `d3.csvFormat`, JavaScript key order) plus `\n` after every row,
    new `data.js_json_stringify` (compact `JSON.stringify`, JavaScript number formatting) without
    `__fm_id`; parity tests against d3, `JSON.stringify`, `tableToCSV`, `featuresToGeoJSON` and
    `projectStem`. `p.extract_stem`, `p.extracted_files`.
  - Project files saved before 2.2 load as self-contained projects and, without data sources, are
    written back unchanged (no new keys); `embed()` or a linked save gives them the format-2 header.
    A file with a newer `formatVersion` loads with the notice "This project was saved by a newer
    FlowMapper (format N)."
  - New module `flowmapper_org.linked` (lookup, fingerprints, notices), ported from the web app's
    `ProjectFiles.js` / `DataFiles.js` (`JS:` references; parity tests for `fingerprintChanges`, `isoTime`).
    Notices use the web app's wording (`DATA_INFO` effects such as "Nodes and flows are not shown",
    the used-column check of `SETTING_FIELDS`, the newer-format note). As on the web site, a
    self-contained save leaves out a linked dataset that was not loaded (with a save notice), and
    `dataSources` lists only file/library sources.
  - `community.build_region_project` (`buildRegionProject`): the region project is self-contained and
    has no `dataSources`. The "not a project file" message matches `loadProjectObject`.
  - Sync with FlowMapper.org 2.2 (2026-12-01): schema regenerated; the CSV/GeoJSON/reference parsers
    only gained the web app's `quiet` collector (no behaviour change for Python); 83 new JS functions
    classified (ported / covered / ui-only), no `todo` left.
  - CLI: `convert --linked` (and `--references`, built-in region ids for `--regions`); new
    `bundle in.json -o out.json --embed | --link [--on-exists error|replace|rename] [--no-extract]
    [--data-dir DIR]` (`--link` extracts the tables without a file next to `out.json`, named after it;
    `--data-dir` only moves them to another folder); new `check in.json [--search DIR]`
    (found / missing / changed, exit code 1 when a file is missing); `info` lists the data sources,
    missing files and load notices (`--search`).

## 0.3.0 — 2026-11-26 (mirrors FlowMapper.org 2.1)

- **Renamed** (breaking): the PyPI name `flowmapper` belongs to an unrelated project. The distribution is
  now `flowmapper.org` (`pip install flowmapper.org`, normalised to `flowmapper-org`), the import package
  `flowmapper_org` (`import flowmapper_org as fm`), the command line `flowmapper-org`. Sources moved to
  `src/flowmapper_org/`; the sync manifest paths and the FlowMapper repository's `sync-python-package`
  skill were updated.
- **Flow-style short names** (Python only): `flowStyleName` accepts `"TAF"` (Tapered Fading Arc, `"nyt"`),
  `"CHA"`, `"SHA"`, `"CFA"`, `"SFA"`, `"TD"` and the full labels, in settings and in the interactive
  widget's `flow_style`. The project file keeps FlowMapper's value. `geometry.resolve_flow_style`,
  `geometry.FLOW_STYLE_ALIASES`.
- **Figure-ground options of the static renderer** (Python only, not saved in the project file; the
  default output is unchanged): `render(..., flow_contrast=0..1)` raises the opacity of gradient flows
  (Tapered Fading Arc, LinGrad) and their legend symbols while keeping the fade
  (`render.core.contrast_stops`); `render(..., flow_halo=True | colour | (colour, px))` draws a casing
  under every flow (`gid="flow-halo"`).
- **Legend and title kept off a zoomed map:** with `render(..., extent=...)` the legend box's width or height
  (whichever costs less) is now kept clear of the extent (`avoid_legend`, default on, as already done when
  fitting the data), and room for the title is kept above it unless `padding` is given. The projection
  label also avoids the scale bar (right of it, or above it).
- **Example notebooks** (`notebooks/`): `00_parameters_guide` (every setting, with side-by-side maps),
  opening web project files, building maps from CSV, TAF / CHA / SHA styles and classification,
  network measures and regionalization (incl. net flow with a white middle class), the flow-matrix tool,
  interactive maps, and `05_recreate_flowmapper_org_maps` (the repository's web maps rebuilt from CSV as
  setting recipes, each as a zoomed high-contrast map). U.S. maps are zoomed to the lower 48. The
  bike-share example was left out until trip flows get locational clustering. Generated and executed by
  `notebooks/_build_notebooks.py`.
- Sync check against FlowMapper.org 2.1: in sync (2026-11-26); no JavaScript changed.
- **Released from github.com/geo-social/flowmapper** (`python/`, replacing the web-app code there):
  `devtools/export_public.py` exports the release from the development repository; GitHub Actions test it
  on Linux, macOS and Windows (Python 3.10 and 3.14) and publish to PyPI with trusted publishing on a
  `vX.Y.Z` tag. The notebooks find the example data of that repository by themselves.
- **Packaging for PyPI:** MIT `LICENSE` (same as the FlowMapper repository) and `THIRD_PARTY_LICENSES.md`
  for the bundled OpenLayers, proj4js, d3 and ColorBrewer files and the ported d3/Delaunator/topojson code;
  both ship in the wheel (`license = "MIT"`, `license-files`, setuptools ≥ 77). Classifiers for Python
  3.10–3.14 (**Python ≥ 3.10**: 3.9 is end-of-life), and project links (FlowMapper.org, example data, paper).

## 0.2.1 — 2026-11-18 (mirrors FlowMapper.org 2.1 with N-60)

- **Project load (N-60):** `project.restore_missing_node_attribute` – a saved node attribute that is not a
  column of the node table (`"noAttr"`, a renamed column) selects the first column, with a load notice when
  the attribute was being mapped (`LoadProject.js:restoreMissingNodeAttribute`). Applied in `Project.from_dict`.
- `Project.from_data` without `node_value` now sets the node attribute to the first node column, as the page
  does after a node file is loaded, instead of keeping the `"14"` placeholder.
- **Rendering:** maps are drawn on a plain matplotlib `Figure` with the Agg canvas instead of `pyplot`. No GUI
  backend (Tk) is started, figures are freed when unreferenced, and rendering is safe in web-server threads.
  `MapFigure.close()` clears the figure.
- **Tests:** `tests/parity/test_portfolio.py` runs every project and migration table of the GitHub example
  data (`FLOWMAPPER_PORTFOLIO`): load notices, lossless round trip, preprocessing/filtering/class-break parity
  with the JS, static and interactive drawing, Leiden/Louvain parity, and node field guessing.
- **Field guessing (N-62, fixed in FlowMapper and here):** `guess_node_fields` recognises `POINT_X`/`POINT_Y`,
  `INSIDE_X`/`INSIDE_Y`, `X_CENTROID`/`Y_CENTROID` and `INTPTLON`/`INTPTLAT`. Its value-range fallback skips
  flow-ID columns and tries columns with decimals first. The GitHub migration tables now get IPUMSID/POINT_X/POINT_Y.
- **Projections (N-63, fixed in FlowMapper and here):** `projections.PROJECTION_AREAS`, `projection_area`,
  `projection_area_share` and `fit_projection_to_nodes`. `Project.from_data` switches to Web Mercator (with a
  load notice) when most nodes are outside the regional projection, e.g. the default Albers U.S. for Rwanda.
  Saved projects keep their projection.
- Sync: the new layout SVG/PDF export in `Export.js` is browser-only (`ui-only`); `schema` regenerated.

## 0.2.0 — 2026-11-16 (mirrors FlowMapper.org 2.0 with the robustness fixes N-49 to N-58)

Re-synced with the web app's robustness pass (FlowMapper `REVISIONS.md` N-49 to N-58, local, not yet
deployed). Behaviour that the port used to mirror on purpose now follows the fixed JavaScript; see
`docs/js_behaviour_notes.md` for the items marked fixed.

- **Node ids** (#1, #2): one key everywhere, the id as trimmed text (`data.node_key`, `measures.node_id_key`).
  No more `_` for spaces or punctuation stripping, so "New York" and "St. Louis" get their flows and circles.
  `data.sanitize_id` is kept but no longer used; `data.id_key` now equals `node_key`.
- **Volumes and attributes:** `data.parse_volume` reads Excel thousands ("1,234", "12 345"); blank and text
  volumes are left out of node totals (#5); flows whose origin or destination has no node location are counted
  in the totals but left out of the top flows (`Preprocessed.unmatched`, notice in `MapData.notices`).
- **Top flows** (#4): `calculate_top_links` is a stable sort of the candidates (finite volume, both ids
  non-blank, origin != destination); no fallback row. *Show top flows* is capped by
  `count_usable_flows`; nodes without usable coordinates are never drawn; every circle of a shown node key
  is visible.
- **Input checks** in `prepare_map_data_from_tables` (`Map.js:validateFlowColumns`,
  `validateNodeCoordinates`): same origin/destination or X/Y column, a volume or node-attribute column
  without numbers, swapped or unusable coordinates raise `MapDataError` with FlowMapper's message.
- **Classes and colours:** `classify.effective_class_count` (no more classes than distinct values) for
  Quantile, Equal Interval and Natural Breaks on nodes, flows and regions; `colors.get_color_range` always
  returns the requested count (spread over the smallest scheme below it, `interpolate_rgb_basis` blend above
  it; new `colors.interpolate_rgb_basis`).
- **Legends** (#8, #11): classified node legends are built per class (`classify.class_rows`), also for the
  size and colour parts of signed data; the flow legend starts at the smallest shown flow and keeps a top
  class that holds only the maximum. Categories with "Map node attribute" off now style the circles.
- **CSV input:** `data.parse_csv_table` / `read_csv` (BOM, `;`/tab/`|` delimiters, blank or repeated column
  names, blank rows; `CSVTableError` for empty, header-only or one-column files) and a port of d3-dsv
  (`data.dsv_parse_rows`, `dsv_parse`). `regions.parse_csv_data` uses it.
- **Files:** damaged shapefile records raise "The .shp file is damaged ..." (#22, #25; was an infinite loop
  in the browser); region GeoJSON/TopoJSON drop features without a geometry and use the *first* TopoJSON
  object with a type (#26); failures return None with FlowMapper's message (`errors=`) and raise
  `RegionsError` in the readers; reference files keep Point features with lon/lat only. Region joins accept
  a field present in any row (`hasKey`).
- **Projects:** `project.normalize_project_data` (checks and repairs tables, references and regions on load;
  `Project.load_notices`). An unknown or missing projection falls back to Web Mercator
  (`projections.resolve_projection`) in the renderer and the widget.
- **Tools:** Flow Matrix to Flow List parses the CSV properly (quoted names, CRLF), reads values with `+s`,
  skips negatives with a notice, quotes names with commas, and raises `MatrixError` when there is nothing to
  convert. Field guessing no longer takes `date`/`distance`/`total` as destination or `OBJECTID` as origin,
  ignores NA-style markers, and drops easting/northing as coordinate names.
- **Edge bundling** (#16): only the flows on the map take part; flows with a non-finite y are dropped.
- Widget: `flowgeom.js` regenerated; `createProjectionSwitcher` takes the page helpers its fallback uses.

## 0.1.0 — 2026-11-15 (mirrors FlowMapper.org 2.0)

First release.

- **Project files:** lossless reading and writing of FlowMapper `projectfile.json`
  (`Project`, `Settings`), schema migrations as in `LoadProject.js`, and per-key interface
  defaults generated from the FlowMapper sources (`_schema.py`).
- **Data semantics:** d3.csv-compatible tables, JavaScript number parsing and formatting.
- **Classification and colour:** ColorBrewer, qualitative and custom schemes; proportional, linear,
  quantile, equal-interval, natural-breaks (ckmeans), manual-break and categorical classing for
  regions, nodes and flows, with legends.
- **Measures:** in/out/gross/net flow and net-flow ratio, top-flow selection, the node and flow set
  FlowMapper draws (`prepare_map_data`).
- **Tools menu:** Polygons to Points, Flow Matrix to Flow List, Flow Coordinates to Nodes, field
  guessing, Normalize Flows and Calculate Node Measures (ports of the Java servlets).
- **Community detection:** Leiden and Louvain with FlowMapper's PRNG (same seed → same partition),
  spatially constrained variant, region boundaries (Voronoi, polygon dissolve, TopoJSON merge),
  region nodes and flows, results as a FlowMapper project.
- **Regions:** dependency-free shapefile reader (zip or loose files, .prj reprojection, .cpg/LDID
  encodings), GeoJSON/TopoJSON, attribute joins with FlowMapper's join statistics, the built-in
  U.S. states file, reference labels.
- **Flow symbols:** outlines of all flow styles (Tapered Fading Arc, curve, half/full arrows,
  tapered, tear drop), symbology sliders, force-directed edge bundling; all 22 projections, map
  scale and north-arrow geometry.
- **Static maps:** matplotlib renderer with one collection per layer (1000 flows + 3000 nodes in
  about 1–1.5 s), all flow styles and gradients, legends, title, north arrow, scale bar; PNG, JPG,
  TIF, SVG and PDF export.
- **Interactive maps:** OpenLayers widget for notebooks (anywidget) and standalone HTML. Flow
  outlines are recomputed in the browser on pan and zoom with FlowMapper's own geometry
  functions, extracted from `DrawFlows.js` (about 9–10 ms per frame for 1000 flows). Includes
  tooltips, node-click filtering, layer toggles, basemap and projection switching, and dark mode.
- **Command line:** `flowmapper-org render | info | convert | measures | tools …`.
- **Synchronisation tooling:** JS oracle (live FlowMapper JavaScript in V8) for parity tests, schema
  generator, sync checker with a manifest of FlowMapper's functions and constants.
