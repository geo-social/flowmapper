"""The functions that take and return tables."""
import pandas as pd
import pytest

import flowmapper_org as fm
from flowmapper_org.tools.expectation import normalize_flows as old_normalize
from flowmapper_org.tools.network import network_node_measures

FLOWS = [{"from": "01", "to": "02", "n": "10"}, {"from": "02", "to": "01", "n": "4"}, {"from": "01", "to": "03", "n": "7"}, {"from": "03", "to": "02", "n": "3"}]
NODES = [{"id": "01", "lon": -93.5, "lat": 41.6, "pop": 100}, {"id": "02", "lon": -87.6, "lat": 41.9, "pop": 250}, {"id": "03", "lon": -95.4, "lat": 29.8, "pop": 50}]


@pytest.fixture(params=["records", "frame", "file"])
def flows(request, tmp_path):
    f = pd.DataFrame(FLOWS)
    if request.param == "file":
        f.to_csv(tmp_path / "f.csv", index=False)
        return tmp_path / "f.csv"
    return f if request.param == "frame" else FLOWS


def test_network_measures(flows):
    m = fm.network_measures(flows)
    assert m.equals(network_node_measures(pd.DataFrame(FLOWS), "from", "to", "n"))
    assert m.set_index("id")["Netflow"].to_dict() == {"01": -13.0, "02": 9.0, "03": 4.0}


def test_normalize_flows(flows):
    d = fm.normalize_flows(flows, model="gravity", nodes=NODES, size="pop")
    o = old_normalize(FLOWS, "from", "to", "n", model="gravity", nodes=NODES, size="pop")
    assert d.equals(o) and d.attrs["stats"]["beta"] == o.attrs["stats"]["beta"]
    assert fm.normalize_flows(flows)["rawvolume"].sum() == 24
    assert len(fm.normalize_flows(flows, include_zero=True)) > 4


def test_flow_pairs(flows):
    p = fm.flow_pairs(flows).set_index(["a", "b"])
    assert p.loc[("01", "02"), ["ab", "ba", "total", "net"]].tolist() == [10, 4, 14, 6]


def test_matrix(tmp_path):
    text = ",A,B\nA,0,7\nB,3,0\n"
    (tmp_path / "m.csv").write_text(text, encoding="utf-8")
    want = [["A", "B", 7], ["B", "A", 3]]
    for m in (text, tmp_path / "m.csv", str(tmp_path / "m.csv"), pd.DataFrame([[0, 7], [3, 0]], index=["A", "B"], columns=["A", "B"])):
        f = fm.matrix_to_flows(m)
        assert list(f.columns) == ["Origin", "Destination", "Volume"] and [list(r) for r in f[f["Volume"] > 0].values] == want
    assert fm.matrix_to_flows(text, rows="destinations").query("Origin == 'A' and Destination == 'B'")["Volume"].item() == 3
    with pytest.raises(ValueError, match="'origins' or 'destinations'"):
        fm.matrix_to_flows(text, rows="row-origin")


def test_coordinates():
    trips = pd.DataFrame({"origin_lon": [-93.5, -93.5, -87.6], "origin_lat": [41.6, 41.6, 41.9], "dest_lon": [-87.6, -87.6, -93.5],
                          "dest_lat": [41.9, 41.9, 41.6], "riders": [2, 3, 4]})
    f, n = fm.coordinates_to_flows(trips, value="riders")
    assert len(n) == 2 and sorted(pd.to_numeric(f.iloc[:, 2])) == [4, 5]
    assert len(fm.coordinates_to_flows(trips, value="riders", combine=False)[0]) == 3
    f, _ = fm.coordinates_to_flows(trips.drop(columns="riders"))
    assert sorted(pd.to_numeric(f.iloc[:, 2])) == [1, 2]                         # every row is one trip
    with pytest.raises(ValueError, match="Name them"):
        fm.coordinates_to_flows(FLOWS)
    other = trips.rename(columns={"origin_lon": "p", "origin_lat": "q", "dest_lon": "r", "dest_lat": "s"})
    assert len(fm.coordinates_to_flows(other, ("p", "q"), ("r", "s"))[1]) == 2


def test_centroids(tmp_path):
    g = {"type": "FeatureCollection", "features": [{"type": "Feature", "properties": {"id": "a"}, "geometry": {
        "type": "Polygon", "coordinates": [[[0, 0], [2, 0], [2, 2], [0, 2], [0, 0]]]}}]}
    c = fm.centroids(g)
    assert c["id"].tolist() == ["a"] and abs(float(c["x"][0]) - 1) < 0.01 and abs(float(c["y"][0]) - 1) < 0.01


def test_wrong_columns_say_which_there_are():
    with pytest.raises(ValueError, match="origin: the flow table has no column 'form'. Did you mean 'from'"):
        fm.network_measures(FLOWS, origin="form")
    with pytest.raises(ValueError, match="size: the node table has no column 'popp'"):
        fm.normalize_flows(FLOWS, nodes=NODES, size="popp")
