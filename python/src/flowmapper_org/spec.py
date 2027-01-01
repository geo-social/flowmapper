"""The settings of a flow map, as plain nested dictionaries.

One table, :data:`OPTIONS`, defines every setting: its name, what it does, the values it takes and
where FlowMapper keeps it in a project file. Everything else is derived from it: checking, the
"Did you mean ...?" messages, ``FlowMap.update``, ``FlowMap.to_spec``, the command line, the JSON
Schema and the tables in the documentation.

A specification has up to six sections::

    {"template": "Atlas",
     "data":    {"flows": "flows.csv", "nodes": "nodes.csv"},
     "flows":   {"style": "swept arrow", "top": 150, "width": [2, 16], "color": "Reds"},
     "nodes":   {"size": {"by": "inflow", "range": [3, 24]}},
     "regions": {"color": "#f2f2f2"},
     "map":     {"projection": "Albers USA", "title": "Moves, 2024"},
     "legend":  {"position": "lower left"},
     "labels":  {"field": "name"}}

Many settings have a short form: ``"color": "Reds"`` is the same as ``"color": {"scheme": "Reds"}``.
"""
from __future__ import annotations

import copy
import difflib
import math
import re
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple

from . import colors as C
from .projections import NORTH_ARROW_STYLES, PROJECTIONS

__all__ = ["OPTIONS", "SECTIONS", "SpecError", "State", "apply_spec", "describe", "json_schema", "options", "read_spec"]

SECTIONS = {"flows": "Flow lines and the columns of the flow table",
            "nodes": "Places: circles and the columns of the node table",
            "regions": "Polygons under the flows",
            "map": "Projection, base map, title and size",
            "legend": "The legend box",
            "labels": "Your own map labels (a GeoJSON file of points)"}


class SpecError(ValueError):
    """Settings that cannot be used. ``errors`` lists every problem that was found."""

    def __init__(self, errors: Sequence[str]):
        self.errors = list(errors)
        n = len(self.errors)
        super().__init__(self.errors[0] if n == 1 else f"{n} problems:\n" + "\n".join(f"  - {e}" for e in self.errors))


class _Bad(Exception):
    """A value that an option does not take (message without the option's name)."""


def _norm(s: Any) -> str:
    return re.sub(r"[^a-z0-9]+", "", str(s).lower())


def _near(word: Any, names: Iterable[str]) -> Optional[str]:
    """The name that ``word`` was probably meant to be."""
    by = {}
    for n in names:
        by.setdefault(_norm(n), n)
    hit = difflib.get_close_matches(_norm(word), list(by), 1, 0.6)
    return by[hit[0]] if hit else None


def _hint(word: Any, names: Iterable[str]) -> str:
    n = _near(word, names)
    return f" Did you mean {n!r}?" if n else ""


def _plain(x: float) -> Any:
    x = round(float(x), 6)
    return int(x) if x.is_integer() else x


def _is_number(v: Any) -> bool:
    if isinstance(v, bool) or isinstance(v, str):
        return False
    try:
        return math.isfinite(float(v))
    except (TypeError, ValueError):
        return False


def _is_list(v: Any) -> bool:
    return not isinstance(v, (str, bytes, dict)) and hasattr(v, "__iter__")


# ------------------------------------------------------------------ kinds of values
class Kind:
    """What an option accepts. ``parse`` gives the canonical value or raises :class:`_Bad`."""
    text = ""

    def parse(self, v: Any, state: "State") -> Any:
        return v

    def schema(self) -> dict:
        return {}


class Flag(Kind):
    text = "True or False"

    def parse(self, v, state):
        if isinstance(v, bool) or type(v).__name__ in ("bool_", "bool"):
            return bool(v)
        raise _Bad(f"{v!r} is not True or False")

    def schema(self):
        return {"type": "boolean"}


class Number(Kind):
    def __init__(self, low=None, high=None, unit: str = "", whole: bool = False):
        self.low, self.high, self.whole = low, high, whole
        rng = f"{low:g} to {high:g}" if low is not None and high is not None else f"{low:g} or more" if low is not None else "a number"
        self.text = f"{rng}{' ' + unit if unit else ''}"

    def parse(self, v, state):
        if not _is_number(v):
            raise _Bad(f"{v!r} is not a number ({self.text})")
        x = float(v)
        if (self.low is not None and x < self.low) or (self.high is not None and x > self.high):
            raise _Bad(f"{_plain(x)} is out of range ({self.text})")
        if self.whole and not x.is_integer():
            raise _Bad(f"{_plain(x)} is not a whole number")
        return _plain(x)

    def schema(self):
        s: dict = {"type": "integer" if self.whole else "number"}
        if self.low is not None:
            s["minimum"] = self.low
        if self.high is not None:
            s["maximum"] = self.high
        return s


class Top(Number):
    """Number of flows, or "all"."""

    def __init__(self):
        super().__init__(1, None, whole=True)
        self.text = 'a whole number, or "all"'

    def parse(self, v, state):
        if isinstance(v, str) and _norm(v) == "all":
            return state.count_flows()
        return super().parse(v, state)

    def schema(self):
        return {"anyOf": [super().schema(), {"const": "all"}]}


class Numbers(Kind):
    """A list of numbers of a fixed length, or ``None``."""

    def __init__(self, names: Sequence[str], optional: bool = True, positive: bool = False):
        self.names, self.optional, self.positive = names, optional, positive
        self.text = "[" + ", ".join(names) + "]"

    def parse(self, v, state):
        if v is None and self.optional:
            return None
        if not _is_list(v) or len(list(v)) != len(self.names) or not all(_is_number(x) for x in v):
            raise _Bad(f"{v!r} is not {self.text}")
        if self.positive and not all(x > 0 for x in v):
            raise _Bad(f"{list(v)!r}: the numbers must be larger than 0")
        return [_plain(x) for x in v]

    def schema(self):
        s = {"type": "array", "items": {"type": "number"}, "minItems": len(self.names), "maxItems": len(self.names)}
        return {"anyOf": [s, {"type": "null"}]} if self.optional else s


class Range(Numbers):
    """``[smallest, largest]``; one number means both."""

    def __init__(self, low, high, unit=""):
        super().__init__(("smallest", "largest"), optional=False)
        self.low, self.high = low, high
        self.text = f"[smallest, largest], {low:g} to {high:g}{' ' + unit if unit else ''}"

    def parse(self, v, state):
        v = super().parse([v, v] if _is_number(v) else v, state)
        for x in v:
            if not self.low <= x <= self.high:
                raise _Bad(f"{x} is out of range ({self.text})")
        if v[0] > v[1]:
            raise _Bad(f"{v!r}: the smallest value comes first")
        return v


class Breaks(Kind):
    text = "a list of 4 to 12 increasing numbers: the smallest value, the limits between the classes, and the largest value"

    def parse(self, v, state):
        if isinstance(v, str):
            v = [x for x in re.split(r"[\s,;]+", v.strip()) if x]
            try:
                v = [float(x) for x in v]
            except ValueError:
                raise _Bad(f"{v!r} is not {self.text}") from None
        if not _is_list(v) or not all(_is_number(x) for x in v) or not 4 <= len(list(v)) <= 12:
            raise _Bad(f"{v!r} is not {self.text}")
        v = [_plain(x) for x in v]
        if any(b <= a for a, b in zip(v, v[1:])):
            raise _Bad(f"{v!r}: the breaks must increase")
        return v

    def schema(self):
        return {"type": "array", "items": {"type": "number"}, "minItems": 4, "maxItems": 12}


class Text(Kind):
    text = "text"

    def parse(self, v, state):
        if isinstance(v, (dict, list)) or v is None or isinstance(v, bool):
            raise _Bad(f"{v!r} is not text")
        return str(v)

    def schema(self):
        return {"type": "string"}


def parse_color(v: Any) -> Optional[str]:
    """``#rrggbb`` of a hex color, a CSS color name or an ``(r, g, b)`` tuple of 0 - 1; None if it is not a color."""
    from matplotlib.colors import to_hex, to_rgba
    if isinstance(v, str):
        v = v.strip()
        if re.fullmatch(r"0?\.\d+|\d+(\.\d+)?|[Cc]\d+|none", v, re.I):   # matplotlib's gray levels and cycle colors
            return None
        m = re.fullmatch(r"rgb\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\)", v)
        if m:
            v = tuple(min(int(x), 255) / 255 for x in m.groups())
    try:
        rgba = to_rgba(v)
    except (ValueError, TypeError):
        return None
    return to_hex(rgba[:3])


class Color(Kind):
    text = 'a color: "#1e3a8a" or a CSS name such as "navy"'

    def __init__(self, optional: bool = False):
        self.optional = optional

    def parse(self, v, state):
        if v is None and self.optional:
            return None
        c = parse_color(v)
        if c is None:
            from matplotlib.colors import CSS4_COLORS
            raise _Bad(f"{v!r} is not a color.{_hint(v, CSS4_COLORS)} Use \"#rrggbb\" or a CSS color name")
        return c

    def schema(self):
        s = {"type": "string"}
        return {"anyOf": [s, {"type": "null"}]} if self.optional else s


class ColorPair(Kind):
    text = "[color of low values, color of high values]"

    def parse(self, v, state):
        if isinstance(v, str):
            v = [v, v]
        if not _is_list(v) or len(list(v)) != 2:
            raise _Bad(f"{v!r} is not {self.text}")
        one = Color()
        return [one.parse(x, state) for x in v]

    def schema(self):
        return {"type": "array", "items": {"type": "string"}, "minItems": 2, "maxItems": 2}


class Choice(Kind):
    """One of several names. Case, spaces and hyphens do not matter, and FlowMapper's own values work too."""

    def __init__(self, what: str, names: Dict[Any, Any], also: Optional[Dict[str, Any]] = None):
        self.what, self.names = what, names           # readable name -> value in the project file
        self.by_norm: Dict[str, Any] = {}
        for stored_first in ((also or {}), {v: v for v in names.values() if isinstance(v, str)}, names):
            for n, v in stored_first.items():
                self.by_norm[_norm(n)] = v
        self.readable = {str(v): n for n, v in names.items()}
        self.text = ", ".join(f'"{n}"' for n in names)

    def parse(self, v, state):
        if isinstance(v, str) and _norm(v) in self.by_norm:
            return self.readable[str(self.by_norm[_norm(v)])]
        raise _Bad(f"{v!r} is not {self.what}.{_hint(v, self.names)} Choose from: {', '.join(map(str, self.names))}")

    def stored(self, name: str) -> Any:
        return self.names[name]

    def read(self, stored: Any) -> Any:
        return self.readable.get(str(stored), stored)

    def schema(self):
        return {"enum": list(self.names)}


class Column(Kind):
    """A column of one of the tables."""

    def __init__(self, table: str, measures: bool = False, optional: bool = False):
        self.table, self.measures, self.optional = table, measures, optional
        self.text = {"flows": "a column of the flow table", "nodes": "a column of the node table", "region_table": "a column of the region table",
                     "region_properties": "a property of the regions", "labels": "a property of the labels",
                     "regions": "a column of the region table, or a property of the regions"}[table]
        if measures:
            self.text += ', or "inflow", "outflow", "gross flow", "net flow", "net flow ratio"'
        if optional:
            self.text += ", or None"

    def parse(self, v, state):
        if v is None and self.optional:
            return None
        if not isinstance(v, (str, int)) or isinstance(v, bool):
            raise _Bad(f"{v!r} is not the name of a column")
        cols = state.columns(self.table)
        name = str(v)
        if name in (cols or ()):
            return name
        if self.measures:
            m = MEASURE_NAMES.get(_norm(re.sub(r"^(measure|__fm):", "", name)))
            if m:
                return f"measure:{m}" if m in (cols or ()) else m
        if cols is None:
            return name
        more = [*cols, *(MEASURES if self.measures else ())]
        shown = ", ".join(cols[:12]) + (" ..." if len(cols) > 12 else "")
        raise _Bad(f"there is no column {name!r}.{_hint(name, more)} Columns: {shown}")

    def schema(self):
        return {"type": ["string", "null"] if self.optional else "string"}


class Halo(Kind):
    text = "True, a color, [color, width], or False"

    def parse(self, v, state):
        if v is None or v is False:
            return False
        if v is True:
            return True
        if _is_list(v) and len(list(v)) == 2 and _is_number(list(v)[1]):
            return [Color().parse(list(v)[0], state), _plain(list(v)[1])]
        return Color().parse(v, state)


class Bundle(Kind):
    text = "True, False, or the strength from 0 to 1"

    def parse(self, v, state):
        if isinstance(v, bool) or v is None:
            return bool(v)
        return float(Number(0, 1).parse(v, state))

    def schema(self):
        return {"anyOf": [{"type": "boolean"}, {"type": "number", "minimum": 0, "maximum": 1}]}


# ------------------------------------------------------------------ names
MEASURES = {"inflow": "__fm:inflow", "outflow": "__fm:outflow", "gross flow": "__fm:grossflow",
            "net flow": "__fm:netflow", "net flow ratio": "__fm:netflowratio"}
MEASURE_NAMES = {**{_norm(k): k for k in MEASURES}, "totalflow": "gross flow", "total": "gross flow", "gross": "gross flow"}
_MEASURE_OF = {v: k for k, v in MEASURES.items()}

STYLES = Choice("a flow style", {
    "tapered fading arrow": "nyt", "curved half arrow": "curve", "straight half arrow": "strtHfArw",
    "curved arrow": "curveFull", "straight arrow": "strtFull", "swept arrow": "swept", "teardrop": "tearDrop",
    "tapered": "tapered"},
    {"TAF": "nyt", "CHA": "curve", "SHA": "strtHfArw", "CFA": "curveFull", "SFA": "strtFull", "TD": "tearDrop", "SA": "swept",
     "Tapered Fading Full Arrow": "nyt", "Tapered Fading F-Arrow": "nyt", "Tapered Fading Arc": "nyt", "curve half arrow": "curve",
     "curve full arrow": "curveFull", "curved full arrow": "curveFull", "straight full arrow": "strtFull", "swept full arrow": "swept"})
_METHOD_ALSO = {"quantiles": "Quantile", "equal intervals": "EqualInterval", "natural break": "NaturalBreak",
                "jenks": "NaturalBreak", "fisher jenks": "NaturalBreak", "manual breaks": "ManualBreak", "user defined": "ManualBreak",
                "category": "Categorical"}
_METHODS = {"proportional": "Proportional", "quantile": "Quantile", "equal interval": "EqualInterval",
            "natural breaks": "NaturalBreak", "manual": "ManualBreak"}
FLOW_METHODS = Choice("a classification method", dict(_METHODS), {**_METHOD_ALSO, "continuous": "Proportional", "linear": "Proportional"})
NODE_METHODS = Choice("a classification method", {**_METHODS, "categories": "Categorical"},
                      {**_METHOD_ALSO, "continuous": "Proportional", "linear": "Proportional"})
REGION_METHODS = Choice("a classification method", {"linear": "Linear", **{k: v for k, v in _METHODS.items() if k != "proportional"},
                                                    "categories": "Categorical"},
                        {**_METHOD_ALSO, "continuous": "Linear", "proportional": "Linear"})
CLASSED = ("quantile", "equal interval", "natural breaks")
PROJECTION_NAMES = {
    "Albers USA": "abEqAreaUS", "Lambert North America": "laeaNA", "Lambert Canada": "lccCanada", "Albers Alaska": "abEqAreaAk",
    "Albers Europe": "abEqAreaEu", "Lambert Europe": "laeaEurope", "British National Grid": "ukBNG", "Lambert Turkey": "lccTurkey",
    "Albers Middle East": "abEqAreaME", "Albers Russia": "abEqAreaRu", "Albers China": "abEqAreaCn", "Albers India": "abEqAreaIn",
    "Albers Africa": "abEqAreaAfc", "Albers Australia": "abEqAreaAs", "Albers South America": "abEqAreaSthAm",
    "Lambert Arctic": "laeaArctic", "Stereographic Antarctica": "psAntarctic", "Equal Earth": "eqEarth", "Robinson": "robin",
    "Mollweide": "moll", "Gall-Peters": "gall", "Web Mercator": "webMct"}
PROJECTION = Choice("a projection", PROJECTION_NAMES,
                    {**{p.label: p.name for p in PROJECTIONS.values()}, "mercator": "webMct", "albers US": "abEqAreaUS",
                     "albers united states": "abEqAreaUS"})
BASEMAP = Choice("a base map", {"light gray": "esriLightGray", "dark gray": "esriDarkGray", "streets": "osm",
                                "satellite": "esriWorldImaginary", "physical": "esriWorldPhysical", "terrain": "esriTerrain",
                                "topographic": "esriTopographic"},
                 {"light grey": "esriLightGray", "dark grey": "esriDarkGray", "OpenStreetMap": "osm", "imagery": "esriWorldImaginary"})


class Scheme(Choice):
    """A color scheme of FlowMapper for one layer."""

    def __init__(self, layer: str):
        special = {"default": "Black"} if layer != "regions" else {}
        groups = ("sequential", "diverging") + (() if layer == "flows" else ("qualitative",))
        names = {v: v for g in groups for v, _ in C.SCHEME_CATALOG[g]}
        extra = {"custom": "Custom", **({"gradient": "LinGrad"} if layer == "flows" else {})}
        super().__init__("a color scheme", {**special, **names, **extra},
                         {lab: v for g in groups for v, lab in C.SCHEME_CATALOG[g]})
        self.text = "a ColorBrewer name such as \"Blues\", \"YlOrRd\" or \"RdBu\"" + (", \"gradient\"" if layer == "flows" else
                                                                                   ", or \"Set2\" and \"OkabeIto\" for categories") \
            + (", or \"default\" (FlowMapper's own: dark blue arrows, otherwise black)" if layer == "flows" else
               ", or \"default\" (black)" if layer == "nodes" else "")


# ------------------------------------------------------------------ the map's state
#: in ``State.extra``: ``map.dark`` was set to False, so images get a light page also with a dark base map
LIGHT_PAGE = "light page"
SETTINGS = ("basemap_settings", "region_settings", "region_join", "node_settings", "flow_settings", "view_settings")


@dataclass
class State:
    """A project plus the settings that exist only in Python (image size, legend position ...)."""
    project: Any
    extra: Dict[str, Any] = field(default_factory=dict)
    flipped: Tuple[str, ...] = ()   # sections whose colors dark mode reversed

    def copy(self) -> "State":
        """A copy with its own settings. The tables are shared; nothing changes them in place."""
        p = copy.copy(self.project)
        for a in SETTINGS:
            setattr(p, a, copy.deepcopy(getattr(p, a)))
        for a in ("sources", "source_status", "_source_hash", "extra", "missing_sources", "load_notices", "save_notices"):
            setattr(p, a, copy.copy(getattr(p, a)))
        return State(p, copy.deepcopy(self.extra), self.flipped)

    def columns(self, table: str) -> Optional[List[str]]:
        p = self.project
        if table in ("flows", "nodes", "region_table"):
            t = getattr(p, table)
            return None if t is None else [str(c) for c in t.columns]
        if table == "region_properties":
            if p.regions is None:
                return None
            from .tools.fields import region_field_names
            return [str(c) for c in region_field_names(p.regions)]
        if table == "regions":
            a, b = self.columns("region_table"), self.columns("region_properties")
            return None if a is None and b is None else list(dict.fromkeys([*(a or ()), *(b or ())]))
        if table == "labels":
            if p.references is None:
                return None
            from .regions import reference_fields
            return [str(c) for c in reference_fields(p.references)]
        return None

    def is_numeric(self, table: str, column: str) -> bool:
        from .data import records
        from .tools.fields import is_numeric_column
        p = self.project
        if table == "regions":
            t = self.columns("region_table") or ()
            if column in t:
                return is_numeric_column(records(p.region_table), column)
            return is_numeric_column([(f or {}).get("properties") or {} for f in p.regions.get("features") or []], column)
        return is_numeric_column(records(getattr(p, table)), column)

    def count_flows(self) -> int:
        from .data import records
        from .measures import count_usable_flows
        p = self.project
        fs = p.flow_settings
        if p.flows is None:
            raise _Bad('"all" needs a flow table; give a number')
        return max(1, count_usable_flows(records(p.flows), fs.get("origin"), fs.get("destination"), fs.get("volume"),
                                         flow_type=fs.str("flowDirection", "directed") or "directed",
                                         pair_rows=fs.str("pairRows", "auto") or "auto"))


# ------------------------------------------------------------------ options
@dataclass(frozen=True)
class Option:
    """One setting. ``attr``/``key``: where a project keeps it; no ``attr``: it exists only in Python."""
    path: str
    doc: str
    kind: Kind
    attr: Optional[str] = None
    key: Any = None
    default: Any = None                          # of settings that exist only in Python
    get: Optional[Callable[[State], Any]] = None
    put: Optional[Callable[[State, Any], None]] = None

    @property
    def python_only(self) -> bool:
        return self.attr is None

    def read(self, st: State) -> Any:
        """The value in the map, in the form that :meth:`write` takes."""
        if self.get:
            return self.get(st)
        if self.attr is None:
            return copy.deepcopy(st.extra.get(self.path, self.default))
        s, k = getattr(st.project, self.attr), self.key
        if isinstance(k, tuple):
            pair = [s.get(x) for x in k]
            return [v.lower() if isinstance(v, str) else v for v in pair] if isinstance(self.kind, ColorPair) \
                else [_plain(s.num(x)) for x in k]
        if isinstance(self.kind, Choice):
            return self.kind.read(s.get(k))
        if isinstance(self.kind, Flag):
            return s.bool(k)
        if isinstance(self.kind, Number):
            v = s.num(k)
            return None if math.isnan(v) else _plain(v)
        v = s.get(k)
        return v.lower() if isinstance(self.kind, Color) and isinstance(v, str) else v

    def write(self, st: State, v: Any) -> None:
        if self.put:
            self.put(st, v)
        elif self.attr is None:
            st.extra[self.path] = v
        else:
            s = getattr(st.project, self.attr)
            if isinstance(self.key, tuple):
                for k, x in zip(self.key, v):
                    s[k] = x
            else:
                s[self.key] = self.kind.stored(v) if isinstance(self.kind, Choice) else v


def _share(attr: str, key: str) -> dict:
    """An opacity: 0 - 1 here, 0 - 100 in project files."""
    def get(st):
        v = getattr(st.project, attr).num(key, 100.0)
        return 1 if math.isnan(v) else _plain(v / 100)

    def put(st, v):
        getattr(st.project, attr)[key] = _plain(v * 100)
    return {"attr": attr, "key": key, "get": get, "put": put}


def _sym(key: str) -> dict:
    def get(st):
        s = st.project.flow_settings.get("symbology")
        from .project import SYMBOLOGY_DEFAULTS
        v = (s if isinstance(s, dict) else {}).get(key, SYMBOLOGY_DEFAULTS[key])
        return _plain(v)

    def put(st, v):
        st.project.flow_settings["symbology"] = {**(st.project.flow_settings.get("symbology") or {}), key: v}
    return {"attr": "flow_settings", "key": "symbology." + key, "get": get, "put": put}


def _bundle_get(st):
    s = st.project.flow_settings.get("symbology") or {}
    v = s.get("bundleStrength", 50)
    return _plain(float(v) / 100) if s.get("bundle") else False


def _bundle_put(st, v):
    s = dict(st.project.flow_settings.get("symbology") or {})
    s["bundle"] = v is not False
    if not isinstance(v, bool):
        s["bundleStrength"] = _plain(v * 100)
    st.project.flow_settings["symbology"] = s


def _breaks(attr: str) -> dict:
    def get(st):
        t = getattr(st.project, attr).str("breakInput").strip()
        try:
            return [_plain(float(x)) for x in re.split(r"[\s,;]+", t)] if t else None
        except ValueError:
            return t

    def put(st, v):
        getattr(st.project, attr)["breakInput"] = " ".join(f"{x}" for x in v)
    return {"attr": attr, "key": "breakInput", "get": get, "put": put}


def _legend_show(layer: str) -> dict:
    def get(st):
        v = st.project.view_settings.get("legendVisibility")
        return not isinstance(v, dict) or v.get(layer) is not False

    def put(st, v):
        cur = st.project.view_settings.get("legendVisibility")
        st.project.view_settings["legendVisibility"] = {"regions": True, "nodes": True, "flows": True,
                                                        **(cur if isinstance(cur, dict) else {}), layer: v}
    return {"attr": "view_settings", "key": "legendVisibility." + layer, "get": get, "put": put}


def _size_by() -> dict:
    def get(st):
        s = st.project.node_settings
        if not s.bool("ifMapAttribute"):
            return None
        v = s.get("volume")
        if v in _MEASURE_OF:
            m = _MEASURE_OF[v]
            return f"measure:{m}" if m in (st.columns("nodes") or ()) else m
        return v

    def put(st, v):
        s = st.project.node_settings
        s["ifMapAttribute"] = v is not None
        if v is not None:
            m = str(v).removeprefix("measure:")
            own = not str(v).startswith("measure:") and str(v) in (st.columns("nodes") or ())
            s["volume"] = MEASURES[m] if m in MEASURES and not own else v
    return {"attr": "node_settings", "key": "volume", "get": get, "put": put}


def _regions_by() -> dict:
    def get(st):
        return st.project.region_join.get("value") if st.project.region_settings.bool("ifMapRegionAttribute") else None

    def put(st, v):
        p = st.project
        p.region_settings["ifMapRegionAttribute"] = v is not None
        if v is not None:
            p.region_join["value"] = v
            table = st.columns("region_table")
            p.region_settings["attrSource"] = "csv" if table is not None and v in table else "polygon" \
                if st.columns("region_properties") is not None else p.region_settings.get("attrSource")
    return {"attr": "region_join", "key": "value", "get": get, "put": put}


def _gradient_middle() -> dict:
    def get(st):
        s = st.project.flow_settings
        return (s.get("flowLinGradMiddleColor") or "#ffffff").lower() if str(s.get("flowLinGradStops")) == "3" else None

    def put(st, v):
        s = st.project.flow_settings
        s["flowLinGradStops"] = "2" if v is None else "3"
        if v is not None:
            s["flowLinGradMiddleColor"] = v
    return {"attr": "flow_settings", "key": "flowLinGradMiddleColor", "get": get, "put": put}


def _arrow(key: str, default: Any) -> dict:
    def get(st):
        v = st.project.view_settings.get("northArrow")
        v = v if isinstance(v, dict) else {}
        if key == "position":
            return [v["x"], v["y"]] if _is_number(v.get("x")) and _is_number(v.get("y")) else None
        return v.get(key, default)

    def put(st, v):
        cur = st.project.view_settings.get("northArrow")
        cur = {"style": "classic", "size": 1, "trueNorth": True, **(cur if isinstance(cur, dict) else {})}
        if key == "position":
            cur.update(x=None if v is None else v[0], y=None if v is None else v[1])
        else:
            cur[key] = v
        st.project.view_settings["northArrow"] = cur
    return {"attr": "view_settings", "key": "northArrow." + key, "get": get, "put": put}


def _dark() -> dict:
    def get(st):
        return st.project.view_settings.bool("darkMode")

    def put(st, v):
        st.project.view_settings["darkMode"] = v
    return {"attr": "view_settings", "key": "darkMode", "get": get, "put": put}


_LAYER = {"flows": "flow_settings", "nodes": "node_settings", "regions": "region_settings"}
_COUNT = Number(2, 12, whole=True)


def _colors(sec: str) -> List[Option]:
    a = _LAYER[sec]
    return [Option(f"{sec}.color.scheme", "Color scheme", Scheme(sec), a, "clrScheme"),
            Option(f"{sec}.color.range", "Two colors of your own, for low and high values", ColorPair(), a, ("minCustomColor", "maxCustomColor")),
            Option(f"{sec}.color.reverse", "Reverse the color scheme", Flag(), a, "ifFlipColor")]


def _classes(sec: str) -> List[Option]:
    a = _LAYER[sec]
    what = {"flows": "widths and colors", "nodes": "sizes and colors", "regions": "colors"}[sec]
    m = {"flows": FLOW_METHODS, "nodes": NODE_METHODS, "regions": REGION_METHODS}[sec]
    return [Option(f"{sec}.classes.method", f"How values become {what}", m, a, "cfMethod"),
            Option(f"{sec}.classes.count", "Number of classes (quantile, equal interval, natural breaks)", _COUNT, a, "clsNum"),
            Option(f"{sec}.classes.breaks", "Your own class limits, from the smallest to the largest", Breaks(), **_breaks(a))]


def _surface(sec: str, max_width: float) -> List[Option]:
    a = _LAYER[sec]
    return [Option(f"{sec}.opacity", "0 is invisible, 1 is solid", Number(0, 1), **_share(a, "fillOpacity")),
            Option(f"{sec}.outline.color", "Color of the outline", Color(), a, "strokeColor"),
            Option(f"{sec}.outline.width", "Width of the outline; 0 for none", Number(0, max_width, "pixels"), a, "strokeWidth")]


def _legend(sec: str) -> List[Option]:
    a = _LAYER[sec]
    return [Option(f"{sec}.legend.show", "Show this part of the legend", Flag(), **_legend_show(sec)),
            Option(f"{sec}.legend.title", "Title of this part of the legend", Text(), a, "legendTitle"),
            Option(f"{sec}.legend.decimals", "Decimals of the numbers in the legend", Number(0, 10, whole=True), a, "decimalPlaces")]


_F, _N, _R, _J, _B, _V = ("flow_settings", "node_settings", "region_settings", "region_join", "basemap_settings", "view_settings")

_LIST: List[Option] = [
    # ---- flows
    Option("flows.origin", "Column with the place where a flow starts (found automatically)", Column("flows"), _F, "origin"),
    Option("flows.destination", "Column with the place where it ends (found automatically)", Column("flows"), _F, "destination"),
    Option("flows.value", "Column with the size of the flow (found automatically)", Column("flows"), _F, "volume"),
    Option("flows.type", "Directed flows, one line for each pair of places with both directions added, or net flows",
           Choice("a flow type", {"directed": "directed", "undirected": "undirected", "net": "net"}, {"net flow": "net", "net flows": "net"}),
           _F, "flowDirection"),
    Option("flows.pair_rows", "When both rows of a pair have the same value: add them, or count them once (undirected and net flows)",
           Choice("a rule for pairs", {"auto": "auto", "sum": "sum", "once": "once"}), _F, "pairRows"),
    Option("flows.top", "Show this many of the largest flows", Top(), _F, "numTopFlows"),
    Option("flows.absolute", "Use values without their sign", Flag(), _F, "isDisplayedAsAbs"),
    Option("flows.style", "Shape of directed and net flows", STYLES, _F, "flowStyleName"),
    Option("flows.line_style", "Shape of undirected flows", Choice("a line style", {"tapered ends": "taperedEnds", "plain": "plain"},
                                                                   {"plain line": "plain"}), _F, "lineStyle"),
    Option("flows.layout", "How undirected and net flows are curved",
           Choice("a layout", {"auto": "auto", "uniform": "uniform", "straight": "straight", "bundled": "bundled"}), _F, "flowLayout"),
    Option("flows.width", "Width of the smallest and the largest flow", Range(0.5, 40, "pixels"), _F, ("widthMin", "widthMax")),
    Option("flows.color.by", "What the color shows; imbalance is for undirected flows",
           Choice("a color rule", {"value": "volume", "imbalance": "imbalance"}), _F, "flowColorBy"),
    *_colors("flows"),
    Option("flows.color.origin", "Gradient: color at the origin", Color(), _F, "originColor"),
    Option("flows.color.middle", "Gradient: color in the middle, or None", Color(optional=True), **_gradient_middle()),
    Option("flows.color.middle_opacity", "Gradient: opacity in the middle", Number(0, 1), **_share(_F, "flowLinGradMidFillOpacity")),
    Option("flows.color.destination", "Gradient: color at the destination", Color(), _F, "destinationColor"),
    *_classes("flows"),
    *_surface("flows", 5),
    Option("flows.bundle", "Draw flows that run the same way together", Bundle(), _F, "symbology.bundle", get=_bundle_get, put=_bundle_put),
    Option("flows.shape.curvature", "How much flows curve; 1 is the normal shape of the style", Number(0, 3), **_sym("curvature")),
    Option("flows.shape.bend", "Move the curve toward the destination", Number(0, 1), **_sym("bend")),
    Option("flows.shape.head_length", "Length of the arrowhead; 1 is normal", Number(0.25, 3), **_sym("headLength")),
    Option("flows.shape.head_width", "Width of the arrowhead; 1 is normal", Number(0.25, 3), **_sym("headWidth")),
    Option("flows.shape.end_width", "Undirected flows: width at the ends, as a share of the line", Number(0, 1), **_sym("endWidth")),
    Option("flows.shape.taper_length", "Undirected flows: length of the tapered part, as a share of the line", Number(0.05, 0.5), **_sym("taperLength")),
    *_legend("flows"),
    Option("flows.legend.share", "Write which share of the total flow is shown", Flag(), _F, "legendShare"),
    Option("flows.contrast", "Images only: make faint flows of the tapered fading arrow and of gradients stronger", Number(0, 1), default=0),
    Option("flows.halo", "Images only: a light edge around each flow", Halo(), default=False),
    # ---- nodes
    Option("nodes.id", "Column with the name or code of the place, as used in the flow table (found automatically)", Column("nodes"), _N, "id"),
    Option("nodes.longitude", "Column with the longitude (found automatically)", Column("nodes"), _N, "X"),
    Option("nodes.latitude", "Column with the latitude (found automatically)", Column("nodes"), _N, "Y"),
    Option("nodes.size.by", "What the size and the color show. Measures are calculated from the flows", Column("nodes", True, True), **_size_by()),
    Option("nodes.size.range", "Radius of the smallest and the largest circle, with size.by", Range(0, 60, "pixels"), _N, ("radiusMin", "radiusMax")),
    Option("nodes.size.radius", "Radius of every circle, without size.by", Number(1, 50, "pixels"), _N, "noAttrRadius"),
    *_colors("nodes"),
    Option("nodes.color.fill", "One color for every circle, without size.by", Color(), _N, "noAttrFillColor"),
    *_classes("nodes"),
    *_surface("nodes", 5),
    Option("nodes.absolute", "Use values without their sign", Flag(), _N, "isDisplayedAsAbs"),
    Option("nodes.show_unconnected", "Also draw places without a flow on the map", Flag(), _N, "showNoFlowNodes"),
    *_legend("nodes"),
    # ---- regions
    Option("regions.join.table", "Column of the region table with the code of the region (found automatically)", Column("region_table"), _J, "CSVId"),
    Option("regions.join.regions", "Property of the regions with the same code (found automatically)", Column("region_properties"), _J, "geoId"),
    Option("regions.color.by", "Value shown by the color", Column("regions", optional=True), **_regions_by()),
    *_colors("regions"),
    Option("regions.color.fill", "One color for every region, without color.by", Color(), _R, "fillColorNoAttr"),
    *_classes("regions"),
    *_surface("regions", 10),
    Option("regions.hide_missing", "Do not draw regions without a value", Flag(), _R, "ifHideNull"),
    *_legend("regions"),
    # ---- map
    Option("map.projection", "Map projection", PROJECTION, _B, "projection"),
    Option("map.basemap.name", "Online base map", BASEMAP, _B, "baseMap"),
    Option("map.basemap.opacity", "0 for no base map", Number(0, 1), **_share(_B, "baseMapOpacity")),
    Option("map.basemap.labels", "Place names on the base map", Flag(), _B, "ifDisplayReferences"),
    Option("map.basemap.in_images", "Images: draw the base map too (needs flowmapper.org[basemap] and a connection)", Flag(), default=False),
    Option("map.title.show", "Show the title", Flag(), _B, "ifAddTitle"),
    Option("map.title.text", "Title", Text(), _B, "title"),
    Option("map.title.color", "Color of the title", Color(), _B, "titleColor"),
    Option("map.title.size", "Size of the title", Number(6, 120, "pixels"), _B, "titleSize"),
    Option("map.description.show", "Show the description", Flag(), _B, "ifAddDescription"),
    Option("map.description.text", "Text under the map, such as the source of the data", Text(), _B, "description"),
    Option("map.north_arrow.show", "Show a north arrow", Flag(), _B, "ifAddNorthArrow"),
    Option("map.north_arrow.style", "Shape of the north arrow", Choice("a north arrow", {k: k for k in NORTH_ARROW_STYLES}), **_arrow("style", "classic")),
    Option("map.north_arrow.size", "Size; 1 is normal", Number(0.1, 10), **_arrow("size", 1)),
    Option("map.north_arrow.true_north", "Point to true north at its place on the map", Flag(), **_arrow("trueNorth", True)),
    Option("map.north_arrow.position", "Place on the map, as shares of its width and height", Numbers(("x", "y")), **_arrow("position", None)),
    Option("map.projection_label", "Write the name of the projection on the map", Flag(), _B, "ifAddProjectionLabel"),
    Option("map.top_layer", "Which layer is on top", Choice("a layer", {"flows": "flows", "nodes": "nodes"}), _V, "drawingOrder"),
    Option("map.size", "Width and height of the map", Numbers(("width", "height"), positive=True), default=None),
    Option("map.dpi", "Images only: resolution; 96 gives one dot for each pixel of the size", Number(10, 2400), default=192),
    Option("map.extent", "Images only: the area to show, in degrees", Numbers(("west", "south", "east", "north")), default=None),
    Option("map.center", "Images only: center of the map, with map.scale", Numbers(("longitude", "latitude")), default=None),
    Option("map.scale", "Images only: 1 : this number", type("Scale", (Number,), {
        "parse": lambda self, v, st: None if v is None else Number.parse(self, v, st)})(1, None), default=None),
    Option("map.padding", "Images only: space around the data, in pixels", Numbers(("top", "right", "bottom", "left")), default=None),
    Option("map.scale_bar", "Images only: show the scale bar", Flag(), default=True),
    Option("map.background", "Images only: color of the page", Color(optional=True), default=None),
    # ---- legend, labels
    Option("legend.show", "Show the legend box", Flag(), default=True),
    Option("legend.position", "Images only: corner of the legend",
           Choice("a corner", {k: k for k in ("lower right", "lower left", "upper right", "upper left")}), default="lower right"),
    Option("legend.avoid_data", "Images only: make room so that the legend covers no data", Flag(), default=True),
    Option("labels.show", "Show your labels", Flag(), _B, "ifUploadReferences"),
    Option("labels.field", "Property with the text of the label", Column("labels"), _B, "referenceField"),
    Option("labels.size", "Size of the text", Number(4, 72, "pixels"), _B, "labelFontSize"),
    Option("labels.color", "Color of the text", Color(), _B, "refColor"),
    Option("labels.opacity", "0 is invisible, 1 is solid", Number(0, 1), **_share(_B, "refOpacity")),
    Option("labels.dot", "Radius of the dot at each label; 0 for none", Number(0, 20, "pixels"), _B, "refRadius"),
    Option("labels.on_top", "Draw the labels over the flows and nodes", Flag(), _B, "ifRefTop"),
    # ---- last: reverses color schemes that were not given in the same update
    Option("map.dark", "Dark map. Color schemes are reversed and the base map becomes dark, unless you set them. Images of a map with a dark base map have a dark page too; False gives a light page", Flag(), **_dark()),
]
OPTIONS: Dict[str, Option] = {o.path: o for o in _LIST}
_RANK = {p: i for i, p in enumerate(OPTIONS)}


# ------------------------------------------------------------------ short forms
def _short_color(sec: str):
    def expand(v, st):
        if v is None and sec != "flows":
            return {"by": None}
        if isinstance(v, str):
            s, rev = v.strip(), False
            kind = OPTIONS[f"{sec}.color.scheme"].kind
            if s.endswith("_r") and _norm(s[:-2]) in kind.by_norm:   # matplotlib's name of a reversed scheme
                s, rev = s[:-2], True
            if _norm(s) in kind.by_norm:
                return {"scheme": s, "reverse": rev}
            c = parse_color(s)
            if c is None:
                from matplotlib.colors import CSS4_COLORS
                raise _Bad(f"{v!r} is not a color or a color scheme.{_hint(v, [*kind.names, *CSS4_COLORS])} Use a color "
                           '("#1e3a8a", "navy"), two colors, or a scheme such as "Blues"')
            v = c
        if _is_list(v) and not (len(list(v)) in (3, 4) and all(_is_number(x) for x in v)):
            v = list(v)
            if len(v) != 2:
                raise _Bad(f"{v!r}: give two colors, for low and high values")
            return {"scheme": "custom", "range": v, "reverse": False}
        out = {"scheme": "custom", "range": [v, v], "reverse": False}
        return out if sec == "flows" else {"fill": v, **(out if sec == "nodes" else {"by": None})}
    return expand


def _short_classes(v, st):
    if isinstance(v, str):
        return {"method": v}
    if _is_number(v):
        return {"count": v}
    if _is_list(v):
        return {"breaks": v}
    raise _Bad(f"{v!r} is not a method, a number of classes or a list of breaks")


def _short_outline(sec):
    def expand(v, st):
        if v is None or v is False:
            return {"width": 0}
        if _is_number(v):
            return {"width": v}
        if _is_list(v) and len(list(v)) == 2 and _is_number(list(v)[1]):
            return {"color": list(v)[0], "width": list(v)[1]}
        return {"color": v, **({} if OPTIONS[f"{sec}.outline.width"].read(st) else {"width": 0.5})}
    return expand


def _short_size(v, st):
    if v is None:
        return {"by": None}
    if isinstance(v, str):
        return {"by": v}
    if _is_number(v):
        return {"by": None, "radius": v}
    if _is_list(v):
        return {"range": v}
    raise _Bad(f"{v!r} is not a radius, a [smallest, largest] range, a column or a measure")


def _short_text(v, st):
    if isinstance(v, bool) or v is None:
        return {"show": bool(v)}
    return {"show": True, "text": v}


def _short_legend(v, st):
    return {"show": v} if isinstance(v, bool) else {"show": True, "title": v}


def _short_basemap(v, st):
    if v is None or v is False or (isinstance(v, str) and _norm(v) == "none"):
        return {"opacity": 0}
    visible = {} if OPTIONS["map.basemap.opacity"].read(st) else {"opacity": 1}
    return {"in_images": True, **visible} if v is True else {"name": v, **visible}


def _short_arrow(v, st):
    return {"show": bool(v)} if isinstance(v, bool) or v is None else {"show": True, "style": v}


def _short_join(v, st):
    if _is_list(v) and len(list(v)) == 2:
        v = list(v)
        return {"table": v[0], "regions": v[1]}
    return {"table": v, "regions": v}


@dataclass(frozen=True)
class Group:
    """Settings that belong together, with a short form."""
    doc: str
    expand: Callable[[Any, State], dict]
    short: str
    implied: Optional[Callable[[dict], dict]] = None   # added when the long form is used


def _shown(d: dict) -> dict:
    return {"show": True} if "show" not in d and any(k in d for k in ("text", "title", "style")) else {}


GROUPS: Dict[str, Group] = {
    **{f"{s}.color": Group("Color", _short_color(s), 'a color, [low, high], or a scheme such as "Reds"') for s in _LAYER},
    **{f"{s}.classes": Group("Classification", _short_classes, "a method, a number of classes, or a list of breaks") for s in _LAYER},
    **{f"{s}.outline": Group("Outline", _short_outline(s), "a color, a width, [color, width], or False") for s in _LAYER},
    **{f"{s}.legend": Group("Legend", _short_legend, "True, False, or a title") for s in _LAYER},
    "flows.shape": Group("Shape of the flow symbols", lambda v, st: _raise(f"{v!r} is not a dictionary of shape settings"), ""),
    "nodes.size": Group("Size", _short_size, 'a radius, a measure or column such as "inflow", or [smallest, largest]'),
    "regions.join": Group("Join of the region table", _short_join, "the column, or [table column, region property]"),
    "map.title": Group("Title", _short_text, "the text, or False", _shown),
    "map.description": Group("Description", _short_text, "the text, or False", _shown),
    "map.north_arrow": Group("North arrow", _short_arrow, "True, False, or a style", _shown),
    "map.basemap": Group("Base map", _short_basemap, "a name, True (draw it in images too), or False"),
}


def _raise(msg):
    raise _Bad(msg)


_SHORT_SECTION = {"legend": lambda v: {"show": v} if isinstance(v, bool) else {"position": v} if isinstance(v, str) else None,
                  "labels": lambda v: {"show": v} if isinstance(v, bool) else {"field": v} if isinstance(v, str) else None}

#: FlowMapper's own names and names of other libraries -> ours, for the error messages.
_OTHER_NAMES = {"stroke": "outline", "strokecolor": "outline.color", "strokewidth": "outline.width", "alpha": "opacity", "fillopacity": "opacity",
                "colour": "color", "cmap": "color", "palette": "color", "fill": "color", "radius": "size", "method": "classes.method",
                "classification": "classes", "breaks": "classes.breaks", "bins": "classes", "numflows": "top", "limit": "top", "n": "top",
                "topflows": "top", "numtopflows": "top", "volume": "value", "weight": "value", "source": "origin", "target": "destination",
                "lon": "longitude", "lng": "longitude", "lat": "latitude", "x": "longitude", "y": "latitude", "basemapopacity": "basemap.opacity",
                "flowstyle": "style", "flowtype": "type", "colorby": "color.by", "sizeby": "size.by", "darkmode": "dark", "crs": "projection",
                "drawingorder": "top_layer", "resolution": "dpi", "bbox": "extent", "loc": "position", "width": "size", "height": "size", "figsize": "size", "scheme": "color.scheme", "reverse": "color.reverse"}


def _children(path: str) -> List[str]:
    """Names directly below a section or group."""
    pre = path + "."
    return list(dict.fromkeys(p[len(pre):].split(".")[0] for p in OPTIONS if p.startswith(pre)))


def _old_name(sec: str, key: str) -> Optional[str]:
    """Our name for a FlowMapper project-file key, within a section."""
    for o in _LIST:
        keys = o.key if isinstance(o.key, tuple) else (o.key,)
        if o.path.startswith(sec + ".") and any(isinstance(k, str) and _norm(k.split(".")[-1]) == _norm(key) for k in keys):
            return o.path
    n = _OTHER_NAMES.get(_norm(key))
    if n and (f"{sec}.{n}" in OPTIONS or f"{sec}.{n}" in GROUPS):
        return f"{sec}.{n}"
    stored = {k.split(".")[-1]: o.path for o in _LIST if o.path.startswith(sec + ".")
              for k in (o.key if isinstance(o.key, tuple) else (o.key,)) if isinstance(k, str)}
    near = difflib.get_close_matches(str(key).lower(), [k.lower() for k in stored], 1, 0.85)
    return next(p for k, p in stored.items() if k.lower() == near[0]) if near else None


def _unknown(path: str, key: str) -> str:
    sec, names = path.split(".")[0], _children(path)
    old = _old_name(sec, key)
    if old:
        return f"{path}.{key}: unknown setting. Use {old!r}"
    near = _near(key, names)
    if near:
        return f"{path}.{key}: unknown setting. Did you mean {path + '.' + near!r}?"
    n = _near(key, {p.split(".")[-1] for p in OPTIONS if p.startswith(sec + ".")})
    full = next((p for p in OPTIONS if p.startswith(sec + ".") and p.endswith("." + n)), None) if n else None
    return f"{path}.{key}: unknown setting." + (f" Did you mean {full!r}?" if full else "") + f" Settings of {path}: {', '.join(names)}"


# ------------------------------------------------------------------ reading a specification
def _flatten(spec: dict, st: State, errors: List[str]) -> Dict[str, Any]:
    """``{option path: value}`` of a nested specification, with short forms written out."""
    flat: Dict[str, Any] = {}

    def walk(path: str, v: Any) -> None:
        if path in OPTIONS:
            flat[path] = v
            return
        g = GROUPS.get(path)
        if not isinstance(v, dict):
            short = None
            try:
                if g:
                    short = g.expand(v, st)
                elif path in _SHORT_SECTION:
                    short = _SHORT_SECTION[path](v)
            except _Bad as e:
                errors.append(f"{path}: {e}")
                return
            if short is None:
                errors.append(f"{path}: {v!r} is not a dictionary of settings, such as {{{_children(path)[0]!r}: ...}}")
                return
            v = short
        elif g and g.implied:
            v = {**g.implied(v), **v}
        names = {_norm(n): n for n in _children(path)}
        for k, x in v.items():
            head, _, rest = str(k).partition(".")
            n = names.get(_norm(head))
            if path == "nodes.color" and _norm(head) == "by":      # one measure sets both size and color
                if flat.get("nodes.size.by", x) != x:
                    errors.append("nodes.color.by: on a FlowMapper map, one column or measure sets both the size and the color of nodes")
                flat["nodes.size.by"] = x
            elif n is None:
                errors.append(_unknown(path, str(k)))
            else:
                walk(f"{path}.{n}", {rest: x} if rest else x)

    for k, v in spec.items():
        head, _, rest = str(k).partition(".")
        sec = next((s for s in SECTIONS if _norm(s) == _norm(head)), None)
        if sec is None:
            errors.append(f"{k}: unknown section.{_hint(k, SECTIONS)} Sections: {', '.join(SECTIONS)}")
        else:
            walk(sec, {rest: v} if rest else v)
    return flat


_BY_KEYWORD: Dict[str, str] = {}


def _keyword_paths() -> Dict[str, str]:
    if not _BY_KEYWORD:
        groups = [*SECTIONS, *GROUPS]
        for p in [*groups, *OPTIONS]:
            _BY_KEYWORD[p.replace(".", "_")] = p
        _BY_KEYWORD["nodes_color_by"] = "nodes.color.by"
    return _BY_KEYWORD


def nest_keywords(kw: Dict[str, Any], skip: Sequence[str] = ()) -> Dict[str, Any]:
    """Keyword arguments as a specification: ``flows_top=150`` is ``{"flows.top": 150}``."""
    paths, out, errors = _keyword_paths(), {}, []
    for k, v in kw.items():
        if k in paths:
            out[paths[k]] = v
            continue
        sec, _, rest = k.partition("_")
        if sec in SECTIONS and rest:
            old = _old_name(sec, rest)
            near = old.replace(".", "_") if old else _near(k, [p for p in paths if p.startswith(sec + "_")])
        else:
            near = _near(k, [*paths, *skip])
        errors.append(f"{k}: unknown setting." + (f" Did you mean {near!r}?" if near else f" Settings start with {', '.join(s + '_' for s in SECTIONS)}"))
    if errors:
        raise SpecError(errors)
    return out


def _implied(flat: Dict[str, Any], st: State, errors: List[str]) -> None:
    """Settings that follow from others: two colors mean the scheme "custom", breaks the method "manual" ..."""
    for sec in _LAYER:
        c, m = f"{sec}.color", f"{sec}.classes"
        if f"{c}.scheme" not in flat:
            if f"{c}.range" in flat:
                flat[f"{c}.scheme"] = "custom"
            elif sec == "flows" and any(f"{c}.{k}" in flat for k in ("origin", "destination", "middle", "middle_opacity")):
                flat[f"{c}.scheme"] = "gradient"
        if f"{m}.breaks" in flat and f"{m}.method" not in flat:
            flat[f"{m}.method"] = "manual"
        elif f"{m}.count" in flat and f"{m}.method" not in flat and \
                OPTIONS[f"{m}.method"].read(st) not in CLASSED:
            flat[f"{m}.method"] = "quantile"
    if "nodes.size.radius" in flat and "nodes.size.by" not in flat:
        flat["nodes.size.by"] = None
    for f in ("labels.field",):
        if f in flat and "labels.show" not in flat:
            flat["labels.show"] = True


def _after(flat: Dict[str, Any], before: State, st: State, errors: List[str], notices: List[str]) -> None:
    """What depends on several settings, once they are all written."""
    def now(p):
        return OPTIONS[p].read(st)

    for sec, by in (("nodes", "nodes.size.by"), ("regions", "regions.color.by")):
        v, m = flat.get(by), f"{sec}.classes.method"
        if v is None:
            continue
        col = str(v).removeprefix("measure:")
        known = col in (st.columns(sec) or ()) and not str(v).startswith("measure:")
        text = known and not st.is_numeric(sec, col)
        if text and m not in flat:
            OPTIONS[m].write(st, "categories")
        elif text and now(m) != "categories":
            errors.append(f"{by}: the column {col!r} holds text, so {m} must be 'categories'")
        elif not text and m not in flat and now(m) == "categories":
            OPTIONS[m].write(st, "proportional" if sec == "nodes" else "quantile")
    for sec in ("nodes", "regions"):
        if now(f"{sec}.classes.method") == "categories" and f"{sec}.color.scheme" not in flat \
                and not C.is_qualitative_scheme(getattr(st.project, _LAYER[sec]).get("clrScheme")):
            OPTIONS[f"{sec}.color.scheme"].write(st, "Set2")
        elif now(f"{sec}.classes.method") != "categories" and \
                C.is_qualitative_scheme(getattr(st.project, _LAYER[sec]).get("clrScheme")):
            if f"{sec}.color.scheme" in flat:
                errors.append(f"{sec}.color: {now(f'{sec}.color.scheme')!r} is for categories. Use a scheme such as 'Blues', "
                              f"or set {sec}.classes to 'categories'")
            else:
                OPTIONS[f"{sec}.color.scheme"].write(st, "default" if sec == "nodes" else "Blues")
    for sec in _LAYER:
        scheme = getattr(st.project, _LAYER[sec]).get("clrScheme")
        counts = C.COLORBREWER.get(scheme)
        n = now(f"{sec}.classes.count")
        if counts and n is not None and now(f"{sec}.classes.method") in CLASSED and not min(counts) <= n <= max(counts):
            if f"{sec}.classes.count" in flat:
                errors.append(f"{sec}.classes.count: the color scheme {scheme!r} has {min(counts)} to {max(counts)} classes")
            else:
                OPTIONS[f"{sec}.classes.count"].write(st, min(max(n, min(counts)), max(counts)))
        if now(f"{sec}.classes.method") == "manual" and not OPTIONS[f"{sec}.classes.breaks"].read(st) and f"{sec}.classes.method" in flat:
            errors.append(f"{sec}.classes: the method 'manual' needs breaks, for example {{'breaks': [0, 100, 500, 1000]}}")
    if now("flows.color.by") == "imbalance" and "flows.color.by" in flat and now("flows.type") != "undirected":
        errors.append("flows.color.by: 'imbalance' compares the two directions of a pair; set flows.type to 'undirected'")
    if now("nodes.size.by") is None and "nodes.size.range" in flat:
        notices.append("nodes.size.range has no effect yet: say what the size shows with nodes.size.by.")
    if now("nodes.size.by") is None and "nodes.color.scheme" in flat and "nodes.color.fill" not in flat:
        notices.append("nodes.color: colors for low and high values have no effect yet: say what they show with nodes.size.by.")
    if "regions.color.scheme" in flat and now("regions.color.by") is None:
        notices.append("regions.color: colors for low and high values have no effect yet: say what they show with regions.color.by.")
    # ---- dark mode, as on FlowMapper.org (JS: DarkMode.js:setDarkMode)
    was, dark = OPTIONS["map.dark"].read(before), now("map.dark")
    if dark and not was:
        done = []
        for sec, a in _LAYER.items():
            s = getattr(st.project, a)
            if f"{sec}.color.reverse" in flat and flat[f"{sec}.color.reverse"]:
                continue
            if sec in getattr(flat, "explicit", ()) or not C.is_sequential_scheme(s.get("clrScheme")) or s.bool("ifFlipColor"):
                continue
            s["ifFlipColor"] = True
            done.append(sec)
        st.flipped = tuple(done)
        if "map.basemap.name" not in flat and now("map.basemap.name") == "light gray":
            OPTIONS["map.basemap.name"].write(st, "dark gray")
    elif was and not dark:
        for sec in st.flipped:
            if f"{sec}.color.reverse" not in flat:
                getattr(st.project, _LAYER[sec])["ifFlipColor"] = False
        st.flipped = ()
        if "map.basemap.name" not in flat and now("map.basemap.name") == "dark gray":
            OPTIONS["map.basemap.name"].write(st, "light gray")


class _Flat(dict):
    """Flat settings; ``explicit``: layers whose ``color.reverse`` was written out by the user."""
    explicit: Tuple[str, ...] = ()


def _explicit_reverse(spec: dict) -> Tuple[str, ...]:
    out = []
    for sec in _LAYER:
        v = spec.get(f"{sec}.color.reverse")
        c = spec.get(f"{sec}.color", spec.get(sec, {}).get("color") if isinstance(spec.get(sec), dict) else None)
        if v is not None or (isinstance(c, dict) and "reverse" in c) or (isinstance(c, str) and c.endswith("_r")):
            out.append(sec)
    return tuple(out)


def apply_spec(st: State, spec: Dict[str, Any], notices: Optional[List[str]] = None) -> State:
    """A new state with the settings of ``spec``. Nothing is changed when one of them is wrong.

    Raises :class:`SpecError` with every problem.
    """
    if not isinstance(spec, dict):
        raise SpecError([f"{spec!r} is not a dictionary of settings"])
    errors: List[str] = []
    notices = [] if notices is None else notices
    flat = _Flat(_flatten(spec, st, errors))
    flat.explicit = _explicit_reverse(spec)
    _implied(flat, st, errors)
    new = st.copy()
    for path in sorted(flat, key=_RANK.__getitem__):
        o = OPTIONS[path]
        try:
            flat[path] = o.kind.parse(flat[path], new)
            o.write(new, flat[path])
        except _Bad as e:
            errors.append(f"{path}: {e}")
    if not errors:
        _after(flat, st, new, errors, notices)
    if errors:
        raise SpecError(errors)
    if "map.dark" in flat:
        new.extra.pop(LIGHT_PAGE, None)
        if not flat["map.dark"]:
            new.extra[LIGHT_PAGE] = True
    return new


# ------------------------------------------------------------------ writing a specification
def read_one(st: State, path: str) -> Any:
    """The value of a setting, or of a group or section as a dictionary with everything written out."""
    key = ".".join(_norm(x) for x in str(path).split("."))
    if key == "nodes.colorby":
        key = "nodes.sizeby"
    same = {".".join(_norm(x) for x in p.split(".")): p for p in [*SECTIONS, *GROUPS, *OPTIONS]}
    p = same.get(key) or _keyword_paths().get(str(path))
    if p is None:
        near = _near(str(path), [*SECTIONS, *GROUPS, *OPTIONS])
        raise SpecError([f"{path}: unknown setting." + (f" Did you mean {near!r}?" if near else f" Sections: {', '.join(SECTIONS)}")])
    if p in OPTIONS:
        return OPTIONS[p].read(st)
    out: dict = {}
    for o in _LIST:
        if o.path.startswith(p + "."):
            node, parts = out, o.path[len(p) + 1:].split(".")
            for k in parts[:-1]:
                node = node.setdefault(k, {})
            node[parts[-1]] = o.read(st)
    return out


def _active(v: Dict[str, Any], path: str) -> bool:
    """Whether a setting has an effect on the map with these settings."""
    sec, _, rest = path.partition(".")
    if sec in _LAYER:
        scheme, method = v[f"{sec}.color.scheme"], v[f"{sec}.classes.method"]
        mapped = {"flows": True, "nodes": v["nodes.size.by"] is not None, "regions": v["regions.color.by"] is not None}[sec]
        if rest == "color.fill" or rest == "size.radius":
            return not mapped
        if not mapped and (rest.startswith(("color.", "classes.", "join.")) or rest in ("size.range", "hide_missing", "absolute")) \
                and rest != "color.by":
            return False
        if rest == "color.range":
            return scheme == "custom"
        if rest == "color.reverse":
            return scheme not in ("default", "gradient") and method != "categories"
        if rest in ("color.origin", "color.destination", "color.middle"):
            return scheme == "gradient"
        if rest == "color.middle_opacity":
            return scheme == "gradient" and v["flows.color.middle"] is not None
        if rest == "classes.count":
            return method in CLASSED
        if rest == "classes.breaks":
            return method == "manual"
        directed = v["flows.type"] == "directed"
        if rest in ("layout", "pair_rows"):
            return not directed
        if rest in ("line_style", "color.by", "shape.end_width", "shape.taper_length") and sec == "flows":
            return v["flows.type"] == "undirected"
    if sec == "labels" and rest != "show":
        return v["labels.show"]
    if path == "map.title.text":
        return v["map.title.show"]
    if path.startswith("map.description.") and path != "map.description.show":
        return v["map.description.show"]
    if path.startswith("map.north_arrow.") and path != "map.north_arrow.show":
        return v["map.north_arrow.show"]
    if path.startswith("map.basemap.") and path != "map.basemap.opacity":
        return v["map.basemap.opacity"] != 0
    return True


def _values(st: State) -> Dict[str, Any]:
    return {p: o.read(st) for p, o in OPTIONS.items()}


def read_spec(st: State, base: Optional[State] = None, *, columns: bool = True) -> dict:
    """The settings of a map as a nested specification, in short forms where possible.

    Only what differs from ``base`` is written (``None``: everything that has an effect). Applying
    the result to ``base`` gives the same map.
    """
    now = _values(st)
    ref = _values(base) if base is not None else {}
    flat = {}
    for p, v in now.items():
        if not _active(now, p) or (v is None and p not in ("nodes.size.by", "regions.color.by", "flows.color.middle")):
            continue
        if isinstance(OPTIONS[p].kind, Column) and not columns and p not in ("nodes.size.by", "regions.color.by"):
            continue
        if base is not None and p in ref and ref[p] == v:
            continue
        flat[p] = v
    if st.extra.get(LIGHT_PAGE) and not now["map.dark"]:
        flat["map.dark"] = False
    elif base is None and not now["map.dark"] and now["map.basemap.name"] == "dark gray":
        flat.pop("map.dark", None)               # written out, it would mean a light page
    for sec in _LAYER:                           # two colors of one's own are written together with their scheme
        if flat.get(f"{sec}.color.scheme") == "custom":
            flat[f"{sec}.color.range"] = now[f"{sec}.color.range"]
    if now["map.dark"] and "map.dark" in flat:   # turning it on would change these
        for sec, a in _LAYER.items():
            if _active(now, f"{sec}.color.reverse") and C.is_sequential_scheme(getattr(st.project, a).get("clrScheme")):
                flat[f"{sec}.color.reverse"] = now[f"{sec}.color.reverse"]
        if _active(now, "map.basemap.name"):
            flat["map.basemap.name"] = now["map.basemap.name"]
    out: dict = {}
    for p in sorted(flat, key=lambda p: (list(SECTIONS).index(p.split(".")[0]), _RANK[p])):
        node, parts = out, p.split(".")
        for k in parts[:-1]:
            node = node.setdefault(k, {})
        node[parts[-1]] = flat[p]
    for sec in out:
        for k, d in list(out[sec].items()):
            if isinstance(d, dict):
                out[sec][k] = _shorten(f"{sec}.{k}", d, now)
    return out


def _shorten(path: str, d: dict, now: Dict[str, Any]) -> Any:
    """The short form of a group, when it says the same."""
    sec, name = path.split(".")
    keys = set(d)
    if now["map.dark"] and "reverse" in keys:
        return d   # written out, so that turning dark mode on does not change it
    if name == "color":
        plain = not now[f"{path}.reverse"]
        scheme = d.get("scheme")
        if keys <= {"scheme", "reverse"} and scheme and scheme not in ("custom", "gradient") and (plain or "reverse" in keys):
            return scheme if plain else d
        if "range" in keys and scheme in (None, "custom"):
            rest = {k: v for k, v in d.items() if k not in ("scheme", "range", "reverse")}
            r = d["range"]
            if not rest and plain:
                return r[0] if r[0] == r[1] and sec == "flows" else r
            return {k: v for k, v in d.items() if k != "scheme"}
        if scheme == "gradient" and keys & {"origin", "destination", "middle"}:
            return {k: v for k, v in d.items() if k != "scheme"}
        if "fill" in keys and keys <= {"fill", "by"}:
            return d["fill"]
    if name in ("title", "description") and {"show", "text"} < keys and d["show"]:
        return {k: v for k, v in d.items() if k != "show"}   # a text is shown
    if name == "classes":
        if keys == {"method"} and d["method"] != "manual":
            return d["method"]
        if "breaks" in keys and keys <= {"method", "breaks"}:
            return d["breaks"]
    if name == "size":
        if "radius" in keys and keys <= {"by", "radius"}:
            return d["radius"]
        if keys == {"by"} and d["by"] is not None:
            return d["by"]
    if name in ("title", "description") and keys <= {"show", "text"}:
        return False if d.get("show") is False else d["text"] if "text" in d else d
    if name == "basemap":
        if keys == {"name"}:
            return d["name"]
        if d.get("opacity") == 0 and keys == {"opacity"}:
            return False
    if name == "north_arrow" and keys == {"show"}:
        return d["show"]
    return d


# ------------------------------------------------------------------ documentation
def _start() -> State:
    from .project import Project
    return State(Project())


def describe(path: str = "") -> List[dict]:
    """``name, description, values, default, choices`` of every setting, or of those that start with ``path``."""
    st = _start()
    out = []
    key = _norm(path)
    for p, o in OPTIONS.items():
        if key and not _norm(p).startswith(key):
            continue
        d = o.read(st)
        out.append({"name": p, "description": o.doc, "values": o.kind.text, "default": None if isinstance(o.kind, Column) else d,
                    "choices": list(o.kind.names) if isinstance(o.kind, Choice) else None})
    out.sort(key=lambda r: list(SECTIONS).index(r["name"].split(".")[0]))
    return out


def options(path: str = ""):
    """All settings as a table, or those of one section or group.

    The column ``choices`` lists the names a setting takes, such as all color schemes or projections.

    >>> options("flows.width").iloc[0]["values"]
    '[smallest, largest], 0.5 to 40 pixels'
    >>> options("map.projection").iloc[0]["choices"][:2]
    ['Albers USA', 'Lambert North America']
    """
    import pandas as pd
    rows = describe(path)
    if not rows:
        near = _near(path, [*SECTIONS, *GROUPS, *OPTIONS])
        raise SpecError([f"{path}: unknown setting." + (f" Did you mean {near!r}?" if near else f" Sections: {', '.join(SECTIONS)}")])
    return pd.DataFrame(rows)


#: address of ``docs/flowmap.schema.json``; specifications refer to it, so that editors can check them
SCHEMA_URL = "https://raw.githubusercontent.com/geo-social/flowmapper/main/python/docs/flowmap.schema.json"


def json_schema() -> dict:
    """The JSON Schema of a specification, for editors that check and complete JSON files."""
    any_data = {"type": "object", "description": "Files, or {\"values\": [...]}"}
    root: dict = {"$schema": "https://json-schema.org/draft/2020-12/schema", "$id": SCHEMA_URL, "title": "FlowMapper map specification", "type": "object",
                  "additionalProperties": False,
                  "properties": {"$schema": {"type": "string"}, "name": {"type": "string"}, "data": any_data,
                                 "template": {"type": "string", "description": "Name of a built-in template, or a template file"}}}
    for sec, doc in SECTIONS.items():
        root["properties"][sec] = {"type": "object", "description": doc, "additionalProperties": False, "properties": {}}
    for p, o in OPTIONS.items():
        parts = p.split(".")
        node = root["properties"][parts[0]]
        if len(parts) == 3:
            g = GROUPS[".".join(parts[:2])]
            full = node["properties"].setdefault(parts[1], {"description": g.doc + (f". Short form: {g.short}" if g.short else ""), "anyOf": [
                {"type": "object", "additionalProperties": False, "properties": {}},
                *([{"type": ["string", "number", "boolean", "array", "null"]}] if g.short else [])]})
            node = full["anyOf"][0]
        node["properties"][parts[-1]] = {"description": f"{o.doc} ({o.kind.text})", **o.kind.schema()}
    return root
