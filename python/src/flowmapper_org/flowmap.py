"""The flow map: one object for the data, the settings and the output.

>>> import flowmapper_org as fm                                           # doctest: +SKIP
>>> m = fm.FlowMap("flows.csv", nodes="nodes.csv", template="Atlas")      # doctest: +SKIP
>>> m.update({"flows": {"style": "swept arrow", "top": 150}})             # doctest: +SKIP
>>> m.save("map.html")                                                    # doctest: +SKIP
"""
from __future__ import annotations

import copy
import json
import math
import os
import re
import warnings
import weakref
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Union

import pandas as pd

from . import spec as S
from . import templates as T
from .project import Project

__all__ = ["FlowMap"]

PathLike = Union[str, "os.PathLike[str]"]

IMAGE_FORMATS = ("png", "svg", "pdf", "jpg", "jpeg", "tif", "tiff")
#: names in the "data" section -> attribute of the project, key of its source
_DATA = {"flows": ("flows", "flowData"), "nodes": ("nodes", "pointData"), "regions": ("regions", "selfDesignedBaseMapData"),
         "region_table": ("region_table", "choroplethMapData"), "labels": ("references", "refData")}
_COLUMN_ARGS = {"flows.origin": "origin", "flows.destination": "destination", "flows.value": "volume",
                "nodes.id": "node_id", "nodes.longitude": "x", "nodes.latitude": "y"}


def _is_path(v: Any) -> bool:
    return isinstance(v, (str, os.PathLike))


def _table_input(t: Any, what: str) -> Any:
    """A table as a path, DataFrame or list of records. Points of a GeoDataFrame become columns."""
    if t is None or _is_path(t):
        return t
    geom = getattr(t, "geometry", None) if isinstance(t, pd.DataFrame) and type(t).__name__ == "GeoDataFrame" else None
    if geom is not None:
        if getattr(t, "crs", None) is not None:
            t = t.to_crs(4326)
            geom = t.geometry
        df = pd.DataFrame(t.drop(columns=geom.name))
        if what == "nodes" and not {"longitude", "latitude"} & set(df.columns):
            df["longitude"], df["latitude"] = list(geom.x), list(geom.y)
        return df
    if isinstance(t, pd.DataFrame):
        return t
    if isinstance(t, dict) and set(t) == {"values"}:
        t = t["values"]
    try:
        return pd.DataFrame(list(t) if not isinstance(t, dict) else t)
    except (TypeError, ValueError) as e:
        raise TypeError(f"{what}: give a file, a DataFrame or a list of records, not {type(t).__name__}") from e


def _geo_input(g: Any, what: str) -> Any:
    """Polygons or labels as a path, or GeoJSON/TopoJSON read as FlowMapper reads it."""
    if g is None or _is_path(g):
        return g
    if hasattr(g, "__geo_interface__"):
        if getattr(g, "crs", None) is not None:
            g = g.to_crs(4326)
        g = g.__geo_interface__
    if isinstance(g, dict) and set(g) == {"values"}:
        g = g["values"]
    if not isinstance(g, dict):
        raise TypeError(f"{what}: give a file, GeoJSON or a GeoDataFrame, not {type(g).__name__}")
    from .regions import read_references, read_regions
    g = json.loads(json.dumps(g, default=_json_value))
    return read_references(g) if what == "labels" else read_regions(g)


def _json_value(v: Any) -> Any:
    if hasattr(v, "item"):
        v = v.item()
    return v if isinstance(v, (int, float, str, bool, type(None))) else list(v) if isinstance(v, tuple) else str(v)


def _dictionary(spec: Any) -> dict:
    if spec is not None and not isinstance(spec, dict):
        raise TypeError(f"settings are a dictionary, such as {{'flows': {{'top': 50}}}}, or keyword arguments, not {type(spec).__name__}")
    return dict(spec or {})


def json_text(v: Any, indent: str = "", row: bool = False) -> str:
    """JSON that is easy to read and edit: short lists, such as ``[2, 16]``, and rows of tables are on one line."""
    line = json.dumps(v, ensure_ascii=False, default=_json_value)
    if not v or not isinstance(v, (dict, list)) or (isinstance(v, dict) and row):
        return line
    if isinstance(v, list) and len(line) < 100 and not any(isinstance(x, (dict, list)) for x in v):
        return line
    step = indent + "  "
    if isinstance(v, list):
        return "[\n" + ",\n".join(step + json_text(x, step, True) for x in v) + f"\n{indent}]"
    return "{\n" + ",\n".join(f"{step}{json.dumps(str(k), ensure_ascii=False)}: {json_text(x, step)}" for k, x in v.items()) + f"\n{indent}}}"


def _records(t: pd.DataFrame) -> List[dict]:
    """Rows as plain JSON values; missing values are None."""
    def one(v):
        v = v.item() if hasattr(v, "item") else v
        return None if v is None or v is pd.NaT or (isinstance(v, float) and not math.isfinite(v)) else \
            v if isinstance(v, (int, float, str, bool)) else str(v)
    return [{str(k): one(v) for k, v in row.items()} for row in t.to_dict("records")]


def _typed(t: Optional[pd.DataFrame], text: Sequence[Any], numbers: Sequence[Any] = ()) -> Optional[pd.DataFrame]:
    """A copy of a table with numbers as numbers. The columns ``text`` (names and codes of places) stay text."""
    if t is None:
        return None
    from .data import parse_volume
    out = t.copy()
    for c in out.columns:
        if c in text:
            out[c] = [None if v is None or (isinstance(v, float) and math.isnan(v)) else str(S._plain(v)) if isinstance(v, float) else str(v)
                      for v in out[c]]
        elif c in numbers:
            out[c] = pd.Series([parse_volume(v) for v in out[c]], index=out.index, dtype=float)
        elif out[c].dtype == object or pd.api.types.is_string_dtype(out[c].dtype):
            s = out[c].map(lambda v: v.strip() if isinstance(v, str) else v).replace("", None)
            if any(isinstance(v, str) and len(v) > 1 and v[0] == "0" and v[1].isdigit() for v in s):
                continue   # codes such as "01"
            num = pd.to_numeric(s, errors="coerce")
            if s.notna().any() and num.notna().sum() == s.notna().sum():
                out[c] = num
    return out


class FlowMap:
    """A flow map.

    Parameters
    ----------
    flows : path, DataFrame or list of records
        The flow table: origin, destination and value of each flow. The columns are found automatically;
        name them with ``flows_origin``, ``flows_destination`` and ``flows_value`` if the guess is wrong.
        A table with the longitude and latitude of both ends needs no ``nodes``.
    nodes : path, DataFrame, GeoDataFrame or list of records
        The places: name or code, longitude and latitude.
    regions : path, GeoJSON, GeoDataFrame or ``"us-states"``
        Polygons drawn under the flows (GeoJSON, TopoJSON, shapefile or zip).
    region_table : path or DataFrame
        Values of the regions, joined by a common code.
    labels : path or GeoJSON of points
        Your own map labels.
    template : str, path or :class:`Template`
        A ready-made design, such as ``"Atlas"`` (see :func:`flowmapper_org.list_templates`).
    name : str
        Name of the project on FlowMapper.org.
    spec : dict
        Settings as a nested dictionary, as in :meth:`update`.
    **settings
        Settings by name, with underscores between the levels: ``flows_top=150`` is
        ``{"flows": {"top": 150}}``. See :func:`flowmapper_org.options` for all of them.

    Examples
    --------
    >>> m = FlowMap([{"from": "A", "to": "B", "n": 5}, {"from": "B", "to": "A", "n": 2}],
    ...             nodes=[{"id": "A", "lon": -93.6, "lat": 41.6}, {"id": "B", "lon": -87.6, "lat": 41.9}],
    ...             flows_style="swept arrow", map_title="Two places")
    >>> m.update({"flows": {"width": [3, 12], "color": "Reds"}}).to_spec(data=False)["flows"]["color"]
    'Reds'
    """

    def __init__(self, flows: Any = None, nodes: Any = None, *, regions: Any = None, region_table: Any = None,
                 labels: Any = None, template: Any = None, name: Optional[str] = None, spec: Optional[dict] = None,
                 **settings: Any):
        spec = _dictionary(spec) | S.nest_keywords(settings, ("flows", "nodes", "regions", "region_table", "labels", "template", "name"))
        self._setup(_build({"flows": flows, "nodes": nodes, "regions": regions, "region_table": region_table, "labels": labels},
                           spec, name))
        if template is not None:
            self._apply_template(template)
        if spec:
            self._set(spec)

    def _setup(self, project: Project) -> None:
        self._state = S.State(project)
        self._template: Optional[T.Template] = None
        self._template_file: Optional[Path] = None
        self._content: Dict[str, Any] = {}     # what the template set about the content, and what the user had chosen
        self._widgets: "weakref.WeakSet" = weakref.WeakSet()
        self._draw_notices: List[str] = []

    # ------------------------------------------------------------------ opening
    @classmethod
    def load(cls, source: Union[PathLike, dict], *, search: Optional[Sequence[PathLike]] = None, missing: str = "warn") -> "FlowMap":
        """Open a project file of FlowMapper.org, or a specification written by :meth:`save` or :meth:`to_spec`.

        ``search``: more folders in which to look for the data files of a linked project. ``missing``:
        ``"warn"`` opens the map without the files that are not found, ``"error"`` stops.
        """
        base = None
        obj = source
        if not isinstance(source, dict):
            path = Path(source)
            base = path.absolute().parent
            try:
                obj = json.loads(path.read_text(encoding="utf-8-sig"))
            except ValueError as e:
                raise ValueError(f"{path.name} could not be read as JSON. Open tables with FlowMap({path.name!r}, nodes=...).") from e
        if isinstance(obj, dict) and "onlineBaseMapSettings" in obj:
            m = cls.from_project(Project.from_dict(obj, project_dir=base, search=search, missing=missing))
            for n in m._state.project.load_notices if missing == "warn" and m._state.project.missing_sources else ():
                warnings.warn(_reword(n), UserWarning, stacklevel=2)
            return m
        if isinstance(obj, dict) and obj.get("type") == T.FILE_TYPE:
            raise ValueError("This is a template file. Use it with FlowMap(..., template=...).")
        return cls.from_spec(obj, folder=base)

    @classmethod
    def from_spec(cls, spec: dict, *, folder: Optional[PathLike] = None, **data: Any) -> "FlowMap":
        """A map from a specification. ``folder``: where its relative file names start.

        Tables can be given here instead of in the specification: ``FlowMap.from_spec(spec, flows=df, nodes=df2)``.
        """
        if not isinstance(spec, dict):
            raise S.SpecError(["a specification is a dictionary with sections such as 'data', 'flows' and 'map'"])
        spec = {k: v for k, v in spec.items() if k != "$schema"}
        inputs = dict(spec.pop("data", None) or {})
        inputs.update(data)
        unknown = [k for k in inputs if k not in _DATA]
        if unknown:
            raise S.SpecError([f"data.{k}: unknown.{S._hint(k, _DATA)} Data: {', '.join(_DATA)}" for k in unknown])

        def find(v):
            if folder is not None and isinstance(v, str) and not Path(v).is_absolute() and (Path(folder) / v).exists():
                return Path(folder) / v
            return v
        template = find(spec.pop("template", None))
        name = spec.pop("name", None)
        m = cls.__new__(cls)
        m._setup(_build({k: find(inputs.get(k)) for k in _DATA}, spec, name))
        if template is not None:
            m._apply_template(template)
        if spec:
            m._set(spec)
        return m

    @classmethod
    def from_project(cls, project: Project) -> "FlowMap":
        """A map from a project object of earlier versions of this package."""
        m = cls.__new__(cls)
        m._setup(S.State(project).copy().project)
        return m

    # ------------------------------------------------------------------ settings
    def update(self, spec: Optional[dict] = None, /, **settings: Any) -> "FlowMap":
        """Change settings. Returns the map, so that calls can be chained.

        ``spec`` is a nested dictionary (:func:`flowmapper_org.options` lists the settings); the same can
        be written as keyword arguments. Settings that are not named stay as they are. If a setting is
        unknown or a value is wrong, :class:`SpecError` says what to use, and nothing is changed.

        >>> m = FlowMap(template="Ink")
        >>> m.update({"flows": {"top": 80, "color": ["#f2a48f", "#8c1c13"]}, "map": {"title": "Moves"}})   # doctest: +ELLIPSIS
        FlowMap(...)
        >>> m.update(flows_top=40, map_title=False)                                  # doctest: +ELLIPSIS
        FlowMap(...)
        """
        spec = dict(spec or {})
        template = settings.pop("template", spec.pop("template", None))
        name = settings.pop("name", spec.pop("name", None))
        for k in ("data", *_DATA):
            if k == "data" and k in spec or (k in settings and not isinstance(settings[k], dict)):
                raise S.SpecError([f"{k}: update() changes settings. Use with_data({k if k != 'data' else 'flows'}=...) for other data"])
        keyword = S.nest_keywords(settings)
        before = (self._state, self._template, self._template_file, self._content)
        try:
            if template is not None:
                self._apply_template(template)
            for part in (spec, keyword):
                if part:
                    self._set(part)
        except Exception:
            self._state, self._template, self._template_file, self._content = before
            raise
        if name is not None:
            self._state.project.name = str(name)
        self._refresh()
        return self

    def get(self, path: str) -> Any:
        """The value of one setting, or of a group of settings as a dictionary.

        >>> m = FlowMap(flows_classes=5)
        >>> m.get("flows.classes.method"), m.get("flows.classes")
        ('quantile', {'method': 'quantile', 'count': 5, 'breaks': None})
        """
        return S.read_one(self._state, path)

    def _set(self, spec: dict) -> None:
        notes: List[str] = []
        self._state = S.apply_spec(self._state, spec, notes)
        for n in notes:
            warnings.warn(n, UserWarning, stacklevel=3)

    def _apply_template(self, template: Any) -> None:
        t = T.load_template(template)
        st = self._state.copy()
        d, own, _ = T.resolve(t.design, T.design_of(st.project), self._content.get("set"), self._content.get("own"))
        if d.get(T.ATTR_ON) and str(d.get(T.ATTR)).startswith("__fm:") and st.project.flows is None and st.project.nodes is not None:
            d[T.ATTR_ON] = False   # a measure needs flows
            d.pop(T.ATTR, None)
        T.write_design(st.project, d)
        st.flipped = ()
        st.extra.pop(S.LIGHT_PAGE, None)
        now = T.design_of(st.project)
        self._state, self._template = st, t
        self._template_file = Path(template).absolute() if _is_path(template) and t.id is None else None
        self._content = {"set": {k: now.get(k) for k in T.CONTENT}, "own": own}

    def to_spec(self, *, full: bool = False, data: bool = True) -> dict:
        """The map as a nested dictionary that :meth:`from_spec` reads. It can be written as JSON.

        By default it holds only what differs from FlowMapper's defaults and the template. ``full=True``
        writes every setting that has an effect. Tables from files are written as file names, other
        tables in full; ``data=False`` leaves them out.
        """
        return self._spec(full, data, None)

    def _spec(self, full: bool, data: bool, folder: Optional[Path]) -> dict:
        p = self._state.project
        out: dict = {}
        if p.name != _NAME:
            out["name"] = p.name
        named = self._template is not None and (self._template.id is not None or self._template_file is not None)
        if data:
            d = {k: _source(p, k, folder) for k in _DATA}
            if any(v is not None for v in d.values()):
                out["data"] = {k: v for k, v in d.items() if v is not None}
        if named and not full:
            out["template"] = self._template.name if self._template.id else _relative(self._template_file, folder)
        base = None
        if not full:
            b = FlowMap.__new__(FlowMap)
            b._setup(_build({k: getattr(p, a) for k, (a, _) in _DATA.items()} if data else {}, {}, None, prepared=True, strict=False))
            if not data:   # the same tables, so that names of columns are read in the same way
                for a, _ in _DATA.values():
                    setattr(b._state.project, a, getattr(p, a))
            if named:
                b._apply_template(self._template)
            base = b._state
        out.update(S.read_spec(self._state, base, columns=data))
        return out

    def copy(self) -> "FlowMap":
        """An independent copy of the map."""
        m = FlowMap.__new__(FlowMap)
        m._setup(self._state.copy().project)
        m._state.extra, m._state.flipped = copy.deepcopy(self._state.extra), self._state.flipped
        m._template, m._template_file, m._content = self._template, self._template_file, copy.deepcopy(self._content)
        return m

    def with_data(self, flows: Any = None, nodes: Any = None, *, regions: Any = None, region_table: Any = None,
                  labels: Any = None, **settings: Any) -> "FlowMap":
        """A copy of the map with other data and the same design.

        Only the tables that are given change. Columns that the new tables do not have are found again.
        """
        m = self.copy()
        new = {k: v for k, v in {"flows": flows, "nodes": nodes, "regions": regions, "region_table": region_table,
                                 "labels": labels}.items() if v is not None}
        spec = S.nest_keywords(settings, tuple(_DATA))
        p = m._state.project
        q = _build({**{k: getattr(p, a) for k, (a, _) in _DATA.items()}, **new}, spec, None, prepared=tuple(k for k in _DATA if k not in new),
                   keep=p)
        for k in new:
            a, key = _DATA[k]
            setattr(p, a, getattr(q, a))
            p.sources.pop(key, None)
            p._source_hash.pop(key, None)
            if key in q.sources:
                p.sources[key], p._source_hash[key] = q.sources[key], q._source_hash.get(key)
        for path in (*_COLUMN_ARGS, "regions.join.table", "regions.join.regions"):
            o = S.OPTIONS[path]
            getattr(p, o.attr)[o.key] = getattr(q, o.attr).get(o.key)
        if "flows" in new or "nodes" in new:
            p.flow_settings._values.pop("lineCurves", None)
        if spec:
            m._set(spec)
        by = S.OPTIONS["nodes.size.by"].read(m._state)
        if "nodes" in new and by is not None and by not in S.MEASURES and by not in (m._state.columns("nodes") or ()):
            raise S.SpecError([f"nodes.size.by: the new node table has no column {by!r}; set nodes_size_by=..."])
        return m

    # ------------------------------------------------------------------ data
    @property
    def flows(self) -> Optional[pd.DataFrame]:
        """The flow table. Values are numbers; names and codes of places are text."""
        p = self._state.project
        fs = p.flow_settings
        return _typed(p.flows, (fs.get("origin"), fs.get("destination")), (fs.get("volume"),))

    @property
    def nodes(self) -> Optional[pd.DataFrame]:
        """The node table. Values are numbers; names and codes of places are text."""
        ns = self._state.project.node_settings
        return _typed(self._state.project.nodes, (ns.get("id"),), (ns.get("X"), ns.get("Y")))

    @property
    def regions(self) -> Optional[dict]:
        """The polygons, as GeoJSON."""
        return self._state.project.regions

    @property
    def region_table(self) -> Optional[pd.DataFrame]:
        """The table joined to the regions."""
        return _typed(self._state.project.region_table, (self._state.project.region_join.get("CSVId"),))

    @property
    def name(self) -> str:
        """Name of the project on FlowMapper.org."""
        return self._state.project.name

    @property
    def template(self) -> Optional[str]:
        """Name of the template that was used last."""
        return self._template.name if self._template else None

    @property
    def project(self) -> Project:
        """A copy of the map as a project object, with FlowMapper's own names for the settings (for advanced use)."""
        return self._state.copy().project

    @property
    def notices(self) -> List[str]:
        """What FlowMapper would tell you about the data and the last drawing."""
        return list(dict.fromkeys([*map(_reword, self._state.project.load_notices), *map(_reword, self._draw_notices)]))

    def shown_flows(self) -> pd.DataFrame:
        """The flows on the map, largest first: ``origin``, ``destination``, ``value``.

        For undirected and net flows also ``forward`` and ``back`` (both directions) and ``total``.
        """
        from .measures import prepare_map_data
        md = prepare_map_data(self._state.project)
        f = md.displayed_flows.iloc[::-1].reset_index(drop=True)
        out = {"origin": "source", "destination": "target", "value": "volume"}
        if md.flow_type.type != "directed":
            out.update(forward="ab", back="ba", total="total")
        return pd.DataFrame({k: f[c] if len(f) else pd.Series(dtype=float) for k, c in out.items()})

    def node_measures(self) -> pd.DataFrame:
        """In-flow, out-flow, net flow and 12 more measures of each place. See :func:`flowmapper_org.network_measures`."""
        from .tables import network_measures
        return network_measures(*self._flow_args())

    def flow_pairs(self) -> pd.DataFrame:
        """Both directions, total and net flow of each pair of places. See :func:`flowmapper_org.flow_pairs`."""
        from .tables import flow_pairs
        return flow_pairs(*self._flow_args(), pair_rows=self._state.project.flow_settings.str("pairRows", "auto") or "auto")

    def _flow_args(self):
        p = self._state.project
        if p.flows is None:
            raise ValueError("The map has no flow table.")
        return p.flows, p.flow_settings.get("origin"), p.flow_settings.get("destination"), p.flow_settings.get("volume")

    def communities(self, method: str = "scleiden", **options: Any):
        """Find groups of places with strong flows between them (*Regionalization* on FlowMapper.org).

        ``method``: ``"scleiden"`` or ``"sclouvain"`` (connected regions), ``"leiden"`` or ``"louvain"``.
        Options are ``resolution``, ``runs``, ``seed``, ``min_size``, ``size_field``, ``boundary`` and
        ``placement``. Returns a :class:`~flowmapper_org.community.CommunityResult`; its ``to_map()``
        gives the regions as a new map.
        """
        from .community import detect_communities
        r = detect_communities(self._state.project, method=method, **options)
        r.membership = _typed(r.membership, (self._state.project.node_settings.get("id"), "region"))
        return r

    def arrange_lines(self) -> "FlowMap":
        """Arrange the lines of up to 500 undirected or net flows, so that they cross less, and keep the curves.

        Up to 200 lines are arranged whenever the map is drawn; this is for more.
        """
        from .flow_layout import arrange_flows
        arrange_flows(self._state.project)
        self._refresh()
        return self

    # ------------------------------------------------------------------ output
    def _with_settings(self, spec: Optional[dict], settings: Dict[str, Any]) -> "FlowMap":
        """A copy with settings for one output. In keyword arguments, ``map_`` can be left out."""
        if not settings and not spec:
            return self
        names = {k: k if k.split("_")[0] in S.SECTIONS and k != "map" else "map_" + k for k in settings}
        m = self.copy()
        try:
            keyword = S.nest_keywords({names[k]: v for k, v in settings.items()})
        except S.SpecError as e:
            short = [k for k in settings if names[k] != k]
            raise S.SpecError([re.sub(r"\bmap_(?=\w)", "", x) if x.split(":")[0][4:] in short else x for x in e.errors]) from None
        for part in (_dictionary(spec), keyword):
            if part:
                m._set(part)
        return m

    def draw(self, spec: Optional[dict] = None, *, ax: Any = None, **settings: Any):
        """Draw the map with matplotlib. Returns a result with ``fig``, ``ax``, ``notices`` and ``save()``.

        ``ax``: draw in these axes. Settings can be given for this drawing only, as a dictionary or as
        keyword arguments: ``m.draw(size=(900, 600), dark=True)``.
        """
        from .render.core import render
        m = self._with_settings(spec, settings)
        v = {p: o.read(m._state) for p, o in S.OPTIONS.items() if o.python_only}
        w, h = v["map.size"] or (1200, 800)
        project = m._state.project
        bare = not (v["map.basemap.in_images"] or v["map.background"] or m._state.extra.get(S.LIGHT_PAGE))
        if bare and project.basemap_settings.str("baseMap") == "esriDarkGray" and project.basemap_settings.num("baseMapOpacity", 1):
            project = m._state.copy().project   # a dark page in place of the dark base map; the colors stay
            project.view_settings["darkMode"] = True
        r = render(project, width=w, height=h, dpi=v["map.dpi"], extent=v["map.extent"], center=v["map.center"],
                   scale=v["map.scale"], padding=v["map.padding"], basemap="auto" if v["map.basemap.in_images"] else None,
                   legend=v["legend.show"], legend_loc=v["legend.position"], avoid_legend=v["legend.avoid_data"],
                   scale_bar=v["map.scale_bar"], background=v["map.background"], flow_contrast=v["flows.contrast"] or None,
                   flow_halo=tuple(v["flows.halo"]) if isinstance(v["flows.halo"], list) else v["flows.halo"] or None, ax=ax)
        r.notices = list(dict.fromkeys(map(_reword, r.notices)))
        self._draw_notices = list(r.notices)
        return r

    def _web_options(self, page: bool = False) -> dict:
        size = self._state.extra.get("map.size")
        out: dict = {"legend": self._state.extra.get("legend.show", True)}
        if size:
            out.update(width=size[0], height=size[1])
        elif page:
            out["height"] = "100vh"
        return out

    def to_html(self, spec: Optional[dict] = None, **settings: Any) -> str:
        """The interactive map as one HTML page. ``save("map.html")`` writes it to a file."""
        from .interactive.html import html_document
        from .interactive.payload import build_payload
        m = self._with_settings(spec, settings)
        payload = build_payload(m._state.project, **m._web_options(True))
        self._draw_notices = list(payload.get("notices") or [])
        return html_document(payload)

    def widget(self, height: Optional[float] = None):
        """The interactive map for a notebook (needs ``flowmapper.org[interactive]``). :meth:`update` also changes it.

        It is as wide as the page. ``height``: in pixels; or set ``map.size`` for the width and the height.
        """
        try:
            from .interactive.widget import FlowMapWidget
        except ImportError as e:
            raise ImportError("The interactive map in a notebook needs anywidget: pip install \"flowmapper.org[interactive]\". "
                              "save('map.html') works without it.") from e
        own = {} if height is None else {"height": height}
        w = FlowMapWidget(self._state.copy().project, **{**self._web_options(), **own})
        w._own_options = own
        self._widgets.add(w)
        return w

    def _refresh(self) -> None:
        for w in list(self._widgets):
            w._options = {}
            w.update(project=self._state.copy().project, fit=False, basemap=None, projection=None, **{**self._web_options(), **w._own_options})

    def show(self) -> Any:
        """Show the interactive map: in the notebook, or in the web browser when run from a script."""
        try:
            from IPython import get_ipython
            shell = get_ipython()
        except ImportError:
            shell = None
        if shell is not None and hasattr(shell, "kernel"):
            from IPython.display import display
            display(self)
            return None
        import tempfile
        import webbrowser
        path = Path(tempfile.mkdtemp(prefix="flowmap_")) / "map.html"
        path.write_text(self.to_html(), encoding="utf-8")
        webbrowser.open(path.as_uri())
        return None

    def _repr_mimebundle_(self, include=None, exclude=None):
        from .interactive import anywidget_available
        if anywidget_available():
            w = self.widget()
            self._shown = w   # keep it, so that update() reaches it
            return w._repr_mimebundle_(include=include, exclude=exclude)
        import io
        buf = io.BytesIO()
        self.draw().save(buf, format="png")
        return {"image/png": buf.getvalue(), "text/plain": repr(self)}, {}

    def save(self, path: PathLike, spec: Optional[dict] = None, *, linked: bool = False, on_exists: str = "error", **settings: Any) -> Path:
        """Write the map. The ending of the file name decides what is written:

        ========================  =====================================================================
        ``.html``                 interactive map, one file that works without a server
        ``.png .jpg .tif``        image (``map.dpi`` sets the resolution)
        ``.svg .pdf``             vector graphics, for papers and slides
        ``.json``                 project file: open it on FlowMapper.org with *File > Project > Load Project*
        ``.spec.json``            the settings as readable JSON (:meth:`to_spec`)
        ``.fmtemplate.json``      the design as a template
        ========================  =====================================================================

        Settings can be given for this file only, as a dictionary or as keyword arguments:
        ``m.save("slide.png", size=(1600, 900), dark=True)``.

        A project file does not keep the settings that FlowMapper.org does not have, such as ``map.extent`` and
        ``map.size``; ``.spec.json`` does. :attr:`notices` names them.

        ``linked=True`` writes a project that holds the names of the data files instead of the data;
        tables without a file are written next to it. ``on_exists`` says what happens when such files
        exist: ``"error"``, ``"replace"`` or ``"rename"``.
        """
        p = Path(path)
        name, ext = p.name.lower(), p.suffix.lower().lstrip(".")
        if ext not in ("html", "htm", "json", *IMAGE_FORMATS):
            raise ValueError(f"{p.name}: the ending of the file name says what to write. Use .html, .png, .svg, .pdf, .jpg, .tif, "
                             ".json (project for FlowMapper.org), .spec.json or .fmtemplate.json")
        m = self._with_settings(spec, settings)
        p.parent.mkdir(parents=True, exist_ok=True)
        if ext in IMAGE_FORMATS:
            r = m.draw()
            self._draw_notices = list(r.notices)
            return Path(r.save(p))
        if ext in ("html", "htm"):
            p.write_text(m.to_html(), encoding="utf-8")
            self._draw_notices = m._draw_notices
            return p
        if name.endswith(".spec.json"):
            spec = {"$schema": S.SCHEMA_URL, **m._spec(False, True, p.absolute().parent)}
            p.write_text(json_text(spec) + "\n", encoding="utf-8")
            return p
        if name.endswith(".fmtemplate.json"):
            return m.to_template(p.name[:-len(".fmtemplate.json")]).save(p)
        lost = [k for k, o in S.OPTIONS.items() if o.python_only and o.read(m._state) != o.read(S._start())]
        project = m._state.copy().project
        out = project.save(p, data="linked", extract=True, on_exists=on_exists) if linked else project.save(p, data="embedded")
        self._draw_notices = list(project.save_notices)
        if project.missing_sources and not linked:   # the file has less than the project it came from
            for n in project.save_notices:
                warnings.warn(_reword(n), UserWarning, stacklevel=2)
        if lost:
            self._draw_notices.append(f"The project file does not keep {', '.join(lost)}: FlowMapper.org has no such setting. "
                                      "save('map.spec.json') does.")
        return Path(out)

    def to_template(self, name: str, description: str = "") -> T.Template:
        """The design of this map as a template, for other data or for FlowMapper.org.

        It holds no data, columns, titles or projection. Manual class breaks become natural breaks, and
        a node column becomes gross flow, because other data do not have them.
        """
        t = T.make_template(self._state.project, name, description)
        for n in t.notes:
            warnings.warn(n, UserWarning, stacklevel=2)
        return t

    def __repr__(self) -> str:
        p = self._state.project
        n = [f"{len(t):,} {k}" for k, t in (("flows", p.flows), ("nodes", p.nodes)) if t is not None]
        if p.regions is not None:
            n.append(f"{len(p.regions.get('features') or []):,} regions")
        return f"FlowMap({', '.join(n) or 'no data'}{f'; template {self.template!r}' if self.template else ''})"


_NAME = "flowmapper project"


def _reword(n: str) -> str:
    """Notices of the web app, with the names of settings used here."""
    for name, field in sorted(S.MEASURES.items(), key=lambda x: -len(x[1])):
        n = n.replace(field, name)
    return n.replace("Choose a projection for your region in the Base Map tab.", "Choose one for your region with map.projection.") \
        .replace('"Show top flows"', "flows.top") \
        .replace('relink() the file first, or save with data="linked"', "give it with with_data() first, or save with linked=True") \
        .replace("Use relink() to choose", "Use with_data() to choose")


def _relative(path: Path, folder: Optional[Path]) -> str:
    if folder is None:
        return Path(path).as_posix()
    try:
        return Path(os.path.relpath(path, folder)).as_posix()
    except ValueError:   # another drive
        return Path(path).as_posix()


def _source(p: Project, name: str, folder: Optional[Path]) -> Any:
    """A dataset as written in a specification: a file name, or its values."""
    attr, key = _DATA[name]
    t, src = getattr(p, attr), p.sources.get(key) or {}
    if t is None:
        return None
    if src.get("library"):
        return src["library"]
    f = src.get("file") or next((x for x in src.get("files") or () if str(x).lower().endswith((".shp", ".zip"))), None)
    if f and not p._changed_since_read(key):
        return _relative(Path(f), folder)
    return {"values": _records(t) if isinstance(t, pd.DataFrame) else t}


def _build(data: Dict[str, Any], spec: dict, name: Optional[str], *, prepared: Any = False, strict: bool = True,
           keep: Optional[Project] = None) -> Project:
    """A project from the tables. Columns are taken from ``spec``, then from ``keep``, and the others are found."""
    d = {}
    for k in _DATA:
        ready = prepared is True or (prepared and k in prepared)
        v = data.get(k)
        d[k] = v if ready else _geo_input(v, k) if k in ("regions", "labels") else _table_input(v, k)
    for k, v in d.items():
        if _is_path(v) and not Path(v).exists():
            from .regions import REGION_LIBRARY
            ids = [r["id"] for r in REGION_LIBRARY]
            if k == "regions" and str(v) in ids:
                continue
            raise FileNotFoundError(f"{k}: there is no file {str(v)!r}" + (f"; built-in regions: {', '.join(ids)}" if k == "regions" else ""))
    given: Dict[str, Any] = {}
    flat = S._flatten({k: v for k, v in spec.items() if str(k).split(".")[0] in ("flows", "nodes")},
                      S._start(), [])
    for path, arg in _COLUMN_ARGS.items():
        if flat.get(path) is not None:
            given[arg] = str(flat[path])
    note = None
    if d["flows"] is not None and d["nodes"] is None and strict:
        d["flows"], d["nodes"], note = _places_of_trips(d["flows"], given)
    if strict and d["flows"] is not None and d["nodes"] is not None:
        known = _known(given, keep, d)
        found, notice = _match_places(d["flows"], d["nodes"], known)
        given = {**known, **found}
        note = note or notice
    p = Project.from_data(d["nodes"], d["flows"], regions=d["regions"], region_table=d["region_table"], references=d["labels"],
                          name=name or _NAME, **_known(given, keep, d))
    if note:
        p.load_notices.append(note)
    if strict:
        problems = []
        for path, arg in _COLUMN_ARGS.items():
            o, table = S.OPTIONS[path], getattr(p, path.split(".")[0])
            v = getattr(p, o.attr).get(o.key)
            if table is None:
                continue
            cols = [str(c) for c in table.columns]
            if v is None or str(v) not in cols:
                sec, _, opt = path.partition(".")
                problems.append((f"{path}: the column was not found automatically" if v is None else f"{path}: there is no column {v!r}")
                                + f". Name it with {sec}_{opt}=... Columns: {', '.join(cols)}")
        if problems:
            raise S.SpecError(problems)
    if p.regions is not None and p.region_table is not None:
        from .tools.fields import guess_region_join
        old = None if keep is None else (keep.region_join.get("CSVId"), keep.region_join.get("geoId"))
        cols = [str(c) for c in p.region_table.columns]
        g = old if old and old[0] in cols else guess_region_join(p.region_table, p.regions)
        if g:
            p.region_join["CSVId"], p.region_join["geoId"] = g[0], g[1]
    if p.references is not None:
        p.basemap_settings["ifUploadReferences"] = True
        from .regions import reference_fields
        fields = reference_fields(p.references)
        if fields:
            p.basemap_settings["referenceField"] = next((f for f in fields if str(f).lower() in ("name", "label")), fields[0])
    return p


def _match_places(flows: Any, nodes: Any, given: Dict[str, Any]) -> tuple:
    """Columns of origin, destination, value and node name, if those found by their names alone do not fit together.

    Returns the columns to use and a notice. Nothing changes when the flows match the nodes.
    """
    from .data import read_csv, records
    from .tools.fields import column_values, guess_flow_fields, guess_node_fields, is_numeric_column
    f, n = (records(read_csv(t) if _is_path(t) else t if isinstance(t, pd.DataFrame) else pd.DataFrame(list(t))) for t in (flows, nodes))
    if not f or not n:
        return {}, None
    if any(c not in f[0] for c in (given.get("origin"), given.get("destination")) if c) or given.get("node_id", next(iter(n[0]))) not in n[0]:
        return {}, None      # a wrong name, which is reported as such
    everything = 10 ** 9

    def share(o, e, ids):
        a, b = column_values(f, o, everything), column_values(f, e, everything)
        return min(sum(x in ids for x in v) / len(v) if v else 0 for v in (a, b))

    g = guess_flow_fields(f, None) or {}
    o, e = given.get("origin") or g.get("origin"), given.get("destination") or g.get("destination")
    if not o or not e:
        return {}, None
    places = set(column_values(f, o, everything)) | set(column_values(f, e, everything))
    k = given.get("node_id") or (guess_node_fields(n, places) or {}).get("id")
    now = share(o, e, set(column_values(n, k, everything))) if k else 0
    if now >= 0.5:
        return {}, None
    names = {c: column_values(n, c, everything) for c in n[0]}
    names = {c: set(v) for c, v in names.items() if len(set(v)) > 1 and len(set(v)) == len(v)}   # every place once
    best = None
    for c in [given["node_id"]] if given.get("node_id") else names:
        ids = names.get(c) or set(column_values(n, c, everything))
        h = guess_flow_fields(f, ids) or {}
        a, b = given.get("origin") or h.get("origin"), given.get("destination") or h.get("destination")
        if a and b and a != b and share(a, b, ids) > max(now, best[0] if best else 0):
            best = (share(a, b, ids), a, b, c)
    if best is None:
        if now == 0:
            raise S.SpecError([f"flows and nodes do not match: no place of the flow table (columns {o!r} and {e!r}) is in the node table"
                               + (f" (column {k!r})" if k else "") + ". Name the columns with flows_origin=..., flows_destination=... and "
                               f"nodes_id=... Columns: {', '.join(map(str, f[0]))}; {', '.join(map(str, n[0]))}"])
        return {}, None
    _, o, e, k = best
    out = {"origin": o, "destination": e, "node_id": k}
    if not given.get("volume"):
        codes = [c for c in f[0] if c in (o, e) or any(sum(x in ids for x in v) > len(v) / 2 for ids in names.values()
                                                       for v in [column_values(f, c, 500)] if v)]
        rest = [c for c in f[0] if c not in codes]
        if any(is_numeric_column(f, c) for c in rest):
            out["volume"] = (guess_flow_fields([{"": "", " ": "", **{c: r[c] for c in rest}} for r in f], None) or {}).get("volume")
    return {a: str(c) for a, c in out.items() if c}, (f"The flows were matched to the nodes with the columns {o!r} and {e!r} of the flow table and "
                                                     f"{k!r} of the node table" + (f"; the value is {out['volume']!r}" if out.get("volume") else "") + ".")


def _known(given: Dict[str, Any], keep: Optional[Project], d: Dict[str, Any]) -> Dict[str, Any]:
    """Names of columns: those given, and those of ``keep`` that the tables still have."""
    out = dict(given)
    if keep is not None:
        from .data import read_csv
        for sec in ("flows", "nodes"):
            t = d[sec]
            cols = [] if t is None else [str(c) for c in (read_csv(t) if _is_path(t) else t).columns]
            mine = {arg: getattr(keep, S.OPTIONS[path].attr).get(S.OPTIONS[path].key) for path, arg in _COLUMN_ARGS.items() if path.startswith(sec)}
            for arg, c in mine.items():
                if arg not in out and c is not None and str(c) in cols:
                    out[arg] = str(c)
    return out


def _places_of_trips(flows: Any, given: Dict[str, Any]):
    """Nodes for a flow table that has coordinates instead of names of places."""
    from .data import read_csv, records
    from .tables import coordinates_to_flows
    from .tools.coords import guess_flow_coord_columns
    t = read_csv(flows) if _is_path(flows) else flows
    cols = guess_flow_coord_columns([str(c) for c in t.columns], records(t))
    if not all(cols.get(k) for k in ("ox", "oy", "dx", "dy")):
        raise S.SpecError(["nodes: a flow map needs a table with the longitude and latitude of each place. Give nodes=..., or a flow "
                           f"table with the coordinates of both ends. Columns of the flow table: {', '.join(map(str, t.columns))}"])
    value = given.pop("volume", None)
    f, n = coordinates_to_flows(t, value=value)
    return f, n, (f"The flow table has coordinates, so {len(n):,} places were made from them "
                  f"({cols['ox']}, {cols['oy']} to {cols['dx']}, {cols['dy']}).")
