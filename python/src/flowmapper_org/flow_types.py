"""Directed, undirected and net flows from the same flow table.

FlowMapper (3.0) can show a flow table in three ways (Flows > *Flow type*,
``flowMapFileSettings.flowDirection``):

* ``"directed"``   one line per row of the file, as always;
* ``"undirected"`` one line per pair of places; volume = A to B plus B to A;
* ``"net"``        one line per pair, toward the place that receives more; volume = the
  difference between the two directions.

The data is never changed. Places are paired first and the top flows are ranked afterwards, so
"top 50" means the 50 largest pairs. :func:`pair_table` gives the pairs as a table;
:func:`flowmapper_org.measures.prepare_map_data` uses the same functions for the map.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

__all__ = ["FLOW_TYPES", "PAIR_ROWS", "BALANCE_CLASSES", "ONE_WAY_COLOR", "ONE_WAY_LABEL", "BALANCE_LEGEND_COLOR",
           "Pair", "PairedFlows", "ResolvedPair", "FlowTypeSummary", "pair_flows", "resolve_pairs", "link_rows",
           "looks_like_rate", "summarize_flows", "flow_type_notices", "pair_text", "legend_lines", "imbalance",
           "imbalance_color", "pair_table"]

#: ``flowDirection`` values and their names in the *Flow type* menu.
FLOW_TYPES: Dict[str, str] = {"directed": "Directed", "undirected": "Undirected", "net": "Net"}
#: ``pairRows`` values (Flows > *Same pair*): how several rows of the same pair count.
PAIR_ROWS: Dict[str, str] = {"auto": "Automatic", "sum": "Add all rows", "once": "Count equal values once"}
#: Imbalance classes ``(upper limit, color, label)``; the imbalance is net / total of a pair
#: (0 = equal exchange, 1 = one way).
BALANCE_CLASSES: List[Tuple[float, str, str]] = [
    (0.05, "#9aa5b5", "under 5%"), (0.15, "#e3b04b", "5% to 15%"), (0.3, "#dd7a2c", "15% to 30%"),
    (math.inf, "#a8280f", "30% and more")]
#: Only one direction is listed in the file: the other may be zero, or missing.
ONE_WAY_COLOR, ONE_WAY_LABEL = "#8c6bb1", "one direction listed"
BALANCE_LEGEND_COLOR = "#64748b"


@dataclass
class Pair:
    """Rows of a pair of places; ``a`` is the origin of its first row."""
    a: str
    b: str
    ab: List[float] = field(default_factory=list)   #: volumes a to b
    ba: List[float] = field(default_factory=list)   #: volumes b to a


@dataclass
class PairedFlows:
    """Flow rows grouped by pair (:func:`pair_flows`).

    ``both``: pairs with flows in both directions; ``equal``: of these, with the same value twice;
    ``repeated``: directions listed more than once; ``exact``: of these, with a value listed twice;
    ``symmetric``: the file lists undirected flows twice.
    """
    pairs: List[Pair]
    rows: int = 0
    negative: int = 0
    both: int = 0
    equal: int = 0
    repeated: int = 0
    exact: int = 0
    symmetric: bool = False


@dataclass
class ResolvedPair:
    """One value per direction of a pair; ``ab`` / ``ba`` are ``None`` when the file has no row
    for that direction. ``once``: the same value was listed in both directions and counts once."""
    a: str
    b: str
    ab: Optional[float]
    ba: Optional[float]
    total: float
    net: float
    once: bool = False


def _sum(values: Sequence[float]) -> float:
    s = 0.0
    for v in values:
        s += v
    return s


def _nearly_equal(a: float, b: float) -> bool:
    return abs(a - b) <= 1e-9 * max(abs(a), abs(b))


def _difference(ab: Optional[float], ba: Optional[float]) -> float:
    """A to B minus B to A. Equal values give 0, not a rounding error (0.1 + 0.2 - 0.3).

    JS: FlowTypes.js:difference
    """
    return 0.0 if _nearly_equal(ab or 0.0, ba or 0.0) else (ab or 0.0) - (ba or 0.0)


def _usable(v: Any, o: str, d: str) -> bool:
    return v is not None and math.isfinite(v) and o != d and o != "" and d != ""


def pair_flows(volumes: Sequence[float], origins: Sequence[str], destinations: Sequence[str]) -> PairedFlows:
    """Group flow rows by pair of places, in the order of first appearance.

    Rows without a number, with a blank place or within one place are left out.

    JS: FlowTypes.js:pairFlows
    """
    index: Dict[Tuple[str, str], Pair] = {}
    res = PairedFlows([])
    for v, o, d in zip(volumes, origins, destinations):
        if not _usable(v, o, d):
            continue
        res.rows += 1
        if v < 0:
            res.negative += 1
        key = (o, d) if o < d else (d, o)
        p = index.get(key)
        if p is None:
            p = index[key] = Pair(o, d)
            res.pairs.append(p)
        (p.ab if p.a == o else p.ba).append(float(v))
    values = set()
    for p in res.pairs:
        ab, ba = _sum(p.ab), _sum(p.ba)
        if p.ab and p.ba and ab != 0 and ba != 0:      # a listed 0 is no evidence of a second direction
            res.both += 1
            if _nearly_equal(ab, ba):
                res.equal += 1
                values.add(ab)
        for rows in (p.ab, p.ba):
            if len(rows) >= 2:
                res.repeated += 1
                if len(set(rows)) < len(rows):
                    res.exact += 1
    # Every pair listed in both directions has the same value twice: the file is undirected and
    # lists its pairs twice. A few pairs, or one constant value, can agree by chance.
    res.symmetric = (res.both == res.equal and res.both * 2 >= len(res.pairs)
                     and ((res.both >= 5 and len(values) >= 2) or (res.both >= 3 and len(values) >= 3)))
    return res


def resolve_pairs(grouped: PairedFlows, rule: str = "auto", symmetric: Optional[bool] = None) -> List[ResolvedPair]:
    """One value per direction and pair.

    ``rule`` (see :data:`PAIR_ROWS`): ``"auto"`` adds the rows, but a file that lists every pair
    twice counts once; ``"sum"`` adds all rows; ``"once"`` counts equal values of a pair once.
    ``symmetric``: use this finding (for other rows of the same file).

    JS: FlowTypes.js:resolve
    """
    once = rule == "once" or (rule != "sum" and (grouped.symmetric if symmetric is None else symmetric))

    def value(rows):
        if not rows:
            return None
        return _sum(list(dict.fromkeys(rows)) if rule == "once" else rows)
    out = []
    for p in grouped.pairs:
        ab, ba = value(p.ab), value(p.ba)
        same = bool(once and ab is not None and ba is not None and _nearly_equal(ab, ba))
        out.append(ResolvedPair(p.a, p.b, ab, ba, ab if same else (ab or 0.0) + (ba or 0.0), _difference(ab, ba), same))
    return out


def link_rows(flow_type: str, resolved: Sequence[ResolvedPair]) -> List[dict]:
    """Rows to rank and draw: ``source, target, volume`` and the values of both directions
    (``ab`` = source to target). Pairs without exchange, and for net flows balanced pairs, are left out.

    JS: FlowTypes.js:linkRows
    """
    out = []
    for p in resolved:
        net = flow_type == "net"
        v = abs(p.net) if net else p.total
        if (v == 0) if net else not (p.ab or p.ba):
            continue
        flip = net and p.net < 0
        a, b, ab, ba = (p.b, p.a, p.ba, p.ab) if flip else (p.a, p.b, p.ab, p.ba)
        out.append({"source": a, "target": b, "volume": v, "ab": ab, "ba": ba, "total": p.total, "once": p.once})
    return out


_RATE = re.compile(r"(^|[^a-z])(rate|ratio|percent|percentage|pct|share|avg|average|mean|median|index|probability|"
                   r"prob|density)([^a-z]|\Z)", re.I | re.A)


def looks_like_rate(field_name: Any, volumes: Sequence[float]) -> bool:
    """Averages, rates and shares cannot be added up or subtracted.

    JS: FlowTypes.js:looksLikeRate
    """
    from .geometry import js_round
    if _RATE.search(re.sub(r"([a-z])([A-Z])", r"\1_\2", str(field_name or ""))):
        return True
    n = fraction = 0
    for v in volumes:
        if v is None or not math.isfinite(v):
            continue
        if v > 1 or v < -1:
            return False
        n += 1
        if v != js_round(v):
            fraction += 1
    return n > 0 and fraction > n / 2


@dataclass
class FlowTypeSummary:
    """What was paired and counted for the map (``FlowTypes.summary()``).

    ``count``, ``sum``: lines and their total volume before the top flows are chosen;
    ``movement``: volume of both directions; ``once``: every pair has one value, the file is
    undirected; ``node_total``: one total per place for such a file (in and out would only tell
    how the pairs are written); ``inflow``, ``outflow``: totals of places without the rows that
    *Count equal values once* leaves out; ``color``: ``"volume"`` or ``"imbalance"``.
    """
    type: str = "directed"
    rule: str = "auto"
    color: str = "volume"
    rows: int = 0
    pairs: int = 0
    both: int = 0
    equal: int = 0
    repeated: int = 0
    exact: int = 0
    negative: int = 0
    symmetric: bool = False
    rate: bool = False
    count: int = 0
    sum: float = 0.0
    movement: float = 0.0
    once: bool = False
    some_once: bool = False
    node_total: Optional[dict] = None
    inflow: Optional[dict] = None
    outflow: Optional[dict] = None


def summarize_flows(flow_type: str, volumes: Sequence[float], origins: Sequence[str], destinations: Sequence[str],
                    all_volumes: Optional[Sequence[float]] = None, *, rule: str = "auto", color_by: str = "volume",
                    volume_field: Any = None) -> Tuple[FlowTypeSummary, Optional[List[dict]]]:
    """Pair the rows of a flow table and describe them: ``(summary, rows to draw)``.

    The rows are ``None`` for directed flows (use the file rows). ``volumes`` is NaN for a flow to
    a place that is not on the map; ``all_volumes`` has its volume, which counts in the totals of places.

    JS: FlowTypes.js:prepare
    JS: FlowTypes.js:nodeTotals
    """
    if flow_type not in FLOW_TYPES:
        flow_type = "directed"
    g = pair_flows(volumes, origins, destinations)
    s = FlowTypeSummary(flow_type, rule, "volume", g.rows, len(g.pairs), g.both, g.equal, g.repeated, g.exact,
                        g.negative, g.symmetric, looks_like_rate(volume_field, volumes), g.rows)
    rows = None
    if flow_type == "directed":
        s.sum = _sum([v for v, o, d in zip(volumes, origins, destinations) if _usable(v, o, d)])
        s.movement = s.sum
    else:
        resolved = resolve_pairs(g, rule)
        rows = link_rows(flow_type, resolved)
        s.count = len(rows)
        s.sum = _sum([r["volume"] for r in rows])
        s.movement = _sum([p.total for p in resolved])
        two_way = [p for p in resolved if p.ab and p.ba]
        s.some_once = any(p.once for p in two_way)
        s.once = s.some_once and all(p.once for p in two_way)
        if (s.once and flow_type == "undirected") or rule == "once":
            _node_totals(s, resolve_pairs(pair_flows(volumes if all_volumes is None else all_volumes, origins,
                                                     destinations), rule, g.symmetric))
    if flow_type == "undirected" and color_by == "imbalance" and not s.once and g.both > 0:
        s.color = "imbalance"      # needs two directions that can differ
    return s, rows


def _node_totals(s: FlowTypeSummary, pairs: Sequence[ResolvedPair]) -> None:
    def add(d, k, v):
        d[k] = d.get(k, 0.0) + v
    if s.once and s.type == "undirected":
        s.node_total = {}
        for p in pairs:
            add(s.node_total, p.a, p.total)
            add(s.node_total, p.b, p.total)
        return
    s.inflow, s.outflow = {}, {}
    for p in pairs:
        if p.ab is not None:
            add(s.outflow, p.a, p.ab)
            add(s.inflow, p.b, p.ab)
        if p.ba is not None:
            add(s.outflow, p.b, p.ba)
            add(s.inflow, p.a, p.ba)


# ------------------------------------------------------------------------------ messages
def _n0(x: int) -> str:
    return f"{x:,}"


def pair_text(s: FlowTypeSummary) -> str:
    """The line under *Flow type* in the web app, e.g. "1,161 pairs of places. 936 have flows in both directions."

    JS: FlowTypes.js:pairText
    """
    t = _n0(s.pairs) + (" pair" if s.pairs == 1 else " pairs") + " of places. "
    have = " has" if s.both == 1 else " have"
    if s.once and s.symmetric:
        return t + ("Each pair is listed twice with the same value and counted once." if s.both == s.pairs
                    else _n0(s.both) + " are listed twice with the same value and counted once.")
    if s.some_once:
        return t + _n0(s.both) + have + " flows in both directions; equal values are counted once."
    if s.both == 0:
        return t + "None has flows in both directions."
    if s.both == s.pairs:
        return t + "All have flows in both directions."
    return t + _n0(s.both) + have + " flows in both directions."


def flow_type_notices(s: FlowTypeSummary, volume_field: Any) -> List[str]:
    """What the web app tells about the data when the flow type is not directed (plain text).

    JS: FlowTypes.js:notify
    """
    if s.type == "directed":
        return []
    net, name, out = s.type == "net", str(volume_field), []
    if s.negative:
        out.append(f"{name} has negative values. Their {'difference' if net else 'sum'} may not mean what the lines suggest.")
    elif s.rate:
        out.append(f"{name} looks like a rate, share or average. Such values should not be "
                   f"{'subtracted' if net else 'added'}; use counts.")
    if s.symmetric:
        which = ("Every pair has the same value in both directions" if s.both == s.pairs
                 else f"All {_n0(s.both)} pairs listed in both directions have the same value twice")
        if s.rule == "sum":
            out.append(f"{which}, so the totals count {'each pair' if s.both == s.pairs else 'them'} twice.")
        elif not net:
            out.append(f"{which}. FlowMapper read the file as undirected and counted each pair once. "
                       "To change this, use Same pair in the Flows tab.")
    else:
        if s.rule != "once" and s.equal >= 5 and s.equal >= s.both / 2:
            out.append(f"{_n0(s.equal)} of {_n0(s.both)} pairs with both directions have the same value twice. If the "
                       "file lists each pair twice, choose Count equal values once under Same pair.")
        if s.both == 0:
            out.append("No pair has flows in both directions, so "
                       + ("the net flows are the flows in the file." if net else "the lines show one direction only."))
        elif s.both < s.pairs * 0.1:
            out.append(f"Only {_n0(s.both)} of {_n0(s.pairs)} pairs have flows in both directions.")
    if s.repeated:
        t = f"{_n0(s.repeated)} flow{' is' if s.repeated == 1 else 's are'} listed more than once (same origin and destination)"
        if s.exact:
            t += f", {_n0(s.exact)} of them with the same value"
        t += ". The rows are "
        if s.rule == "once":
            t += "added after counting equal values once."
        else:
            t += "added. If they are years or categories, use a file with one of them"
            t += "; if they are duplicates, choose Count equal values once." if s.exact else "."
        out.append(t)
    return out


# ------------------------------------------------------------------------------ legend
def _percent(x: float) -> str:
    """JS: FlowTypes.js:percent"""
    from .classify import d3_format
    return d3_format(100 * x, 0 if x >= 0.9995 or x == 0 else 1, comma=False) + "%"


def legend_lines(s: Optional[FlowTypeSummary], shown: Sequence[float], share: bool = False) -> Tuple[List[str], List[str]]:
    """Text of the flow legend: ``(under the title, below the symbols)``.

    ``shown``: volumes of the flows on the map; ``share``: the setting ``legendShare``
    (*Show share of flows*).

    JS: FlowTypes.js:legendLines
    """
    head: List[str] = []
    foot: List[str] = []
    if s is None:
        return head, foot
    if s.type == "undirected":
        head.append("No direction shown" if s.both == 0 else "Total of each pair" if s.once
                    else "Both directions added, equal values once" if s.some_once else "Both directions added")
    if s.type == "net":
        head.append("Net flow, toward the larger receiver")
    if not share or not s.count:
        return head, foot
    word = ("flow" if s.type == "directed" else "pair") + ("" if s.count == 1 else "s")
    everything = len(shown) >= s.count
    line = (f"All {_n0(s.count)}" if everything else f"Top {_n0(len(shown))} of {_n0(s.count)}") + " " + word
    if not s.negative and not s.rate and s.sum > 0:
        if not everything:
            line += f": {_percent(_sum(shown) / s.sum)} of " + ("net flow" if s.type == "net" else "the total")
        foot.append(line)
        if s.type == "net" and s.movement > 0:
            foot += [f"Net flow is {_percent(s.sum / s.movement)} of all flow;", "widths are scaled to net flow"]
    else:
        foot.append(line)
    return head, foot


# ------------------------------------------------------------------------------ colors
def _missing(v: Any) -> bool:
    return v is None or (isinstance(v, float) and math.isnan(v))


def imbalance(ab: Optional[float], ba: Optional[float]) -> float:
    """Share of a pair's flow that is not returned: |A to B - B to A| / (|A to B| + |B to A|).

    JS: FlowTypes.js:imbalanceOf
    """
    ab, ba = 0.0 if _missing(ab) else ab, 0.0 if _missing(ba) else ba
    t = abs(ab) + abs(ba)
    return abs(ab - ba) / t if t > 0 else 0.0


def imbalance_color(ab: Optional[float], ba: Optional[float]) -> str:
    """Color of an undirected flow with *Color shows: Imbalance* (``None`` = direction not in the file).

    JS: FlowTypes.js:imbalanceColor
    """
    if _missing(ab) or _missing(ba):
        return ONE_WAY_COLOR
    r = imbalance(ab, ba)
    return next(color for below, color, _ in BALANCE_CLASSES if r < below)


# ------------------------------------------------------------------------------ table
def pair_table(flows: Any, origin: str, destination: str, volume: str, *, pair_rows: str = "auto"):
    """Undirected and net flows of a flow table, one row per pair of places.

    Returns a DataFrame with ``a, b`` (the places), ``ab, ba`` (volume of each direction; missing
    when the file has no such row), ``total`` (the undirected flow), ``net`` (positive = toward
    ``b``), ``imbalance`` (share of the total that is not returned) and ``once`` (the same value
    was listed twice and counted once), in the order in which the pairs appear in the file.
    ``pair_rows``: ``"auto"``, ``"sum"`` or ``"once"``, the setting *Two rows for a pair* of the
    web app. Ids and volumes are read as on the map.
    """
    import pandas as pd
    from .data import node_key, parse_volume
    from .tools._js import table_rows
    if pair_rows not in PAIR_ROWS:
        raise ValueError(f"unknown pair_rows {pair_rows!r}; valid: {', '.join(PAIR_ROWS)}")
    rows = table_rows(flows)
    for c in (origin, destination, volume):
        if rows and c not in rows[0]:
            raise ValueError(f"{c!r} is not a column of the flow table")
    g = pair_flows([parse_volume(r.get(volume)) for r in rows], [node_key(r.get(origin)) for r in rows],
                   [node_key(r.get(destination)) for r in rows])
    res = resolve_pairs(g, pair_rows)
    return pd.DataFrame({"a": [p.a for p in res], "b": [p.b for p in res],
                         "ab": pd.Series([p.ab for p in res], dtype=float), "ba": pd.Series([p.ba for p in res], dtype=float),
                         "total": [p.total for p in res], "net": [p.net for p in res],
                         "imbalance": [float("nan") if p.ab is None or p.ba is None else imbalance(p.ab, p.ba) for p in res],
                         "once": [p.once for p in res]})
