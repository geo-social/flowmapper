"""The tutorial of the README (the PyPI page): its code runs, and gives the project and the numbers of the video."""
import json
import re
from pathlib import Path

import pytest

import flowmapper_org as fm
from flowmapper_org.tutorial import TUTORIAL_FILES

ROOT = Path(__file__).resolve().parents[1]
gen = pytest.importorskip("devtools.gen_tutorial")
TEXT = (ROOT / "README.md").read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def tutorial(tmp_path_factory):
    folder = tmp_path_factory.mktemp("tutorial")
    return gen.run(folder, TEXT), folder


def test_writes_the_maps_and_the_project(tutorial):
    env, folder = tutorial
    figures = [name for kind, name in gen.parts(TEXT) if kind == "figure"]
    assert figures == ["regions.png", "raw_flows.png", "normalized_flows.png"]
    for f in [*figures, "family_tree_1857_1872.html", "family_tree_1857_1872.json", "family_tree_1857_1872.pdf"]:
        assert (folder / f).stat().st_size > 10_000, f
    for f in figures:
        assert (ROOT / "docs" / "examples" / f"tutorial_{f}").is_file()
    again = fm.FlowMap.load(folder / "family_tree_1857_1872.json")
    assert len(again.flows) == 1229 and again.notices == []


def test_same_settings_as_the_project_saved_in_the_video(tutorial):
    video = json.loads((ROOT / "tests" / "fixtures" / "tutorial_video_settings.json").read_text(encoding="utf-8"))
    saved = json.loads((tutorial[1] / "family_tree_1857_1872.json").read_text(encoding="utf-8"))
    video["viewSettings"].pop("northArrow")   # the page always writes it; the map has no north arrow
    for block, settings in video.items():
        for key, value in settings.items():
            if block == "pointMapFileSettings" and key in ("maxCustomColor", "noAttrFillColor"):
                continue                          # no effect: these circles have one color and an attribute
            if key == "symbology":                # the video was recorded before the two settings of undirected flows
                value = {**value, "endWidth": 0.15, "taperLength": 0.25}
                assert saved[block].get(key) == value
                continue
            assert str(saved[block].get(key)) == str(value), (block, key)


def test_node_measures_in_the_table(tutorial):
    m = tutorial[0]["measures"].set_index("id")
    rows = re.findall(r"^\| [A-Z][\w ]+ \((\d+)\) \| (.+) \|$", TEXT, re.M)
    assert len(rows) == 6
    for state, cells in rows:
        shown = [float(c.replace(",", "").replace("−", "-")) for c in cells.split(" | ")]
        real = m.loc[state, ["Inflow", "Outflow", "Netflow", "TotalFlow", "NetflowRatio"]]
        assert shown == [round(v, 2 if c == "NetflowRatio" else 0) for c, v in real.items()], state


def test_numbers_in_the_text(tutorial):
    env = tutorial[0]
    s, n = env["stats"], env["normalized"]
    output = [t for kind, t in gen.parts(TEXT) if kind == "output"]
    assert output == [f"distance exponent: {s['beta']:.2f}\noverlap with the observed flows: {s['cpc']:.2f}\n"
                      f"places without coordinates, left out: {s['missing_nodes']}"]
    pairs = fm.normalize_flows(env["flows"], model="gravity_doubly", nodes=env["nodes"], include_zero=True)
    near = pairs["distance_km"] < 1000
    assert round(pairs["rawvolume"][near].sum() / pairs["rawvolume"].sum(), 2) == 0.82 and round(near.mean(), 2) == 0.30
    flow = n.set_index(["origin", "destination"])
    assert flow.loc[("117", "129"), "rawvolume"] == 2704 and flow.loc[("117", "129"), "modularity"] < 0
    assert n.nlargest(3, "rawvolume")["destination"].iloc[2] == "129"          # third largest raw flow
    assert 950 < flow.loc[("117", "120"), "modularity"] < 1000
    assert list(env["to_kansas"].nlargest(3, "modularity")["origin"]) == ["117", "118", "139"]
    raw = {(o, d): v for o, d, v in zip(n["origin"], n["destination"], n["rawvolume"])}
    assert [raw["117", "119"], raw["117", "120"], raw["139", "119"], raw["139", "120"]] == [2816, 1618, 1919, 563]


def test_notebook_has_the_text_of_the_readme():
    nb = json.loads(gen.NOTEBOOK.read_text(encoding="utf-8"))
    assert [(c["cell_type"], "".join(c["source"])) for c in nb["cells"]] == gen.cells(TEXT)
    assert all(c["outputs"] == [] or c["outputs"][0]["output_type"] != "error" for c in nb["cells"] if c["cell_type"] == "code")


def test_tutorial_data_keeps_files_that_are_there(tmp_path):
    d = fm.tutorial_data(tmp_path / "a" / "b")
    assert sorted(f.name for f in d.iterdir()) == sorted(TUTORIAL_FILES)
    (d / "nodes_1857_1872.csv").write_text("mine", encoding="utf-8")
    assert fm.tutorial_data(d) == d and (d / "nodes_1857_1872.csv").read_text(encoding="utf-8") == "mine"
