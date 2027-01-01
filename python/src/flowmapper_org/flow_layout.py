"""Line layout of undirected and net flows: one bend per flow, so that lines cross less.

FlowMapper (3.0) arranges the lines of undirected and net flows automatically (Flows >
*Line layout*): every line is a quadratic curve whose control point is chosen so that the
lines cross less, keep clear of places they do not belong to and spread around a place.
The method follows the design principles of Jenny et al. (2018, *Cartography and Geographic
Information Science* 45(1):62-75) and the force-directed layout of Jenny et al. (2017, *Int.
J. of Geographical Information Science* 31(8):1521-1540), with a local search added at the end.

:func:`force_layout` is the calculation (``FlowLayout.js``, same numbers in the same order, so
the curves are identical to the web app's). :func:`arrange_flows` runs it for a project, as
``FlowCurves.js`` does: places and lines are put in a fixed 900 x 600 px frame and each bend is
kept relative to the straight line between its two places - ``(along, across)``, shares of the
length - so the curves do not depend on the map size or the zoom level. FlowMapper saves them in
the project (``flowMapFileSettings.lineCurves``).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

from . import geometry as G

__all__ = ["LINE_LAYOUTS", "LAYOUT_DEFAULTS", "REFINE_DEFAULTS", "MAX_ARRANGED_AUTOMATICALLY", "MAX_ARRANGED",
           "LayoutResult", "force_layout", "arc_layout", "uniform_layout", "LineLayout", "too_many_lines", "default_bend",
           "center_line", "line_path_d", "line_layout", "arrange_flows"]

#: ``flowLayout`` values and their names in the *Line layout* menu.
LINE_LAYOUTS: Dict[str, str] = {"auto": "Automatic", "uniform": "Same curve for all", "straight": "Straight lines",
                                "bundled": "Edge bundling"}

#: Settings of :func:`force_layout` (``FlowLayout.DEFAULTS``).
LAYOUT_DEFAULTS: Dict[str, Any] = {
    "iterations": 60,
    "wFlows": 1, "wNodes": 0.5, "wTorsion": 0.8, "wSpring": 1, "wAngle": 1,
    "kShort": 0.5, "kLong": 0.05, "peripheral": 2.5, "angleK": 4, "angleClamp": 4,
    "box": 0.25, "canvas": 2, "clearance": 4, "spacing": 20, "maxSamples": 24, "smoothSign": 0.15,
    "uncross": True, "avoid": True, "maxSpiral": 2500, "repair": True, "refine": True,
}
#: Settings of the local search after the forces (``REFINE`` in ``FlowLayout.js``).
REFINE_DEFAULTS: Dict[str, Any] = {
    "passes": 4, "bulges": [0, 0.05, 0.1, 0.15, 0.2, 0.25, 0.3], "skew": [0.15, -0.15, 0.3, -0.3],
    "cCross": 1, "cSibling": 3, "cAcute": 1, "cTouch": 5, "cTouchDepth": 0.3, "cAlong": 6, "cAngle": 4,
    "angleChord": 0.35, "cBulge": 20, "bulge0": 0.1, "cSkew": 1,
}
NSEG = 24
#: More lines than this are arranged only on request (the web app's *Arrange lines* button).
MAX_ARRANGED_AUTOMATICALLY = 200
#: More lines than this are never arranged.
MAX_ARRANGED = 500
REF_W, REF_H = 900, 600
MAX_EXTRA_NODES = 300

_T = np.arange(NSEG + 1) / NSEG
_U = 1 - _T
_CA, _CB, _CC = _U * _U, 2 * _U * _T, _T * _T


@dataclass
class LayoutResult:
    """Control points of the quadratic curves, in the order of the flows."""
    cx: List[float]
    cy: List[float]
    stats: Dict[str, int] = field(default_factory=dict)


def _seq_sum(rows: np.ndarray) -> np.ndarray:
    """Sum over the first axis, one row after the other, as a JavaScript loop adds
    (``numpy.sum`` adds in pairs along a contiguous axis, which rounds differently)."""
    if not rows.shape[0]:
        return np.zeros(rows.shape[1:])
    if rows.ndim == 2 and rows.shape[1] > 1 and rows.flags.c_contiguous:
        return np.add.reduce(rows, axis=0) + 0.0     # adds whole rows, first to last
    return np.add.accumulate(rows, axis=0)[-1] + 0.0


def _order(nodes, flows) -> List[int]:
    """Canonical order: large first, then by end points.

    JS: FlowLayout.js:order
    """
    def key(i):
        f = flows[i]
        A, B = nodes[f["a"]], nodes[f["b"]]
        first = A["x"] < B["x"] or (A["x"] == B["x"] and A["y"] <= B["y"])
        k = (A["x"], A["y"], B["x"], B["y"]) if first else (B["x"], B["y"], A["x"], A["y"])
        return (-f["v"],) + k + (i,)
    return sorted(range(len(flows)), key=key)


class _Geo:
    """Geometry shared by the layout methods, for flows in canonical order.

    JS: FlowLayout.js:Geo
    """

    def __init__(self, nodes, flows, o):
        self.o, self.nodes, self.flows = o, nodes, flows
        self.n, self.nn = len(flows), len(nodes)
        self.NX = np.array([p["x"] for p in nodes], dtype=float)
        self.NY = np.array([p["y"] for p in nodes], dtype=float)
        self.NR = np.array([p["r"] for p in nodes], dtype=float)
        self.a = np.array([f["a"] for f in flows], dtype=np.int64)
        self.b = np.array([f["b"] for f in flows], dtype=np.int64)
        self.w = np.array([f["w"] for f in flows], dtype=float)
        self.ax, self.ay, self.bx, self.by = self.NX[self.a], self.NY[self.a], self.NX[self.b], self.NY[self.b]
        dx, dy = self.bx - self.ax, self.by - self.ay
        B = np.sqrt(dx * dx + dy * dy)
        self.B = np.where(B == 0, 1e-9, B)
        self.mx, self.my = (self.ax + self.bx) / 2, (self.ay + self.by) / 2
        self.cx, self.cy = self.mx.copy(), self.my.copy()
        self.inc: List[List[int]] = [[] for _ in nodes]
        for i, f in enumerate(flows):
            self.inc[f["a"]].append(i)
            self.inc[f["b"]].append(i)
        heads = [f.get("head") for f in flows]
        self.heads = heads
        self.hj = np.array([j for j, h in enumerate(heads) if h], dtype=np.int64)
        self.hlen = np.array([heads[j]["len"] for j in self.hj], dtype=float)
        self.hhalf = np.array([heads[j]["half"] for j in self.hj], dtype=float)
        self.P = np.empty((self.n, NSEG + 1, 2))
        self.bb = np.empty((self.n, 4))
        self.refresh()

    # ---- curves
    def polylines(self, f, px, py) -> np.ndarray:
        """Curves of flows ``f`` (index array) through control points, as [c, 25, 2]."""
        out = np.empty((len(px), NSEG + 1, 2))
        out[:, :, 0] = _CA * self.ax[f][:, None] + _CB * px[:, None] + _CC * self.bx[f][:, None]
        out[:, :, 1] = _CA * self.ay[f][:, None] + _CB * py[:, None] + _CC * self.by[f][:, None]
        return out

    @staticmethod
    def bounds(p: np.ndarray) -> np.ndarray:
        return np.column_stack([p[:, :, 0].min(1), p[:, :, 1].min(1), p[:, :, 0].max(1), p[:, :, 1].max(1)])

    def refresh(self, idx=None) -> None:
        idx = np.arange(self.n) if idx is None else np.asarray(idx, dtype=np.int64)
        self.P[idx] = self.polylines(idx, self.cx[idx], self.cy[idx])
        self.bb[idx] = self.bounds(self.P[idx])

    def set(self, i: int, x: float, y: float) -> None:
        self.cx[i], self.cy[i] = x, y
        self.refresh([i])

    def shared(self, i: int, j: int) -> int:
        """Node that two flows share (-1 = none).

        JS: FlowLayout.js:Geo
        """
        fa, fb, ga, gb = self.a[i], self.b[i], self.a[j], self.b[j]
        if fa == ga or fa == gb:
            return int(fa)
        return int(fb) if (fb == ga or fb == gb) else -1

    # ---- circles in the way
    def head_circles(self):
        """Arrowheads as circles around the middle of the head."""
        j = self.hj
        zx, zy = self.bx[j], self.by[j]
        dx, dy = self.cx[j] - zx, self.cy[j] - zy
        d = np.sqrt(dx * dx + dy * dy)
        d = np.where(d == 0, 1e-9, d)
        k = (self.NR[self.b[j]] + self.hlen * 0.55) / d
        return zx + dx * k, zy + dy * k, self.hhalf * 0.8

    def overlap(self, f, px, py, polys=None, any_only=False, places=None) -> np.ndarray:
        """Depth (px) by which each curve enters the clear zone of places and arrowheads
        that are not its own. ``f``: flow of each curve. With ``any_only`` the result only
        tells whether it is 0; ``places``: the only places to look at (the others are known to be
        out of reach).

        JS: FlowLayout.js:curveDist2
        """
        f = np.asarray(f, dtype=np.int64)
        px, py = np.asarray(px, dtype=float), np.asarray(py, dtype=float)
        total = np.zeros(len(f))
        if not len(f):
            return total
        if polys is None:
            polys = self.polylines(f, px, py)
        fa, fb, w = self.a[f], self.b[f], self.w[f]
        sx, sy = np.diff(polys[:, :, 0]), np.diff(polys[:, :, 1])
        half = np.sqrt((sx * sx + sy * sy).max(axis=1)) / 2 + 1e-6
        x0 = np.minimum(np.minimum(self.ax[f], self.bx[f]), px)[:, None]
        x1 = np.maximum(np.maximum(self.ax[f], self.bx[f]), px)[:, None]
        y0 = np.minimum(np.minimum(self.ay[f], self.by[f]), py)[:, None]
        y1 = np.maximum(np.maximum(self.ay[f], self.by[f]), py)[:, None]

        def test(qx, qy, qr, skip, weight):
            R = qr[None, :] + (w / 2)[:, None] + self.o["clearance"]
            near = ~skip & ~((qx < x0 - R) | (qx > x1 + R) | (qy < y0 - R) | (qy > y1 + R))
            if any_only:
                near &= (total == 0)[:, None]
            c, k = np.nonzero(near)
            if not len(c):
                return
            # distance to the points of the curve first: most circles are clearly off the line
            vx, vy = polys[c, :, 0] - qx[k][:, None], polys[c, :, 1] - qy[k][:, None]
            dv = (vx * vx + vy * vy).min(axis=1)
            r = R[c, k]
            reach = r + half[c]
            keep = dv < reach * reach
            if any_only:
                sure = dv < r * r * (1 - 1e-9)
                total[c[sure]] = 1.0
                keep &= total[c] == 0
            c, k = c[keep], k[keep]
            if not len(c):
                return
            d2 = _curve_dist2(polys[c], qx[k], qy[k])
            r = r[keep]
            hit = d2 < r * r
            np.add.at(total, c[hit], weight * (r[hit] - np.sqrt(d2[hit])))   # in order, one by one

        K = np.arange(self.nn) if places is None else places
        test(self.NX[K], self.NY[K], self.NR[K], (K == fa[:, None]) | (K == fb[:, None]), 1)
        if len(self.hj):
            hx, hy, hr = self.head_circles()
            hb = self.b[self.hj]
            test(hx, hy, hr, (self.hj == f[:, None]) | (hb == fa[:, None]) | (hb == fb[:, None]), 1 / 3)
        return total


def _seg_dist2(qx, qy, ax, ay, bx, by):
    """JS: FlowLayout.js:segDist2"""
    dx, dy = bx - ax, by - ay
    L = dx * dx + dy * dy
    pos = L > 0
    t = np.where(pos, ((qx - ax) * dx + (qy - ay) * dy) / np.where(pos, L, 1.0), 0.0)
    t = np.where(t < 0, 0.0, np.where(t > 1, 1.0, t))
    dx, dy = ax + t * dx - qx, ay + t * dy - qy
    return dx * dx + dy * dy


def _curve_dist2(p: np.ndarray, qx: np.ndarray, qy: np.ndarray) -> np.ndarray:
    return _seg_dist2(qx[:, None], qy[:, None], p[:, :-1, 0], p[:, :-1, 1], p[:, 1:, 0], p[:, 1:, 1]).min(axis=1)


_PART = 6          # segments in a part of a curve
_PART_POINTS = np.arange(0, NSEG, _PART)[:, None] + np.arange(_PART + 1)


def _part_boxes(p):
    """Boxes of the parts of curves [c, 25, 2], as [c, parts, 4]."""
    u = p[:, _PART_POINTS]
    return np.concatenate([u.min(axis=2), u.max(axis=2)], axis=2)


def _segment_boxes(p):
    u, v = p[:, :-1], p[:, 1:]
    return np.concatenate([np.minimum(u, v), np.maximum(u, v)], axis=2)


def _boxes_meet(a, b, eps):
    a, b = a[:, :, None, :], b[:, None, :, :]
    return ((a[..., 0] <= b[..., 2] + eps) & (b[..., 0] <= a[..., 2] + eps)
            & (a[..., 1] <= b[..., 3] + eps) & (b[..., 1] <= a[..., 3] + eps))


def _crossings(p, pb, q, qb, sx, sy, sr) -> Tuple[np.ndarray, np.ndarray]:
    """Crossings of curve pairs ``p[k]``, ``q[k]`` and how many of them are below 30
    degrees. Points inside the circle of a shared place (``sr`` >= 0) do not count.

    JS: FlowLayout.js:crossings
    """
    m = len(p)
    count, acute = np.zeros(m, dtype=np.int64), np.zeros(m, dtype=np.int64)
    near = np.nonzero(~((pb[:, 0] > qb[:, 2]) | (qb[:, 0] > pb[:, 2]) | (pb[:, 1] > qb[:, 3]) | (qb[:, 1] > pb[:, 3])))[0]
    if not len(near):
        return count, acute
    p, q = p[near], q[near]
    # boxes of parts of 6 segments first, then of the segments in the parts that meet (a
    # little wider than needed: rounding)
    eps = 1e-6
    k, i, j = np.nonzero(_boxes_meet(_part_boxes(p), _part_boxes(q), eps))
    if not len(k):
        return count, acute
    pi, qj = _PART_POINTS[i], _PART_POINTS[j]
    e, si, sj = np.nonzero(_boxes_meet(_segment_boxes(p[k[:, None], pi]), _segment_boxes(q[k[:, None], qj]), eps))
    if not len(e):
        return count, acute
    k, i, j = k[e], i[e] * _PART + si, j[e] * _PART + sj
    ax, ay, bx, by = p[k, i, 0], p[k, i, 1], q[k, j, 0], q[k, j, 1]
    rx, ry = p[k, i + 1, 0] - ax, p[k, i + 1, 1] - ay
    tx, ty = q[k, j + 1, 0] - bx, q[k, j + 1, 1] - by
    d = rx * ty - ry * tx
    nz = d != 0
    dd = np.where(nz, d, 1.0)
    t = ((bx - ax) * ty - (by - ay) * tx) / dd
    u = ((bx - ax) * ry - (by - ay) * rx) / dd
    ok = nz & ~((t < 0) | (t >= 1) | (u < 0) | (u >= 1))
    g = near[k]
    S = sr[g]
    ex, ey = ax + t * rx - sx[g], ay + t * ry - sy[g]
    ok &= ~((S >= 0) & (ex * ex + ey * ey < (S + 1) * (S + 1)))
    dot = rx * tx + ry * ty
    sharp = ok & (3 * d * d < dot * dot)
    return np.bincount(g[ok], minlength=m), np.bincount(g[sharp], minlength=m)


def _runs_along(p, pb, q, qb, gap, sx, sy, sr, clear) -> np.ndarray:
    """Share of curve ``p[k]`` that runs on top of ``q[k]`` (a plain crossing counts as 0).

    JS: FlowLayout.js:runsAlong
    """
    out = np.zeros(len(p))
    near = np.nonzero(~((pb[:, 0] > qb[:, 2] + gap) | (qb[:, 0] > pb[:, 2] + gap)
                        | (pb[:, 1] > qb[:, 3] + gap) | (qb[:, 1] > pb[:, 3] + gap)))[0]
    if not len(near):
        return out
    s = np.arange(2, NSEG - 1, 2)
    x, y = p[near][:, s, 0], p[near][:, s, 1]
    g = gap[near][:, None]
    b = qb[near]
    use = ~((x < b[:, :1] - g) | (x > b[:, 2:3] + g) | (y < b[:, 1:2] - g) | (y > b[:, 3:4] + g))
    dx, dy = x - sx[near][:, None], y - sy[near][:, None]
    use &= ~((sr[near] >= 0)[:, None] & (dx * dx + dy * dy < (clear * clear)[near][:, None]))
    k, c = np.nonzero(use)
    if not len(k):
        return out
    # only the parts of the other curve that are near the point
    parts, px, py, pg = _part_boxes(q[near]), x[k, c], y[k, c], gap[near[k]]
    b = parts[k]
    m, part = np.nonzero((px[:, None] >= b[:, :, 0] - pg[:, None]) & (px[:, None] <= b[:, :, 2] + pg[:, None])
                         & (py[:, None] >= b[:, :, 1] - pg[:, None]) & (py[:, None] <= b[:, :, 3] + pg[:, None]))
    close = _curve_dist2(q[near[k[m]][:, None], _PART_POINTS[part]], px[m], py[m]) < pg[m] * pg[m]
    hit = np.bincount(m[close], minlength=len(k)) > 0
    hits = np.bincount(k[hit], minlength=len(near))
    out[near] = np.where(hits < 2, 0.0, (hits - 1) / len(s))
    return out


def _flow_table(nodes, flows) -> Tuple[List[dict], List[dict]]:
    ns = [{"x": float(p["x"]), "y": float(p["y"]), "r": float(p["r"])} for p in nodes]
    fs = [{"a": int(f["a"]), "b": int(f["b"]), "w": float(f["w"]), "v": float(f["v"]), "head": f.get("head")}
          for f in flows]
    return ns, fs


def force_layout(nodes: Sequence[Mapping[str, float]], flows: Sequence[Mapping[str, Any]],
                 options: Optional[Mapping[str, Any]] = None) -> LayoutResult:
    """Automatic line layout: one control point of a quadratic curve per flow.

    Parameters
    ----------
    nodes : ``[{"x", "y", "r"}]``
        Circle centers and radii in pixels at the reference scale (y down).
    flows : ``[{"a", "b", "w", "v", "head"}]``
        Node numbers, line width, value and, for flows with an arrowhead at ``b``, its size
        ``{"len", "half"}`` (otherwise ``None``).
    options : changes to :data:`LAYOUT_DEFAULTS`; ``refineOptions`` changes :data:`REFINE_DEFAULTS`.

    The result is the same as in the web app: only ``+ - * /`` and square roots are used, in the
    same order, without random numbers.

    JS: FlowLayout.js:force
    """
    with np.errstate(all="ignore"):
        return _force(nodes, flows, {**LAYOUT_DEFAULTS, **(options or {})})


def _force(nodes, flows_in, o) -> LayoutResult:
    nodes, flows_in = _flow_table(nodes, flows_in)
    order = _order(nodes, flows_in)
    flows = [flows_in[i] for i in order]
    stats = {"uncrossed": 0, "moved": 0, "unresolved": 0, "symmetrized": 0}
    n, nn = len(flows), len(nodes)
    if not n:
        return LayoutResult([], [], stats)
    g = _Geo(nodes, flows, o)
    ax, ay, bx, by, mx, my, B = g.ax, g.ay, g.bx, g.by, g.mx, g.my, g.B
    ux, uy = (bx - ax) / B, (by - ay) / B
    Bmax = float(B.max())
    locked = np.zeros(n, dtype=bool)
    ns = np.array([min(o["maxSamples"], max(3, int(G.js_round(b / o["spacing"])))) for b in B.tolist()], dtype=np.int64)
    off = np.concatenate([[0], np.cumsum(ns)])
    T = int(off[-1])
    X0, X1 = float(min(ax.min(), bx.min())), float(max(ax.max(), bx.max()))
    Y0, Y1 = float(min(ay.min(), by.min())), float(max(ay.max(), by.max()))
    W, H = (X1 - X0) * (o["canvas"] - 1) / 2, (Y1 - Y0) * (o["canvas"] - 1) / 2
    X0, X1, Y0, Y1 = X0 - W, X1 + W, Y0 - H, Y1 + H

    def clamp(i, x, y):
        """Flow rectangle, then canvas: pull towards the midpoint (JS: FlowLayout.js:clamp)."""
        dx, dy = x - mx[i], y - my[i]
        along, across = np.abs(dx * ux[i] + dy * uy[i]), np.abs(dy * ux[i] - dx * uy[i])
        f = np.maximum(along / (B[i] / 2), across / (B[i] * o["box"]))
        f = np.where(f > 1, f, 1.0)
        dx, dy = dx / f, dy / f
        f = np.ones_like(dx)
        f = np.where(mx[i] + dx > X1, np.minimum(f, (X1 - mx[i]) / dx), f)
        f = np.where(mx[i] + dx < X0, np.minimum(f, (X0 - mx[i]) / dx), f)
        f = np.where(my[i] + dy > Y1, np.minimum(f, (Y1 - my[i]) / dy), f)
        f = np.where(my[i] + dy < Y0, np.minimum(f, (Y0 - my[i]) / dy), f)
        return mx[i] + dx * f, my[i] + dy * f

    # samples: number of the flow, position on the curve; a padded [position, flow] index
    owner = np.repeat(np.arange(n), ns)
    pos = np.arange(T) - off[owner]
    t = (pos + 1) / (ns[owner] + 1)
    u = 1 - t
    c0, c1, c2 = u * u, 2 * u * t, t * t
    maxk = int(ns.max())
    pad = np.minimum(off[:-1][None, :] + np.arange(maxk)[:, None], T - 1)
    has = np.arange(maxk)[:, None] < ns[None, :]
    chunk = max(16, int(6e4 // max(T, 1)))          # small enough for the processor's cache

    # flows at each end: [place in the list, flow]; -1 = none
    def incident(end):
        lists = [[j for j in g.inc[int(k)] if j != i] for i, k in enumerate(end)]
        m = max((len(c) for c in lists), default=0)
        out = np.full((m, n), -1, dtype=np.int64)
        for i, c in enumerate(lists):
            out[:len(c), i] = c
        return out
    inc_a, inc_b = incident(g.a), incident(g.b)
    smooth = o["smoothSign"]

    def angular(end, inc):
        """JS: FlowLayout.js:angular"""
        if not inc.shape[0]:
            return np.zeros(n)
        qx, qy = g.NX[end], g.NY[end]
        x, y = g.cx - qx, g.cy - qy
        d = np.sqrt(x * x + y * y)
        d = np.where(d == 0, 1e-9, d)
        x, y = x / d, y / d
        X, Y = g.cx[inc] - qx, g.cy[inc] - qy
        e = np.sqrt(X * X + Y * Y)
        e = np.where(e == 0, 1e-9, e)
        X, Y = X / e, Y / e
        sin = X * y - Y * x
        chord2 = (X - x) * (X - x) + (Y - y) * (Y - y)
        sg = sin / np.sqrt(sin * sin + smooth * smooth) if smooth else np.sign(sin)
        q = 1 / (1 + o["angleK"] * chord2 / 16)      # JS: FlowLayout.js:expNeg
        q = q * q
        q = q * q
        q = q * q
        return _seq_sum(np.where(inc >= 0, sg * (q * q), 0.0))

    # pairs of flows that share a place, in the order the web app visits them
    pi, pj, pk = [], [], []
    for k, L in enumerate(g.inc):
        for s, i in enumerate(L):
            iA = flows[i]["b"] if flows[i]["a"] == k else flows[i]["a"]
            for j in L[s + 1:]:
                if iA != (flows[j]["b"] if flows[j]["a"] == k else flows[j]["a"]):
                    pi.append(i)
                    pj.append(j)
                    pk.append(k)
    pi, pj, pk = (np.array(v, dtype=np.int64) for v in (pi, pj, pk))

    def pair_crosses(sel):
        out = np.zeros(len(sel), dtype=bool)
        for s in range(0, len(sel), 2000):
            e = sel[s:s + 2000]
            i, j, k = pi[e], pj[e], pk[e]
            out[s:s + 2000] = _crossings(g.P[i], g.bb[i], g.P[j], g.bb[j], g.NX[k], g.NY[k], g.NR[k])[0] > 0
        return out

    def uncross():
        flag = np.zeros(len(pi), dtype=bool)
        sel = np.nonzero(~(locked[pi] | locked[pj]))[0]
        flag[sel] = pair_crosses(sel)
        at = -1
        while True:
            nxt = np.nonzero(flag[at + 1:])[0]
            if not len(nxt):
                return
            at += 1 + int(nxt[0])
            i, j, k = int(pi[at]), int(pj[at]), int(pk[at])
            iA = flows[i]["b"] if flows[i]["a"] == k else flows[i]["a"]
            jA = flows[j]["b"] if flows[j]["a"] == k else flows[j]["a"]
            sx, sy = nodes[k]["x"], nodes[k]["y"]
            ci, cj = (float(g.cx[i]), float(g.cy[i])), (float(g.cx[j]), float(g.cy[j]))
            M = _line_line(nodes[iA]["x"], nodes[iA]["y"], *ci, sx, sy, *cj)
            Q = _line_line(nodes[jA]["x"], nodes[jA]["y"], *cj, sx, sy, *ci)
            if M is None or Q is None:
                continue
            g.cx[i], g.cy[i] = clamp(i, *M)
            g.cx[j], g.cy[j] = clamp(j, *Q)
            g.refresh([i, j])
            stats["uncrossed"] += 1
            rest = np.arange(at + 1, len(pi))
            touched = (pi[rest] == i) | (pj[rest] == i) | (pi[rest] == j) | (pj[rest] == j)
            rest = rest[touched & ~(locked[pi[rest]] | locked[pj[rest]])]
            flag[rest] = pair_crosses(rest)

    sp = _spiral_steps(o)

    def spiral(i) -> bool:
        """First free control point on a spiral around the present one (JS: FlowLayout.js:spiral)."""
        x, y = g.cx[i] + sp[0] * sp[2], g.cy[i] + sp[1] * sp[2]
        along = np.abs((x - mx[i]) * ux[i] + (y - my[i]) * uy[i])
        across = np.abs((y - my[i]) * ux[i] - (x - mx[i]) * uy[i])
        ok = np.nonzero((along <= B[i] / 2) & (across <= B[i] * o["box"]) & (x >= X0) & (x <= X1) & (y >= Y0) & (y <= Y1))[0]
        # only places near the flow rectangle can be in the way (a quadratic curve goes half as
        # far out as its control point)
        R = g.NR + g.w[i] / 2 + o["clearance"]
        qx, qy = g.NX - mx[i], g.NY - my[i]
        k = np.nonzero((np.arange(nn) != g.a[i]) & (np.arange(nn) != g.b[i])
                       & (np.abs(qx * ux[i] + qy * uy[i]) <= B[i] / 2 + R + 1e-3)
                       & (np.abs(qy * ux[i] - qx * uy[i]) <= B[i] * o["box"] / 2 + R + 1e-3))[0]
        # most positions are out because a place is clearly on the curve: a few points show it
        near = k
        R = R[k] * (1 - 1e-9)
        R2 = np.where(R > 0, R * R, 0.0)
        for m in (12, 7, 17, 3, 21, 10, 14, 5, 19):
            if not len(ok) or not len(k):
                break
            qx = (_CA[m] * ax[i] + _CC[m] * bx[i] + _CB[m] * x[ok])[:, None] - g.NX[k]
            qy = (_CA[m] * ay[i] + _CC[m] * by[i] + _CB[m] * y[ok])[:, None] - g.NY[k]
            ok = ok[~(qx * qx + qy * qy < R2).any(axis=1)]
        size = 16
        s = 0
        while s < len(ok):
            e = ok[s:s + size]
            free = np.nonzero(g.overlap(np.full(len(e), i), x[e], y[e], any_only=True, places=near) == 0)[0]
            if len(free):
                g.set(i, float(x[e[free[0]]]), float(y[e[free[0]]]))
                return True
            s += size
            size = min(size * 2, 256)
        return False

    def touching() -> List[int]:
        """JS: FlowLayout.js:touching"""
        idx = np.nonzero(~locked)[0]
        v = g.overlap(idx, g.cx[idx], g.cy[idx], g.P[idx])
        bad = [(float(d), int(i)) for d, i in zip(v, idx) if d > 0]
        return [i for d, i in sorted(bad, key=lambda b: (-b[0], b[1]))]

    wait = 0
    iters = o["iterations"]
    own_skip = (np.arange(nn)[:, None] == g.a) | (np.arange(nn)[:, None] == g.b)
    for it in range(iters):
        w = 1 - it / iters
        sx = c0 * ax[owner] + c1 * g.cx[owner] + c2 * bx[owner]
        sy = c0 * ay[owner] + c1 * g.cy[owner] + c2 * by[owner]
        # 1. flows push flows
        Fx, Fy, Sw = np.empty(T), np.empty(T), np.empty(T)
        for s in range(0, T, chunk):
            e = slice(s, min(s + chunk, T))
            dx, dy = sx[e] - sx[:, None], sy[e] - sy[:, None]
            d2 = dx * dx + dy * dy
            q = np.where((d2 < 1e-12) | (owner[:, None] == owner[e]), 0.0, 1 / (d2 * d2))
            Fx[e], Fy[e], Sw[e] = _seq_sum(dx * q), _seq_sum(dy * q), _seq_sum(q)
        ok = Sw > 0
        Fx, Fy = np.where(ok, Fx / Sw, 0.0), np.where(ok, Fy / Sw, 0.0)
        ex, ey = _seq_sum(np.where(has, Fx[pad], 0.0)), _seq_sum(np.where(has, Fy[pad], 0.0))
        length = _seq_sum(np.where(has, np.sqrt(Fx * Fx + Fy * Fy)[pad], 0.0))
        per = np.where(length > 0, np.sqrt(ex * ex + ey * ey) / length, 0.0)
        ex, ey = ex / ns, ey / ns
        # 2. places push flows: the nearest sample of each flow
        dx, dy = sx - g.NX[:, None], sy - g.NY[:, None]
        d2 = dx * dx + dy * dy
        near = np.argmin(np.where(has[None], d2[:, pad], np.inf), axis=1)      # [node, flow]
        at = off[:-1][None, :] + near
        row = np.arange(nn)[:, None]
        best = d2[row, at]
        q = np.where(own_skip | (best < 1e-12), 0.0, 1 / (best * best))
        fx, fy, sw = _seq_sum(dx[row, at] * q), _seq_sum(dy[row, at] * q), _seq_sum(q)
        ok = sw > 0
        fx, fy = np.where(ok, fx / sw, fx), np.where(ok, fy / sw, fy)
        # 3. anti-torsion, 4. spring, 5. angles at places
        cx, cy = g.cx, g.cy
        along = (cx - mx) * ux + (cy - my) * uy
        spring = ((o["kLong"] - o["kShort"]) * B / Bmax + o["kShort"]) * (per * o["peripheral"] + 1)
        sa, sb = angular(g.a, inc_a), angular(g.b, inc_b)
        dax, day, dbx, dby = cx - ax, cy - ay, cx - bx, cy - by
        rx, ry = -day * sa - dby * sb, dax * sa + dbx * sb
        lim = np.sqrt(np.minimum(dax * dax + day * day, dbx * dbx + dby * dby)) / o["angleClamp"]
        rl = np.sqrt(rx * rx + ry * ry)
        over = rl > lim
        rx, ry = np.where(over, rx * (lim / rl), rx), np.where(over, ry * (lim / rl), ry)
        a1 = (w - w * w) * o["wAngle"]
        x = cx + w * (o["wFlows"] * ex + o["wNodes"] * fx - o["wTorsion"] * along * ux + o["wSpring"] * spring * (mx - cx)) + a1 * rx
        y = cy + w * (o["wFlows"] * ey + o["wNodes"] * fy - o["wTorsion"] * along * uy + o["wSpring"] * spring * (my - cy)) + a1 * ry
        x, y = clamp(slice(None), x, y)
        g.cx, g.cy = np.where(locked, cx, x), np.where(locked, cy, y)
        g.refresh()

        if o["uncross"] and len(pi):
            uncross()
        if o["avoid"] and it > iters * 0.1:
            if wait <= 0:
                bad = touching()
                count = math.ceil(len(bad) / max(1, iters - it - 1))
                for i in bad:
                    if count <= 0:
                        break
                    if spiral(i):
                        locked[i] = True
                        stats["moved"] += 1
                        count -= 1
                wait = math.floor((iters - it) / (len(bad) + 1) / 2)
            else:
                wait -= 1
    if o["repair"]:
        for i in touching():
            if spiral(i):
                stats["moved"] += 1
                locked[i] = True
    if o["refine"]:
        stats["refined"] = _refine(g, True)
    if o["avoid"]:
        stats["unresolved"] = int(np.count_nonzero(g.overlap(np.arange(n), g.cx, g.cy, g.P) > 0))
    return _in_input_order(order, g, stats)


def _in_input_order(order, g, stats) -> LayoutResult:
    cx, cy = [0.0] * len(order), [0.0] * len(order)
    for i, orig in enumerate(order):
        cx[orig], cy[orig] = float(g.cx[i]), float(g.cy[i])
    return LayoutResult(cx, cy, stats)


def _line_line(x1, y1, x2, y2, x3, y3, x4, y4) -> Optional[Tuple[float, float]]:
    """JS: FlowLayout.js:lineLine"""
    d = (x1 - x2) * (y3 - y4) - (y1 - y2) * (x3 - x4)
    if abs(d) < 1e-9:
        return None
    a, b = x1 * y2 - y1 * x2, x3 * y4 - y3 * x4
    return (a * (x3 - x4) - (x1 - x2) * b) / d, (a * (y3 - y4) - (y1 - y2) * b) / d


def _spiral_steps(o) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Directions and radii of the Archimedean spiral (turned with a rational rotation).

    JS: FlowLayout.js:spiral
    """
    gap = step = o["clearance"]
    dx, dy, r = 1.0, 0.0, gap / 2
    X, Y, R = [], [], []
    for _ in range(o["maxSpiral"]):
        X.append(dx)
        Y.append(dy)
        R.append(r)
        t = min(step / r, 1) / 2
        q = 1 + t * t
        co, si = (1 - t * t) / q, 2 * t / q
        dx, dy = dx * co - dy * si, dx * si + dy * co
        r += gap * 2 * t / 6.283185307179586
    return np.array(X), np.array(Y), np.array(R)


def _refine(g: _Geo, keep_start: bool) -> int:
    """Local search: one flow at a time (large first) tries symmetric arcs, then skewed ones
    if the best still touches something, and keeps the lowest score.

    JS: FlowLayout.js:refine
    JS: FlowLayout.js:score
    """
    o = {**REFINE_DEFAULTS, **(g.o.get("refineOptions") or {})}
    n = g.n
    J = np.arange(n)
    a, b = g.a, g.b
    # shared place of each pair of flows (-1 = none)
    fa, fb = a[:, None], b[:, None]
    sh = np.where((fa == a) | (fa == b), fa, np.where((fb == a) | (fb == b), fb, -1))
    sym_a, sym_h, skew_a, skew_h = [], [], [], []
    for h in o["bulges"]:
        sym_h.append(h)
        if h:
            sym_h.append(-h)
    sym_a = [0.0] * len(sym_h)
    for s in o["skew"]:
        for h in o["bulges"]:
            if h:
                skew_a += [s, s]
                skew_h += [h, -h]
    sym = (np.array(sym_a), np.array(sym_h, dtype=float))
    skew = (np.array(skew_a), np.array(skew_h, dtype=float))

    def cheap(i, x, y, along, h):
        """Bulge, skew, angles at the two places and touched circles."""
        d0 = np.abs(h) - o["bulge0"]
        c = o["cBulge"] * d0 * d0 + np.where(np.abs(along) > 0.02, o["cSkew"] * (1 + 2 * np.abs(along)), 0.0)
        f = g.flows[i]
        for end in (f["a"], f["b"]):
            L = np.array([m for m in g.inc[end] if m != i], dtype=np.int64)
            if not len(L):
                continue
            qx, qy, qr = g.NX[end], g.NY[end], g.NR[end]
            dx, dy = x - qx, y - qy
            d = np.sqrt(dx * dx + dy * dy)
            d = np.where(d == 0, 1e-9, d)
            X, Y = g.cx[L] - qx, g.cy[L] - qy
            D = np.sqrt(X * X + Y * Y)
            D = np.where(D == 0, 1e-9, D)
            u, v = (X / D)[:, None] - dx / d, (Y / D)[:, None] - dy / d
            ch = np.sqrt(u * u + v * v)
            need = np.full(len(L), float(o["angleChord"]))
            ha = g.heads[i] if g.heads[i] and f["b"] == end else None
            for m, other in enumerate(L):
                f2 = g.flows[other]
                hb = g.heads[other] if g.heads[other] and f2["b"] == end else None
                if ha or hb:          # arrowheads need room
                    room = ((ha["half"] if ha else f["w"] / 2) + (hb["half"] if hb else f2["w"] / 2) + 1) / \
                           (qr + max(ha["len"] if ha else 0, hb["len"] if hb else 0))
                    need[m] = min(1, max(need[m], room))
            k = 1 - ch / need[:, None]
            terms = np.where(ch < need[:, None], o["cAngle"] * k * k, 0.0)
            c = _seq_sum(np.vstack([c[None, :], terms]))
        polys = g.polylines(np.full(len(x), i), x, y)
        ov = g.overlap(np.full(len(x), i), x, y, polys)
        return np.where(ov > 0, c + (o["cTouch"] + o["cTouchDepth"] * ov), c), polys

    def full(i, c, polys):
        """Adds crossings and parts that run on top of other lines."""
        m = len(c)
        others = J[J != i]
        k = len(others)
        if not k:
            return c
        bb = g.bounds(polys)
        ci = np.repeat(np.arange(m), k)
        oj = np.tile(others, m)
        s = sh[i, oj]
        has = s >= 0
        sx, sy, sr = np.where(has, g.NX[s], 0.0), np.where(has, g.NY[s], 0.0), np.where(has, g.NR[s], -1.0)
        p, pb, q, qb = polys[ci], bb[ci], g.P[oj], g.bb[oj]
        cnt, acute = _crossings(p, pb, q, qb, sx, sy, sr)
        t1 = cnt * np.where(has, o["cSibling"], o["cCross"]) + acute * o["cAcute"]
        rows = [c[None, :], np.where(cnt > 0, t1, 0.0).reshape(m, k).T]
        if o["cAlong"]:
            run = _runs_along(p, pb, q, qb, (g.w[i] + g.w[oj]) / 2 + 1, sx, sy, sr,
                              np.where(has, sr + np.minimum(g.B[i], g.B[oj]) / 3, 0.0))
            rows.append((o["cAlong"] * run).reshape(m, k).T)
        return _seq_sum(np.vstack(rows))

    changed = 0
    for pas in range(o["passes"]):
        moved = 0
        for i in range(n):
            dx, dy, mx, my = g.bx[i] - g.ax[i], g.by[i] - g.ay[i], g.mx[i], g.my[i]
            B2 = g.B[i] * g.B[i]
            x0, y0 = g.cx[i], g.cy[i]
            ex, ey = x0 - mx, y0 - my
            al, hh = (ex * dx + ey * dy) / B2, (ey * dx - ex * dy) / B2
            if not keep_start and pas == 0:
                best = math.inf
            else:
                c, polys = cheap(i, np.array([x0]), np.array([y0]), np.array([al]), np.array([hh]))
                best = float(full(i, c, polys)[0]) - 1e-6
            bx, by = x0, y0

            def search(cand, best, bx, by):
                """Lowest score of the candidates, the first one if equal. Candidates whose
                cheap part is already too high are left out."""
                aa, h = cand
                x, y = mx + aa * dx - h * dy, my + aa * dy + h * dx
                c, polys = cheap(i, x, y, aa, h)
                todo = np.argsort(c, kind="stable")
                top, where = best, -1
                for s in range(0, len(todo), 4):
                    e = todo[s:s + 4]
                    e = e[c[e] <= top]
                    if not len(e):
                        break
                    for v, k in zip(full(i, c[e], polys[e]).tolist(), e.tolist()):
                        if v < top or (v == top and 0 <= k < where):
                            top, where = v, k
                return (top, x[where], y[where]) if where >= 0 else (best, bx, by)
            best, bx, by = search(sym, best, bx, by)
            if best > o["cSibling"]:
                best, bx, by = search(skew, best, bx, by)
            if bx != x0 or by != y0:
                g.set(i, float(bx), float(by))
                moved += 1
        changed += moved
        if not moved:
            break
    return changed


def arc_layout(nodes: Sequence[Mapping[str, float]], flows: Sequence[Mapping[str, Any]],
               options: Optional[Mapping[str, Any]] = None) -> LayoutResult:
    """The local search of :func:`force_layout` alone, started from straight lines.

    JS: FlowLayout.js:arcs
    """
    nodes, flows = _flow_table(nodes, flows)
    order = _order(nodes, flows)
    if not flows:
        return LayoutResult([], [], {"changed": 0})
    with np.errstate(all="ignore"):
        g = _Geo(nodes, [flows[i] for i in order], {**LAYOUT_DEFAULTS, **(options or {})})
        return _in_input_order(order, g, {"changed": _refine(g, False)})


def uniform_layout(nodes: Sequence[Mapping[str, float]], flows: Sequence[Mapping[str, Any]], k: float,
                   directed: bool = False) -> LayoutResult:
    """The same arc for every flow (``k`` = bulge as a share of the length; 0 = straight).

    Undirected flows bow up, vertical ones to the left, whichever place comes first.

    JS: FlowLayout.js:uniform
    """
    cx, cy = [], []
    for f in flows:
        A, B = nodes[f["a"]], nodes[f["b"]]
        dx, dy = B["x"] - A["x"], B["y"] - A["y"]
        s = -1 if not directed and (dx > 0 or (dx == 0 and dy < 0)) else 1
        cx.append((A["x"] + B["x"]) / 2 - dy * k * s)
        cy.append((A["y"] + B["y"]) / 2 + dx * k * s)
    return LayoutResult(cx, cy, {})


# ------------------------------------------------------------------------------ on the map
def default_bend(kind: str, layout: str, dx: float, dy: float, symbology: Optional[Mapping[str, float]] = None
                 ) -> Tuple[float, float]:
    """Bend ``(along, across)`` of a line that has no curve of its own.

    JS: FlowCurves.js:bend
    """
    if layout == "straight":
        return 0.0, 0.0
    k = G.FULL_ARROW_CURVATURE * (G.symbology(symbology)["curvature"] if layout == "uniform" else 1)
    if kind == "net":
        return 0.0, k                       # to the right of travel, as in directed maps
    return 0.0, -k if dx > 1e-6 or (abs(dx) <= 1e-6 and dy < 0) else k


def center_line(x0: float, y0: float, x1: float, y1: float, r0: float, r1: float, bend: Tuple[float, float],
                end_gap: float = 0.0) -> Optional[List[List[float]]]:
    """Center line of a curved flow from circle edge to circle edge, in pixels
    (``None`` = the places are too close).

    JS: FlowCurves.js:centerLine
    """
    dx, dy = x1 - x0, y1 - y0
    cx, cy = (x0 + x1) / 2 + bend[0] * dx - bend[1] * dy, (y0 + y1) / 2 + bend[0] * dy + bend[1] * dx
    if not (math.isfinite(cx) and math.isfinite(cy)):
        return None
    if math.sqrt(dx * dx + dy * dy) < r0 + r1 + end_gap + 4:
        return None
    return G.quadratic_between(x0, y0, r0, cx, cy, x1, y1, r1 + end_gap, 2 if bend[0] == 0 and bend[1] == 0 else 40)


def line_path_d(kind: str, style: str, x0: float, y0: float, x1: float, y1: float, width: float, r0: float, r1: float,
                bend: Tuple[float, float], symbology: Optional[Mapping[str, Any]] = None,
                line_style: str = "taperedEnds") -> Optional[str]:
    """SVG path of one undirected (``kind="undirected"``) or net flow with its own bend.

    JS: FlowCurves.js:path
    """
    style = "undirected" if kind == "undirected" else style
    so = G.full_style_options(style)
    pts = center_line(x0, y0, x1, y1, r0, r1, bend, so["endGap"] if so else 0.0)
    if not pts:
        return None
    w = G._jsmax(G._or(G._tonum(width), 0), 0.5)
    return G.symbol_along(pts, w, style, False, symbology, line_style)


def _r4(x: float) -> float:
    return G.js_round(x * 1e4) / 1e4


def _arrow_of(w: float, style: str, symbology) -> Optional[Dict[str, float]]:
    """JS: FlowCurves.js:arrowOf"""
    if style in ("tapered", "tearDrop"):
        return None
    sym = G.symbology(symbology)
    h = (G.half_arrow_head(w, sym) if style in ("curve", "strtHfArw")
         else G.full_arrow_head(w, math.inf, G.full_style_options(style) or {}, sym))
    return {"len": G.js_round(h["len"] * 100) / 100, "half": G.js_round(h["half"] * 100) / 100}


@dataclass
class LineLayout:
    """Line layout of a map: ``bends`` maps ``(source, target)`` to ``(along, across)``.

    ``status``: ``"arranged"`` (calculated now), ``"saved"`` (curves of the project file),
    ``"too_many"`` (not arranged, the same curve is used for all) or the name of another layout.
    """
    layout: str
    bends: Dict[Tuple[str, str], Tuple[float, float]] = field(default_factory=dict)
    status: str = ""
    count: int = 0

    def bend(self, source: str, target: str, kind: str, dx: float, dy: float,
             symbology: Optional[Mapping[str, float]] = None) -> Tuple[float, float]:
        if self.layout == "auto":
            b = self.bends.get((source, target))
            if b is not None:
                return b
        return default_bend(kind, self.layout, dx, dy, symbology)

    def line_curves(self) -> List[list]:
        """The curves as a project file stores them (``lineCurves``)."""
        return [[s, t, a, c] for (s, t), (a, c) in self.bends.items()]


def _frame(links: Sequence[Mapping[str, Any]], others: Sequence[Tuple[float, float, float]]):
    """Places and lines in the reference frame (pixels, y down).

    ``links``: ``{"s", "t", "xy0", "xy1", "r0", "r1", "w", "v", "head"}`` with map coordinates.

    JS: FlowCurves.js:buildInput
    """
    ids: Dict[str, int] = {}
    nodes: List[List[float]] = []

    def node(k, xy, r):
        if k not in ids:
            ids[k] = len(nodes)
            nodes.append([float(xy[0]), -float(xy[1]), float(r)])
        return ids[k]
    flows = [{"a": node(d["s"], d["xy0"], d["r0"]), "b": node(d["t"], d["xy1"], d["r1"]), "w": d["w"], "v": d["v"],
              "head": d["head"]} for d in links]
    if not flows or not all(math.isfinite(p[0]) and math.isfinite(p[1]) for p in nodes):
        return None
    used = len(nodes)
    extra = [(k, xy, r) for k, xy, r in others if k not in ids]
    if len(extra) <= MAX_EXTRA_NODES:
        for k, xy, r in extra:
            node(k, xy, r)
    if not all(math.isfinite(p[0]) and math.isfinite(p[1]) for p in nodes):
        return None                          # as the web app: a place cannot be projected
    x0, x1 = min(p[0] for p in nodes[:used]), max(p[0] for p in nodes[:used])
    y0, y1 = min(p[1] for p in nodes[:used]), max(p[1] for p in nodes[:used])
    w, h = x1 - x0, y1 - y0
    sc = min(REF_W / w if w > 0 else math.inf, REF_H / h if h > 0 else math.inf)
    if not math.isfinite(sc):
        sc = 1.0

    def q(v):
        return G.js_round(v * 100) / 100
    return ([{"x": q((p[0] - x0) * sc), "y": q((p[1] - y0) * sc), "r": q(p[2])} for p in nodes],
            [{**f, "w": q(f["w"])} for f in flows])


def _relative(nodes, flows, res: LayoutResult) -> List[Tuple[float, float]]:
    """Control points relative to the straight lines.

    JS: FlowCurves.js:store
    """
    out = []
    for f, cx, cy in zip(flows, res.cx, res.cy):
        A, B = nodes[f["a"]], nodes[f["b"]]
        dx, dy = B["x"] - A["x"], B["y"] - A["y"]
        L2 = dx * dx + dy * dy
        ex, ey = cx - (A["x"] + B["x"]) / 2, cy - (A["y"] + B["y"]) / 2
        out.append((_r4((ex * dx + ey * dy) / L2), _r4((ey * dx - ex * dy) / L2)) if L2 > 0 else (0.0, 0.0))
    return out


def _saved_bends(curves: Any, keys: Sequence[Tuple[str, str]]) -> Optional[Dict[Tuple[str, str], Tuple[float, float]]]:
    """The curves of a project file, if they are those of the drawn flows.

    JS: FlowCurves.js:usePreset
    """
    from .data import node_key
    if not isinstance(curves, (list, tuple)) or not curves or len(curves) != len(keys):
        return None
    m: Dict[Tuple[str, str], Tuple[float, float]] = {}
    for c in curves:
        if isinstance(c, (list, tuple)) and len(c) >= 4:
            a, b = G._tonum(c[2]), G._tonum(c[3])
            if math.isfinite(a) and math.isfinite(b):
                m[(node_key(c[0]), node_key(c[1]))] = (a, b)
    return m if all(k in m for k in keys) else None


def line_layout(md, flow_styles, node_styles, project, projection: str, *, arrange: Optional[bool] = None,
                use_saved: bool = True) -> Optional[LineLayout]:
    """Line layout of the drawn flows (``None`` for directed flows).

    ``md``: :class:`~flowmapper_org.measures.MapData`; styles from
    :mod:`flowmapper_org.classify`. With the layout *Automatic*, the curves saved in the project
    are used if they belong to the drawn flows; otherwise up to
    :data:`MAX_ARRANGED_AUTOMATICALLY` lines are arranged, and up to :data:`MAX_ARRANGED` with
    ``arrange=True``. ``arrange=False`` never calculates.

    JS: FlowCurves.js:ensure
    """
    from .projections import project_lonlat
    from .tools._js import js_key
    if md is None or md.flow_type.type == "directed" or md.flows.empty:
        return None
    fs, ns = project.flow_settings, project.node_settings
    layout = fs.str("flowLayout", "auto")
    if layout not in LINE_LAYOUTS:
        layout = "auto"
    if layout != "auto":
        return LineLayout(layout, status=layout)
    df = md.flows[md.flows["drawable"] & md.flows["displayed"]]
    n = len(df)
    if n > MAX_ARRANGED:
        return LineLayout(layout, status="too_many", count=n)
    keys = list(zip(df["source"], df["target"]))
    if use_saved:
        saved = _saved_bends(fs.get("lineCurves"), keys)
        if saved is not None:
            return LineLayout(layout, saved, "saved", n)
    if arrange is False or (arrange is None and n > MAX_ARRANGED_AUTOMATICALLY):
        return LineLayout(layout, status="too_many", count=n)

    sw = ns.num("strokeWidth", 0.0)
    sw = 0.0 if math.isnan(sw) else sw
    plain = ns.num("noAttrRadius", 0.0)
    with_values = ns.bool("ifMapAttribute")

    def radius(k):
        r = node_styles.radius_for_value(md.volume_by_node_id.get(js_key(k))) if with_values else plain
        return (0.0 if r is None or math.isnan(float(r)) else float(r)) + sw

    with np.errstate(all="ignore"):
        ax, ay = project_lonlat(projection, df["x0"].to_numpy(float), df["y0"].to_numpy(float))
        bx, by = project_lonlat(projection, df["x1"].to_numpy(float), df["y1"].to_numpy(float))
    ax, ay, bx, by = (np.atleast_1d(np.asarray(v, dtype=float)) for v in (ax, ay, bx, by))
    style, sym = fs.str("flowStyleName", "nyt") or "nyt", G.effective_symbology(fs.get("symbology") or {})
    net = md.flow_type.type == "net"
    links = []
    for i, (s, t, v) in enumerate(zip(df["source"], df["target"], df["volume"])):
        w = G._jsmax(G._or(G._tonum(flow_styles.width_for_volume(v)), 0), 0.5)
        links.append({"s": s, "t": t, "xy0": (ax[i], ay[i]), "xy1": (bx[i], by[i]), "r0": radius(s), "r1": radius(t),
                      "w": w, "v": float(v), "head": _arrow_of(w, style, sym) if net else None})
    others = []
    if ns.bool("showNoFlowNodes") and md.node_ids:
        from .data import node_key
        pos = np.asarray(md.positions, dtype=float).reshape(-1, 2)
        with np.errstate(all="ignore"):
            ox, oy = project_lonlat(projection, pos[:, 0], pos[:, 1])
        ox, oy = np.atleast_1d(np.asarray(ox, dtype=float)), np.atleast_1d(np.asarray(oy, dtype=float))
        for i, nid in enumerate(md.node_ids):
            r = node_styles.radius[i] if i < len(node_styles.radius) else 0.0
            others.append((node_key(nid), (ox[i], oy[i]), (0.0 if r is None or math.isnan(float(r)) else float(r)) + sw))
    frame = _frame(links, others)
    if frame is None:
        return LineLayout(layout, status="uniform", count=n)
    nodes, flows = frame
    bends = _relative(nodes, flows, force_layout(nodes, flows))
    return LineLayout(layout, dict(zip(keys, bends)), "arranged", n)


def too_many_lines(n: int) -> str:
    """Notice when undirected or net flows are not arranged.

    JS: FlowCurves.js:status
    """
    if n > MAX_ARRANGED:
        return (f"More than {MAX_ARRANGED} lines: the same curve is used for all. Show fewer flows to arrange them.")
    return (f"More than {MAX_ARRANGED_AUTOMATICALLY} lines: the same curve is used for all. "
            "Call arrange_flows(project) to arrange them.")


def arrange_flows(project, projection: Optional[str] = None, *, save: bool = True) -> LineLayout:
    """Arrange the lines of an undirected or net flow map and keep the curves in the project.

    The same as FlowMapper's automatic line layout, also for 201 to 500 lines, for which the web
    app waits for the *Arrange lines* button. With ``save=True`` the curves are stored in
    ``project.flow_settings["lineCurves"]``, so maps and the saved project use them at once.
    Raises ``ValueError`` for directed flows, for another line layout and for more than 500 lines.

    JS: FlowCurves.js:request
    """
    from .classify import flow_styles, node_styles
    from .measures import prepare_map_data
    from .projections import resolve_projection
    md = prepare_map_data(project)
    if md.flow_type.type == "directed":
        raise ValueError("The lines of directed flows are not arranged; set flowDirection to 'undirected' or 'net'.")
    if (project.flow_settings.str("flowLayout", "auto") or "auto") != "auto":
        raise ValueError("Only the line layout 'auto' is arranged; set flowLayout to 'auto'.")
    fst = flow_styles(md.flows["volume"].tolist(), project.flow_settings, top_volumes=md.top_volume_list,
                      flow_type=md.flow_type)
    nst = node_styles(list(md.node_values), project.node_settings)
    proj = resolve_projection(projection or project.basemap_settings.get("projection"), [])
    res = line_layout(md, fst, nst, project, proj, arrange=True, use_saved=False)
    if res.status == "too_many":
        raise ValueError(f"{res.count} lines: at most {MAX_ARRANGED} can be arranged. Show fewer flows.")
    if save:
        project.flow_settings["lineCurves"] = res.line_curves()
    return res
