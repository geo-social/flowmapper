"""Map templates: ready-made designs for a flow map, the same as on FlowMapper.org.

A template is a look: base map, colors, widths, flow style and node symbols. It never holds data,
columns, titles or the projection. What you chose about the content is kept when a template is
applied: the number of flows, the node measure and the flow type (unless the template is made for
one flow type, such as "Net movement").

>>> import flowmapper_org as fm
>>> fm.list_templates()["name"].tolist()[:3]
['FlowMapper green', 'Newsroom', 'Atlas']
>>> m = fm.FlowMap("flows.csv", nodes="nodes.csv", template="Atlas")     # doctest: +SKIP
>>> m.to_template("My design").save("my_design.fmtemplate.json")         # doctest: +SKIP

Template files (``.fmtemplate.json``) can be used on FlowMapper.org and here. The built-in templates
are generated from the web app (``devtools/gen_templates.py``).
"""
from __future__ import annotations

import datetime as _dt
import json
import math
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

from . import colors as C
from .data import js_number

__all__ = ["Template", "TemplateError", "list_templates", "load_template"]

FILE_TYPE = "flowmapper-template"
FILE_VERSION = 1

BASE, REGION = "onlineBaseMapSettings", "selfDesignedBaseMapSettings"
NODE, FLOW, SYM = "pointMapFileSettings", "flowMapFileSettings", "symbology"
DRAWING_ORDER = "viewSettings.drawingOrder"
TYPE, TOP = FLOW + ".flowDirection", FLOW + ".numTopFlows"
ATTR_ON, ATTR = NODE + ".ifMapAttribute", NODE + ".volume"
CONTENT = (TYPE, TOP, ATTR_ON, ATTR)
_CLASS_KEYS = ("cfMethod", "clrScheme", "clsNum", "ifFlipColor", "minCustomColor", "maxCustomColor")
NODE_CLASSES = tuple(f"{NODE}.{k}" for k in _CLASS_KEYS)
REGION_CLASSES = tuple(f"{REGION}.{k}" for k in _CLASS_KEYS)
FLOW_CLASSES = tuple(f"{FLOW}.{k}" for k in _CLASS_KEYS)
_MEASURES = ("__fm:inflow", "__fm:outflow", "__fm:grossflow", "__fm:netflow", "__fm:netflowratio")
_PROJECT_KEYS = ("onlineBaseMapSettings", "pointMapFileSettings", "flowMapFileSettings")


class TemplateError(ValueError):
    """A template was not found, or a file is not a FlowMapper template."""


@lru_cache(maxsize=1)
def _data() -> dict:
    d = json.loads((Path(__file__).resolve().parent / "_data" / "templates.json").read_text(encoding="utf-8"))
    for f in d["fields"]:
        f["name"] = f"{f['group']}.{f['key']}"
    return d


def _fields() -> List[dict]:
    return _data()["fields"]


def defaults() -> Dict[str, Any]:
    """The design FlowMapper starts with, as ``{"group.key": value}``.

    JS: MapTemplates.js:defaults
    """
    return dict(_data()["defaults"])


# ------------------------------------------------------------------ checking values
def _js_round(x: float) -> float:
    return math.floor(x + 0.5)


def _plain(x: float) -> Union[int, float]:
    return int(x) if float(x).is_integer() else x


def _scheme_exists(group: str, v: str) -> bool:
    """JS: MapTemplates.js:schemeExists"""
    if v == "Custom":
        return True
    if v == "Black":
        return group != REGION
    if v == "LinGrad":
        return group == FLOW
    return any(s[0] == v for s in C.SCHEME_CATALOG["sequential"] + C.SCHEME_CATALOG["diverging"])


def _clean(f: dict, v: Any) -> Any:
    """The value as it can be used, or None: files are written by other people.

    JS: MapTemplates.js:clean
    """
    if v is None:
        return None
    kind = f["kind"]
    if kind == "check":
        return True if v is True or v == "true" else False if v is False or v == "false" else None
    if kind == "number":
        if isinstance(v, bool) or not isinstance(v, (int, float, str)) or (isinstance(v, str) and not v.strip()):
            return None
        x = js_number(v)
        if not math.isfinite(x):
            return None
        x = min(max(x, f["range"][0]), f["range"][1])
        return _plain(_js_round(x * 100) / 100)
    if isinstance(v, (dict, list)):
        return None
    v = ("true" if v else "false") if isinstance(v, bool) else str(_plain(v)) if isinstance(v, float) else str(v)
    if kind == "color":
        return v.lower() if re.fullmatch(r"#[0-9a-fA-F]{6}", v) else None
    if kind == "scheme":
        return v if _scheme_exists(f["group"], v) else None
    if kind == "measure":
        return v if v in _MEASURES else None
    return v if v in f["options"] else None


def _fit_classes(d: dict, group: str) -> None:
    """Keep the number of classes within the color scheme. JS: MapTemplates.js:fitClasses"""
    n, counts = d.get(group + ".clsNum"), C.COLORBREWER.get(d.get(group + ".clrScheme"))
    if n is not None and counts:
        d[group + ".clsNum"] = max(min(counts), min(max(counts), n))


def clean_design(d: Dict[str, Any]) -> Dict[str, Any]:
    """The usable settings of a design: known names, valid values, numbers held to their range.

    JS: MapTemplates.js:cleanDesign
    """
    out = {}
    for f in _fields():
        v = _clean(f, d.get(f["name"]))
        if v is not None:
            out[f["name"]] = v
    if d.get(DRAWING_ORDER) in ("nodes", "flows"):
        out[DRAWING_ORDER] = d[DRAWING_ORDER]
    if out.get(ATTR_ON) and not out.get(ATTR):
        out[ATTR] = "__fm:grossflow"
    for g in (REGION, NODE, FLOW):
        _fit_classes(out, g)
    return out


# ------------------------------------------------------------------ files and projects
def from_groups(o: dict) -> Dict[str, Any]:
    """``{"group.key": value}`` of the settings groups of a template or project file.

    JS: MapTemplates.js:fromGroups
    """
    d = {}
    for f in _fields():
        g = o.get(FLOW if f["group"] == SYM else f["group"])
        if f["group"] == SYM:
            g = g.get("symbology") if isinstance(g, dict) else None
        if not isinstance(g, dict) or f["key"] not in g:
            continue
        v = g[f["key"]]
        if f.get("percent") and v is not None and v != "" and math.isfinite(js_number(v)):
            v = js_number(v) * 100
        d[f["name"]] = v
    if isinstance(o.get("viewSettings"), dict):
        d[DRAWING_ORDER] = o["viewSettings"].get("drawingOrder")
    return d


def to_groups(design: Dict[str, Any]) -> dict:
    """The design in the groups, names and units of project files. JS: MapTemplates.js:toFile"""
    out: dict = {}
    for f in _fields():
        v = design.get(f["name"])
        if v is None:
            continue
        g = out.setdefault(FLOW if f["group"] == SYM else f["group"], {})
        if f["group"] == SYM:
            g = g.setdefault("symbology", {})
        g[f["key"]] = _plain(_js_round(v * 100) / 10000) if f.get("percent") else v
    if design.get(DRAWING_ORDER):
        out["viewSettings"] = {"drawingOrder": design[DRAWING_ORDER]}
    return out


def design_of(project) -> Dict[str, Any]:
    """The current design of a project, as ``{"group.key": value}`` (on screen: percent).

    JS: MapTemplates.js:current
    """
    groups = {BASE: dict(project.basemap_settings), REGION: dict(project.region_settings),
              NODE: dict(project.node_settings), FLOW: dict(project.flow_settings)}
    d = from_groups(groups)
    kinds = {f["name"]: f["kind"] for f in _fields()}
    for k, v in d.items():
        if kinds[k] == "number" and v is not None:
            x = js_number(v)
            d[k] = _plain(round(x, 10)) if math.isfinite(x) else v
        elif kinds[k] == "check":
            d[k] = v is True or str(v).strip().lower() == "true"
        elif kinds[k] == "color" and isinstance(v, str):
            d[k] = v.lower()
    d[DRAWING_ORDER] = project.view_settings.str("drawingOrder", "flows") or "flows"
    return d


def design_to_share(project) -> Tuple[Dict[str, Any], List[str]]:
    """The design without what belongs to this data set, and notes about what was changed.

    JS: MapTemplates.js:designFromPanel
    """
    d, notes = design_of(project), []
    for g, label, keys in ((FLOW, "Flow", FLOW_CLASSES), (NODE, "Node", NODE_CLASSES), (REGION, "Region", REGION_CLASSES)):
        k = g + ".cfMethod"
        if d.get(k) == "ManualBreak":
            d[k] = "NaturalBreak"
            notes.append(f"{label} classes: manual breaks fit only this data, so the template uses natural breaks.")
        if d.get(k) == "Categorical":
            for c in keys:
                d.pop(c, None)
    if d.get(ATTR_ON) and d.get(ATTR) not in _MEASURES:
        if d.get(NODE + ".cfMethod") is None:
            d[ATTR_ON] = False   # categories
        else:
            notes.append(f"Node attribute: other data may not have “{d.get(ATTR)}”, so the template uses gross flow.")
            d[ATTR] = "__fm:grossflow"
    return d, notes


# ------------------------------------------------------------------ applying
def resolve(design: Dict[str, Any], now: Dict[str, Any], before: Optional[Dict[str, Any]] = None,
            own: Optional[Dict[str, Any]] = None) -> Tuple[Dict[str, Any], Dict[str, Any], List[str]]:
    """What a template changes on a map: ``(design, own, kept)``. The user's choices about the content win.

    ``now``: the map's settings; ``before``: the content settings the last template set (default:
    FlowMapper's defaults); ``own``: what the user had chosen before that.

    JS: MapTemplates.js:resolve
    """
    before = defaults() if before is None else before
    own, d, kept = dict(own or {}), dict(design), []
    if now.get(TYPE) != before.get(TYPE):
        own["type"] = now.get(TYPE)
    if now.get(TOP) != before.get(TOP):
        own["top"] = now.get(TOP)
    attr_now = now.get(ATTR) if now.get(ATTR_ON) else ""
    if attr_now != (before.get(ATTR) if before.get(ATTR_ON) else ""):
        if attr_now:
            own["attr"] = attr_now
        else:
            own.pop("attr", None)

    if d.get(TYPE) is None:
        d[TYPE] = now.get(TYPE)
    elif d[TYPE] == "directed" and own.get("type") and own["type"] != "directed":
        d[TYPE] = own["type"]
        kept.append("type")
    if own.get("top") and d.get(TOP) is not None and own["top"] != d[TOP]:
        d[TOP] = own["top"]
        kept.append("top")
    if own.get("attr") and d.get(ATTR) != own["attr"]:
        # colors made for a calculated net value do not suit another attribute, and the other way round
        diverging = any(s[0] == d.get(NODE + ".clrScheme") for s in C.SCHEME_CATALOG["diverging"])
        if diverging or str(own["attr"]).startswith("__fm:net") or now.get(NODE + ".cfMethod") == "Categorical" \
                or not d.get(ATTR_ON):
            for k in NODE_CLASSES:
                d.pop(k, None)
        d[ATTR_ON], d[ATTR] = True, own["attr"]
        kept.append("attr")
    if now.get(REGION + ".cfMethod") == "Categorical":   # categories have their own colors
        for k in REGION_CLASSES:
            d.pop(k, None)
    return d, own, kept


def write_design(project, design: Dict[str, Any]) -> None:
    """Set a design's settings in a project."""
    groups = to_groups(design)
    for block, attr in ((BASE, "basemap_settings"), (REGION, "region_settings"), (NODE, "node_settings"),
                        (FLOW, "flow_settings"), ("viewSettings", "view_settings")):
        g = dict(groups.get(block) or {})
        sym = g.pop("symbology", None)
        s = getattr(project, attr)
        s.update(g)
        if sym:
            s["symbology"] = {**(s.get("symbology") or {}), **sym}


# ------------------------------------------------------------------ templates
def _text(s: Any, n: int) -> str:
    """JS: MapTemplates.js:cleanText"""
    return re.sub(r"[\x00-\x1f\x7f]+", " ", "" if s is None else str(s)).strip()[:n]


@dataclass(frozen=True)
class Template:
    """A map design. Use it with ``FlowMap(..., template=...)`` or ``FlowMap.update(template=...)``.

    Attributes
    ----------
    name, description : str
    tags : tuple of str
        ``directed``, ``both`` (undirected or net flows), ``dark``, ``print``, ``many`` (many flows),
        ``safe`` (readable with color vision deficiency).
    design : dict
        The settings as ``{"group.key": value}``, in the names of project files.
    notes : tuple of str
        What was changed when the template was made from a map.
    """
    name: str
    description: str = ""
    tags: Tuple[str, ...] = ()
    design: Dict[str, Any] = field(default_factory=dict, repr=False)
    id: Optional[str] = None
    created: str = ""
    notes: Tuple[str, ...] = field(default=(), repr=False)

    @classmethod
    def from_dict(cls, o: Any, name: str = "") -> "Template":
        """A template from the parsed JSON of a template file, or of a project file (only its design).

        JS: MapTemplates.js:importText
        """
        if not isinstance(o, dict):
            raise TemplateError("This is not a FlowMapper template.")
        project = o.get("type") != FILE_TYPE and all(k in o for k in _PROJECT_KEYS)
        if o.get("type") != FILE_TYPE and not project:
            raise TemplateError("This is not a FlowMapper template or project file.")
        version = js_number(o.get("templateVersion"))
        if not project and version > FILE_VERSION:
            raise TemplateError("This template was made with a newer version of FlowMapper. Update the package: "
                                "pip install --upgrade flowmapper.org")
        raw = from_groups(o if project else o.get("design") if isinstance(o.get("design"), dict) else {})
        for g in (FLOW, NODE, REGION):
            if raw.get(g + ".cfMethod") == "ManualBreak":
                raw[g + ".cfMethod"] = "NaturalBreak"
        d = clean_design(raw)
        if not any(k.startswith((FLOW + ".", SYM + ".", NODE + ".")) for k in d):
            raise TemplateError("The file has no design settings that FlowMapper can use.")
        label = _text(o.get("projectName" if project else "name"), 60) or name or "Untitled template"
        return cls(label, f"Design of the project “{label}”." if project else _text(o.get("description"), 200),
                   tuple(o.get("tags") or ()) if o.get("id") else (), d, o.get("id"), _text(o.get("created"), 20))

    def to_dict(self) -> dict:
        """The template file as a dictionary. JS: MapTemplates.js:toFile"""
        from ._version import FLOWMAPPER_WEB_VERSION
        return {"type": FILE_TYPE, "templateVersion": FILE_VERSION, "appVersion": FLOWMAPPER_WEB_VERSION,
                "name": self.name, "description": self.description, "created": self.created, "design": to_groups(self.design)}

    def save(self, path: Union[str, Path]) -> Path:
        """Write a template file. Import it on FlowMapper.org under *Map templates*, or load it with :func:`load_template`.

        ``.fmtemplate.json`` is added to a name without an extension; for a folder, the name of the
        template is used.
        """
        p = Path(path)
        if p.is_dir():
            p = p / template_file_name(self.name)
        elif not p.suffix:
            p = p.with_name(p.name + ".fmtemplate.json")
        p.write_text(json.dumps(self.to_dict(), indent=2, ensure_ascii=False), encoding="utf-8")
        return p

    def to_spec(self) -> dict:
        """The design as FlowMap settings: what differs from FlowMapper's defaults."""
        from .flowmap import FlowMap
        m = FlowMap(template=self)
        m._template = None   # written out, not by name
        return m.to_spec(data=False)


def template_file_name(name: str) -> str:
    """JS: MapTemplates.js:fileName"""
    s = re.sub(r"\s+", "_", re.sub(r'[\\/:*?"<>|\x00-\x1f]+', " ", name))
    return (re.sub(r"^\.+", "", s)[:60] or "template") + ".fmtemplate.json"


@lru_cache(maxsize=1)
def _built_in() -> Tuple[Template, ...]:
    return tuple(Template.from_dict(t) for t in _data()["templates"])


def list_templates():
    """The built-in templates as a table: ``name``, ``description``, ``tags``.

    >>> len(list_templates())
    15
    """
    import pandas as pd
    return pd.DataFrame([{"name": t.name, "description": t.description, "tags": ", ".join(t.tags)} for t in _built_in()])


def _key(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", s.lower())


def load_template(source: Union[str, Path, dict, Template]) -> Template:
    """A template by the name of a built-in one, from a file, or from parsed JSON.

    Files can be template files (``.fmtemplate.json``) and FlowMapper project files, of which only the
    design is used.

    >>> load_template("night lights").name
    'Night lights'
    """
    if isinstance(source, Template):
        return source
    if isinstance(source, dict):
        return Template.from_dict(source)
    if isinstance(source, str):
        for t in _built_in():
            if _key(source) in (_key(t.name), _key(t.id or "")):
                return t
    p = Path(source)
    if p.suffix.lower() != ".json" and not p.is_file():
        import difflib
        names = [t.name for t in _built_in()]
        near = difflib.get_close_matches(str(source).lower(), [n.lower() for n in names], 1, 0.5)
        hint = f" Did you mean {next(n for n in names if n.lower() == near[0])!r}?" if near else ""
        raise TemplateError(f"There is no template {str(source)!r}.{hint} Templates: {', '.join(names)}; or the path of a file.")
    try:
        o = json.loads(p.read_text(encoding="utf-8-sig"))
    except ValueError as e:
        raise TemplateError(f"{p.name} is not a template file: it could not be read as JSON.") from e
    return Template.from_dict(o, re.sub(r"(\.fmtemplate)?\.[^.]*$", "", p.name))


def make_template(project, name: str, description: str = "") -> Template:
    """A template from the design of a project."""
    d, notes = design_to_share(project)
    return Template(_text(name, 60) or "Untitled template", _text(description, 200), (), clean_design(d), None,
                    _dt.date.today().isoformat(), tuple(notes))
