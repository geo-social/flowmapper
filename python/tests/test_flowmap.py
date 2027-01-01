"""FlowMap: data in, settings, maps and files out."""
import json
import math
import warnings

import pandas as pd
import pytest

import flowmapper_org as fm
from flowmapper_org.interactive.payload import build_payload
from flowmapper_org.project import Project

NODES = [{"id": "A", "lon": -93.5, "lat": 41.6, "pop": 100, "kind": "x"}, {"id": "B", "lon": -87.6, "lat": 41.9, "pop": 250, "kind": "y"},
         {"id": "C", "lon": -95.4, "lat": 29.8, "pop": 50, "kind": "x"}, {"id": "D", "lon": -104.9, "lat": 39.7, "pop": 75, "kind": "x"}]
FLOWS = [{"from": "A", "to": "B", "n": 10}, {"from": "B", "to": "A", "n": 4}, {"from": "A", "to": "C", "n": 7}, {"from": "C", "to": "B", "n": 3},
         {"from": "B", "to": "D", "n": 1}]
LABELS = {"type": "FeatureCollection", "features": [{"type": "Feature", "properties": {"name": "Here"}, "geometry": {"type": "Point", "coordinates": [-95, 38]}}]}


def square(k, x):
    return {"type": "Feature", "properties": {"code": k}, "geometry": {"type": "Polygon", "coordinates": [[[x, 30], [x + 8, 30], [x + 8, 40], [x, 40], [x, 30]]]}}


REGIONS = {"type": "FeatureCollection", "features": [square("r1", -100), square("r2", -92)]}
VALUES = pd.DataFrame({"code": ["r1", "r2"], "rate": [1.5, -2.5]})


@pytest.fixture(autouse=True)
def old_names_are_not_used_inside():
    with warnings.catch_warnings():
        warnings.simplefilter("error", fm.FlowMapperDeprecationWarning)
        yield


@pytest.fixture
def m():
    return fm.FlowMap(FLOWS, NODES)


@pytest.fixture
def files(tmp_path):
    pd.DataFrame(FLOWS).to_csv(tmp_path / "flows.csv", index=False)
    pd.DataFrame(NODES).to_csv(tmp_path / "nodes.csv", index=False)
    (tmp_path / "regions.geojson").write_text(json.dumps(REGIONS), encoding="utf-8")
    VALUES.to_csv(tmp_path / "values.csv", index=False)
    return tmp_path


def payload(m):
    p = build_payload(m.project)
    p.pop("id", None)
    return json.loads(json.dumps(p, default=str))


# ------------------------------------------------------------------ data
def test_columns_are_found(m):
    s = m.to_spec(full=True)
    assert [s["flows"][k] for k in ("origin", "destination", "value")] == ["from", "to", "n"]
    assert [s["nodes"][k] for k in ("id", "longitude", "latitude")] == ["id", "lon", "lat"]
    assert repr(m) == "FlowMap(5 flows, 4 nodes)"


def test_columns_can_be_named():
    f = [{"p": "A", "q": "B", "r": 1, "s": 9}]
    m = fm.FlowMap(f, NODES, flows_origin="q", flows_destination="p", flows_value="s")
    assert m.shown_flows().values.tolist() == [["B", "A", 9]]
    with pytest.raises(fm.SpecError, match="no column 'z'"):
        fm.FlowMap(f, NODES, flows_origin="z")


def test_same_map_from_every_kind_of_table(m, files):
    frames = fm.FlowMap(pd.DataFrame(FLOWS), pd.DataFrame(NODES))
    paths = fm.FlowMap(files / "flows.csv", nodes=str(files / "nodes.csv"))
    assert payload(m)["flows"] == payload(frames)["flows"] == payload(paths)["flows"]


def test_points_of_a_geodataframe():
    shapely = pytest.importorskip("shapely.geometry")

    class GeoDataFrame(pd.DataFrame):   # geopandas is not needed for the test
        crs = None

        @property
        def _constructor(self):
            return pd.DataFrame

        @property
        def geometry(self):
            return type("GeoSeries", (), {"name": "geometry", "x": pd.Series([p.x for p in self["geometry"]]), "y": pd.Series([p.y for p in self["geometry"]])})
    g = GeoDataFrame({"id": ["A", "B"], "geometry": [shapely.Point(-93.5, 41.6), shapely.Point(-87.6, 41.9)]})
    n = fm.FlowMap(FLOWS[:2], g).nodes
    assert n.shape[0] == 2 and -93.5 in n.select_dtypes("number").values


def test_tables_have_numbers_and_codes_stay_text():
    m = fm.FlowMap([{"o": "01", "d": "10", "v": "1,200"}], [{"id": "01", "x": "1", "y": "2", "fips": "007"}, {"id": "10", "x": "3", "y": "4", "fips": "008"}])
    assert m.flows.iloc[0].tolist() == ["01", "10", 1200.0]
    assert m.nodes.iloc[0].tolist() == ["01", 1, 2, "007"]
    t = m.flows                                                              # a copy: the map does not change
    t["v"] = 5
    assert m.flows["v"][0] == 1200


def test_trips_need_no_nodes():
    m = fm.FlowMap([{"origin_lon": 1, "origin_lat": 2, "dest_lon": 3, "dest_lat": 4}])
    assert len(m.nodes) == 2 and any("coordinates" in n for n in m.notices)


def test_data_errors(tmp_path):
    with pytest.raises(FileNotFoundError, match="flows: there is no file 'nope.csv'"):
        fm.FlowMap("nope.csv", NODES)
    with pytest.raises(FileNotFoundError, match="built-in regions: .*us-states"):
        fm.FlowMap(regions="us-state")
    with pytest.raises(fm.SpecError, match="nodes: a flow map needs"):
        fm.FlowMap(FLOWS)
    with pytest.raises(TypeError, match="flows: give a file"):
        fm.FlowMap(3, NODES)
    with pytest.raises(TypeError, match="regions: give a file"):
        fm.FlowMap(regions=[1])


def test_shown_flows_and_measures(m):
    m.update(flows_top=2)
    assert m.shown_flows()["value"].tolist() == [10, 7]
    m.update(flows_top=100, flows_type="undirected")
    f = m.shown_flows()
    assert f.iloc[0][["value", "total"]].tolist() == [14, 14] and {f.iloc[0]["forward"], f.iloc[0]["back"]} == {10, 4}
    assert m.node_measures().set_index("id").loc["B", "Inflow"] == 13
    assert len(m.flow_pairs()) == 4
    with pytest.raises(ValueError, match="no flow table"):
        fm.FlowMap().node_measures()


# ------------------------------------------------------------------ settings
def test_update_changes_all_or_nothing(m):
    before = m.to_spec(full=True)
    for bad in ({"flows": {"top": 5, "stile": 1}}, {"flows": {"top": 5}, "map": {"title": {"size": "big"}}}):
        with pytest.raises(fm.SpecError):
            m.update(bad)
        assert m.to_spec(full=True) == before
    with pytest.raises(fm.SpecError, match="flows.stile.*style") as e:
        m.update({"flows": {"stile": 1}, "nodes": {"opacity": 7}})
    assert len(e.value.errors) == 2                                          # all mistakes at once
    with pytest.raises(fm.SpecError, match="with_data"):
        m.update(flows=FLOWS)


def test_dictionary_keywords_and_dots_do_the_same():
    a, b, c = (fm.FlowMap(FLOWS, NODES) for _ in range(3))
    a.update({"flows": {"style": "swept arrow", "color": {"scheme": "Reds", "reverse": True}}})
    b.update(flows_style="Swept Arrow", flows_color_scheme="reds", flows_color_reverse=True)
    c.update({"flows.style": "swept-arrow", "flows.color": {"scheme": "Reds"}, "flows.color.reverse": True})
    assert a.to_spec() == b.to_spec() == c.to_spec()


def test_copy_is_independent(m):
    c = m.copy().update(flows_top=1, name="copy")
    assert (m.to_spec(full=True)["flows"]["top"], m.name) == (100, "flowmapper project") and c.name == "copy" and len(c.shown_flows()) == 1


def test_with_data_keeps_the_design(m):
    m.update(flows_style="tapered", nodes_size_by="pop", map_title="T")
    n = m.with_data(flows=pd.DataFrame(FLOWS).rename(columns={"n": "moves"})[:2])
    assert n.shown_flows()["value"].tolist() == [10, 4]
    s = n.to_spec(data=False)
    assert s["flows"]["style"] == "tapered" and s["map"]["title"] == "T" and s["nodes"]["size"] == "pop"
    assert len(m.flows) == 5
    with pytest.raises(fm.SpecError, match="no column 'pop'"):
        m.with_data(nodes=pd.DataFrame(NODES).drop(columns="pop"))


def test_data_can_be_added_later(m):
    r = fm.FlowMap(regions=REGIONS, region_table=VALUES, regions_color="RdBu", regions_color_by="rate")
    assert "2 regions" in repr(r)
    f = r.with_data(flows=FLOWS, nodes=NODES, nodes_size_by="pop")
    assert len(f.flows) == 5 and f.to_spec(data=False)["regions"] == r.to_spec(data=False)["regions"]


def test_regions_and_labels(files):
    m = fm.FlowMap(files / "flows.csv", files / "nodes.csv", regions=files / "regions.geojson", region_table=files / "values.csv", labels=LABELS)
    m.update({"regions": {"color": {"by": "rate", "scheme": "RdBu"}}, "labels": {"show": True}})
    p = payload(m)
    fills = {s["fill"] for s in p["regions"]["styles"]} if isinstance(p.get("regions"), dict) and "styles" in p["regions"] else None
    assert m.region_table["rate"].tolist() == [1.5, -2.5] and len(m.regions["features"]) == 2 and (fills is None or len(fills) == 2)
    assert "Here" in json.dumps(p)


def test_categories(m):
    m.update(nodes_color_by="kind")
    assert m.project.node_settings["cfMethod"] == "Categorical"
    assert fm.FlowMap.from_spec(m.to_spec()).to_spec() == m.to_spec()


# ------------------------------------------------------------------ files
def test_specification_is_plain_json_and_round_trips(m, files):
    m.update(template="Rivers", flows_top=3, map_title="Zürich", flows_halo=True, map_size=(500, 400))
    spec = m.to_spec()
    assert json.loads(json.dumps(spec)) == spec
    again = fm.FlowMap.from_spec(spec)
    assert again.to_spec() == spec and payload(again) == payload(m)
    linked = fm.FlowMap(files / "flows.csv", files / "nodes.csv", template="Rivers")
    linked.save(files / "map.spec.json")
    d = json.loads((files / "map.spec.json").read_text(encoding="utf-8"))
    assert d["data"] == {"flows": "flows.csv", "nodes": "nodes.csv"} and d["$schema"].endswith("flowmap.schema.json")
    assert payload(fm.FlowMap.load(files / "map.spec.json")) == payload(linked)
    assert fm.FlowMap.from_spec({"flows": {"top": 1}}, flows=FLOWS, nodes=NODES).shown_flows()["value"].tolist() == [10]
    with pytest.raises(fm.SpecError, match="data.flow: unknown. Did you mean 'flows'"):
        fm.FlowMap.from_spec({"data": {"flow": "x"}})


def test_changed_tables_are_written_in_full(files):
    m = fm.FlowMap(files / "flows.csv", files / "nodes.csv").with_data(flows=FLOWS[:1])
    d = m.to_spec()["data"]
    assert d["flows"] == {"values": FLOWS[:1]} and str(d["nodes"]).endswith("nodes.csv")


@pytest.mark.parametrize("name", ["m.html", "m.png", "m.jpg", "m.tif", "m.svg", "m.pdf", "m.json", "m.spec.json", "sub/m.fmtemplate.json"])
def test_save(m, tmp_path, name):
    out = m.save(tmp_path / name)
    assert out == tmp_path / name and out.stat().st_size > 100


def test_save_image_size_and_settings_for_one_file(m, tmp_path):
    from PIL import Image
    f = m.save(tmp_path / "a.png", size=(600, 400), dpi=96, flows_top=1, title="Only here")
    assert Image.open(f).size == (600, 400)
    assert Image.open(m.save(tmp_path / "b.png", size=(600, 400))).size == (1200, 800)
    assert m.to_spec(data=False) == {}                                         # the map itself did not change


def test_save_project(m, files):
    m = fm.FlowMap(files / "flows.csv", files / "nodes.csv", map_title="T", name="N")
    o = json.loads(m.save(files / "p.json").read_text(encoding="utf-8"))
    assert o["projectName"] == "N" and len(o["flowData"]) == 5
    assert payload(fm.FlowMap.load(files / "p.json")) == payload(m)
    link = m.save(files / "l.json", linked=True)
    assert link.stat().st_size < 20_000 and len(fm.FlowMap.load(link).flows) == 5
    (files / "flows.csv").unlink()
    with pytest.warns(UserWarning, match="flows.csv"):
        part = fm.FlowMap.load(link)
    assert part.flows is None
    with pytest.raises(fm.MissingDataError, match="with_data"):
        fm.FlowMap.load(link, missing="error")
    with pytest.warns(UserWarning, match="not in the saved project; give it with with_data"):
        part.save(files / "r.json")
    assert len(part.with_data(flows=FLOWS[:2]).flows) == 2
    m.update(flows_halo=True, map_extent=(-100, 25, -80, 45)).save(files / "q.json")
    assert any("does not keep flows.halo, map.extent" in n for n in m.notices)   # not settings of FlowMapper.org


def test_file_names(m, tmp_path):
    with pytest.raises(ValueError, match="the ending of the file name"):
        m.save(tmp_path / "map.docx")
    (tmp_path / "t.csv").write_text("a,b\n1,2\n", encoding="utf-8")
    with pytest.raises(ValueError, match="could not be read as JSON"):
        fm.FlowMap.load(tmp_path / "t.csv")


# ------------------------------------------------------------------ the same as with the old interface
def test_same_as_a_project_written_in_the_old_way(m):
    p = Project.from_data(NODES, FLOWS, node_value="__fm:grossflow")
    p.flow_settings.update(flowStyleName="strtHfArw", cfMethod="NaturalBreak", clsNum=3, numTopFlows=4)
    p.node_settings.update(radiusMin=3, radiusMax=14, fillOpacity=30)
    p.basemap_settings.update(ifAddTitle=True, title="Moves")
    m.update({"flows": {"style": "straight half arrow", "classes": {"method": "natural breaks", "count": 3}, "top": 4},
              "nodes": {"size": {"by": "gross flow", "range": [3, 14]}, "opacity": 0.3}, "map": {"title": "Moves"}})
    assert payload(m) == payload(fm.FlowMap.from_project(p))


# ------------------------------------------------------------------ drawing
def test_draw_in_given_axes(m):
    import matplotlib.pyplot as plt
    fig, axes = plt.subplots(1, 2)
    r = m.draw(ax=axes[1])
    assert r.ax is axes[1]
    plt.close(fig)


def test_draw_size(m):
    r = m.draw(size=(900, 600), dpi=100, dark=True)
    assert [math.isclose(a, b) for a, b in zip(r.fig.get_size_inches() * 96, (900, 600))] == [True, True]


def test_notebook_shows_a_picture_without_anywidget(m, monkeypatch):
    monkeypatch.setattr("flowmapper_org.interactive.anywidget_available", lambda: False)
    data, _ = m._repr_mimebundle_()
    assert data["image/png"][:4] == b"\x89PNG"


def test_widget_follows_the_map(m):
    pytest.importorskip("anywidget")
    w = m.widget()
    before = w._payload if hasattr(w, "_payload") else w.payload
    m.update(flows_top=1, map_title="New")
    after = w._payload if hasattr(w, "_payload") else w.payload
    assert before != after and "New" in json.dumps(after, default=str)


def test_communities(m):
    r = m.communities("leiden", seed=1)
    assert isinstance(r.to_map(), fm.FlowMap)


def test_arrange_lines(m):
    assert m.update(flows_type="net").arrange_lines() is m and m.project.flow_settings["lineCurves"]


# ------------------------------------------------------------------ columns that do not fit together by their names
CODES = [{"from": "Iowa", "to": "Illinois", "code a": "A", "code b": "B", "year": 2020, "people": 30},
         {"from": "Illinois", "to": "Iowa", "code a": "B", "code b": "A", "year": 2020, "people": 20}]


def test_columns_are_matched_by_what_is_in_them():
    places = [{"id": "A", "lon": -93.5, "lat": 41.6}, {"id": "B", "lon": -87.6, "lat": 41.9}]
    m = fm.FlowMap(CODES, places)
    assert m.shown_flows().values.tolist() == [["A", "B", 30], ["B", "A", 20]]
    assert any("'code a' and 'code b'" in n and "'people'" in n for n in m.notices)
    assert not any("matched" in n for n in fm.FlowMap(FLOWS, NODES).notices)          # nothing to correct
    named = fm.FlowMap(CODES, places, flows_value="year")
    assert named.shown_flows().iloc[:, 2].tolist() == [2020, 2020]


def test_tables_without_a_common_place():
    with pytest.raises(fm.SpecError, match="do not match.*flows_origin=.*nodes_id="):
        fm.FlowMap([{"origin": "Mars", "destination": "Venus", "value": 1}], NODES)


# ------------------------------------------------------------------ settings as a dictionary, everywhere
def test_dictionaries_and_keywords_are_equal(files):
    spec = {"flows": {"top": 1}, "map": {"size": (500, 400)}}
    assert fm.FlowMap(FLOWS, NODES, spec=spec).to_spec() == fm.FlowMap(FLOWS, NODES, flows_top=1, map_size=(500, 400)).to_spec()
    m = fm.FlowMap(FLOWS, NODES)
    a, b = m.draw(spec), m.draw(flows_top=1, size=(500, 400))
    assert (a.width, a.height, len(a.flows)) == (b.width, b.height, len(b.flows)) == (500, 400, 1)
    assert repr(a).startswith("<flow map, 500 x 400 pixels: 1 flows")
    a.close(), b.close()
    assert m.to_html(spec) == m.to_html(flows_top=1, size=(500, 400)) != m.to_html()
    m.save(files / "a.spec.json", spec)
    assert fm.FlowMap.load(files / "a.spec.json").get("flows.top") == 1
    assert m.get("flows.top") != 1                                                     # only for that output
    from matplotlib.figure import Figure
    with pytest.raises(TypeError, match="dictionary"):
        m.draw(Figure().add_subplot())


def test_hints_name_what_was_typed(m):
    with pytest.raises(fm.SpecError) as e:
        m.draw(width=900)
    assert str(e.value).startswith("width: unknown setting") and "'size'" in str(e.value)


def test_get(m):
    m.update(flows_classes=5, flows_color="Reds")
    assert m.get("flows.classes.count") == m.get("flows_classes_count") == 5
    assert m.get("flows.classes") == {"method": "quantile", "count": 5, "breaks": None}
    assert m.get("flows")["color"]["scheme"] == "Reds"
    with pytest.raises(fm.SpecError, match="Did you mean 'flows.style'"):
        m.get("flows.stile")


def test_light_page_with_a_dark_base_map(m):
    from matplotlib.colors import to_hex

    def page(x):
        r = x.draw()
        r.close()
        return to_hex(r.fig.get_facecolor())
    m.update(map_basemap="dark gray")
    dark = page(m)
    assert dark != "#ffffff" and "dark" not in m.to_spec(full=True)["map"]
    m.update(map_dark=False)
    assert page(m) == "#ffffff" and m.to_spec()["map"]["dark"] is False
    again = fm.FlowMap(FLOWS, NODES, spec=m.to_spec(data=False))
    assert again.get("map.dark") is False
    m.update(template="Night lights")
    assert page(m) != "#ffffff"


def test_custom_scheme_is_written_with_its_colors(m):
    m.update(flows_color=["#aaccee", "#113355"])
    c = m.to_spec()["flows"]["color"]
    assert c == ["#aaccee", "#113355"] or c["range"] == ["#aaccee", "#113355"]


def test_widget_keeps_its_height(m):
    pytest.importorskip("anywidget")
    w = m.widget(height=650)
    assert w.payload["height"] == "650px"
    m.update(flows_top=1)
    assert w.payload["height"] == "650px"


def test_membership_has_numbers(m):
    r = m.communities()
    assert pd.api.types.is_numeric_dtype(r.membership["pop"]) and repr(r).startswith("<")
