"""Functions that take tables and return tables, as in the Tools menu of FlowMapper.org.

All of them accept a DataFrame, a CSV file or a list of records, find the columns themselves, take
the same names (``origin``, ``destination``, ``value``) when the guess is wrong, and return
DataFrames with the column names of the files that FlowMapper.org writes.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Optional, Sequence, Tuple

import pandas as pd

__all__ = ["centroids", "coordinates_to_flows", "flow_pairs", "matrix_to_flows", "network_measures", "normalize_flows"]


def _table(t: Any) -> Any:
    if isinstance(t, (str, os.PathLike)):
        from .data import read_csv
        return read_csv(t)
    return t if isinstance(t, pd.DataFrame) else pd.DataFrame(list(t))


def _check(t: pd.DataFrame, what: str, **columns: Optional[str]) -> None:
    from .spec import _hint
    names = [str(c) for c in t.columns]
    for arg, c in columns.items():
        if c is not None and str(c) not in names:
            raise ValueError(f"{arg}: the {what} table has no column {c!r}.{_hint(c, names)} Columns: {', '.join(names)}")


def _flow_columns(t: pd.DataFrame, origin: Optional[str], destination: Optional[str], value: Optional[str]) -> Tuple[str, str, str]:
    _check(t, "flow", origin=origin, destination=destination, value=value)
    if not (origin and destination and value):
        from .data import records
        from .tools.fields import guess_flow_fields
        g = guess_flow_fields(records(t), None) or {}
        origin, destination, value = origin or g.get("origin"), destination or g.get("destination"), value or g.get("volume")
    missing = [n for n, c in (("origin", origin), ("destination", destination), ("value", value)) if not c]
    if missing:
        raise ValueError(f"The column for {', '.join(missing)} was not found automatically. Name it, for example {missing[0]}=... "
                         f"Columns: {', '.join(map(str, t.columns))}")
    return origin, destination, value   # type: ignore[return-value]


def network_measures(flows: Any, origin: Optional[str] = None, destination: Optional[str] = None,
                     value: Optional[str] = None) -> pd.DataFrame:
    """Fifteen measures of each place, calculated from the flows (*Calculate Node Measures*).

    Returns one row per place: ``id``, ``TotalFlow``, ``Inflow``, ``Outflow``, ``Netflow``,
    ``NetflowRatio``, entropy and Gini of the flows, ``WithinFlow`` and the number of partners
    (``Degree``, ``InDegree``, ``OutDegree``).

    >>> network_measures([{"origin": "A", "destination": "B", "value": 5}]).set_index("id")["Netflow"].tolist()
    [-5.0, 5.0]
    """
    from .tools.network import network_node_measures
    t = _table(flows)
    return network_node_measures(t, *_flow_columns(t, origin, destination, value))


def normalize_flows(flows: Any, model: str = "flow_adjusted", *, nodes: Any = None, origin: Optional[str] = None,
                    destination: Optional[str] = None, value: Optional[str] = None, id: Optional[str] = None,
                    longitude: Optional[str] = None, latitude: Optional[str] = None, size: Optional[str] = None,
                    deterrence: str = "power", bins: int = 50, include_zero: bool = False) -> pd.DataFrame:
    """Compare each flow with the flow that a model expects (*Normalize Flows*).

    Parameters
    ----------
    model : str
        ``"flow_adjusted"`` (default), ``"configuration"`` and ``"quasi_independence"`` need only the
        flows. ``"gravity"``, ``"gravity_production"``, ``"gravity_attraction"``, ``"gravity_doubly"``,
        ``"distance_binned"``, ``"radiation"``, ``"radiation_extended"``, ``"opportunities"``, ``"pwo"``
        and ``"population"`` also need ``nodes``.
    nodes : table
        Places with ``id``, ``longitude`` and ``latitude`` (found automatically).
    size : str
        Column of ``nodes`` with the population or another size. Without it, the totals of the flows are used.
    deterrence : ``"power"`` or ``"exponential"``
        How flows decrease with distance in gravity models.
    include_zero : bool
        Also return pairs of places without a flow.

    Returns
    -------
    DataFrame
        ``origin``, ``destination``, ``modularity`` (observed minus expected), ``rawvolume`` (observed),
        ``expectation``, ``ratio``, ``std_residual`` and, for models with distance, ``distance_km``.
        ``df.attrs["stats"]`` holds the fitted parameters.
    """
    from .tools.expectation import normalize_flows as run
    t = _table(flows)
    n = None if nodes is None else _table(nodes)
    if n is not None:
        _check(n, "node", id=id, longitude=longitude, latitude=latitude, size=size)
    return run(t, *_flow_columns(t, origin, destination, value), model=model, nodes=n, node_id=id, x=longitude, y=latitude,
               size=size, deterrence=deterrence, bins=bins, include_zero=include_zero)


def flow_pairs(flows: Any, origin: Optional[str] = None, destination: Optional[str] = None, value: Optional[str] = None, *,
               pair_rows: str = "auto") -> pd.DataFrame:
    """Both directions, total and net flow of each pair of places (undirected and net flows).

    Returns ``a``, ``b``, ``ab``, ``ba``, ``total``, ``net`` (positive: toward ``b``), ``imbalance`` and ``once``.
    """
    from .flow_types import pair_table
    t = _table(flows)
    return pair_table(t, *_flow_columns(t, origin, destination, value), pair_rows=pair_rows)


def matrix_to_flows(matrix: Any, *, rows: str = "origins") -> pd.DataFrame:
    """A flow table from a matrix (*Flow Matrix to Flow List*): ``Origin``, ``Destination``, ``Volume``.

    ``matrix``: a CSV file, its text, or a DataFrame with the places in the index and the columns.
    ``rows``: what the rows are, ``"origins"`` or ``"destinations"``.

    >>> matrix_to_flows(pd.DataFrame([[0, 7], [3, 0]], index=["A", "B"], columns=["A", "B"])).values.tolist()
    [['A', 'B', 7.0], ['B', 'A', 3.0]]
    """
    from .tools.matrix import convert_flow_matrix_to_flow_list
    if rows not in ("origins", "destinations"):
        raise ValueError(f"rows: {rows!r} is not 'origins' or 'destinations'")
    if isinstance(matrix, pd.DataFrame):
        matrix = matrix.to_csv()
    elif isinstance(matrix, os.PathLike) or (isinstance(matrix, str) and "\n" not in matrix):
        matrix = Path(matrix)
    return convert_flow_matrix_to_flow_list(matrix, "row-origin" if rows == "origins" else "column-origin", as_frame=True)


def coordinates_to_flows(trips: Any, origin: Optional[Sequence[str]] = None, destination: Optional[Sequence[str]] = None,
                         value: Optional[str] = None, *, precision: int = 4, combine: bool = True) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """Flow and node tables from a table with the coordinates of both ends (*Flow Coordinates to Nodes*).

    Parameters
    ----------
    origin, destination : (longitude column, latitude column)
        Found automatically when omitted.
    value : str
        Column with the size of the flow. Without one, every row counts as 1.
    precision : int
        Points that are the same to this many decimals are one place.
    combine : bool
        Add up repeated pairs of places.

    Returns
    -------
    flows, nodes : DataFrame
        For ``FlowMap(flows, nodes)``. Places are named ``N1``, ``N2`` ...
    """
    from .data import records
    from .tools.coords import convert_flow_coordinates_to_nodes, guess_flow_coord_columns
    t = _table(trips)
    cols = dict(guess_flow_coord_columns([str(c) for c in t.columns], records(t)))
    if origin:
        cols["ox"], cols["oy"] = origin
    if destination:
        cols["dx"], cols["dy"] = destination
    if value:
        cols["vol"] = value
    _check(t, "trip", origin=cols.get("ox"), destination=cols.get("dx"), value=cols.get("vol"))
    if not all(cols.get(k) for k in ("ox", "oy", "dx", "dy")):
        raise ValueError("The coordinates were not found automatically. Name them: origin=(longitude, latitude), "
                         f"destination=(longitude, latitude). Columns: {', '.join(map(str, t.columns))}")
    if not cols.get("vol") or cols["vol"] in (cols["ox"], cols["oy"], cols["dx"], cols["dy"]):
        t = t.copy()
        t["trips"] = 1
        cols["vol"] = "trips"
    r = convert_flow_coordinates_to_nodes(t, cols, precision, combine)
    if not r.flows:
        raise ValueError(r.summary())
    return pd.DataFrame(r.flows), pd.DataFrame(r.nodes)


def centroids(regions: Any, projection: Any = "EPSG:3857") -> pd.DataFrame:
    """The center of each polygon, as a node table (*Polygons to Points*).

    ``regions``: a GeoJSON, TopoJSON or shapefile, parsed GeoJSON, or a GeoDataFrame. Returns the
    properties of the polygons and the columns ``x`` (longitude) and ``y`` (latitude).
    """
    from .flowmap import _geo_input
    from .tools.centroids import polygon_centroids
    return polygon_centroids(regions if isinstance(regions, (str, os.PathLike)) else _geo_input(regions, "regions"), projection)
