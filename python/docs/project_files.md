# Self-contained and linked project files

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
