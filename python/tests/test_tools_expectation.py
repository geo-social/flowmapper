"""Unit tests: Normalize Flows with the expectation models of FlowMapper.org 2.4."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from flowmapper_org.tools import EXPECTATION_MODELS, normalize_flows
from flowmapper_org.tools.expectation import MAX_DISTANCE_NODES, columns_to_csv
from flowmapper_org.tools.fields import flow_fields_or_guess

FLOWS = [{"o": "A", "d": "B", "v": "10"}, {"o": "B", "d": "A", "v": "4"}, {"o": "A", "d": "C", "v": "6"},
         {"o": "C", "d": "B", "v": "2"}, {"o": "A", "d": "A", "v": "50"}, {"o": "C", "d": "A", "v": "0"}]
DEN = 22 - 124 / 22


@pytest.fixture(scope="module")
def case():
    rng = np.random.default_rng(4)
    n = 20
    nodes = pd.DataFrame({"id": [f"n{i}" for i in range(n)], "lon": rng.uniform(-100, -80, n),
                          "lat": rng.uniform(30, 45, n), "pop": rng.integers(100, 9000, n)})
    A = rng.poisson(8, (n, n))
    o, d = np.nonzero(A * ~np.eye(n, dtype=bool))
    return pd.DataFrame({"o": nodes.id.to_numpy()[o], "d": nodes.id.to_numpy()[d], "v": A[o, d]}), nodes


def test_adjusted_flow_hand_computed():
    df = normalize_flows(FLOWS)
    assert list(zip(df.origin, df.destination)) == [("A", "B"), ("A", "C"), ("B", "A"), ("C", "B")]
    assert df.expectation.tolist() == pytest.approx([16 * 12 / DEN, 16 * 6 / DEN, 16 / DEN, 24 / DEN])
    assert df.modularity.tolist() == pytest.approx((df.rawvolume - df.expectation).tolist())
    assert df.ratio.tolist() == pytest.approx((df.rawvolume / df.expectation).tolist())
    s = df.attrs["stats"]
    assert (s["within"], s["zero"], s["observed"], s["nodes"]) == (1, 1, 22, 3)
    assert s["expected"] == pytest.approx(22)


def test_configuration_model():
    assert normalize_flows(FLOWS, model="configuration").expectation.tolist() == pytest.approx(
        [16 * 12 / 22, 16 * 6 / 22, 16 / 22, 24 / 22])


def test_repeated_pairs_ids_and_bad_rows():
    df = normalize_flows([{"o": "06", "d": "A", "v": "1,000"}, {"o": "06", "d": "A", "v": 5}, {"o": "A", "d": "06", "v": -1},
                          {"o": "", "d": "A", "v": 3}, {"o": "A", "d": "B", "v": "x"}, {"o": "A", "d": "06", "v": 2}])
    assert df.origin.tolist() == ["06", "A"] and df.rawvolume.tolist() == [1005, 2]
    s = df.attrs["stats"]
    assert (s["duplicates"], s["negative"], s["invalid"]) == (1, 1, 2)


@pytest.mark.parametrize("model", list(EXPECTATION_MODELS))
def test_totals_kept_by_each_model(case, model):
    flows, nodes = case
    df = normalize_flows(flows, "o", "d", "v", model=model, nodes=nodes, size="pop", include_zero=True)
    s = df.attrs["stats"]
    assert s.get("converged", True) or model in ("radiation_extended", "opportunities")
    if model != "configuration":
        assert df.expectation.sum() == pytest.approx(flows.v.sum(), rel=1e-6)
        assert s["expected"] == pytest.approx(flows.v.sum(), rel=1e-6)
    ref = flows.groupby("o").v.sum(), flows.groupby("d").v.sum()
    got = df.groupby("origin").expectation.sum(), df.groupby("destination").expectation.sum()
    keeps_out = model in ("quasi_independence", "gravity_production", "gravity_doubly", "radiation",
                          "radiation_extended", "opportunities", "pwo")
    if keeps_out:
        np.testing.assert_allclose(got[0], ref[0], rtol=1e-6)
    if model in ("quasi_independence", "gravity_attraction", "gravity_doubly"):
        np.testing.assert_allclose(got[1], ref[1], rtol=1e-6)


def test_gravity_recovers_its_parameter(case):
    _, nodes = case
    base = normalize_flows([{"o": a, "d": b, "v": 1} for a in nodes.id for b in nodes.id if a != b], model="gravity",
                           nodes=nodes)
    m = nodes.set_index("id")["pop"]
    v = m[base.origin].to_numpy() * m[base.destination].to_numpy() * base.distance_km.to_numpy() ** -1.7
    flows = base[["origin", "destination"]].assign(v=v)
    s = normalize_flows(flows, model="gravity", nodes=nodes, size="pop").attrs["stats"]
    assert s["beta"] == pytest.approx(1.7, abs=1e-4)
    assert s["origin_exponent"] == pytest.approx(1, abs=1e-4)
    assert s["cpc"] == pytest.approx(1, abs=1e-6)
    assert normalize_flows(flows, model="gravity_doubly", nodes=nodes).attrs["stats"]["beta"] == pytest.approx(1.7, abs=1e-4)


def test_missing_nodes_are_reported(case):
    flows, nodes = case
    s = normalize_flows(flows, model="pwo", nodes=nodes.iloc[1:]).attrs["stats"]
    assert s["missing_nodes"] == 1 and s["missing_names"] == ["n0"] and s["missing_rows"] > 0


@pytest.mark.parametrize("model", ["radiation", "radiation_extended"])
def test_radiation_totals_with_a_place_left_without_flows(model):
    flows = [{"o": o, "d": d, "v": v} for o, d, v in [("A", "B", 5), ("B", "C", 6), ("C", "A", 7), ("X", "Y", 3)]]
    nodes = [{"id": i, "lon": x, "lat": y} for i, x, y in [("A", 0, 0), ("B", 1, 1), ("C", 5, 2), ("X", .2, .1)]]
    s = normalize_flows(flows, model=model, nodes=nodes).attrs["stats"]
    assert s["expected"] == pytest.approx(18) and 0 < s["cpc"] < 1


def test_errors(case):
    flows, nodes = case
    with pytest.raises(ValueError, match="Unknown expectation model"):
        normalize_flows(flows, model="x")
    with pytest.raises(ValueError, match="needs a node table"):
        normalize_flows(flows, model="radiation")
    with pytest.raises(ValueError, match="population or another size"):
        normalize_flows(flows, model="population", nodes=nodes)
    with pytest.raises(ValueError, match="could be matched"):
        normalize_flows(flows, model="gravity", nodes=nodes.assign(id="z"))
    with pytest.raises(ValueError, match="three different columns"):
        normalize_flows(flows, "o", "o", "v")
    with pytest.raises(ValueError, match="no positive flows"):
        normalize_flows([{"o": "A", "d": "A", "v": 1}])
    many = [{"o": f"a{i}", "d": f"b{i}", "v": 1} for i in range(MAX_DISTANCE_NODES)]
    with pytest.raises(ValueError, match="pairs without flow"):
        normalize_flows(many, include_zero=True)


def test_volume_column_with_a_stray_text():
    rows = [{"from": "A", "to": "B", "n": "1"}, {"from": "B", "to": "A", "n": "x"}]
    assert flow_fields_or_guess(rows) == ("from", "to", "n")


def test_csv_text():
    df = pd.DataFrame({"origin": ["a,b"], "x": [1e-7], "y": [float("nan")], "z": [3.0]})
    assert columns_to_csv(df) == 'origin,x,y,z\n"a,b",1e-7,,3\n'
