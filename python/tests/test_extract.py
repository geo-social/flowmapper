"""extract_project / CLI extract (Extract data files tool, FlowMapper.org 2.3)."""
from __future__ import annotations

import json

import pytest

from flowmapper_org import Project, ProjectFormatError, extract_project
from flowmapper_org.cli import main as cli_main
from flowmapper_org.data import js_json_stringify, records
from flowmapper_org.extract import file_extraction_files, linked_project_from_file, plan_file_extraction

NODES = [{"id": "A", "x": "-93.5", "y": "41.6"}, {"id": "B", "x": "-87.6", "y": "41.9"}]
FLOWS = [{"o": "A", "d": "B", "v": "10"}, {"o": "B", "d": "A", "v": "4"}]


def project_obj(**extra):
    p = {"projectName": "My map: 2024", "date": "01/01/2024",
         "onlineBaseMapSettings": {"projection": "mercator"},
         "pointMapFileSettings": {"id": "id", "X": "x", "Y": "y"},
         "flowMapFileSettings": {"origin": "o", "destination": "d", "volume": "v"},
         "viewSettings": {"darkMode": False}}
    p.update(extra)
    return p


def write(path, obj):
    path.write_text(json.dumps(obj, indent=2), encoding="utf-8")
    return path


def test_extract_writes_data_and_linked_project(tmp_path):
    src = write(tmp_path / "map.json", project_obj(pointData=NODES, flowData=FLOWS, extraKey=[1, 2]))
    before = src.read_bytes()
    r = extract_project(src)
    assert src.read_bytes() == before                                   # never changed
    assert [p.name for p in r.data_files] == ["map_flows.csv", "map_nodes.csv"]
    assert r.project_file == tmp_path / "map_linked.json" and r.stem == "map" and r.kept == []
    assert (tmp_path / "map_flows.csv").read_text(encoding="utf-8") == "o,d,v\nA,B,10\nB,A,4\n"
    text = r.project_file.read_text(encoding="utf-8")
    obj = json.loads(text)
    assert list(obj)[:6] == ["projectName", "date", "formatVersion", "projectType", "appVersion", "dataSources"]
    assert list(obj)[-1] == "extraKey" and "flowData" not in obj and "pointData" not in obj
    assert obj["projectName"] == "My map: 2024" and obj["projectType"] == "linked" and obj["formatVersion"] == 2
    assert obj["flowMapFileSettings"] == {"origin": "o", "destination": "d", "volume": "v"}
    fs = obj["dataSources"]["flowData"]
    assert list(fs) == ["file", "format", "size", "rows", "columns", "modified"]
    assert fs["file"] == "map_flows.csv" and fs["rows"] == 2 and fs["columns"] == ["o", "d", "v"]
    # the text is what the pure functions give, plus "modified" from the written files
    job = plan_file_extraction(json.loads(before), "map.json")
    files = file_extraction_files(job, "map")
    for f in files:
        f["source"]["modified"] = obj["dataSources"][f["key"]]["modified"]
    assert text == js_json_stringify(linked_project_from_file(job, files, date=obj["date"]), indent=2)
    # the linked project opens with the same data as the original
    a, b = Project.load(src), Project.load(r.project_file)
    assert records(a.flows) == records(b.flows) and records(a.nodes) == records(b.nodes)
    assert b.project_type == "linked" and not b.missing_sources


def test_out_folder(tmp_path):
    src = write(tmp_path / "map.json", project_obj(pointData=NODES))
    r = extract_project(src, tmp_path / "out" / "sub")
    assert r.project_file == tmp_path / "out" / "sub" / "map_linked.json"
    assert (tmp_path / "out" / "sub" / "map_nodes.csv").is_file()


def test_nothing_to_extract(tmp_path):
    src = write(tmp_path / "empty.json", project_obj())
    r = extract_project(src)
    assert r.project_file is None and r.written == []
    assert "nothing to extract" in r.notes[-1] and "holds no data tables" in r.notes[-1]
    assert sorted(p.name for p in tmp_path.iterdir()) == ["empty.json"]


def test_already_linked_nothing_to_extract(tmp_path):
    src = write(tmp_path / "l.json", project_obj(dataSources={"flowData": {"file": "f.csv", "format": "csv"}}))
    r = extract_project(src)
    assert r.project_file is None and r.kept == ["flowData"]
    assert "already linked" in r.notes[-1] and "f.csv" in r.notes[-1]


@pytest.mark.parametrize("content", ["not json", "[1, 2]", json.dumps({"projectName": "x", "flowData": FLOWS})])
def test_not_a_project(tmp_path, content):
    src = tmp_path / "x.json"
    src.write_text(content, encoding="utf-8")
    with pytest.raises(ProjectFormatError, match="not a FlowMapper project file"):
        extract_project(src)
    assert [p.name for p in tmp_path.iterdir()] == ["x.json"]


def test_hybrid_keeps_links(tmp_path):
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "flows.csv").write_text("o,d,v\nA,B,10\nB,A,4\n", encoding="utf-8")
    ds = {"flowData": {"file": "data/flows.csv", "format": "csv", "rows": 2}}
    src = write(tmp_path / "h.json", project_obj(dataSources=ds, pointData=NODES))
    r = extract_project(src)
    assert r.kept == ["flowData"] and [p.name for p in r.data_files] == ["h_nodes.csv"]
    obj = json.loads(r.project_file.read_text(encoding="utf-8"))
    assert list(obj["dataSources"]) == ["flowData", "pointData"]
    assert obj["dataSources"]["flowData"] == ds["flowData"]           # copied unchanged
    p = Project.load(r.project_file)
    assert not p.missing_sources and len(p.flows) == 2 and len(p.nodes) == 2


def test_hybrid_other_folder_notes_links(tmp_path):
    ds = {"flowData": {"file": "flows.csv", "format": "csv"}}
    src = write(tmp_path / "h.json", project_obj(dataSources=ds, pointData=NODES))
    r = extract_project(src, tmp_path / "elsewhere")
    assert any("copied unchanged" in n for n in r.notes)


def test_conflicts(tmp_path):
    src = write(tmp_path / "map.json", project_obj(pointData=NODES, flowData=FLOWS))
    extract_project(src)
    with pytest.raises(FileExistsError) as ei:
        extract_project(src)
    assert "map_linked.json" in str(ei.value) and "map_2" in str(ei.value)
    (tmp_path / "map_nodes.csv").write_text("stale", encoding="utf-8")
    r = extract_project(src, on_exists="replace")
    assert r.stem == "map" and (tmp_path / "map_nodes.csv").read_text(encoding="utf-8").startswith("id,x,y\n")
    r2 = extract_project(src, on_exists="rename")
    assert r2.stem == "map_2" and r2.project_file.name == "map_2_linked.json"
    assert [p.name for p in r2.data_files] == ["map_2_flows.csv", "map_2_nodes.csv"]
    obj = json.loads(r2.project_file.read_text(encoding="utf-8"))
    assert obj["dataSources"]["flowData"]["file"] == "map_2_flows.csv"
    # one file of the set existing is enough to move the whole set on
    (tmp_path / "map_3_nodes.csv").write_text("x", encoding="utf-8")
    assert extract_project(src, on_exists="rename").stem == "map_4"
    with pytest.raises(ValueError):
        extract_project(src, on_exists="bogus")


def test_stem_and_name_rules(tmp_path):
    src = write(tmp_path / "My map (v2).JSON", project_obj(projectName="test project", pointData=NODES))
    r = extract_project(src)
    assert r.stem == "My_map_v2" and r.project_file.name == "My_map_v2_linked.json"
    assert json.loads(r.project_file.read_text(encoding="utf-8"))["projectName"] == "My_map_v2"


def test_cli_extract(tmp_path, capsys):
    src = write(tmp_path / "c.json", project_obj(pointData=NODES, flowData=FLOWS))
    assert cli_main(["extract", str(src), "--out", str(tmp_path / "o")]) == 0
    out = capsys.readouterr().out
    assert "c_linked.json" in out and "c_flows.csv" in out
    assert cli_main(["extract", str(src), "--out", str(tmp_path / "o")]) == 1
    assert cli_main(["extract", str(src), "--out", str(tmp_path / "o"), "--on-exists", "rename"]) == 0
    assert (tmp_path / "o" / "c_2_linked.json").is_file()
    bad = tmp_path / "bad.json"
    bad.write_text("{}", encoding="utf-8")
    assert cli_main(["extract", str(bad)]) == 1
