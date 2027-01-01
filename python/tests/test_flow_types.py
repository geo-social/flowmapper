"""Undirected and net flows: pairing, line layout, static and interactive maps, project files and command line.

The calculations are compared with the web app in ``tests/parity/test_flow_types_parity.py``.
"""
from __future__ import annotations

import json
import math

import matplotlib

matplotlib.use("Agg")

import pandas as pd  # noqa: E402
import pytest  # noqa: E402

import flowmapper_org as fm  # noqa: E402
from flowmapper_org import Project, arrange_flows, pair_table, render_map  # noqa: E402
from flowmapper_org.cli import main  # noqa: E402
from flowmapper_org.flow_layout import LineLayout, line_layout, too_many_lines  # noqa: E402
from flowmapper_org.interactive.payload import build_payload  # noqa: E402
from flowmapper_org.measures import prepare_map_data  # noqa: E402

PLACES = [("A", -100.0, 40.0), ("B", -90.0, 42.0), ("C", -95.0, 33.0), ("D", -82.0, 38.0), ("E", -95.0, 40.9)]
FLOWS = [("A", "B", 100), ("B", "A", 60), ("A", "C", 30), ("C", "B", 20), ("B", "C", 20), ("A", "D", 50), ("D", "A", 5)]


def project(flows=FLOWS, **settings) -> Project:
    p = Project.from_data(pd.DataFrame(PLACES, columns=["id", "lon", "lat"]),
                          pd.DataFrame(flows, columns=["origin", "destination", "volume"]),
                          node_id="id", x="lon", y="lat", origin="origin", destination="destination", volume="volume")
    p.basemap_settings["projection"] = "abEqAreaUS"
    for k, v in settings.items():
        p.flow_settings[k] = v
    return p


# ------------------------------------------------------------------ pairs
def test_pair_table():
    t = pair_table(pd.DataFrame(FLOWS, columns=["o", "d", "v"]), "o", "d", "v")
    assert list(t.columns) == ["a", "b", "ab", "ba", "total", "net", "imbalance", "once"]
    ab = t.set_index(["a", "b"]).loc[("A", "B")]
    assert (ab["ab"], ab["ba"], ab["total"], ab["net"]) == (100, 60, 160, 40)
    assert ab["imbalance"] == pytest.approx(0.25)
    ac = t.set_index(["a", "b"]).loc[("A", "C")]           # only one direction in the file
    assert ac["ab"] == 30 and math.isnan(ac["ba"]) and math.isnan(ac["imbalance"])
    with pytest.raises(ValueError, match="not a column"):
        pair_table(pd.DataFrame(FLOWS, columns=["o", "d", "v"]), "o", "d", "volume")
    with pytest.raises(ValueError, match="pair_rows"):
        pair_table(pd.DataFrame(FLOWS, columns=["o", "d", "v"]), "o", "d", "v", pair_rows="twice")


def test_pair_table_of_an_undirected_file():
    """Every pair is listed twice with the same value: an undirected file, counted once."""
    rows = [(a, b, v) for a, b, v in [("A", "B", 9), ("A", "C", 4), ("B", "D", 7)] for a, b in ((a, b), (b, a))]
    df = pd.DataFrame(rows, columns=["o", "d", "v"])
    assert pair_table(df, "o", "d", "v")["total"].tolist() == [9, 4, 7]
    assert pair_table(df, "o", "d", "v", pair_rows="sum")["total"].tolist() == [18, 8, 14]


# ------------------------------------------------------------------ maps
def test_undirected_and_net_map_data():
    md = prepare_map_data(project(flowDirection="undirected"))
    assert md.flow_type.type == "undirected"
    assert sorted(md.flows["volume"]) == [30, 40, 55, 160]
    md = prepare_map_data(project(flowDirection="net"))
    net = {(r.source, r.target): r.volume for r in md.flows.itertuples()}
    assert net == {("A", "B"): 40, ("A", "C"): 30, ("A", "D"): 45}      # B-C is balanced: no net flow
    assert md.flow_type.type == "net"


def test_directed_is_the_default():
    p = project()
    assert p.flow_settings["flowDirection"] == "directed"
    r = render_map(p, width=500, height=400)
    assert [f.style for f in r.flows] == ["nyt"] * len(r.flows) and len(r.flows) == 7


@pytest.mark.parametrize("flow_type,n,first", [("undirected", 4, "Both directions added"),
                                               ("net", 3, "Net flow, toward the larger receiver")])
def test_rendered_map(flow_type, n, first):
    r = render_map(project(legendShare=True), flow_type=flow_type, width=700, height=500)
    assert len(r.flows) == n and all(f.path is not None for f in r.flows)
    assert {f.style for f in r.flows} == ({"undirected"} if flow_type == "undirected" else {"nyt"})


@pytest.mark.parametrize("layout", ["auto", "uniform", "straight", "bundled"])
@pytest.mark.parametrize("flow_type", ["undirected", "net"])
def test_every_line_layout(flow_type, layout, tmp_path):
    p = project(flowDirection=flow_type, flowLayout=layout)
    r = render_map(p, width=600, height=450)
    assert len(r.flows) == (4 if flow_type == "undirected" else 3)
    out = fm.save_map(p, tmp_path / "m.svg", width=600, height=450)
    assert out.stat().st_size > 1000


def test_legend_of_the_map():
    from flowmapper_org.render.core import compute_styles
    p = project(flowDirection="undirected", flowColorBy="imbalance", legendShare=True, numTopFlows=3)
    lg = compute_styles(p, prepare_map_data(p), [], False, [])["flows"].legend
    assert lg.subtitle == "Both directions added"
    assert lg.color_title == "Imbalance (net ÷ total)"
    assert [e.label for e in lg.color_entries] == ["under 5%", "5% to 15%", "15% to 30%", "30% and more"]
    assert lg.notes == ["Top 3 of 4 pairs: 89.5% of the total"]
    p.flow_settings["legendShare"] = False
    assert compute_styles(p, prepare_map_data(p), [], False, [])["flows"].legend.notes == []


def test_balanced_flows_have_no_net_map():
    flows = [("A", "B", 5), ("B", "A", 5), ("A", "C", 8), ("C", "A", 8)]
    md = prepare_map_data(project(flows, flowDirection="net"))
    assert md.flow_type.type != "net" and md.notices          # drawn another way, and the notice says so


# ------------------------------------------------------------------ line layout
def test_arranged_lines_are_saved_and_used(tmp_path):
    p = project(flowDirection="undirected")
    lay = arrange_flows(p)
    assert lay.status == "arranged" and len(p.flow_settings["lineCurves"]) == 4
    p.save(tmp_path / "p.json")
    q = Project.load(tmp_path / "p.json")
    assert q.flow_settings["lineCurves"] == lay.line_curves()
    from flowmapper_org.render.core import compute_styles
    md = prepare_map_data(q)
    st = compute_styles(q, md, [], False, [])
    again = line_layout(md, st["flows"], st["nodes"], q, "abEqAreaUS", arrange=False)
    assert again.status == "saved" and again.bends == lay.bends


def test_arrange_flows_explains_what_it_cannot_do():
    with pytest.raises(ValueError, match="directed"):
        arrange_flows(project())
    with pytest.raises(ValueError, match="auto"):
        arrange_flows(project(flowDirection="net", flowLayout="straight"))
    assert "arrange_flows(project)" in too_many_lines(300) and "fewer" in too_many_lines(501)


def test_line_avoids_a_place_on_its_way():
    """E is on the straight line from A to B: the arranged line goes around it."""
    p = project([("A", "B", 10), ("E", "C", 5)], flowDirection="undirected")
    p.flow_settings["flowLayout"] = "auto"
    along, across = arrange_flows(p).bends[("A", "B")]
    assert abs(across) > 0.02


def test_bend_without_layout_does_not_depend_on_the_order():
    lay = LineLayout("uniform")
    a = lay.bend("A", "B", "undirected", 100, 20)
    b = lay.bend("B", "A", "undirected", -100, -20)
    assert a[1] == -b[1] != 0                                # the same side of the map


# ------------------------------------------------------------------ interactive map
def test_payload_of_undirected_flows():
    pl = build_payload(project(), flow_type="undirected", color_by="imbalance", line_style="plain")
    json.dumps(pl, allow_nan=False)
    fl = pl["flows"]
    assert (pl["flow_type"], pl["line_style"], pl["line_layout"]) == ("undirected", "plain", "auto")
    assert len(fl["bend"]) == len(fl["ab"]) == len(fl["ba"]) == len(fl["total"]) == len(fl["once"]) == len(fl["o"]) == 4
    assert all(len(b) == 2 for b in fl["bend"])
    k = [(s, t) for s, t in zip(fl["source"], fl["target"])].index(("A", "C"))
    assert (fl["ab"][k], fl["ba"][k], fl["total"][k]) == (30, None, 30)
    lg = pl["legends"][0]
    assert lg["subtitle"] == "Both directions added" and lg["color_title"] and len(lg["color_entries"]) == 5


def test_payload_of_directed_flows_is_unchanged():
    pl = build_payload(project())
    assert pl["flow_type"] == "directed" and pl["line_layout"] is None
    assert not {"ab", "ba", "total", "once", "bend"} & set(pl["flows"]) and pl["nodes"]["total"] == []


def test_payload_of_an_undirected_file_has_node_totals():
    rows = [(a, b, v) for a, b, v in [("A", "B", 9), ("A", "C", 4), ("B", "D", 7)] for a, b in ((a, b), (b, a))]
    n = build_payload(project(rows), flow_type="undirected")["nodes"]
    assert dict(zip(n["id"], n["total"])) == {"A": 13, "B": 16, "C": 4, "D": 7}


def test_payload_bundles_by_line_layout():
    assert build_payload(project(), flow_type="undirected", line_layout="bundled")["bundles"]
    assert build_payload(project(), flow_type="undirected", bundle=True)["bundles"] is None   # the check box is for directed flows


@pytest.mark.parametrize("option", ["flow_type", "line_layout", "line_style", "color_by", "pair_rows"])
def test_unknown_choice_is_an_error(option):
    with pytest.raises(ValueError, match=f"unknown {option}"):
        build_payload(project(), **{option: "nonsense"})


# ------------------------------------------------------------------ command line
def test_command_line(tmp_path, capsys):
    p = project()
    p.save(tmp_path / "p.json")
    main(["render", str(tmp_path / "p.json"), "-o", str(tmp_path / "m.png"), "--flow-type", "undirected", "--line-style",
          "plain", "--color-by", "imbalance", "--no-legend-share", "--arrange", "--width", "500", "--height", "400"])
    assert (tmp_path / "m.png").stat().st_size > 1000
    p.nodes.to_csv(tmp_path / "n.csv", index=False)
    p.flows.to_csv(tmp_path / "f.csv", index=False)
    assert main(["convert", "--nodes", str(tmp_path / "n.csv"), "--flows", str(tmp_path / "f.csv"), "--flow-type", "net",
                 "--line-layout", "straight", "-o", str(tmp_path / "c.json")]) == 0
    fs = Project.load(tmp_path / "c.json").flow_settings
    assert (fs["flowDirection"], fs["flowLayout"]) == ("net", "straight")
    capsys.readouterr()
    assert main(["info", str(tmp_path / "c.json")]) == 0
    assert "flowDirection=net" in capsys.readouterr().out
    assert main(["tools", "pairs", str(tmp_path / "f.csv")]) == 0
    assert capsys.readouterr().out.splitlines()[0] == "a,b,ab,ba,total,net,imbalance,once"


def test_former_name_of_drawing_order():
    assert render_map(project(), drawing_order="flows", width=300, height=300).drawing_order == "flows"
    assert render_map(project(), drawing_order_="flows", width=300, height=300).drawing_order == "flows"
