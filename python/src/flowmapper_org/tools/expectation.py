"""Tools > Normalize Flows: observed flows against the flows *expected* from a model.

A port of FlowMapper.org's ``ExpectationModels.js`` (version 2.4), vectorised with numpy.
Every model gives an expected flow for pairs of different places,
``E(i, j) = a(i) * b(j) * K(i, j)``; flows inside a place are left out. ``O`` and ``D`` are the
observed out- and in-flow totals, ``F`` the total flow, ``m`` the size of a place (a column of
the node table, or its flow totals), ``d`` the great-circle distance and ``f(d)`` a power or
exponential distance effect.

======================  ==========================================================  =========
model                   expected flow                                               needs
======================  ==========================================================  =========
``flow_adjusted``       O D / (F - sum(O D) / F); Guo 2009 (default)                flows
``configuration``       O D / F; Leicht & Newman 2008                               flows
``quasi_independence``  a b, every O and D kept; Goodman 1968 (IPF)                 flows
``population``          proportional to m(i) m(j)                                   size
``gravity``             k m(i)^p m(j)^q f(d); Flowerdew & Aitkin 1982 (Poisson)     distance
``gravity_production``  every O kept; Wilson 1971                                   distance
``gravity_attraction``  every D kept; Wilson 1971                                   distance
``gravity_doubly``      every O and D kept; Wilson 1971                             distance
``distance_binned``     m(i) m(j) f(d), f measured from the data; Expert et al.     distance
                        2011
``radiation``           Simini et al. 2012, normalised as in Masucci et al. 2013    distance
``radiation_extended``  with a scale parameter alpha; Yang et al. 2014              distance
``opportunities``       intervening opportunities; Schneider 1959                   distance
``pwo``                 population-weighted opportunities; Yan et al. 2014          distance
======================  ==========================================================  =========

Parameters are fitted by maximum likelihood.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Iterable, Optional, Sequence

import numpy as np
import pandas as pd

from ..data import js_number_to_string, node_key, parse_volume
from ._js import table_columns, table_rows
from .fields import flow_fields_or_guess, guess_node_fields

__all__ = ["EXPECTATION_MODELS", "MAX_DISTANCE_NODES", "MAX_PAIR_ROWS", "FlowSystem", "build_flow_system",
           "normalize_flows", "columns_to_csv"]

#: What each model needs. JS: ExpectationModels.js:EXPECTATION_MODELS
EXPECTATION_MODELS: dict[str, dict] = {
    "flow_adjusted": {"needs": "flows"},
    "configuration": {"needs": "flows"},
    "quasi_independence": {"needs": "flows"},
    "population": {"needs": "mass"},
    "gravity": {"needs": "distance", "mass": True, "deterrence": True},
    "gravity_production": {"needs": "distance", "mass": True, "deterrence": True},
    "gravity_attraction": {"needs": "distance", "mass": True, "deterrence": True},
    "gravity_doubly": {"needs": "distance", "mass": False, "deterrence": True},
    "distance_binned": {"needs": "distance", "mass": True, "bins": True},
    "radiation": {"needs": "distance", "mass": True, "opportunities": True},
    "radiation_extended": {"needs": "distance", "mass": True, "opportunities": True},
    "opportunities": {"needs": "distance", "mass": True, "opportunities": True},
    "pwo": {"needs": "distance", "mass": True, "opportunities": True},
}

MAX_DISTANCE_NODES = 5000   #: node limit of the distance models (n x n tables), as in the web app
MAX_PAIR_ROWS = 1_000_000   #: row limit with ``include_zero=True``, as in the web app
EARTH_RADIUS_KM = 6371.0088


# ---------------------------------------------------------------------- flow table
@dataclass
class FlowSystem:
    """Places and one entry per origin-destination pair (indices into ``ids``)."""
    ids: list
    origin: np.ndarray
    destination: np.ndarray
    volume: np.ndarray
    within: np.ndarray
    stats: dict


def build_flow_system(origins: Sequence[str], destinations: Sequence[str], volumes: Sequence[float],
                      keep_zero_nodes: bool = False) -> FlowSystem:
    """Node list (first appearance) and flows per pair; repeated pairs are added up.

    Rows without an ID or a finite volume, and rows with a negative volume, are left out and
    counted in ``stats``. Places that only have zero volumes are kept with ``keep_zero_nodes``.

    JS: ExpectationModels.js:buildFlowSystem
    """
    v = np.asarray(volumes, dtype=np.float64)
    o = np.empty(len(v), dtype=object)
    d = np.empty(len(v), dtype=object)
    o[:] = list(origins)
    d[:] = list(destinations)
    ok = (o != "").astype(bool) & (d != "").astype(bool) & np.isfinite(v)
    neg, zero = ok & (v < 0), ok & (v == 0)
    use = ok & (v >= 0 if keep_zero_nodes else v > 0)
    o, d, v = o[use], d[use], v[use]
    both = np.empty(2 * len(v), dtype=object)
    both[0::2], both[1::2] = o, d
    codes, ids = pd.factorize(both) if len(both) else (np.zeros(0, np.int64), np.zeros(0, object))
    n = len(ids)
    i, j = codes[0::2].astype(np.int64), codes[1::2].astype(np.int64)
    pos = v > 0
    same = pos & (i == j)
    pair = pos & (i != j)
    within = np.bincount(i[same], weights=v[same], minlength=n)
    key, uniq = pd.factorize(i[pair] * max(n, 1) + j[pair])
    uniq = np.asarray(uniq, dtype=np.int64)
    vol = np.bincount(key, weights=v[pair], minlength=len(uniq))
    stats = {"rows": len(ok), "duplicates": int(pair.sum()) - len(uniq), "within": int(same.sum()),
             "invalid": int((~ok).sum()), "negative": int(neg.sum()), "zero": int(zero.sum())}
    return FlowSystem(list(ids), uniq // max(n, 1), uniq % max(n, 1), vol, within, stats)


# ---------------------------------------------------------------------- geometry
def _unit_vectors(x: np.ndarray, y: np.ndarray) -> np.ndarray:
    """JS: ExpectationModels.js:unitVectors"""
    rad = math.pi / 180
    c = np.cos(y * rad)
    return np.stack([c * np.cos(x * rad), c * np.sin(x * rad), np.sin(y * rad)], axis=1)


def _chord_to_km(sq: np.ndarray) -> np.ndarray:
    return 2 * EARTH_RADIUS_KM * np.arcsin(np.minimum(1, np.sqrt(sq) / 2))


def _distance_km(vec: np.ndarray, i: Any, j: Any) -> np.ndarray:
    """Great-circle distance in km.

    JS: ExpectationModels.js:unitDistanceKm
    """
    df = vec[i] - vec[j]
    return _chord_to_km(df[..., 0] * df[..., 0] + df[..., 1] * df[..., 1] + df[..., 2] * df[..., 2])


def _distance_matrix(vec: np.ndarray) -> np.ndarray:
    sq = np.zeros((len(vec), len(vec)))
    for k in range(3):
        df = vec[:, k, None] - vec[None, :, k]
        df *= df
        sq += df
    return _chord_to_km(sq)


# ---------------------------------------------------------------------- models without distance
def _share(total: np.ndarray, s: np.ndarray) -> np.ndarray:
    """``total / s`` where both are positive, else 0.

    JS: ExpectationModels.js:share
    """
    return np.divide(total, s, out=np.zeros(len(total)), where=(total > 0) & (s > 0))


def _margin_expectation(model: str, O: np.ndarray, D: np.ndarray, F: float, mass: Optional[np.ndarray]):
    """JS: ExpectationModels.js:marginExpectation"""
    if model in ("flow_adjusted", "configuration"):
        den = F if model == "configuration" else F - float(O @ D) / F
        with np.errstate(all="ignore"):
            return O / np.float64(den), D, None, {}
    if model == "population":
        s = float(mass.sum())
        return F * mass / (s * s - float(mass @ mass)), mass, None, {}
    # quasi-independence: iterative proportional fitting with an empty diagonal, O(n) per step
    a, b, err, it = np.zeros(len(O)), D / F, math.inf, 0
    B = float(b.sum())
    while it < 20000 and err > 1e-10:
        it += 1
        rest = B - b
        err = float(np.abs(a * rest - O).sum()) / F
        a = _share(O, rest)
        b = _share(D, float(a.sum()) - a)
        B = float(b.sum())
    return a, b, None, {"iterations": it, "margin_error": err, "converged": err <= 1e-6}


# ---------------------------------------------------------------------- gravity models
def _distance_term(vec: np.ndarray, deterrence: str) -> tuple[np.ndarray, float, int]:
    """``h`` of ``K = exp(-beta h)``: d / mean(d) (exponential) or ln d (power), its scale and the
    number of pairs at the same place (half the smallest distance is used for them).

    JS: ExpectationModels.js:distanceTerm
    """
    n = len(vec)
    h = _distance_matrix(vec)
    off = ~np.eye(n, dtype=bool)
    mean = float(h.sum()) / (n * (n - 1))
    if not mean > 0:
        raise ValueError("All nodes are at the same location, so a distance model cannot be used.")
    same = (h <= 0) & off
    zero = int(same.sum()) // 2
    if deterrence == "exponential":
        return h / mean, mean, zero
    h[same] = h[h > 0].min() / 2
    np.fill_diagonal(h, 1.0)   # ln 1 = 0 on the diagonal, which is never used
    return np.log(h), 1.0, zero


def _kernel(h: np.ndarray, beta: float) -> np.ndarray:
    """JS: ExpectationModels.js:fillKernel"""
    K = np.exp(-beta * h)
    np.fill_diagonal(K, 0)
    return K


def _balance(constraint: str, K, O, D, mO, mD, start, tol: float):
    """Balancing factors a, b and the remaining error of the margins.

    JS: ExpectationModels.js:balance, rowSums, columnSums
    """
    if constraint == "production":
        return _share(O, K @ mD), mD, 0.0
    if constraint == "attraction":
        return mO, _share(D, mO @ K), 0.0
    b, a, err, F = (D if start is None else start), None, math.inf, float(O.sum())
    for _ in range(1000):
        s = K @ b
        if a is not None:
            err = float(np.abs(a * s - O).sum()) / F
            if err <= tol:
                break
        a = _share(O, s)
        b = _share(D, a @ K)
    return a, b, err


def _constrained_gravity(constraint: str, sys: FlowSystem, O, D, mO, mD, h, scale: float):
    """Maximum likelihood for beta: the mean distance term of the expected flows equals the
    observed one.

    JS: ExpectationModels.js:constrainedGravity
    """
    hv = h[sys.origin, sys.destination]
    target, size = float(sys.volume @ hv), float(sys.volume @ np.abs(hv))
    state: dict = {"b": None}

    def solve(beta, tol):
        K = _kernel(h, beta)
        a, b, err = _balance(constraint, K, O, D, mO, mD, state["b"] if constraint == "doubly" else None, tol)
        state.update(a=a, b=b, K=K, err=err)

    def f(beta):
        solve(beta, 1e-9)
        return (float(state["a"] @ ((state["K"] * h) @ state["b"])) - target) / (size or 1)

    lo, flo, beta, ok = 0.0, f(0.0), 0.0, True
    sign = 1 if flo > 0 else -1
    limit = 64 if sign > 0 else 8
    if abs(flo) > 1e-10:
        hi = float(sign)
        fhi = f(hi)
        while fhi * sign > 0 and abs(hi) < limit:
            lo, flo = hi, fhi
            hi *= 2
            fhi = f(hi)
        beta = hi
        if fhi * sign > 0:
            ok = False
        else:   # regula falsi (Illinois)
            side = 0
            for _ in range(60):
                beta = (lo * fhi - hi * flo) / (fhi - flo)
                fb = f(beta)
                if abs(fb) < 1e-10 or abs(hi - lo) < 1e-12:
                    break
                if fb * fhi > 0:
                    hi, fhi = beta, fb
                    if side == 1:
                        flo /= 2
                    side = 1
                else:
                    lo, flo = beta, fb
                    if side == -1:
                        fhi /= 2
                    side = -1
    solve(beta, 1e-10)
    return state["a"], state["b"], state["K"], {
        "beta": beta / scale, "converged": ok and state["err"] <= 1e-6, "margin_error": state["err"]}


def _solve_small(M: np.ndarray, y: np.ndarray) -> np.ndarray:
    """Solve a small symmetric system; a parameter that cannot be told apart from the others gets 0.

    JS: ExpectationModels.js:solveSmall
    """
    n = len(y)
    A = np.column_stack([M, y]).astype(np.float64)
    scale = [abs(M[q, q]) or 1 for q in range(n)]
    for i in range(n):
        if abs(A[i, i]) < 1e-11 * scale[i]:
            A[:, i] = 0
            A[i, :] = 0
            A[i, i] = 1
            continue
        for j in range(n):
            if j != i:
                A[j, i:] -= A[j, i] / A[i, i] * A[i, i:]
    return A[:, n] / np.diag(A)


def _poisson_gravity(sys: FlowSystem, mO, mD, h, scale: float, F: float):
    """Unconstrained gravity model, Poisson regression over all pairs (zero flows included).

    JS: ExpectationModels.js:poissonGravity
    """
    n = len(mO)

    def centre(m):
        out = np.full(n, np.nan)
        out[m > 0] = np.log(m[m > 0])
        return out - np.nanmean(out)

    lo, ld = centre(mO), centre(mD)
    ri, ci = np.nonzero(mO > 0)[0], np.nonzero(mD > 0)[0]
    pairs = ri[:, None] != ci[None, :]
    H = h[np.ix_(ri, ci)]
    cnt = int(pairs.sum())
    h_mean = float(H[pairs].sum()) / cnt
    H = H - h_mean
    x1, x2, v = lo[ri], ld[ci], sys.volume
    XT = np.array([v.sum(), v @ lo[sys.origin], v @ ld[sys.destination],
                   v @ (h[sys.origin, sys.destination] - h_mean)])

    def moments(t):
        with np.errstate(over="ignore", invalid="ignore"):
            mu = np.exp(t[0] + t[1] * x1[:, None] + t[2] * x2[None, :] + t[3] * H) * pairs
            m0, muh = mu.sum(1), mu * H
            m2, m3 = mu @ x2, muh.sum(1)
            S = np.array([[m0.sum(), x1 @ m0, m2.sum(), m3.sum()],
                          [0, (x1 * x1) @ m0, x1 @ m2, x1 @ m3],
                          [0, 0, (mu @ (x2 * x2)).sum(), (muh @ x2).sum()],
                          [0, 0, 0, (muh * H).sum()]])
            S = np.triu(S) + np.triu(S, 1).T
            return S, float(t @ XT - S[0, 0])

    t = np.array([math.log(F / cnt), 0.0, 0.0, 0.0])
    S, ll = moments(t)
    ok = False
    for _ in range(100):
        g = XT - S[0]
        step, f, new = _solve_small(S, g), 1.0, None
        for _half in range(40):
            cand = t + f * step
            S2, ll2 = moments(cand)
            if math.isfinite(ll2) and ll2 >= ll - 1e-12 * abs(ll):
                new = (cand, S2, ll2)
                break
            f /= 2
        if new is None:
            ok = bool(np.all(np.abs(g) < 1e-6 * F))
            break
        ok = float(np.max(np.abs(step))) * f < 1e-10
        t, S, ll = new
        if ok:
            break
    a, b = np.zeros(n), np.zeros(n)
    a[ri], b[ci] = np.exp(t[0] + t[1] * x1), np.exp(t[2] * x2)
    K = np.exp(t[3] * (h - h_mean))
    np.fill_diagonal(K, 0)
    return a, b, K, {"beta": -t[3] / scale, "origin_exponent": float(t[1]), "destination_exponent": float(t[2]),
                     "converged": ok}


def _binned_distance(sys: FlowSystem, mO, mD, vec, bins: Optional[int]):
    """Distance effect measured in classes with equal numbers of node pairs.

    JS: ExpectationModels.js:binnedDistance
    """
    n = len(mO)
    iu, ju = np.triu_indices(n, 1)
    d = _distance_km(vec, iu, ju)
    npairs = len(d)
    bins = max(1, min(int(bins or 50), (npairs // 5) or 1))
    srt = np.sort(d)
    edges: list = []
    for i in range(1, bins):
        e = srt[i * npairs // bins]
        if e > srt[0] and (not edges or e > edges[-1]):
            edges.append(e)
    nb = len(edges) + 1
    q = np.searchsorted(np.array(edges), d, side="right")
    den = np.bincount(q, weights=mO[iu] * mD[ju] + mO[ju] * mD[iu], minlength=nb)
    Q = np.zeros((n, n), dtype=np.int64)
    Q[iu, ju] = Q[ju, iu] = q
    num = np.bincount(Q[sys.origin, sys.destination], weights=sys.volume, minlength=nb)
    K = np.divide(num, den, out=np.zeros(nb), where=den > 0)[Q]
    np.fill_diagonal(K, 0)
    return mO, mD, K, {"bins": nb, "converged": True}


# ---------------------------------------------------------------------- opportunity models
def _intervening_mass(vec: np.ndarray, m: np.ndarray) -> np.ndarray:
    """``s(i, j)``: size within the circle around i that reaches j, without i and j. Places at the
    same distance as j are inside the circle.

    JS: ExpectationModels.js:interveningMass
    """
    n = len(m)
    s = np.zeros((n, n))
    for i in range(n):
        d = _distance_km(vec, i, slice(None))
        order = np.argsort(d, kind="stable")
        order = order[order != i]
        ds, cum = d[order], np.cumsum(m[order])
        limit = ds * (1 + 1e-9) + 1e-9
        starts = np.concatenate([[0], np.nonzero(ds[1:] > limit[:-1])[0] + 1, [n - 1]])
        end = np.repeat(starts[1:], np.diff(starts))
        # a chain of near-equal distances can be longer than the tolerance: split it as the JS does
        for a, b in zip(starts[:-1], starts[1:]):
            if b - a > 2 and ds[b - 1] > limit[a]:
                k = a
                while k < b:
                    e = k + int(np.searchsorted(ds[k:b], limit[k], side="right"))
                    end[k:e] = e
                    k = e
        s[i, order] = np.maximum(0, cum[end - 1] - m[order])
    return s


def _opportunity_kernel(model: str, s: np.ndarray, m: np.ndarray, M: float, par: float) -> np.ndarray:
    """JS: ExpectationModels.js:fillOpportunityKernel"""
    mi, mj = m[:, None], m[None, :]
    with np.errstate(all="ignore"):
        if model == "radiation":
            a = mi + s
            K = mj / (a * (a + mj))
        elif model == "radiation_extended":
            a = mi + s
            x = np.power(a, par)
            K = x * np.expm1(par * np.log1p(mj / a)) / ((1 + x) * (1 + np.power(a + mj, par)))
        elif model == "opportunities":
            K = -np.exp(-par * s) * np.expm1(-par * mj)
        else:   # pwo: circle around the destination
            K = np.maximum(0, mj * (1 / (s.T + mi + mj) - 1 / M))
    np.fill_diagonal(K, 0)
    return K


def _opportunity_model(model: str, sys: FlowSystem, O, m, vec):
    """Radiation family; one parameter by maximum likelihood where the model has one.

    JS: ExpectationModels.js:opportunityModel
    """
    M, info = float(m.sum()), {"converged": True}
    s = _intervening_mass(vec, m)

    def solve(par):
        K = _opportunity_kernel(model, s, m, M, par)
        return K, K.sum(1)

    if model in ("radiation_extended", "opportunities"):
        def loglik(t):
            K, sums = solve(math.exp(t))
            with np.errstate(all="ignore"):
                p = K[sys.origin, sys.destination] / sums[sys.origin]
            return float(sys.volume @ np.log(np.where(p > 1e-300, p, 1e-300)))

        lo, hi = (math.log(1e-3 / M), math.log(1e5 / M)) if model == "opportunities" else (math.log(0.02), math.log(8))
        steps = 14
        w = (hi - lo) / steps
        ll = [loglik(lo + i * w) for i in range(steps + 1)]
        best = int(np.argmax(ll))
        info["converged"] = 0 < best < steps
        g = (math.sqrt(5) - 1) / 2   # golden section on the logarithm
        x0, x3 = lo + max(0, best - 1) * w, lo + min(steps, best + 1) * w
        x1, x2 = x3 - g * (x3 - x0), x0 + g * (x3 - x0)
        f1, f2 = loglik(x1), loglik(x2)
        while x3 - x0 > 1e-4:
            if f1 >= f2:
                x3, x2, f2 = x2, x1, f1
                x1 = x3 - g * (x3 - x0)
                f1 = loglik(x1)
            else:
                x0, x1, f1 = x1, x2, f2
                x2 = x0 + g * (x3 - x0)
                f2 = loglik(x2)
        par = math.exp((x0 + x3) / 2)
        info["gamma" if model == "opportunities" else "alpha"] = par
        K, sums = solve(par)
    else:
        K, sums = solve(0.0)
    info["empty_origins"] = int(((O > 0) & ~(sums > 0)).sum())
    return _share(O, sums), np.ones(len(m)), K, info


# ---------------------------------------------------------------------- the tool
def _precise(x: np.ndarray, digits: int) -> np.ndarray:
    """``+x.toPrecision(digits)``; not finite = NaN."""
    fmt = f"%.{digits - 1}e"
    return np.array([float(fmt % v) if math.isfinite(v) else math.nan for v in x.tolist()], dtype=np.float64)


def _column(table: Any, name: str) -> list:
    if isinstance(table, pd.DataFrame):
        return table[name].tolist()
    return [r.get(name) for r in table_rows(table)]


def read_flow_columns(flows: Any, origin: Optional[str], destination: Optional[str], volume: Optional[str],
                      node_ids: Optional[Iterable] = None) -> tuple[list, list, list]:
    """Origins and destinations as text and volumes as numbers; fields not given are guessed.

    JS: FlowTools.js:flowColumns
    """
    f = flow_fields_or_guess(flows, origin, destination, volume, node_ids)
    if len(set(f)) < 3:
        raise ValueError("Origin, destination and volume need three different columns.")
    return ([node_key(v) for v in _column(flows, f[0])], [node_key(v) for v in _column(flows, f[1])],
            [parse_volume(v) for v in _column(flows, f[2])])


def _match_nodes(sys: FlowSystem, nodes: dict, geo: bool, use_mass: bool, stats: dict):
    """Keep the flows whose places have a usable node row; returns positions and sizes."""
    x, y, mass = nodes["x"], nodes["y"], nodes["mass"]
    usable: dict = {}
    extra = []
    index = set(sys.ids)
    for i, nid in enumerate(nodes["ids"]):
        if nid == "" or nid in usable:
            continue
        if geo and not (math.isfinite(x[i]) and math.isfinite(y[i]) and abs(x[i]) <= 360 and abs(y[i]) <= 90):
            continue
        if use_mass and not (mass[i] > 0 and math.isfinite(mass[i])):
            continue
        usable[nid] = i
        if use_mass and nid not in index:   # a place without flows still counts as an opportunity
            extra.append(nid)
    ids = [i for i in sys.ids if i in usable] + extra
    missing = [i for i in sys.ids if i not in usable]
    stats["missing_nodes"], stats["missing_names"] = len(missing), missing[:5]
    pos = {nid: q for q, nid in enumerate(ids)}
    remap = np.array([pos.get(i, -1) for i in sys.ids], dtype=np.int64)
    o, d = remap[sys.origin], remap[sys.destination]
    keep = (o >= 0) & (d >= 0)
    stats["missing_rows"] = int((~keep).sum())
    if not keep.any():
        raise ValueError("No flow could be matched to the nodes. Check that the node IDs are the same as the origins "
                         "and destinations" + (", and that the size column has positive numbers." if use_mass else "."))
    if geo and len(ids) < 3:
        raise ValueError("Distance models need at least three nodes.")
    if geo and len(ids) > MAX_DISTANCE_NODES:
        raise ValueError(f"Distance models work with up to {MAX_DISTANCE_NODES} nodes; this table has {len(ids)}. "
                         "Choose a model without distance, or fewer nodes.")
    rows = [usable[i] for i in ids]
    vec = _unit_vectors(np.array([x[r] for r in rows]), np.array([y[r] for r in rows])) if geo else None
    size = np.array([mass[r] for r in rows], dtype=np.float64) if use_mass else None
    return FlowSystem(ids, o[keep], d[keep], sys.volume[keep], sys.within, stats), vec, size


def normalize_flows(flows: Any, origin: Optional[str] = None, destination: Optional[str] = None,
                    volume: Optional[str] = None, *, model: str = "flow_adjusted", nodes: Any = None,
                    node_id: Optional[str] = None, x: Optional[str] = None, y: Optional[str] = None,
                    size: Optional[str] = None, deterrence: str = "power", bins: int = 50,
                    include_zero: bool = False) -> pd.DataFrame:
    """Compare every flow with the flow expected from a model (Tools > Normalize Flows).

    Parameters
    ----------
    flows : DataFrame or list of dict
        Flow table. ``origin``, ``destination`` and ``volume`` are guessed when not given.
        Repeated pairs are added up; flows inside a place are left out.
    model : str
        One of :data:`EXPECTATION_MODELS` (see the module description).
    nodes : DataFrame or list of dict, optional
        Node table, needed by every model except ``flow_adjusted``, ``configuration`` and
        ``quasi_independence``. ``node_id``, ``x`` (longitude) and ``y`` (latitude) are guessed when
        not given.
    size : str, optional
        Node column with the size of the places, such as the population. Required by
        ``population``; the other models use the flow totals without it.
    deterrence : {"power", "exponential"}
        Distance effect of the gravity models: ``d ** -beta`` or ``exp(-beta * d)``, d in km.
    bins : int
        Number of distance classes of ``distance_binned``.
    include_zero : bool
        Also return the pairs without flow (up to :data:`MAX_PAIR_ROWS` rows).

    Returns
    -------
    DataFrame with ``origin``, ``destination``, ``modularity`` (observed - expected), ``rawvolume``,
    ``expectation``, ``ratio`` (observed / expected), ``std_residual``
    ((observed - expected) / sqrt(expected)), and
    ``distance_km`` for models with distance. ``df.attrs["stats"]`` has the fitted parameters
    (``beta``, ``alpha``, ``gamma``, ...), ``converged``, the totals ``observed`` and ``expected``,
    the common part of flows ``cpc`` and the numbers of rows left out.

    JS: ExpectationModels.js:normalizeFlowTable
    """
    if model not in EXPECTATION_MODELS:
        raise ValueError(f"Unknown expectation model {model!r}. Choose one of: {', '.join(EXPECTATION_MODELS)}.")
    if deterrence not in ("power", "exponential"):
        raise ValueError("deterrence must be 'power' or 'exponential'.")
    spec = EXPECTATION_MODELS[model]
    geo = spec["needs"] == "distance"
    nd = None
    if spec["needs"] != "flows":
        if nodes is None or not len(nodes):
            raise ValueError("This model needs a node table.")
        if spec["needs"] == "mass" and size is None:
            raise ValueError("This model needs a node column with the population or another size.")
        if node_id is None or (geo and (x is None or y is None)):
            f = flow_fields_or_guess(flows, origin, destination, volume)
            flow_ids = {node_key(v) for c in f[:2] for v in _column(flows, c)}
            g = guess_node_fields(nodes, flow_ids) or {}
            node_id, x, y = node_id or g.get("id"), x or g.get("x"), y or g.get("y")
        if node_id is None or (geo and (x is None or y is None)):
            raise ValueError("Name the node columns: node_id" + (", x (longitude) and y (latitude)." if geo else "."))
        num = lambda c: [parse_volume(v) for v in _column(nodes, c)]   # noqa: E731
        nd = {"ids": [node_key(v) for v in _column(nodes, node_id)], "x": num(x) if geo else None,
              "y": num(y) if geo else None, "mass": num(size) if size is not None else None}
    sys = build_flow_system(*read_flow_columns(flows, origin, destination, volume, nd["ids"] if nd else None))
    return _normalize(sys, model, nd, deterrence, bins, include_zero)


def _normalize(sys: FlowSystem, model: str, nd: Optional[dict], deterrence: str, bins: Optional[int],
               include_zero: bool) -> pd.DataFrame:
    spec = EXPECTATION_MODELS[model]
    geo, vec, mass = spec["needs"] == "distance", None, None
    stats = sys.stats
    stats.update(model=model, missing_nodes=0, missing_rows=0)
    if not len(sys.volume):
        raise ValueError("The flow table has no positive flows between two different places.")
    if nd is not None:
        sys, vec, mass = _match_nodes(sys, nd, geo, nd["mass"] is not None and spec.get("mass") is not False, stats)
    n, vol = len(sys.ids), sys.volume
    if include_zero and n * (n - 1) > MAX_PAIR_ROWS:
        raise ValueError(f"The pairs without flow would give {n * (n - 1)} rows (limit {MAX_PAIR_ROWS}).")
    O = np.bincount(sys.origin, weights=vol, minlength=n)
    D = np.bincount(sys.destination, weights=vol, minlength=n)
    F = float(vol.sum())
    mO, mD = (O, D) if mass is None else (mass, mass)

    if not geo:
        a, b, K, info = _margin_expectation(model, O, D, F, mass)
    elif spec.get("opportunities"):
        a, b, K, info = _opportunity_model(model, sys, O, O + D if mass is None else mass, vec)
    elif model == "distance_binned":
        a, b, K, info = _binned_distance(sys, mO, mD, vec, bins)
    else:
        h, scale, same_place = _distance_term(vec, deterrence)
        if model == "gravity":
            a, b, K, info = _poisson_gravity(sys, mO, mD, h, scale, F)
        else:
            a, b, K, info = _constrained_gravity(model[8:], sys, O, D, mO, mD, h, scale)
        info["same_place"] = same_place

    # ordered by origin, then destination, in order of first appearance
    order = np.lexsort((sys.destination, sys.origin))
    i, j, v = sys.origin[order], sys.destination[order], vol[order]
    if include_zero:
        full = np.zeros((n, n))
        full[i, j] = v
        i, j = np.nonzero(~np.eye(n, dtype=bool))
        v = full[i, j]
    with np.errstate(all="ignore"):
        if K is None:
            total = float(a.sum() * b.sum() - a @ b)
        else:   # a place without flows (a = 0) can have an infinite row in the radiation models
            total = float((a * (K @ b))[a > 0].sum())
        e = a[i] * b[j] * (1 if K is None else K[i, j])
        e = np.where(np.abs(v - e) <= 1e-9 * v, v, e)   # rounding noise: exactly as expected
        keep = (v > 0) | (e > 0)
        i, j, v, e = i[keep], j[keep], v[keep], e[keep]
        ratio = np.where(e > 0, v / e, np.nan)
        resid = np.where(e > 0, (v - e) / np.sqrt(e), np.nan)
    flow = v > 0
    ids = np.empty(n, dtype=object)
    ids[:] = sys.ids
    out = pd.DataFrame({"origin": ids[i], "destination": ids[j], "modularity": _precise(v - e, 12), "rawvolume": v,
                        "expectation": _precise(e, 12), "ratio": _precise(ratio, 12),
                        "std_residual": _precise(resid, 12)})
    if geo:
        out["distance_km"] = np.round(_distance_km(vec, i, j), 3)
    stats.update(nodes=n, pairs=len(vol), observed=F, expected=total,
                 cpc=2 * float(np.minimum(v, e)[flow].sum()) / (F + total),
                 above=int((v > e)[flow].sum()), below=int((v < e)[flow].sum()), **info)
    out.attrs["stats"] = stats
    return out


def columns_to_csv(table: pd.DataFrame) -> str:
    """The CSV text FlowMapper.org downloads: numbers as JavaScript writes them, missing = empty.

    JS: ExpectationModels.js:columnsToCSV
    """
    def cell(v):
        if v is None or (isinstance(v, float) and math.isnan(v)):
            return ""
        if isinstance(v, (int, float)):
            return js_number_to_string(v)
        v = str(v)
        return '"' + v.replace('"', '""') + '"' if any(c in v for c in '",\r\n') else v
    cols = [[cell(v) for v in table[c].tolist()] for c in table.columns]
    return "\n".join([",".join(cell(c) for c in table.columns)] + [",".join(r) for r in zip(*cols)]) + "\n"
