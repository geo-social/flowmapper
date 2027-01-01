"""The code in the README outside the tutorial runs. (tests/test_tutorial.py runs the tutorial.)"""
import json
import re
from pathlib import Path

import pandas as pd
import pytest

import flowmapper_org as fm

ROOT = Path(__file__).resolve().parents[1]
README = (ROOT / "README.md").read_text(encoding="utf-8")
TEXT = re.sub(r"<!-- tutorial:start.*?<!-- tutorial:end -->", "", README, flags=re.S)


def blocks(kind):
    return re.findall(rf"```{kind}\n([\s\S]*?)```", TEXT)


@pytest.fixture
def folder(tmp_path, monkeypatch):
    data = fm.tutorial_data(tmp_path / "data")
    flows = pd.read_csv(data / "flows_1857_1872.csv").set_axis(["from", "to", "people"], axis=1)
    nodes = pd.read_csv(data / "nodes_1857_1872.csv").dropna(subset="rootsid").astype({"rootsid": int})
    keep = nodes["rootsid"].tolist()[:25]
    flows = flows[flows["from"].isin(keep) & flows["to"].isin(keep)]
    for name in ("flows.csv", "flows_2025.csv"):
        flows.to_csv(tmp_path / name, index=False)
    nodes.to_csv(tmp_path / "nodes.csv", index=False)
    pd.DataFrame({"origin_lon": [1, 2], "origin_lat": [3, 4], "dest_lon": [5, 6], "dest_lat": [7, 8]}).to_csv(tmp_path / "trips.csv", index=False)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("webbrowser.open", lambda url: True)
    return tmp_path


def test_python_code_runs(folder):
    import matplotlib.pyplot as plt
    env = {"fm": fm, "flows": pd.read_csv("flows.csv"), "nodes": pd.read_csv("nodes.csv"), "ax": plt.subplots()[1]}
    env.update(other_flows=env["flows"], other_nodes=env["nodes"])
    code = blocks("python")
    assert len(code) > 12
    for c in code:
        try:
            exec(compile(c, "README.md", "exec"), env)  # noqa: S102 - our own README
        except Exception as e:
            raise AssertionError(f"{type(e).__name__}: {e}\n\n{c}") from e
    plt.close("all")
    assert (folder / "map.html").exists() and (folder / "regions.json").exists()
    with pytest.raises(fm.SpecError) as e:
        env["m"].update({"flows": {"stile": 1}})
    assert f"SpecError: {e.value}" in blocks("text")[0]


def test_specification_in_the_text(folder):
    o = json.loads(blocks("json")[0])
    m = fm.FlowMap.from_spec(o)
    o["$schema"] = json.loads((ROOT / "docs" / "flowmap.schema.json").read_text(encoding="utf-8"))["$id"]
    assert json.loads(m.save("again.spec.json").read_text(encoding="utf-8")) == o


def test_map_commands_run(folder):
    import shlex

    from flowmapper_org.cli import main
    fm.FlowMap("flows.csv", "nodes.csv").save("projectfile.json")
    lines = [x for x in blocks("bash") if "flowmapper-org map" in x][0].splitlines()
    done = 0
    for line in lines:
        args = shlex.split(line, comments=True)
        if args and args[1] in ("map", "options", "templates", "info"):
            assert main(args[1:]) == 0, line
            done += 1
    assert done == 6 and (folder / "map.pdf").exists()


def test_links_to_files_exist():
    links = re.findall(r"\]\(([^)#\s]+)\)", README)
    assert len(links) > 20
    assert [x for x in links if not re.match(r"https?:", x) and not (ROOT / x).exists()] == []
    titles = {re.sub(r"[^a-z0-9 -]", "", t.lower()).replace(" ", "-") for t in re.findall(r"^#+ (.*)$", README, re.M)}
    assert [x for x in re.findall(r"\]\(#([^)]+)\)", README) if x not in titles] == []
