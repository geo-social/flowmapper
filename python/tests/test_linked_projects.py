"""Self-contained and linked projects (project file format 2, docs/PROJECT_FILES.md)."""
from __future__ import annotations

import copy
import json
import os
import shutil
from pathlib import Path

import pandas as pd
import pytest

from flowmapper_org import MissingDataError, Project
from flowmapper_org.linked import APP_VERSION, KEY_INFO
from flowmapper_org.project import TOP_ORDER, migrate

HEADER = ("formatVersion", "projectType", "appVersion", "dataSources")
SHP = Path(__file__).resolve().parent / "fixtures" / "shapefiles"
WEB = Path(__file__).resolve().parent / "fixtures" / "linked"


def _sq(x, y, d=1.0):
    return {"type": "Polygon", "coordinates": [[[x, y], [x + d, y], [x + d, y + d], [x, y + d], [x, y]]]}


REGIONS = {"type": "FeatureCollection", "features": [
    {"type": "Feature", "properties": {"rid": "A", "name": "Alpha"}, "geometry": _sq(-94, 41)},
    {"type": "Feature", "properties": {"rid": "B", "name": "Beta"}, "geometry": _sq(-88, 41)},
    {"type": "Feature", "properties": {"rid": "C", "name": "Gamma"}, "geometry": _sq(-96, 29)},
]}

TOPOLOGY = {"type": "Topology", "objects": {"regions": {"type": "GeometryCollection", "geometries": [
    {"type": "Polygon", "arcs": [[0]], "properties": {"rid": "A", "name": "Alpha"}},
    {"type": "Polygon", "arcs": [[1]], "properties": {"rid": "B", "name": "Beta"}},
]}}, "arcs": [[[-94, 41], [-93, 41], [-93, 42], [-94, 42], [-94, 41]],
              [[-88, 41], [-87, 41], [-87, 42], [-88, 42], [-88, 41]]]}

REFS = {"type": "FeatureCollection", "features": [
    {"type": "Feature", "properties": {"label": "Des Moines"}, "geometry": {"type": "Point", "coordinates": [-93.6, 41.6]}},
    {"type": "Feature", "properties": {"label": "Chicago"}, "geometry": {"type": "Point", "coordinates": [-87.6, 41.9]}},
]}


def _write_csv(path: Path, rows: list) -> Path:
    cols = list(rows[0].keys())
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(",".join(cols) + "\n" + "".join(",".join(r.get(c, "") for c in cols) + "\n" for r in rows),
                    encoding="utf-8", newline="")
    return path


def _write_json(path: Path, obj) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj), encoding="utf-8")
    return path


@pytest.fixture
def folder(tmp_path, small_nodes, small_flows):
    """A project folder with its data in ``data/``."""
    root = tmp_path / "project"
    d = root / "data"
    files = {
        "nodes": _write_csv(d / "nodes.csv", small_nodes),
        "flows": _write_csv(d / "flows.csv", small_flows),
        "table": _write_csv(d / "rates.csv", [{"code": "A", "rate": "1.5"}, {"code": "B", "rate": "2"},
                                              {"code": "C", "rate": "0.5"}]),
        "regions": _write_json(d / "regions.geojson", REGIONS),
        "topo": _write_json(d / "regions.topojson", TOPOLOGY),
        "refs": _write_json(d / "cities.geojson", REFS),
    }
    for ext in ("shp", "shx", "dbf", "prj", "cpg"):
        shutil.copy(SHP / f"poly_wgs84.{ext}", d / f"poly_wgs84.{ext}")
    shutil.copy(SHP / "poly_wgs84.zip", d / "poly_wgs84.zip")
    files["shp"] = d / "poly_wgs84.shp"
    files["zip"] = d / "poly_wgs84.zip"
    files["root"] = root
    files["data"] = d
    return files


def _build(f, regions_key="regions", **kw):
    regions = "us-states" if regions_key == "library" else f[regions_key]
    p = Project.from_data(f["nodes"], f["flows"], node_id="id", x="x", y="y", origin="o", destination="d",
                          volume="v", regions=regions, region_table=f["table"], references=f["refs"], **kw)
    p.region_join["CSVId"] = "code"
    p.region_join["value"] = "rate"
    return p


def _data(p):
    return {k: p.to_dict().get(k) for k in ("refData", "selfDesignedBaseMapData", "choroplethMapData", "pointData",
                                            "flowData")}


def _settings(d):
    return {k: v for k, v in d.items() if k not in HEADER}


# ---------------------------------------------------------------------- from_data / sources
def test_from_data_records_sources_with_fingerprints(folder):
    p = _build(folder)
    s = p.sources
    assert list(s) == ["refData", "selfDesignedBaseMapData", "choroplethMapData", "pointData", "flowData"]
    fl = s["flowData"]
    assert list(fl) == ["file", "format", "size", "rows", "columns", "modified"]
    assert Path(fl["file"]).is_absolute() and Path(fl["file"]) == folder["flows"].absolute()
    assert fl["format"] == "csv" and fl["rows"] == 6 and fl["columns"] == ["o", "d", "v"]
    assert fl["size"] == folder["flows"].stat().st_size
    assert fl["modified"].endswith("Z") and "T" in fl["modified"]
    assert s["selfDesignedBaseMapData"]["format"] == "geojson" and s["selfDesignedBaseMapData"]["features"] == 3
    assert s["refData"]["format"] == "geojson" and s["refData"]["features"] == 2


def test_dataframes_have_no_source(small_nodes, small_flows):
    p = Project.from_data(pd.DataFrame(small_nodes), small_flows, node_id="id", x="x", y="y")
    assert p.sources == {}


def test_formats_detected(folder):
    assert _build(folder, "topo").sources["selfDesignedBaseMapData"]["format"] == "topojson"
    shp = _build(folder, "shp").sources["selfDesignedBaseMapData"]
    assert shp["format"] == "shapefile" and [Path(f).suffix for f in shp["files"]][:3] == [".shp", ".shx", ".dbf"]
    assert "size" not in shp and shp["features"] > 0 and shp["modified"].endswith("Z")
    assert _build(folder, "zip").sources["selfDesignedBaseMapData"]["format"] == "shapefile-zip"
    assert _build(folder, "library").sources["selfDesignedBaseMapData"] == {"library": "us-states"}


# ---------------------------------------------------------------------- saving
def test_linked_file_layout(folder):
    p = _build(folder)
    out = p.save(folder["root"] / "map.json", data="linked")
    d = json.loads(out.read_text(encoding="utf-8"))
    keys = list(d)
    assert keys[:6] == ["projectName", "date", "formatVersion", "projectType", "appVersion", "dataSources"]
    assert keys == [k for k in TOP_ORDER if k in d]
    assert d["formatVersion"] == 2 and d["projectType"] == "linked" and d["appVersion"] == APP_VERSION
    for k in ("flowData", "pointData", "choroplethMapData", "selfDesignedBaseMapData", "refData"):
        assert k not in d
    assert d["dataSources"]["flowData"]["file"] == "data/flows.csv"
    assert d["dataSources"]["refData"]["file"] == "data/cities.geojson"
    assert p.save_notices == []


def test_self_contained_writes_provenance(folder):
    p = _build(folder)
    d = json.loads(p.save(folder["root"] / "map.json").read_text(encoding="utf-8"))
    assert d["projectType"] == "self-contained"
    assert d["dataSources"]["flowData"]["file"] == "data/flows.csv"
    assert d["flowData"][0] == {"o": "A", "d": "B", "v": "10"}


def test_paths_relative_to_target_folder(folder, tmp_path):
    p = _build(folder)
    d = json.loads(p.save(folder["data"] / "inside.json", data="linked").read_text(encoding="utf-8"))
    assert d["dataSources"]["flowData"]["file"] == "flows.csv"
    out = tmp_path / "elsewhere" / "deep"
    out.mkdir(parents=True)
    d = json.loads(p.save(out / "m.json", data="linked").read_text(encoding="utf-8"))
    assert d["dataSources"]["flowData"]["file"] == "../../project/data/flows.csv"
    assert Project.load(out / "m.json").flows is not None


def test_absolute_path_fallback_with_notice(folder, monkeypatch):
    p = _build(folder)

    def no_relpath(*a, **k):
        raise ValueError("path is on mount 'C:', start on mount 'D:'")
    monkeypatch.setattr(os.path, "relpath", no_relpath)
    d = json.loads(p.save(folder["root"] / "m.json", data="linked").read_text(encoding="utf-8"))
    assert d["dataSources"]["flowData"]["file"] == folder["flows"].absolute().as_posix()
    assert any("flows.csv is not on the same drive" in n for n in p.save_notices)
    monkeypatch.undo()
    assert Project.load(folder["root"] / "m.json").flows is not None


# ---------------------------------------------------------------------- round trips
@pytest.mark.parametrize("regions_key", ["regions", "topo", "shp", "zip", "library"])
def test_linked_equals_self_contained(folder, regions_key):
    p = _build(folder, regions_key)
    emb = p.save(folder["root"] / "embedded.json")
    lnk = p.save(folder["root"] / "linked.json", data="linked")
    a, b = Project.load(emb), Project.load(lnk)
    assert a.load_notices == [] and b.load_notices == []
    assert b.missing_sources == []
    assert _data(a) == _data(b) == _data(p)
    assert a.to_dict() == b.to_dict()                        # same data, settings and sources
    for attr in ("nodes", "flows", "region_table"):
        pd.testing.assert_frame_equal(getattr(a, attr), getattr(b, attr))
    assert b.project_type == "linked" and a.project_type == "self-contained"
    # linked -> linked and embedded -> embedded are stable
    assert b.to_dict("linked") == Project.load(b.save(folder["root"] / "again.json", data="linked")).to_dict("linked")
    if regions_key == "library":
        assert json.loads(lnk.read_text(encoding="utf-8"))["dataSources"]["selfDesignedBaseMapData"] == {"library": "us-states"}


def test_embedded_to_linked_to_embedded(folder):
    p = _build(folder)
    emb = p.save(folder["root"] / "e.json")
    q = Project.load(emb)
    lnk = q.save(folder["root"] / "l.json", data="linked")
    r = Project.load(lnk)
    back = r.save(folder["root"] / "e2.json")
    assert json.loads(back.read_text(encoding="utf-8")) == json.loads(emb.read_text(encoding="utf-8"))


def test_moved_with_data_folder(folder, tmp_path):
    p = _build(folder)
    p.save(folder["root"] / "linked.json", data="linked")
    moved = tmp_path / "moved" / "copy_of_project"
    shutil.copytree(folder["root"], moved)
    shutil.rmtree(folder["root"])
    q = Project.load(moved / "linked.json")
    assert q.missing_sources == [] and q.load_notices == []
    assert _data(q) == _data(p)
    assert q.project_dir == moved.absolute()
    assert Path(q.sources["flowData"]["file"]) == (moved / "data" / "flows.csv").absolute()


def test_load_from_dict_with_project_dir(folder):
    p = _build(folder)
    d = json.loads(p.save(folder["root"] / "l.json", data="linked").read_text(encoding="utf-8"))
    q = Project.load(d, project_dir=folder["root"])
    assert _data(q) == _data(p)


def test_load_resolves_relative_to_project_not_cwd(folder, tmp_path, monkeypatch):
    p = _build(folder)
    f = p.save(folder["root"] / "l.json", data="linked")
    monkeypatch.chdir(tmp_path)
    assert Project.load(str(f.relative_to(tmp_path))).flows is not None


def test_html_loader_resolves_linked_project(folder, tmp_path, monkeypatch):
    from flowmapper_org.interactive import to_html
    p = _build(folder)
    f = p.save(folder["root"] / "l.json", data="linked")
    elsewhere = tmp_path / "cwd"
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)
    html = to_html(str(f))
    assert "Alpha" in html or "-93.5" in html


# ---------------------------------------------------------------------- web-written file
def test_web_app_linked_fixture(tmp_path):
    for f in WEB.iterdir():
        shutil.copy(f, tmp_path / f.name)
    p = Project.load(tmp_path / "web_linked_project.json")
    assert p.missing_sources == []
    assert not [n for n in p.load_notices if "not found" in n or "could not" in n]
    assert p.project_type == "linked" and p.app_version == "2.2" and p.format_version == 2
    assert list(p.flows.columns) == ["o", "d", "v"] and len(p.flows) == 6
    assert p.nodes.iloc[3].to_dict() == {"id": "D", "x": "-104.9", "y": "39.7", "pop": ""}
    # equals the same project with the data embedded
    raw = json.loads((tmp_path / "web_linked_project.json").read_text(encoding="utf-8"))
    from flowmapper_org.data import read_csv, records
    emb = copy.deepcopy(raw)
    emb["projectType"] = "self-contained"
    emb["pointData"] = records(read_csv(tmp_path / "nodes.csv"))
    emb["flowData"] = records(read_csv(tmp_path / "flows.csv"))
    q = Project.load(emb, project_dir=tmp_path)
    a, b = p.to_dict(), q.to_dict()
    assert _settings(a) == _settings(b)
    # the linked load records the files' current modification time; the embedded copy keeps the saved one
    strip = lambda ds: {k: {f: v for f, v in e.items() if f != "modified"} for k, e in ds.items()}  # noqa: E731
    assert strip(a["dataSources"]) == strip(b["dataSources"])
    # re-saved linked next to it: bare names again
    d = json.loads(p.save(tmp_path / "again.json", data="linked").read_text(encoding="utf-8"))
    assert d["dataSources"]["flowData"]["file"] == "flows.csv"


# ---------------------------------------------------------------------- missing files
def _web_project(tmp_path, **files):
    raw = json.loads((WEB / "web_linked_project.json").read_text(encoding="utf-8"))
    for name in ("nodes.csv", "flows.csv"):
        if files.get(name, True):
            shutil.copy(WEB / name, tmp_path / name)
    f = tmp_path / "web.json"
    f.write_text(json.dumps(raw), encoding="utf-8")
    return f


def test_missing_one_file_warns(tmp_path):
    f = _web_project(tmp_path, **{"flows.csv": False})
    p = Project.load(f)
    assert p.flows is None and p.nodes is not None
    assert [k for k, _ in p.missing_sources] == ["flowData"]
    assert "Flows are not shown: flows.csv was not found next to the project file." in p.load_notices
    # the link is kept when saved again
    d = json.loads(p.save(tmp_path / "again.json", data="linked").read_text(encoding="utf-8"))
    assert d["dataSources"]["flowData"]["file"] == "flows.csv" and "flowData" not in d


def test_missing_all_files_error_lists_every_file(tmp_path):
    f = _web_project(tmp_path, **{"flows.csv": False, "nodes.csv": False})
    with pytest.raises(MissingDataError) as e:
        Project.load(f, missing="error")
    assert e.value.files == ["nodes.csv", "flows.csv"]
    assert "nodes.csv" in str(e.value) and "flows.csv" in str(e.value)
    assert isinstance(e.value, FileNotFoundError)
    p = Project.load(f)  # warn: the rest of the project opens
    assert p.nodes is None and p.flows is None and p.flow_settings["origin"] == "o"
    assert "Nodes and flows are not shown: nodes.csv was not found next to the project file." in p.load_notices
    with pytest.raises(ValueError):
        Project.load(f, missing="ignore")


def test_missing_dbf_is_an_error_for_the_dataset(folder):
    p = _build(folder, "shp")
    f = p.save(folder["root"] / "l.json", data="linked")
    (folder["data"] / "poly_wgs84.dbf").unlink()
    q = Project.load(f)
    assert q.regions is None and [k for k, _ in q.missing_sources] == ["selfDesignedBaseMapData"]
    assert any(n.startswith("Regions are not shown: poly_wgs84.dbf was not found") for n in q.load_notices)
    assert q.flows is not None
    with pytest.raises(MissingDataError) as e:
        Project.load(f, missing="error")
    assert e.value.files == ["poly_wgs84.dbf"]


def test_missing_prj_is_a_warning(folder):
    p = _build(folder, "shp")
    f = p.save(folder["root"] / "l.json", data="linked")
    (folder["data"] / "poly_wgs84.prj").unlink()
    q = Project.load(f)
    assert q.regions is not None and q.missing_sources == []
    assert any("poly_wgs84.prj was not found" in n and "WGS84" in n for n in q.load_notices)


def test_missing_library_region_set(folder):
    p = _build(folder, "library")
    d = json.loads(p.save(folder["root"] / "l.json", data="linked").read_text(encoding="utf-8"))
    d["dataSources"]["selfDesignedBaseMapData"] = {"library": "no-such-set"}
    q = Project.load(d, project_dir=folder["root"])
    assert q.regions is None and [k for k, _ in q.missing_sources] == ["selfDesignedBaseMapData"]


# ---------------------------------------------------------------------- lookup
def test_found_via_search_dirs_and_relink(tmp_path):
    proj = tmp_path / "proj"
    proj.mkdir()
    f = _web_project(proj, **{"flows.csv": False})
    other = tmp_path / "downloads"
    other.mkdir()
    shutil.copy(WEB / "flows.csv", other / "flows.csv")
    p = Project.load(f, search=[other])
    assert p.flows is not None and p.missing_sources == []
    assert any("downloads/flows.csv was used" in n for n in p.load_notices)
    # relink after a missing load
    q = Project.load(f)
    assert q.flows is None
    renamed = other / "flows_2026.csv"
    shutil.copy(WEB / "flows.csv", renamed)
    got = q.relink("flows.csv", renamed)
    assert got == renamed.absolute()
    assert q.flows is not None and q.missing_sources == []
    assert q.to_dict()["flowData"] == p.to_dict()["flowData"]
    d = json.loads(q.save(proj / "relinked.json", data="linked").read_text(encoding="utf-8"))
    assert d["dataSources"]["flowData"]["file"] == "../downloads/flows_2026.csv"
    assert Project.load(proj / "relinked.json").flows is not None


def test_relink_by_key_and_unknown(folder):
    p = _build(folder)
    alt = _write_csv(folder["data"] / "flows_b.csv", [{"o": "A", "d": "B", "v": "1"}, {"o": "B", "d": "A", "v": "2"}])
    p.relink("flows", alt)
    assert len(p.flows) == 2
    assert p.sources["flowData"]["rows"] == 2
    with pytest.raises(KeyError):
        p.relink("nothing.csv", alt)
    with pytest.raises(FileNotFoundError):
        p.relink("flowData", folder["data"] / "absent.csv")


def test_case_insensitive_match_below_project_folder(tmp_path):
    f = _web_project(tmp_path, **{"flows.csv": False})
    sub = tmp_path / "Data" / "2026"
    sub.mkdir(parents=True)
    shutil.copy(WEB / "flows.csv", sub / "FLOWS.CSV")
    p = Project.load(f)
    assert p.flows is not None and p.missing_sources == []
    assert Path(p.sources["flowData"]["file"]).name == "FLOWS.CSV"


def test_ambiguous_match_prefers_shortest_path(tmp_path):
    f = _web_project(tmp_path, **{"flows.csv": False})
    for sub in ("a", "bb/deeper"):
        (tmp_path / sub).mkdir(parents=True)
    shutil.copy(WEB / "flows.csv", tmp_path / "bb" / "deeper" / "flows.csv")
    _write_csv(tmp_path / "a" / "flows.csv", [{"o": "A", "d": "B", "v": "5"}])
    p = Project.load(f)
    assert Path(p.sources["flowData"]["file"]).parent.name == "a"
    assert "Several files are named flows.csv; a/flows.csv was used (the shortest path). Use relink() to choose " \
           "another one." in p.load_notices


def test_hidden_folders_are_not_searched(tmp_path):
    f = _web_project(tmp_path, **{"flows.csv": False})
    (tmp_path / ".git").mkdir()
    shutil.copy(WEB / "flows.csv", tmp_path / ".git" / "flows.csv")
    assert Project.load(f).flows is None


# ---------------------------------------------------------------------- changed files
def test_changed_rows_notice(tmp_path):
    f = _web_project(tmp_path)
    with open(tmp_path / "flows.csv", "a", encoding="utf-8", newline="") as fh:
        fh.write("D,A,2\nD,B,3\n")
    p = Project.load(f)
    assert "flows.csv has changed since the project was saved (6 → 8 rows)." in p.load_notices
    assert len(p.flows) == 8
    assert p.sources["flowData"]["rows"] == 8          # current fingerprint kept for the next save
    assert p.source_status["flowData"]["status"] == "changed"


def test_changed_columns_notice_and_used_column(tmp_path):
    f = _web_project(tmp_path)
    (tmp_path / "nodes.csv").write_text("id,x,y\nA,-93.5,41.6\nB,-87.6,41.9\n", encoding="utf-8")
    (tmp_path / "flows.csv").write_text("o,d,count\nA,B,1\n", encoding="utf-8")
    p = Project.load(f)
    n = p.load_notices
    assert any(x.startswith("nodes.csv has changed since the project was saved (4 → 2 rows; column removed: pop")
               for x in n)
    assert any("column removed: v; column added: count" in x for x in n)
    assert ("flows.csv no longer has the column v, which the project uses as the flow volume; please check the "
            "field menus.") in n
    assert any(x.startswith("nodes.csv no longer has the column pop, which the project uses as the node attribute")
               for x in n)
    assert p.source_status["pointData"]["status"] == "changed"
    # the node attribute falls back to the first column (existing loader behaviour)
    assert p.node_settings["volume"] == "id"


def test_size_change_only(tmp_path):
    f = _web_project(tmp_path)
    (tmp_path / "flows.csv").write_text("o,d,v\nA,B,10\nB,A,4\nA,C,7\nC,B,3\nA,A,99\nB,C,100\n", encoding="utf-8",
                                        newline="")
    p = Project.load(f)
    assert "flows.csv has changed since the project was saved (size 44 → 46 bytes)." in p.load_notices


def test_unchanged_files_no_notice(folder):
    p = _build(folder, "shp")
    q = Project.load(p.save(folder["root"] / "l.json", data="linked"))
    assert q.load_notices == []
    assert {s["status"] for s in q.source_status.values()} == {"found"}


# ---------------------------------------------------------------------- hybrid, embed, link
def test_hybrid_dataframe_tables_are_embedded(folder, small_nodes):
    p = Project.from_data(pd.DataFrame(small_nodes), folder["flows"], node_id="id", x="x", y="y",
                          origin="o", destination="d", volume="v")
    d = json.loads(p.save(folder["root"] / "h.json", data="linked").read_text(encoding="utf-8"))
    assert d["projectType"] == "linked"
    assert d["pointData"][0]["id"] == "A" and "flowData" not in d
    assert list(d["dataSources"]) == ["flowData"]
    assert len(p.save_notices) == 1 and p.save_notices[0].startswith("The node table has no data file")
    q = Project.load(folder["root"] / "h.json")
    assert _data(q) == _data(p)


def test_table_changed_in_python_is_embedded(folder):
    p = Project.load(_build(folder).save(folder["root"] / "l.json", data="linked"))
    p.flows = p.flows[p.flows["o"] == "A"].reset_index(drop=True)
    d = json.loads(p.save(folder["root"] / "l2.json", data="linked").read_text(encoding="utf-8"))
    assert len(d["flowData"]) == 3 and "pointData" not in d
    assert d["dataSources"]["flowData"]["file"] == "data/flows.csv"   # provenance kept
    assert any("changed in Python since it was read from flows.csv" in n for n in p.save_notices)
    assert len(Project.load(folder["root"] / "l2.json").flows) == 3


def test_link_writes_tables_that_reload_identically(tmp_path, small_nodes, small_flows):
    p = Project.from_data(pd.DataFrame(small_nodes), pd.DataFrame(small_flows), node_id="id", x="x", y="y",
                          origin="o", destination="d", volume="v", regions=copy.deepcopy(REGIONS),
                          region_table=[{"code": "A", "rate": "1,5"}, {"code": "B", "rate": "x \"q\""}])
    p.references = copy.deepcopy(REFS)
    before = p.to_dict()
    written = p.link(tmp_path / "data")
    assert [w.name for w in written] == ["flowmapper_project_" + n for n in (
        "flows.csv", "nodes.csv", "region_attributes.csv", "regions.geojson", "references.geojson")]
    assert sorted(w.name[len("flowmapper_project_"):] for w in written) == sorted(i["file"] for i in KEY_INFO.values())
    assert p.extract_stem == "flowmapper_project"
    f = p.save(tmp_path / "map.json", data="linked")
    assert p.save_notices == []
    d = json.loads(f.read_text(encoding="utf-8"))
    assert d["dataSources"]["pointData"]["file"] == "data/flowmapper_project_nodes.csv"
    assert d["dataSources"]["selfDesignedBaseMapData"]["file"] == "data/flowmapper_project_regions.geojson"
    assert "__fm_id" not in (tmp_path / "data" / "flowmapper_project_regions.geojson").read_text(encoding="utf-8")
    q = Project.load(f)
    assert q.load_notices == []
    for k in ("pointData", "flowData", "choroplethMapData", "refData"):
        assert q.to_dict()[k] == before[k], k
    # regions gain FlowMapper's internal id on reading, as when loaded on the web site
    assert [ft["properties"]["name"] for ft in q.regions["features"]] == ["Alpha", "Beta", "Gamma"]
    assert [ft["geometry"] for ft in q.regions["features"]] == [ft["geometry"] for ft in REGIONS["features"]]


# ---------------------------------------------------------------------- extracting data files
def _df_project(small_nodes, small_flows, name="flowmapper project"):
    return Project.from_data(pd.DataFrame(small_nodes), pd.DataFrame(small_flows), node_id="id", x="x", y="y",
                             origin="o", destination="d", volume="v", name=name)


@pytest.mark.parametrize("name,stem", [
    ("My map: 2022/23?", "My_map_202223"), ("Syria refugees 2024", "Syria_refugees_2024"),
    ("  été (2024), v2-b  ", "t_2024_v2-b"), ("???", "FlowMapper_project"), ("", "FlowMapper_project"),
    ("a\t  b", "a_b"), ("map.json", "mapjson"),
])
def test_project_file_stem(name, stem):
    from flowmapper_org.project import project_file_stem
    assert project_file_stem(name) == stem


def test_link_prefix_defaults_to_project_name(tmp_path, small_nodes, small_flows):
    p = _df_project(small_nodes, small_flows, name="My map: 2022/23?")
    written = p.link(tmp_path)
    assert [w.name for w in written] == ["My_map_202223_flows.csv", "My_map_202223_nodes.csv"]
    assert p.link(tmp_path / "other", prefix="custom") == []          # all linked now: nothing to write
    q = _df_project(small_nodes, small_flows)
    assert [w.name for w in q.link(tmp_path / "b", prefix="custom")] == ["custom_flows.csv", "custom_nodes.csv"]
    # the old default name counts as no name (web: rememberProjectSources / DEFAULT_PROJECT_NAME)
    for i, name in enumerate(("test project", "  ", "")):
        r = _df_project(small_nodes, small_flows, name=name)
        assert r.link(tmp_path / f"c{i}")[0].name == "FlowMapper_project_flows.csv"


def test_extracted_csv_bytes(tmp_path):
    rows = [{"name": "a,b", "q": 'say "hi"', "e": "", "u": "Türkiye"}, {"name": "x", "late": "1"}]
    p = Project.from_data(rows, None, node_id="name", x="u", y="e", guess_fields=False)
    (f,) = p.link(tmp_path, prefix="t")
    assert f.read_bytes() == ('name,q,e,u,late\n"a,b","say ""hi""",,Türkiye,\nx,,,,1\n').encode("utf-8")


def test_save_extract_next_to_project(tmp_path, small_nodes, small_flows):
    p = _df_project(small_nodes, small_flows)
    out = p.save(tmp_path / "study.json", data="linked", extract=True)
    assert out == tmp_path / "study.json"
    assert sorted(x.name for x in tmp_path.iterdir()) == ["study.json", "study_flows.csv", "study_nodes.csv"]
    d = json.loads(out.read_text(encoding="utf-8"))
    assert d["dataSources"]["flowData"]["file"] == "study_flows.csv" and "flowData" not in d
    assert p.save_notices == []
    q = Project.load(out)
    assert q.to_dict()["flowData"] == p.to_dict()["flowData"]
    with pytest.raises(ValueError):
        p.save(tmp_path / "x.json", extract=True)            # extract needs data="linked"


def test_conflicts_error_replace_rename(tmp_path, small_nodes, small_flows):
    _df_project(small_nodes, small_flows).save(tmp_path / "study.json", data="linked", extract=True)
    before = {x.name: x.read_bytes() for x in tmp_path.iterdir()}
    with pytest.raises(FileExistsError) as e:
        _df_project(small_nodes, small_flows).save(tmp_path / "study.json", data="linked", extract=True)
    assert "study.json" in str(e.value) and "study_flows.csv" in str(e.value)
    assert {x.name: x.read_bytes() for x in tmp_path.iterdir()} == before      # nothing written
    # only one data file of the set exists: still a conflict for the whole set
    (tmp_path / "solo_nodes.csv").write_text("x", encoding="utf-8")
    with pytest.raises(FileExistsError):
        _df_project(small_nodes, small_flows).save(tmp_path / "solo.json", data="linked", extract=True)
    # replace: the same project, updated
    p = _df_project(small_nodes, small_flows)
    p.flows = p.flows.iloc[:2]
    out = p.save(tmp_path / "study.json", data="linked", extract=True, on_exists="replace")
    assert out.name == "study.json" and len(Project.load(out).flows) == 2
    # rename: the whole set takes the next free stem
    out2 = _df_project(small_nodes, small_flows).save(tmp_path / "study.json", data="linked", extract=True,
                                                       on_exists="rename")
    assert out2.name == "study_2.json"
    assert (tmp_path / "study_2_flows.csv").exists() and (tmp_path / "study_2_nodes.csv").exists()
    assert json.loads(out2.read_text(encoding="utf-8"))["dataSources"]["flowData"]["file"] == "study_2_flows.csv"
    out3 = _df_project(small_nodes, small_flows).save(tmp_path / "study.json", data="linked", extract=True,
                                                       on_exists="rename")
    assert out3.name == "study_3.json" and (tmp_path / "study_3_nodes.csv").exists()
    # a free number is free for the whole set: study_4_flows.csv taken -> study_5
    (tmp_path / "study_4_flows.csv").write_text("x", encoding="utf-8")
    p5 = _df_project(small_nodes, small_flows)
    assert p5.save(tmp_path / "study.json", data="linked", extract=True, on_exists="rename").name == "study_5.json"
    assert p5.extract_stem == "study_5"
    # link() alone
    q = _df_project(small_nodes, small_flows)
    with pytest.raises(FileExistsError):
        q.link(tmp_path, prefix="study")
    assert [w.name for w in q.link(tmp_path, prefix="study", on_exists="rename")] == ["study_6_flows.csv",
                                                                                       "study_6_nodes.csv"]
    with pytest.raises(ValueError):
        _df_project(small_nodes, small_flows).link(tmp_path, on_exists="overwrite")


def test_nothing_to_extract_is_a_plain_save(folder):
    p = _build(folder)
    f = folder["root"] / "map.json"
    f.write_text("{}", encoding="utf-8")
    out = p.save(f, data="linked", extract=True)          # every dataset has a file: no check, no files
    assert out == f and p.extracted_files == []
    assert json.loads(f.read_text(encoding="utf-8"))["dataSources"]["flowData"]["file"] == "data/flows.csv"


def test_partly_linked_project_extracts_only_embedded(folder, small_nodes):
    p = Project.from_data(pd.DataFrame(small_nodes), folder["flows"], node_id="id", x="x", y="y",
                          origin="o", destination="d", volume="v", regions=folder["regions"])
    out = p.save(folder["root"] / "mix.json", data="linked", extract=True)
    assert [x.name for x in p.extracted_files] == ["mix_nodes.csv"]
    d = json.loads(out.read_text(encoding="utf-8"))
    assert d["dataSources"]["pointData"]["file"] == "mix_nodes.csv"
    assert d["dataSources"]["flowData"]["file"] == "data/flows.csv"
    assert d["dataSources"]["selfDesignedBaseMapData"]["file"] == "data/regions.geojson"
    assert Project.load(out).to_dict()["pointData"] == p.to_dict()["pointData"]


def test_extract_after_load_points_at_new_files(tmp_path):
    f = _web_project(tmp_path)
    p = Project.load(f)
    p.nodes = p.nodes.iloc[:2]                              # changed in Python: no longer the file's data
    out = p.save(tmp_path / "web2.json", data="linked", extract=True)
    assert [x.name for x in p.extracted_files] == []       # it has a file source: it is embedded instead
    assert any("changed in Python" in n for n in p.save_notices)
    assert len(json.loads(out.read_text(encoding="utf-8"))["pointData"]) == 2


def test_link_without_writing_keeps_tables_embedded(tmp_path, small_nodes):
    p = Project.from_data(pd.DataFrame(small_nodes), None, node_id="id", x="x", y="y")
    assert p.link(tmp_path / "data", write_tables=False) == []
    assert not (tmp_path / "data").exists()
    d = json.loads(p.save(tmp_path / "m.json", data="linked").read_text(encoding="utf-8"))
    assert "pointData" in d and d["projectType"] == "linked"


def test_embed(tmp_path):
    f = _web_project(tmp_path, **{"flows.csv": False})
    p = Project.load(f)
    with pytest.raises(MissingDataError):
        p.embed()
    d = json.loads(p.save(tmp_path / "e.json").read_text(encoding="utf-8"))
    # as on the web site: a self-contained save leaves out what was not loaded (with a notice)
    assert d["projectType"] == "self-contained" and "flowData" not in d and "flowData" not in d["dataSources"]
    assert any("flows.csv) was not loaded, so it is not in the saved project" in n for n in p.save_notices)
    p.relink("flowData", WEB / "flows.csv")
    assert p.embed() is p and p.project_type == "self-contained"
    d = json.loads(p.save(tmp_path / "e.json").read_text(encoding="utf-8"))
    assert d["projectType"] == "self-contained" and len(d["flowData"]) == 6 and len(d["pointData"]) == 4


def test_copy_keeps_sources(folder):
    p = Project.load(_build(folder).save(folder["root"] / "l.json", data="linked"))
    q = p.copy()
    assert q.sources == p.sources and q.project_dir == p.project_dir
    assert q.to_dict("linked") == p.to_dict("linked")


# ---------------------------------------------------------------------- format 1 and format 3
def _format1(**over):
    d = {"projectName": "t", "date": "01/02/2026",
         "onlineBaseMapSettings": {"baseMap": "esriLightGray", "projection": "abEqAreaUS"},
         "selfDesignedBaseMapSettings": {}, "pointMapFileSettings": {"id": "id"},
         "flowMapFileSettings": {"origin": "o"}, "pointData": [{"id": "A"}]}
    d.update(over)
    return d


def test_format1_saved_without_header(tmp_path):
    p = Project.load(_format1())
    assert p.format_version is None and p.project_type == "self-contained" and p.sources == {}
    d = p.to_dict()
    assert not set(HEADER) & set(d)
    f = p.save(tmp_path / "a.json")
    assert Project.load(f).to_json() == p.to_json()
    p.embed()                                  # explicitly made a format-2 self-contained project
    d = p.to_dict()
    assert d["formatVersion"] == 2 and d["projectType"] == "self-contained" and "dataSources" not in d
    assert not set(HEADER) & set(Project.load(_format1()).to_dict())
    linked = Project.load(_format1()).to_dict("linked")
    assert linked["projectType"] == "linked" and linked["pointData"] == [{"id": "A"}]


def test_new_projects_are_format2(small_nodes):
    d = Project.from_data(small_nodes, None, node_id="id", x="x", y="y").to_dict()
    assert d["formatVersion"] == 2 and d["projectType"] == "self-contained" and "dataSources" not in d


def test_format3_loads_with_note():
    d = _format1(formatVersion=3, projectType="linked", appVersion="3.0", futureKey={"x": 1})
    p = Project.load(d)
    assert ("This project was saved by a newer FlowMapper (format 3). Everything this version can read was "
            "opened; please check the map.") in p.load_notices
    assert p.nodes is not None
    assert p.to_dict()["futureKey"] == {"x": 1}
    assert p.to_dict()["formatVersion"] == 2


def test_unknown_source_keys_and_fields_preserved(folder):
    p = _build(folder)
    d = json.loads(p.save(folder["root"] / "l.json", data="linked").read_text(encoding="utf-8"))
    d["dataSources"]["futureData"] = {"file": "x.bin", "format": "bin"}
    d["dataSources"]["flowData"]["sheet"] = "Sheet1"
    q = Project.load(d, project_dir=folder["root"])
    out = q.to_dict("linked")
    assert out["dataSources"]["futureData"] == {"file": "x.bin", "format": "bin"}
    assert out["dataSources"]["flowData"]["sheet"] == "Sheet1"
    assert "futureData" not in q.extra


def _real_format1_files(fm_data_dir):
    files = sorted(fm_data_dir.rglob("project_files/*.json")) + sorted(fm_data_dir.rglob("teaching/**/*_project.json"))
    # format 1 only: newer samples saved by the web app (formatVersion 2, e.g. us_migration_2024) are left out
    files = [f for f in files if "formatVersion" not in json.loads(f.read_text(encoding="utf-8-sig"))]
    assert files
    return files


@pytest.mark.realdata
def test_real_format1_files_resave_unchanged(fm_data_dir, tmp_path):
    for f in _real_format1_files(fm_data_dir):
        raw = json.loads(f.read_text(encoding="utf-8-sig"))
        assert "formatVersion" not in raw, f.name
        p = Project.load(f)
        assert p.format_version is None and p.sources == {}
        got = p.to_dict()
        assert not set(HEADER) & set(got), f.name
        assert json.dumps(got, sort_keys=True) == json.dumps(migrate(copy.deepcopy(raw)), sort_keys=True), f.name
        out = p.save(tmp_path / f.name)
        again = Project.load(out).save(tmp_path / ("2_" + f.name))
        assert out.read_bytes() == again.read_bytes(), f.name


def _as_loaders_read(d: dict) -> dict:
    """What reading the extracted files gives back, applied to the original project.

    * region ids: "__fm_id" is removed on extraction and set again on reading
      (prepareRegionData), so it is compared without it;
    * tables: parseCSVTable drops rows whose cells are all blank.
    """
    d = _settings(copy.deepcopy(d))
    for ft in (d.get("selfDesignedBaseMapData") or {}).get("features", []):
        ft["properties"].pop("__fm_id", None)
    for k in ("pointData", "flowData", "choroplethMapData"):
        if d.get(k):
            d[k] = [r for r in d[k] if any(str(v).strip() for v in r.values())]
    return d


@pytest.mark.realdata
def test_real_projects_extract_linked_round_trip(fm_data_dir, tmp_path):
    """Every example project: extract -> linked save -> reload equals the original."""
    for i, f in enumerate(_real_format1_files(fm_data_dir)):
        p = Project.load(f)
        before = p.to_dict()
        out = p.save(tmp_path / str(i) / f.name, data="linked", extract=True)
        assert p.save_notices == [], f.name
        raw = json.loads(out.read_text(encoding="utf-8"))
        assert raw["projectType"] == "linked", f.name
        assert not {"flowData", "pointData", "choroplethMapData", "selfDesignedBaseMapData", "refData"} & set(raw)
        stem = f.name[:-5]
        assert all(Path(s["file"]).name.startswith(stem + "_") for s in raw["dataSources"].values()), f.name
        q = Project.load(out)
        assert q.missing_sources == [], f.name
        assert not [n for n in q.load_notices if "not found" in n or "could not" in n], f.name
        assert _as_loaders_read(q.to_dict()) == _as_loaders_read(before), f.name
