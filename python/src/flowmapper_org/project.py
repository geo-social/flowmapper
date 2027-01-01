"""FlowMapper project files (``projectfile.json``).

A project file saved on FlowMapper.org holds every map setting and either a copy
of the data (a **self-contained project**, *Save Project (data included)*) or the
names of the data files (a **linked project**, *Save Project (linked to data
files)*); project files saved before version 2.2 open as self-contained
projects. :class:`Project` reads and writes both losslessly, so a project can
move between Python and the web application in both directions:

>>> p = Project.load("projectfile.json")          # doctest: +SKIP
>>> p.flows.head()                                 # doctest: +SKIP
>>> p.flow_settings["numTopFlows"] = 200           # doctest: +SKIP
>>> p.save("projectfile_edited.json")              # open it on FlowMapper.org
>>> p.save("map_linked.json", data="linked")       # doctest: +SKIP

The key names, interface defaults and migrations follow ``SaveProject.js`` and
``LoadProject.js``; the per-key defaults are generated from the FlowMapper sources
(see :mod:`flowmapper_org._schema`).
"""
from __future__ import annotations

import copy
import datetime as _dt
import json
from collections.abc import MutableMapping
from pathlib import Path
from typing import Any, Iterator, Optional, Sequence, Union

import pandas as pd

from ._schema import SCHEMA
from .data import frame, js_number, records
from . import linked as _linked
from .linked import MissingDataError  # noqa: F401  (re-exported)

PathLike = Union[str, Path]

# Settings blocks: project-file key -> attribute name on Project.
BLOCK_ATTRS = {
    "onlineBaseMapSettings": "basemap_settings",
    "selfDesignedBaseMapSettings": "region_settings",
    "choroplethMapSettings": "region_join",
    "pointMapFileSettings": "node_settings",
    "flowMapFileSettings": "flow_settings",
    "viewSettings": "view_settings",
}

# Data blocks: project-file key -> attribute name on Project.
DATA_ATTRS = {
    "refData": "references",                # GeoJSON points (custom reference labels)
    "selfDesignedBaseMapData": "regions",   # GeoJSON / TopoJSON polygons
    "choroplethMapData": "region_table",    # joined CSV rows
    "pointData": "nodes",                   # node CSV rows
    "flowData": "flows",                    # flow CSV rows
}
TABLE_KEYS = {"choroplethMapData", "pointData", "flowData"}

# Nested settings that are objects rather than interface elements.
SYMBOLOGY_DEFAULTS = {"curvature": 1, "bend": 0, "headLength": 1, "headWidth": 1,
                      "endWidth": 0.15, "taperLength": 0.25, "bundle": False, "bundleStrength": 50}
#: Settings whose absence in a project file means something else than the value the web
#: interface starts with (JS: LoadProject.js:flowTypeSettingsOf).
MISSING_VALUES = {"flowMapFileSettings": {"legendShare": False}}
VIEW_DEFAULTS = {"legendVisibility": {"regions": True, "nodes": True, "flows": True},
                 "drawingOrder": "flows", "darkMode": False, "northArrow": None}

# Keys written in this order by SaveProject.js (top level). The format-2 header
# (formatVersion ... dataSources, docs/PROJECT_FILES.md) follows ``date``.
TOP_ORDER = ["projectName", "date", "formatVersion", "projectType", "appVersion", "dataSources",
             "refData", "onlineBaseMapSettings", "selfDesignedBaseMapSettings",
             "selfDesignedBaseMapData", "choroplethMapSettings", "choroplethMapData",
             "pointMapFileSettings", "pointData", "flowMapFileSettings", "flowData", "viewSettings"]


class ProjectFormatError(ValueError):
    """The file is not a FlowMapper project file."""


def _format_number(v: Any) -> Optional[int]:
    """``formatVersion`` as an int (None when absent or not a number: format 1)."""
    if v is None or isinstance(v, bool):
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return int(f) if f == f and f not in (float("inf"), float("-inf")) else None


def schema_defaults(block: str) -> dict:
    """Out-of-the-box values of a settings block, as the web interface starts."""
    out = {}
    for k, rec in SCHEMA.get(block, {}).items():
        out[k] = copy.deepcopy(rec.get("default"))
    if block == "flowMapFileSettings":
        out["symbology"] = dict(SYMBOLOGY_DEFAULTS)
    if block == "viewSettings":
        out.update(copy.deepcopy(VIEW_DEFAULTS))
    return out


class Settings(MutableMapping):
    """A settings block: a dict of the saved values with interface defaults behind it.

    ``settings[key]`` returns the saved value, or the FlowMapper default when the
    project does not hold the key (older project files). Only keys that were
    loaded or set are written back, unless the block is created from scratch, so
    that a load/save round trip reproduces the original file.

    Typed accessors convert the loosely typed values FlowMapper stores (numbers
    are often saved as strings, e.g. ``"fillOpacity": "100"``):
    :meth:`num`, :meth:`int`, :meth:`bool`, :meth:`str`.
    """

    def __init__(self, block: str, values: Optional[dict] = None, *, fill_defaults: bool = False):
        self.block = block
        self._defaults = schema_defaults(block)
        self._values: dict = {}
        if fill_defaults:
            self._values.update(copy.deepcopy(self._defaults))
            self._values.pop("lineCurves", None)      # only written when lines were arranged
        self._defaults.update(MISSING_VALUES.get(block, {}))
        if values:
            self._values.update(values)

    # mapping protocol ------------------------------------------------------
    def __getitem__(self, key: str) -> Any:
        if key in self._values:
            return self._values[key]
        if key in self._defaults:
            return copy.deepcopy(self._defaults[key])
        raise KeyError(key)

    def __setitem__(self, key: str, value: Any) -> None:
        if key == "flowStyleName" and isinstance(value, str):
            # "TAF", "Tapered Fading Full Arrow" ... -> FlowMapper's value ("nyt"); Python only
            from .geometry import resolve_flow_style
            value = resolve_flow_style(value)
        self._values[key] = value

    def __delitem__(self, key: str) -> None:
        del self._values[key]

    def __iter__(self) -> Iterator[str]:
        seen = set()
        for k in self._values:
            seen.add(k)
            yield k
        for k in self._defaults:
            if k not in seen:
                yield k

    def __len__(self) -> int:
        return len(set(self._values) | set(self._defaults))

    def __repr__(self) -> str:
        return f"Settings({self.block!r}, {self._values!r})"

    # helpers ---------------------------------------------------------------
    def is_set(self, key: str) -> bool:
        """True when the project file itself holds ``key``."""
        return key in self._values

    def default(self, key: str) -> Any:
        return copy.deepcopy(self._defaults.get(key))

    def saved(self) -> dict:
        """The values that will be written to the project file."""
        return dict(self._values)

    def num(self, key: str, default: float = float("nan")) -> float:
        """Value as a float (JavaScript ``+value``); ``default`` when missing."""
        try:
            v = self[key]
        except KeyError:
            return default
        if v is None:
            return default
        return js_number(v)

    def int(self, key: str, default: int = 0) -> int:
        f = self.num(key, float("nan"))
        return default if f != f else int(round(f))

    def bool(self, key: str, default: bool = False) -> bool:
        try:
            v = self[key]
        except KeyError:
            return default
        if v is None:
            return default
        if isinstance(v, str):
            return v.strip().lower() in ("true", "1", "yes", "on")
        return bool(v)

    def str(self, key: str, default: str = "") -> str:
        try:
            v = self[key]
        except KeyError:
            return default
        return default if v is None else str(v)

    def update_from(self, **kwargs: Any) -> "Settings":
        """Set several keys at once and return self (chainable)."""
        for k, v in kwargs.items():
            self[k] = v
        return self


class Project:
    """A FlowMapper project: data layers plus the settings of every map layer.

    Attributes
    ----------
    regions : dict or None
        Region polygons as a GeoJSON ``FeatureCollection`` (or TopoJSON).
    region_table : pandas.DataFrame or None
        Attribute table joined to the regions (``choroplethMapData``).
    nodes : pandas.DataFrame or None
        Node table (``pointData``); values are kept as stored (normally strings).
    flows : pandas.DataFrame or None
        Flow table (``flowData``).
    references : dict or None
        Custom reference points (GeoJSON), drawn as labels.
    basemap_settings, region_settings, region_join, node_settings, flow_settings,
    view_settings : Settings
        The settings blocks of the project file.
    sources : dict
        Where the datasets came from, keyed by data key (``"flowData"``,
        ``"pointData"``, ``"choroplethMapData"``, ``"selfDesignedBaseMapData"``,
        ``"refData"``), in the shape of the project file's ``dataSources``:
        ``{"file": ..., "format": "csv", "size": ..., "rows": ..., "columns": [...],
        "modified": ...}``, ``{"files": [...shapefile set...], "format": "shapefile"}``
        or ``{"library": "us-states"}``. Paths are absolute here and written
        relative to the project file by :meth:`save`. Filled by :meth:`from_data`
        (when given paths), :meth:`load`, :meth:`relink` and :meth:`link`; tables
        built from DataFrames have no entry.
    project_dir : pathlib.Path or None
        Folder of the project file that was loaded (linked files are looked up
        from here).
    project_type : str
        ``"self-contained"`` or ``"linked"``: what the loaded file was (or what
        :meth:`embed` / :meth:`link` made of it).
    format_version : int or None
        ``formatVersion`` of the loaded file; None for project files saved before
        version 2.2 (they are written back without the format-2 header unless
        they gain data sources or are saved linked).
    missing_sources : list of (key, source)
        Linked datasets whose files were not found on loading.
    load_notices, save_notices : list of str
        What happened on loading (repairs, missing or changed files) and on the
        last :meth:`save` (tables embedded for lack of a file, absolute paths).
    """

    def __init__(self, name: str = "test project", date: Optional[str] = None, *, fill_defaults: bool = True):
        self.name = name
        self.date = date or _dt.date.today().strftime("%m/%d/%Y")
        self.regions: Optional[dict] = None
        self.region_table: Optional[pd.DataFrame] = None
        self.nodes: Optional[pd.DataFrame] = None
        self.flows: Optional[pd.DataFrame] = None
        self.references: Optional[dict] = None
        for block, attr in BLOCK_ATTRS.items():
            setattr(self, attr, Settings(block, fill_defaults=fill_defaults))
        self.extra: dict = {}  # unknown top-level keys, preserved on save
        self.load_notices: list = []  # what normalize_project_data repaired or skipped on load
        self.save_notices: list = []  # tables embedded in a linked save, absolute paths written
        self.sources: dict = {}  # dataSources entries, absolute paths
        self.project_dir: Optional[Path] = None
        self.project_type: str = _linked.SELF_CONTAINED
        self.format_version: Optional[int] = _linked.FORMAT_VERSION
        self.app_version: Optional[str] = None  # appVersion of the loaded file
        self.missing_sources: list = []
        self.source_status: dict = {}  # key -> {"status": found|changed|missing|embedded|library|unreadable, ...}
        self._source_hash: dict = {}  # key -> content hash when read from its file
        self.extract_stem: Optional[str] = None  # <stem> of the last link() / save(extract=True)
        self.extracted_files: list = []  # data files written by the last link() / save(extract=True)

    # ------------------------------------------------------------------ loading
    @classmethod
    def load(cls, source: Union[PathLike, dict, str], *, search: Optional[Sequence[PathLike]] = None,
             missing: str = "warn", project_dir: Optional[PathLike] = None) -> "Project":
        """Read a project from a path, a JSON string or an already-parsed dict.

        Self-contained and linked projects are both read. For a linked project
        every data file named in ``dataSources`` is looked up (relative path from
        the project file's folder; the bare name in that folder; the name anywhere
        below it, case-insensitive; then each folder in ``search``) and read as
        FlowMapper reads it, so the result equals loading the self-contained
        project with the same data.

        Parameters
        ----------
        source
            Path of the project file, its JSON text, or the parsed dict.
        search
            Extra folders (or files) to look in for data files that are not next
            to the project file.
        missing
            ``"warn"`` (default): the project opens without the datasets whose
            files were not found; they are listed in :attr:`missing_sources` and
            :attr:`load_notices` (e.g. "Flows are not shown: flows.csv was not
            found next to the project file."). ``"error"``: raise
            :class:`MissingDataError` naming every missing file.
        project_dir
            Folder that relative file names refer to when ``source`` is a dict
            or JSON text (default: the current folder for the lookup).
        """
        if missing not in ("warn", "error"):
            raise ValueError("missing must be 'warn' or 'error'")
        if isinstance(source, dict):
            obj = copy.deepcopy(source)
        else:
            text = None
            if isinstance(source, Path) or (isinstance(source, str) and not source.lstrip().startswith("{")):
                path = Path(source)
                text = path.read_text(encoding="utf-8-sig")
                if project_dir is None:
                    project_dir = path.absolute().parent
            else:
                text = str(source)
            try:
                obj = json.loads(text)
            except json.JSONDecodeError as e:
                raise ProjectFormatError("This file could not be read as a FlowMapper project (it is not valid JSON).") from e
        return cls.from_dict(obj, project_dir=project_dir, search=search, missing=missing)

    @classmethod
    def from_dict(cls, obj: dict, *, project_dir: Optional[PathLike] = None,
                  search: Optional[Sequence[PathLike]] = None, missing: str = "warn") -> "Project":
        """Build from a parsed project object (settings and data, after migration).

        Linked datasets (``dataSources`` entries whose data key is absent) are
        read first, relative to ``project_dir``; then the project goes through
        the same migrations and checks as a self-contained one.

        JS: LoadProject.js:updateBaseMapSettingsFromProjectFile, updatePointMapSettingsFromProjectFile, updateFlowMapSettingsFromProjectFile
        JS: LoadProject.js:loadProject, loadProjectObject, isProjectObject, supportedProjectFormat
        """
        if missing not in ("warn", "error"):
            raise ValueError("missing must be 'warn' or 'error'")
        if not isinstance(obj, dict) or not all(k in obj for k in ("onlineBaseMapSettings", "pointMapFileSettings", "flowMapFileSettings")):
            raise ProjectFormatError("This file does not look like a FlowMapper project file "
                                     "(a .json file saved with File > Project > Save Project).")
        obj = copy.deepcopy(obj)
        pdir = Path(project_dir).absolute() if project_dir is not None else None
        fmt = _format_number(obj.get("formatVersion"))
        fmt_notes: list = []
        if fmt is not None and fmt > _linked.FORMAT_VERSION:
            fmt_notes.append(f"This project was saved by a newer FlowMapper (format {fmt}). "
                             "Everything this version can read was opened; please check the map.")
        res = _linked.resolve_sources(obj, pdir, search)
        if res.missing and missing == "error":
            raise MissingDataError(res.missing, res.missing_files)
        obj = migrate(obj)
        # JS: LoadProject.js:loadProjectObject - resolution notes, then the format note, then repairs
        notes = res.notes + fmt_notes + normalize_project_data(obj)
        notes += restore_missing_node_attribute(obj)
        p = cls(obj.get("projectName", "test project"), obj.get("date"), fill_defaults=False)
        p.load_notices = notes
        p.project_dir = pdir
        p.format_version = fmt
        p.project_type = _linked.LINKED if obj.get("projectType") == _linked.LINKED else _linked.SELF_CONTAINED
        p.app_version = obj.get("appVersion") if isinstance(obj.get("appVersion"), str) else None
        p.sources = res.sources
        p.missing_sources = list(res.missing)
        p.source_status = res.status
        for block, attr in BLOCK_ATTRS.items():
            if block in obj and isinstance(obj[block], dict):
                getattr(p, attr)._values.update(obj[block])
        for key, attr in DATA_ATTRS.items():
            if key in obj and obj[key] is not None:
                val = obj[key]
                setattr(p, attr, frame(val) if key in TABLE_KEYS else val)
        for key in p.sources:
            if key in DATA_ATTRS and getattr(p, DATA_ATTRS[key]) is not None:
                p._source_hash[key] = _linked.content_hash(getattr(p, DATA_ATTRS[key]))
        known = set(BLOCK_ATTRS) | set(DATA_ATTRS) | {"projectName", "date"} | set(_linked.HEADER_KEYS)
        p.extra = {k: v for k, v in obj.items() if k not in known}
        p._present_blocks = {b for b in BLOCK_ATTRS if b in obj}
        return p

    # ------------------------------------------------------------------ saving
    def to_dict(self, data: str = "embedded", *, base_dir: Optional[PathLike] = None) -> dict:
        """The project as the JSON object FlowMapper.org reads.

        Parameters
        ----------
        data
            ``"embedded"`` (self-contained project: every dataset is written) or
            ``"linked"`` (datasets that have a file are written as a
            ``dataSources`` entry only; the others are embedded, see
            :attr:`save_notices`).
        base_dir
            Folder of the project file to be written: file paths are written
            relative to it (default: :attr:`project_dir`).

        The format-2 header (``formatVersion``, ``projectType``, ``appVersion``,
        ``dataSources``) is written unless the project was loaded from a file
        saved before version 2.2, has no data sources and is saved embedded -
        such a file is written back exactly as it was read.

        JS: SaveProject.js:buildProjectObject, getDate
        """
        if data not in ("embedded", "linked"):
            raise ValueError("data must be 'embedded' or 'linked'")
        base = Path(base_dir) if base_dir is not None else self.project_dir
        notes: list = []
        out: dict = {"projectName": self.name, "date": self.date}
        present = getattr(self, "_present_blocks", None)
        blocks = {}
        for block, attr in BLOCK_ATTRS.items():
            s: Settings = getattr(self, attr)
            vals = s.saved()
            if block == "choroplethMapSettings" and not vals and self.regions is None and self.region_table is None \
                    and not _linked.is_linkable(self.sources.get("selfDesignedBaseMapData")) \
                    and not _linked.is_linkable(self.sources.get("choroplethMapData")):
                continue
            if block == "viewSettings" and not vals and present is not None and block not in present:
                continue
            blocks[block] = vals
        payload = {}
        sources_out: dict = {}
        for key, attr in DATA_ATTRS.items():
            v = getattr(self, attr)
            src = self.sources.get(key)
            linkable = _linked.is_linkable(src)
            info = _linked.KEY_INFO[key]
            if v is None:
                # a linked dataset whose file was not found: a linked save keeps the link, a
                # self-contained save leaves it out (as SaveProject.js:buildProjectObject does)
                if linkable:
                    if data == "linked":
                        sources_out[key] = _linked.written_entry(src, base, notes)
                    else:
                        name = _linked._basename(_linked.main_path(src) or f"built-in region set {src.get('library')}")
                        notes.append(f"The {info['what']} ({name}) was not loaded, so it is not in the saved project; "
                                     "relink() the file first, or save with data=\"linked\" to keep the link.")
                continue
            if data == "linked":
                if linkable and not self._changed_since_read(key):
                    sources_out[key] = _linked.written_entry(src, base, notes)
                    continue
                if linkable:
                    name = _linked._basename(_linked.main_path(src) or src.get("library"))
                    notes.append(f"The {info['what']} was changed in Python since it was read from {name}, so it "
                                 "is stored inside the project file (use link() to write it to a file).")
                else:
                    notes.append(f"The {info['what']} has no data file (it was made in Python or by a tool), so it "
                                 "is stored inside the project file (use link() to write it to a file).")
            payload[key] = records(v) if key in TABLE_KEYS else v
            if linkable:
                sources_out[key] = _linked.written_entry(src, base, notes)
        for key, src in self.sources.items():  # entries for keys this version does not know
            if key not in DATA_ATTRS:
                sources_out[key] = src
        header: dict = {}
        if self.format_version is not None or sources_out or data == "linked":
            header["formatVersion"] = _linked.FORMAT_VERSION
            header["projectType"] = _linked.LINKED if data == "linked" else _linked.SELF_CONTAINED
            header["appVersion"] = _linked.APP_VERSION
            if sources_out:
                header["dataSources"] = sources_out
        merged = {**header, **blocks, **payload}
        for k in TOP_ORDER:
            if k in merged:
                out[k] = merged[k]
        out.update(self.extra)
        self.save_notices = notes
        return out

    def _changed_since_read(self, key: str) -> bool:
        """True when the dataset differs from what was read from its file."""
        h = self._source_hash.get(key)
        if h is None:
            return False
        return h != _linked.content_hash(getattr(self, DATA_ATTRS[key]))

    def to_json(self, indent: Optional[int] = 2, data: str = "embedded", *,
                base_dir: Optional[PathLike] = None) -> str:
        return json.dumps(self.to_dict(data, base_dir=base_dir), indent=indent, ensure_ascii=False, allow_nan=False,
                          default=_json_default)

    def save(self, path: PathLike, data: str = "embedded", indent: Optional[int] = 2, *,
             extract: bool = False, on_exists: str = "error") -> Path:
        """Write the project file (open it on FlowMapper.org with *File > Project > Open Project*).

        Parameters
        ----------
        path
            The project file to write.
        data
            ``"embedded"`` (default) writes a **self-contained project**: settings
            and a copy of every dataset (and, for datasets read from files, their
            ``dataSources`` entry as provenance). ``"linked"`` writes a **linked
            project**: settings and the names of the data files, relative to the
            project file's folder with forward slashes (an absolute path, with a
            notice, when the file is on another drive). Datasets without a file
            (DataFrames, tool output) or changed in Python since they were read
            are embedded, and :attr:`save_notices` says which; :meth:`link`
            writes them to files first.
        extract
            With ``data="linked"``: first extract the datasets that have no data
            file next to the project file, named after it (``map.json`` ->
            ``map_flows.csv``, ``map_nodes.csv``...; see :meth:`link`), so the
            whole project is linked.
        on_exists
            With ``extract``, when ``path`` or a data file to be written already
            exists: ``"error"`` (default, :class:`FileExistsError`), ``"replace"``
            or ``"rename"`` (the project file and its data files all take the
            next free ``<stem>_N``). Not checked when there is nothing to extract.

        Returns
        -------
        pathlib.Path
            The file written (with ``"rename"``, the new name).
        """
        path = Path(path)
        if extract:
            if data != "linked":
                raise ValueError("extract=True needs data='linked'")
            name = path.name
            stem = name[:-5] if name.lower().endswith(".json") else name
            ext = name[len(stem):] or ".json"
            final, _ = self._extract(path.absolute().parent, stem, on_exists, path.absolute().parent)
            path = path.with_name(final + ext)
        text = self.to_json(indent, data, base_dir=path.absolute().parent)
        path.write_text(text, encoding="utf-8")
        return path

    # ------------------------------------------------------------------ data sources
    def _source_key(self, key_or_filename: str) -> str:
        if key_or_filename in DATA_ATTRS:
            return key_or_filename
        attr_keys = {a: k for k, a in DATA_ATTRS.items()}
        if key_or_filename in attr_keys:
            return attr_keys[key_or_filename]
        name = _linked._basename(str(key_or_filename)).lower()
        for k, src in self.sources.items():
            if any(_linked._basename(f).lower() == name for f in _linked.entry_paths(src)):
                return k
        raise KeyError(f"No data source {key_or_filename!r}; use a data key ({', '.join(DATA_ATTRS)}), "
                       f"an attribute name ({', '.join(DATA_ATTRS.values())}) or the file name of a source.")

    def relink(self, key_or_filename: str, new_path: PathLike) -> Path:
        """Point a data source at another file and read it.

        Parameters
        ----------
        key_or_filename
            The data key (``"flowData"``), the attribute (``"flows"``) or the
            file name of the source (``"flows.csv"``).
        new_path
            The file to use (for a shapefile, the ``.shp`` or the ``.zip``).

        The dataset is read as on loading; :attr:`load_notices` gets a notice if
        the file differs from the saved fingerprints, and the source leaves
        :attr:`missing_sources`. Returns the absolute path.
        """
        key = self._source_key(key_or_filename)
        new = Path(new_path).absolute()
        if not new.is_file():
            raise FileNotFoundError(f"{new} was not found.")
        old = dict(self.sources.get(key) or {})
        old.pop("library", None)
        notes: list = []
        is_shp = _linked._ext(new.name) in ("shp", "shx", "dbf", "prj", "cpg")
        paths = _linked.shapefile_set(new) if is_shp else [new]
        if is_shp:
            exts = {_linked._ext(p.name) for p in paths}
            if "shp" not in exts or "dbf" not in exts:
                raise FileNotFoundError(f"The shapefile {new.stem} needs its .shp and .dbf files in {new.parent}.")
            if "prj" not in exts:
                notes.append(f"{new.stem}.prj was not found next to {new.stem}.shp: coordinates were treated as "
                             "longitude/latitude (WGS84).")
        value = _linked.read_dataset(key, {}, paths, notes)
        if key in ("pointData", "flowData", "choroplethMapData"):
            obj = {key: value}
            normalize_project_data(obj)
            value = obj.get(key)
        entry = _linked.make_entry(key, paths if is_shp else new, value)
        if old:
            changed = _linked.compare_fingerprints(_linked._basename(_linked.main_path(old) or new.name), old, entry,
                                                   compare_size=not is_shp and _linked._basename(
                                                       _linked.main_path(old) or "") == new.name)
            if changed:
                notes.append(changed)
        settings: dict = {b: getattr(self, a).saved() for b, a in BLOCK_ATTRS.items()}
        settings["dataSources"] = self.sources
        if self.region_table is not None:
            settings["choroplethMapData"] = True
        notes.extend(_linked.missing_used_columns(key, new.name, value, settings))
        attr = DATA_ATTRS[key]
        setattr(self, attr, frame(value) if key in TABLE_KEYS else value)
        if key == "pointData" and value:
            pobj = {"pointData": value, "pointMapFileSettings": self.node_settings._values,
                    "flowData": records(self.flows) if self.flows is not None else None}
            notes += restore_missing_node_attribute(pobj)
        self.sources[key] = entry
        self._source_hash[key] = _linked.content_hash(getattr(self, attr))
        self.missing_sources = [(k, s) for k, s in self.missing_sources if k != key]
        self.source_status[key] = {"status": "found", "file": _linked.main_path(entry), "path": entry.get("file")
                                   or entry["files"][0], "notes": notes}
        self.load_notices.extend(notes)
        return new

    def embed(self) -> "Project":
        """Mark the project as **self-contained** (every dataset is saved inside the file).

        All linked data must be loaded; raises :class:`MissingDataError` listing
        the files that were not found otherwise. The sources are kept as
        provenance. Returns self; save with :meth:`save` (``data="embedded"``).
        """
        missing = [(k, s) for k, s in self.sources.items()
                   if k in DATA_ATTRS and _linked.is_linkable(s) and getattr(self, DATA_ATTRS[k]) is None]
        if missing:
            raise MissingDataError(missing, [_linked.main_path(s) or f"built-in region set {s.get('library')}"
                                             for _, s in missing])
        self.format_version = _linked.FORMAT_VERSION
        self.project_type = _linked.SELF_CONTAINED
        return self

    def link(self, folder: PathLike, write_tables: bool = True, prefix: Optional[str] = None,
             on_exists: str = "error") -> list:
        """Prepare a **linked project**: extract the datasets that have no data file into ``folder``.

        With ``write_tables`` (default) every dataset without a file source
        (DataFrames, tool output, data embedded in a self-contained project) is
        written flat into ``folder`` as ``<stem>_flows.csv``, ``<stem>_nodes.csv``,
        ``<stem>_region_attributes.csv``, ``<stem>_regions.geojson``,
        ``<stem>_references.geojson`` - the same bytes FlowMapper.org writes
        (``d3.csvFormat`` CSV; compact GeoJSON without the internal ``__fm_id``) -
        and its source is set to that file. Datasets that already have a file keep
        it. Save afterwards with ``save(path, data="linked")``, or do both at once
        with ``save(path, data="linked", extract=True)``.

        Parameters
        ----------
        folder
            Where the data files are written (created if needed).
        write_tables
            False: write nothing; the tables stay inside the project file (hybrid).
        prefix
            The ``<stem>``; default: the project name made into a file name
            (:func:`project_file_stem`, e.g. "My map: 2022/23?" -> ``My_map_202223``;
            an unnamed project or the old default name "test project" ->
            ``FlowMapper_project``, as on the web site).
        on_exists
            When ``<stem>.json`` or a data file to be written already exists in
            ``folder``: ``"error"`` (default) raises :class:`FileExistsError`
            naming the files; ``"replace"`` overwrites them (the same project
            being updated); ``"rename"`` uses the next free ``<stem>_2``,
            ``<stem>_3``... for the whole set.

        Returns the paths written. The stem used is in :attr:`extract_stem`.
        """
        self.format_version = _linked.FORMAT_VERSION
        self.project_type = _linked.LINKED
        if not write_tables:
            return []
        if prefix is None:
            # as the web app: "test project" (the old default name) counts as no name
            name = (self.name or "").strip() if isinstance(self.name, str) else ""
            prefix = project_file_stem(name if name and name != "test project" else DEFAULT_PROJECT_NAME)
        stem = prefix
        _, written = self._extract(Path(folder), stem, on_exists, Path(folder))
        return written

    def _extract_keys(self) -> list:
        order = ["flowData", "pointData", "choroplethMapData", "selfDesignedBaseMapData", "refData"]  # EXTRACT_ORDER
        return [k for k in order
                if getattr(self, DATA_ATTRS[k]) is not None and not _linked.is_linkable(self.sources.get(k))]

    def _extract(self, folder: Path, stem: str, on_exists: str, project_folder: Path) -> tuple:
        """Write the datasets without a file as ``<stem>_*`` files; returns ``(stem, paths)``.

        JS: ProjectFiles.js:extractionFiles, setNames, nextFreeStem, attempt, extractedSources, commitExtraction
        JS: ProjectFiles.js:EXTRACT_ORDER, EXTRACT_SUFFIX
        """
        if on_exists not in ("error", "replace", "rename"):
            raise ValueError("on_exists must be 'error', 'replace' or 'rename'")
        folder = folder.absolute()
        keys = self._extract_keys()
        self.extract_stem = stem
        self.extracted_files = []
        if not keys:
            return stem, []

        def targets(s: str) -> list:
            return [folder / f"{s}_{_linked.KEY_INFO[k]['file']}" for k in keys]

        def conflicts(s: str) -> list:
            cand = [project_folder.absolute() / f"{s}.json"] + targets(s)
            return [c for c in cand if c.exists()]
        clash = conflicts(stem)
        if clash and on_exists == "error":
            e = FileExistsError("These files already exist: " + ", ".join(c.as_posix() for c in clash) +
                                ". Use on_exists='replace' to overwrite them (same project), or 'rename' to "
                                f"save as {stem}_2.")
            e.filenames = [c.as_posix() for c in clash]  # type: ignore[attr-defined]
            raise e
        if clash and on_exists == "rename":
            n = 2
            while conflicts(f"{stem}_{n}"):
                n += 1
            stem = f"{stem}_{n}"
        self.extract_stem = stem
        folder.mkdir(parents=True, exist_ok=True)
        from .extract import extraction_file
        written = []
        for key, target in zip(keys, targets(stem)):
            v = getattr(self, DATA_ATTRS[key])
            ef = extraction_file(key, v, stem)
            target.write_bytes(ef["text"].encode("utf-8"))
            fmt = "csv" if key in TABLE_KEYS else "geojson"
            entry = _linked.make_entry(key, target, v, fmt=fmt)
            # fingerprints as ProjectFiles.js:extractionFile records them (rows/columns read back)
            for fk in ("rows", "columns", "features"):
                if fk in ef["source"]:
                    entry[fk] = ef["source"][fk]
            self.sources[key] = _linked.ordered_entry(entry)
            self._source_hash[key] = _linked.content_hash(v)
            self.source_status[key] = {"status": "found", "file": target.name, "path": target.as_posix(),
                                       "notes": []}
            written.append(target)
        self.extracted_files = list(written)
        return stem, written

    # ------------------------------------------------------------------ building
    @classmethod
    def from_data(cls, nodes: Any = None, flows: Any = None, *, node_id: Optional[str] = None,
                  x: Optional[str] = None, y: Optional[str] = None, node_value: Optional[str] = None,
                  origin: Optional[str] = None, destination: Optional[str] = None, volume: Optional[str] = None,
                  regions: Any = None, region_table: Any = None, references: Any = None,
                  name: str = "flowmapper project", guess_fields: bool = True) -> "Project":
        """Build a project from tables (DataFrames, CSV paths or record lists).

        Field names that are not given are guessed like FlowMapper's field
        auto-fill (``FieldGuess.js``) when ``guess_fields`` is true.

        ``regions`` may be a GeoJSON/TopoJSON/shapefile path, a parsed dict, or
        the id of a built-in region set (``"us-states"``, see
        :func:`flowmapper_org.regions.builtin_regions`); ``references`` a
        reference-point GeoJSON path or dict.

        Every dataset given as a path (or a built-in region id) gets an entry in
        :attr:`sources` with its fingerprints, so the project can be saved as a
        linked project (``save(path, data="linked")``); DataFrames and dicts
        have no source and are always embedded.
        """
        from .data import read_csv

        sources: dict = {}

        def _tab(key, t):
            if t is None:
                return None
            if isinstance(t, (str, Path)):
                df = read_csv(t, what=_linked.KEY_INFO[key]["csv_what"])
                sources[key] = _linked.make_entry(key, t, df, fmt="csv")
                return df
            if isinstance(t, pd.DataFrame):
                return t.astype(object)
            return frame(t)

        p = cls(name)
        p.nodes, p.flows = _tab("pointData", nodes), _tab("flowData", flows)
        p.region_table = _tab("choroplethMapData", region_table)
        if isinstance(regions, (str, Path)):
            from .regions import load_builtin_region, read_regions, REGION_LIBRARY
            if isinstance(regions, str) and not Path(regions).exists() and \
                    any(r["id"] == regions for r in REGION_LIBRARY):
                lib = regions
                regions = load_builtin_region(lib)
                sources["selfDesignedBaseMapData"] = {"library": lib}
            else:
                rpath = regions
                regions = read_regions(rpath)
                sources["selfDesignedBaseMapData"] = _linked.make_entry("selfDesignedBaseMapData", rpath, regions)
        p.regions = regions
        if isinstance(references, (str, Path)):
            from .regions import read_references
            rpath = references
            references = read_references(rpath)
            sources["refData"] = _linked.make_entry("refData", rpath, references)
        p.references = references
        p.sources = {k: sources[k] for k in DATA_ATTRS if k in sources}
        for k in p.sources:
            p._source_hash[k] = _linked.content_hash(getattr(p, DATA_ATTRS[k]))
        if guess_fields:
            try:
                from .tools.fields import guess_flow_fields, guess_node_fields
            except Exception:  # pragma: no cover - optional during bootstrapping
                guess_flow_fields = guess_node_fields = None  # type: ignore
            if p.flows is not None and guess_flow_fields and not (origin and destination and volume):
                g = guess_flow_fields(records(p.flows), None) or {}
                origin = origin or g.get("origin")
                destination = destination or g.get("destination")
                volume = volume or g.get("volume")
            if p.nodes is not None and guess_node_fields and not (node_id and x and y):
                flow_ids = None
                if p.flows is not None and origin and destination:
                    from .tools.fields import column_values
                    fr = records(p.flows)
                    flow_ids = set(column_values(fr, origin, 10 ** 9)) | set(column_values(fr, destination, 10 ** 9))
                g = guess_node_fields(records(p.nodes), flow_ids) or {}
                node_id = node_id or g.get("id")
                x = x or g.get("x")
                y = y or g.get("y")
        ns, fs = p.node_settings, p.flow_settings
        if node_id: ns["id"] = node_id
        if x: ns["X"] = x
        if y: ns["Y"] = y
        if node_value:
            ns["volume"] = node_value
            ns["ifMapAttribute"] = True
        elif p.nodes is not None and len(p.nodes.columns):
            # the page selects the first node column once a node file is loaded, so a
            # project saved there never keeps the "14" placeholder (see N-60)
            ns["volume"] = str(p.nodes.columns[0])
        if origin: fs["origin"] = origin
        if destination: fs["destination"] = destination
        if volume: fs["volume"] = volume
        if p.nodes is not None and ns.get("X") and ns.get("Y"):
            # new nodes far outside the (default) regional projection: Web Mercator, as the page does (N-63)
            from .projections import fit_projection_to_nodes
            bs = p.basemap_settings
            prj = fit_projection_to_nodes(bs.get("projection"), records(p.nodes), ns["X"], ns["Y"], p.load_notices)
            if prj != bs.get("projection"):
                bs["projection"] = prj
        return p

    # ------------------------------------------------------------------ maps
    def render(self, **kwargs: Any):
        """Draw the static map (matplotlib); see :func:`flowmapper_org.render.render`."""
        from .render.core import render
        return render(self, **kwargs)

    def save_map(self, path: PathLike, **kwargs: Any):
        """Write the map as PNG/JPG/TIF/SVG/PDF; see :func:`flowmapper_org.render.save_map`."""
        from .render.export import save_map
        return save_map(self, path, **kwargs)

    def interactive(self, **kwargs: Any):
        """Interactive map widget for notebooks; see :func:`flowmapper_org.interactive.flowmap`."""
        from .interactive._old import flowmap
        return flowmap(self, **kwargs)

    def to_html(self, path: PathLike, **kwargs: Any):
        """Standalone interactive HTML map; see :func:`flowmapper_org.interactive.to_html`."""
        from .interactive.html import to_html
        return to_html(self, path, **kwargs)

    # ------------------------------------------------------------------ misc
    def copy(self) -> "Project":
        """An independent copy (data, settings and data sources)."""
        notices = self.save_notices
        q = Project.from_dict(self.to_dict(), project_dir=self.project_dir)
        self.save_notices = notices
        q.sources = copy.deepcopy(self.sources)
        q.project_dir = self.project_dir
        q.project_type = self.project_type
        q.format_version = self.format_version
        q.app_version = self.app_version
        q.missing_sources = copy.deepcopy(self.missing_sources)
        q.source_status = copy.deepcopy(self.source_status)
        q._source_hash = dict(self._source_hash)
        q.load_notices = list(self.load_notices)
        return q

    def __repr__(self) -> str:
        parts = []
        if self.regions is not None:
            parts.append(f"{len(self.regions.get('features', []) or [])} regions")
        if self.nodes is not None:
            parts.append(f"{len(self.nodes)} nodes")
        if self.flows is not None:
            parts.append(f"{len(self.flows)} flows")
        return f"<Project {self.name!r}: {', '.join(parts) or 'empty'}>"


# SaveProject.js:DEFAULT_PROJECT_NAME (the name the web app saves an unnamed project under)
DEFAULT_PROJECT_NAME = "FlowMapper project"

_JS_WS = "\t\n\v\f\r              " \
         "    　﻿"


def project_file_stem(name: Any) -> str:
    """The project file name FlowMapper.org makes from a project name, without ``.json``.

    White space is trimmed and runs of it become ``_``; every character other
    than ASCII letters, digits, ``_`` and ``-`` is removed; an empty result is
    ``FlowMapper_project``. "My map: 2022/23?" -> ``My_map_202223``.

    JS: ProjectFiles.js:projectStem, projectFileName
    """
    import re
    base = ("" if name is None else str(name)).strip(_JS_WS)
    base = re.sub("[" + re.escape(_JS_WS) + "]+", "_", base)
    base = re.sub(r"[^A-Za-z0-9_\-]", "", base)
    return base or "FlowMapper_project"


def _drop_key(v: Any, key: str) -> Any:
    """Copy of JSON data without ``key`` at any depth (a ``JSON.stringify`` replacer)."""
    if isinstance(v, dict):
        return {k: _drop_key(x, key) for k, x in v.items() if k != key}
    if isinstance(v, list):
        return [_drop_key(x, key) for x in v]
    return v


def extracted_file_text(key: str, value: Any) -> str:
    """Content of an extracted data file, as FlowMapper.org writes it.

    Tables: the columns of row 0 then later new keys (JavaScript key order),
    cells quoted as ``d3.csvFormat`` does, ``\\n`` after every row
    (:func:`flowmapper_org.data.csv_format` + ``"\\n"``). Polygons and
    references: compact ``JSON.stringify`` without the internal ``__fm_id``
    (:func:`flowmapper_org.data.js_json_stringify`).

    JS: ProjectFiles.js:tableToCSV, tableColumns, csvField, featuresToGeoJSON
    """
    from .data import csv_format, js_json_stringify
    if key in TABLE_KEYS:
        return csv_format(value if isinstance(value, pd.DataFrame) else list(value)) + "\n"
    from .regions import REGION_ID_KEY
    return js_json_stringify(_drop_key(value, REGION_ID_KEY))


def _json_default(o: Any) -> Any:
    import numpy as np
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, np.floating):
        return float(o)
    if isinstance(o, np.bool_):
        return bool(o)
    if isinstance(o, np.ndarray):
        return o.tolist()
    raise TypeError(f"{type(o).__name__} is not JSON serialisable")


# ---------------------------------------------------------------------- migrations
def migrate(project: dict) -> dict:
    """Upgrade older project schemas exactly as `LoadProject.js` does.

    JS: LoadProject.js:loadProject, hasOption
    """
    project = migrate_map_region_attribute(project)
    project = migrate_legacy_point_map_settings(project)
    fs = project.get("flowMapFileSettings") or {}
    if "flowLinGradStops" not in fs and "linGradStops" in fs:
        fs["flowLinGradStops"] = fs["linGradStops"]
    return project


def normalize_project_data(project: dict) -> list:
    """Check and repair the data parts of a loaded project (in place); returns notes.

    * ``pointData`` / ``flowData`` / ``choroplethMapData``: removed when null,
      not a list, or without object rows; non-object rows are dropped;
    * ``refData`` without features and ``selfDesignedBaseMapData`` without
      features are removed; TopoJSON regions are converted to GeoJSON (first
      object with a type); region features without a geometry are dropped and
      missing ``properties`` become ``{}``.

    JS: LoadProject.js:normalizeProjectData
    """
    notes: list = []

    def table(key: str, label: str) -> None:
        v = project.get(key)
        if key in project and v is None:
            del project[key]
            return
        if v is None:
            return
        if not isinstance(v, list):
            notes.append(f"The {label} in the project file is not a table and was skipped.")
            del project[key]
            return
        rows = [r for r in v if isinstance(r, dict) and _truthy(r)]
        if not rows:
            if v:
                notes.append(f"The {label} in the project file has no usable rows and was skipped.")
            del project[key]
            return
        project[key] = rows

    table("pointData", "node table")
    table("flowData", "flow table")
    table("choroplethMapData", "region attribute table")
    if project.get("flowData") and not project.get("pointData"):
        notes.append("The project has flows but no nodes; load a node file to map them.")
    ref = project.get("refData")
    if _truthy(ref) and not (isinstance(ref, dict) and isinstance(ref.get("features"), list) and ref["features"]):
        notes.append("The custom references in the project file have no features and were skipped.")
        del project["refData"]
    bm = project.get("selfDesignedBaseMapData")
    if isinstance(bm, dict) and bm.get("type") == "Topology" and _truthy(bm.get("objects")):
        from .regions import topology_feature
        objs = bm["objects"] if isinstance(bm["objects"], dict) else {}
        from .tools._js import js_object_keys
        keys = [k for k in js_object_keys(objs) if isinstance(objs[k], dict) and _truthy(objs[k].get("type"))]
        if keys:
            bm = {"type": "FeatureCollection", "features": topology_feature(bm, objs[keys[0]]).get("features") or []}
            project["selfDesignedBaseMapData"] = bm
    if _truthy(bm) and not (isinstance(bm, dict) and isinstance(bm.get("features"), list) and bm["features"]):
        notes.append("The region polygons in the project file have no features and were skipped.")
        project.pop("selfDesignedBaseMapData", None)
    if project.get("selfDesignedBaseMapData"):
        feats = [f for f in project["selfDesignedBaseMapData"]["features"]
                 if isinstance(f, dict) and _truthy(f.get("geometry"))]
        for f in feats:
            if not isinstance(f.get("properties"), (dict, list)):
                f["properties"] = {}
        project["selfDesignedBaseMapData"]["features"] = feats
    return notes


def restore_missing_node_attribute(project: dict) -> list:
    """Replace a saved node attribute that is not a column of the node table (in place).

    FlowMapper fills the node-attribute list with the node table's columns (plus
    the "Calculated from flows" measures when the project has flows). A saved
    attribute that is not one of them (``"noAttr"``, a renamed column, ``""``)
    selects the first column instead (N-60). A notice is returned only when that
    attribute was being mapped and was a real name. A missing (``None``) value is
    left as it is, as the page skips it.

    JS: LoadProject.js:restoreMissingNodeAttribute
    """
    pdata = project.get("pointData")
    s = project.get("pointMapFileSettings")
    if not pdata or not isinstance(s, dict) or not isinstance(pdata[0], dict):
        return []
    saved = s.get("volume")
    if saved is None:
        return []
    from .tools._js import js_object_keys
    from .data import js_number_to_string
    columns = [str(k) for k in js_object_keys(pdata[0])]
    options = list(columns)
    if project.get("flowData"):
        from .measures import NODE_MEASURES
        options += [m["value"] for m in NODE_MEASURES]
    if isinstance(saved, bool):
        as_text = "true" if saved else "false"
    elif isinstance(saved, (int, float)):
        as_text = js_number_to_string(saved)
    else:
        as_text = str(saved)
    if as_text in options or not options:
        return []
    s["volume"] = options[0]
    meaningful = saved != "" and saved != "noAttr" and saved != "14"
    if s.get("ifMapAttribute") and meaningful:
        return [f"The node attribute {as_text} saved in the project is not a column of its node table. "
                f"{options[0]} was selected instead; choose the attribute in the Nodes tab."]
    return []


def _truthy(v: Any) -> bool:
    """JavaScript truthiness (objects and arrays are truthy even when empty)."""
    if v is None or v is False:
        return False
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return v == v and v != 0
    if isinstance(v, str):
        return v != ""
    return True


def migrate_map_region_attribute(project: dict) -> dict:
    """`migrateProjectForMapRegionAttribute` (LoadProject.js).

    JS: LoadProject.js:migrateProjectForMapRegionAttribute
    """
    project.setdefault("selfDesignedBaseMapSettings", {})
    project.setdefault("choroplethMapSettings", {})
    if project["selfDesignedBaseMapSettings"].get("ifMapRegionAttribute", None) is not None or \
            "ifMapRegionAttribute" in project["selfDesignedBaseMapSettings"]:
        return project
    value = project["choroplethMapSettings"].get("value")
    has_value = isinstance(value, str) and len(value.strip()) > 0
    project["selfDesignedBaseMapSettings"]["ifMapRegionAttribute"] = has_value
    return project


def migrate_legacy_point_map_settings(project: dict) -> dict:
    """`migrateLegacyPointMapSettings` (LoadProject.js).

    JS: LoadProject.js:migrateLegacyPointMapSettings
    """
    project.setdefault("pointMapFileSettings", {})
    if "ifMapAttribute" in project["pointMapFileSettings"]:
        return project
    vol = project["pointMapFileSettings"].get("volume")
    has_vol = isinstance(vol, str) and len(vol.strip()) > 0
    project["pointMapFileSettings"]["ifMapAttribute"] = has_vol
    return project


def load_project(path: Union[PathLike, dict, str], **kwargs: Any) -> Project:
    """Shortcut for :meth:`Project.load` (same keyword arguments)."""
    return Project.load(path, **kwargs)
