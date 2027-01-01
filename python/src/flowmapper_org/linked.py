"""Data sources of a project file: self-contained and linked projects (format 2).

A **self-contained project** holds a copy of every dataset; a **linked project**
holds only the settings and the *names* of the data files (``dataSources``),
which are read again every time the project is opened. Both are written by
FlowMapper.org 2.2 (*Save Project (data included)* / *Save Project (linked to
data files)*) and by this package; project files saved before version 2.2 open
as self-contained projects. See ``docs/PROJECT_FILES.md`` in the FlowMapper
repository for the shared specification.

This module finds and reads the files of a ``dataSources`` entry, records their
fingerprints (size, modification time, rows, columns, features) and words the
notices. :class:`flowmapper_org.Project` uses it in ``load``, ``save``,
``relink``, ``embed`` and ``link``.
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple, Union

from ._version import __version__

PathLike = Union[str, Path]

FORMAT_VERSION = 2
APP_VERSION = f"python-{__version__}"
SELF_CONTAINED = "self-contained"
LINKED = "linked"
HEADER_KEYS = ("formatVersion", "projectType", "appVersion", "dataSources")

TABLE_KEYS = ("pointData", "flowData", "choroplethMapData")
GEO_KEYS = ("selfDesignedBaseMapData", "refData")

# key -> (what the dataset is, what is not shown when it is missing, file written by Project.link)
#   "missing" and "csv_what" are the web app's wording (DataFiles.js DATA_INFO.effect, the `what` the
#   CSV parsers pass to parseCSVTable).
KEY_INFO: Dict[str, Dict[str, str]] = {
    "refData": {"what": "custom references", "missing": "Custom references are not shown",
                "file": "references.geojson", "csv_what": "reference"},
    "selfDesignedBaseMapData": {"what": "region polygons", "missing": "Regions are not shown",
                                "file": "regions.geojson", "csv_what": "regions"},
    "choroplethMapData": {"what": "region attribute table",
                          "missing": "Regions are drawn without the values of the attribute table",
                          "file": "region_attributes.csv", "csv_what": "regions attribute"},
    "pointData": {"what": "node table", "missing": "Nodes and flows are not shown", "file": "nodes.csv",
                  "csv_what": "nodes"},
    "flowData": {"what": "flow table", "missing": "Flows are not shown", "file": "flows.csv",
                 "csv_what": "flows"},
}


_ENTRY_ORDER = ("file", "files", "library", "format", "size", "rows", "columns", "features", "modified")
_SHP_ORDER = {"shp": 0, "shx": 1, "dbf": 2, "prj": 3, "cpg": 4}
_SKIP_DIRS = {"__pycache__", "node_modules"}


class MissingDataError(FileNotFoundError):
    """Data files of a linked project were not found (``Project.load(..., missing="error")``).

    Attributes
    ----------
    missing : list of (key, source)
        The datasets that could not be read and their ``dataSources`` entries.
    files : list of str
        Every file that was not found.
    """

    def __init__(self, missing: List[Tuple[str, dict]], files: List[str]):
        self.missing = missing
        self.files = files
        super().__init__("The project is linked to data files that were not found: " + ", ".join(files) +
                         ". Put them next to the project file (or in a subfolder), pass search=[folder], "
                         "or open it with missing='warn' and give the files with FlowMap.with_data().")


# ---------------------------------------------------------------------- entries
def is_library(entry: Any) -> bool:
    return isinstance(entry, dict) and isinstance(entry.get("library"), str) and entry["library"] != ""


def entry_paths(entry: Any) -> List[str]:
    """The file names of an entry (``files`` of a shapefile set, or ``[file]``)."""
    if not isinstance(entry, dict):
        return []
    files = entry.get("files")
    if isinstance(files, list) and files:
        return [str(f) for f in files if isinstance(f, str) and f]
    f = entry.get("file")
    return [f] if isinstance(f, str) and f else []


def main_path(entry: Any) -> Optional[str]:
    """The main file: the ``.shp`` of a shapefile set, else ``file``.

    JS: DataFiles.js:sourceMainFile
    """
    paths = entry_paths(entry)
    if not paths:
        return None
    if isinstance(entry.get("files"), list):
        for p in paths:
            if _ext(p) == "shp":
                return p
    return paths[0]


def is_linkable(entry: Any) -> bool:
    """True when the entry names a file, a shapefile set or a built-in region set.

    JS: DataFiles.js:hasFileSource
    """
    return is_library(entry) or main_path(entry) is not None


def _ext(name: str) -> str:
    n = str(name).replace("\\", "/").rsplit("/", 1)[-1]
    return n.rsplit(".", 1)[-1].lower() if "." in n else ""


def _basename(name: str) -> str:
    return str(name).replace("\\", "/").rstrip("/").rsplit("/", 1)[-1]


def _posix(p: Path) -> str:
    return p.as_posix()


def ordered_entry(entry: dict) -> dict:
    """Entry with the keys in the specification's order (unknown keys last)."""
    out = {k: entry[k] for k in _ENTRY_ORDER if k in entry}
    out.update({k: v for k, v in entry.items() if k not in out})
    return out


def absolutize(entry: dict, base: Optional[Path]) -> dict:
    """Entry with relative file names made absolute against ``base`` (if known)."""
    if base is None:
        return dict(entry)
    out = dict(entry)

    def ab(s: str) -> str:
        p = Path(s)
        return _posix(p if p.is_absolute() else (base / p))
    if isinstance(entry.get("files"), list):
        out["files"] = [ab(f) if isinstance(f, str) and f else f for f in entry["files"]]
    elif isinstance(entry.get("file"), str) and entry["file"]:
        out["file"] = ab(entry["file"])
    return out


def relative_path(path: str, target_dir: Path) -> Tuple[str, bool]:
    """``(path written to the project file, is_absolute)`` for a file seen from ``target_dir``.

    Relative paths use forward slashes. A file on another drive (no relative path)
    keeps its absolute path.
    """
    p = Path(path)
    if not p.is_absolute():
        return path.replace("\\", "/"), False
    try:
        rel = os.path.relpath(os.path.abspath(p), os.path.abspath(target_dir))
    except ValueError:
        return _posix(p), True
    return rel.replace("\\", "/"), False


def written_entry(entry: dict, target_dir: Optional[Path], notes: Optional[list] = None) -> dict:
    """The ``dataSources`` entry as written to a project file in ``target_dir``."""
    out = dict(entry)
    if target_dir is None:
        return ordered_entry(out)
    absolute: List[str] = []

    def rel(s: str) -> str:
        r, is_abs = relative_path(s, target_dir)
        if is_abs:
            absolute.append(r)
        return r
    if isinstance(entry.get("files"), list):
        out["files"] = [rel(f) if isinstance(f, str) and f else f for f in entry["files"]]
    elif isinstance(entry.get("file"), str) and entry["file"]:
        out["file"] = rel(entry["file"])
    if absolute and notes is not None:
        name = _basename(main_path(entry) or absolute[0])
        notes.append(f"{name} is not on the same drive as the project file, so its full path ({absolute[0]}) "
                     "was written; the project will find it only on this computer.")
    return ordered_entry(out)


# ---------------------------------------------------------------------- fingerprints
def file_stamp(path: Path) -> dict:
    """``{"size": bytes, "modified": ISO-8601 UTC}`` of a file.

    JS: DataFiles.js:isoTime
    """
    st = Path(path).stat()
    mod = _dt.datetime.fromtimestamp(st.st_mtime, tz=_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return {"size": int(st.st_size), "modified": mod}


def data_fingerprint(key: str, value: Any) -> dict:
    """``rows``/``columns`` of a table, ``features`` of polygons or references."""
    if value is None:
        return {}
    if key in TABLE_KEYS:
        import pandas as pd
        if isinstance(value, pd.DataFrame):
            return {"rows": int(len(value)), "columns": [str(c) for c in value.columns]}
        rows = list(value)
        cols: List[str] = []
        for r in rows:
            for k in (r.keys() if isinstance(r, dict) else []):
                if k not in cols:
                    cols.append(str(k))
        return {"rows": len(rows), "columns": cols}
    if isinstance(value, dict):
        feats = value.get("features")
        if isinstance(feats, list):
            return {"features": len(feats)}
    return {}


def content_hash(value: Any) -> str:
    """Hash of a dataset as it would be embedded (detects changes made in Python)."""
    import pandas as pd
    from .data import records
    payload = {"columns": [str(c) for c in value.columns], "rows": records(value)} \
        if isinstance(value, pd.DataFrame) else value
    text = json.dumps(payload, ensure_ascii=False, sort_keys=False, default=str)
    return hashlib.sha1(text.encode("utf-8")).hexdigest()


def _fmt_int(n: Any) -> str:
    try:
        return f"{int(n):,}"
    except (TypeError, ValueError):
        return str(n)


def compare_fingerprints(name: str, saved: dict, now: dict, *, compare_size: bool = True) -> Optional[str]:
    """Notice when ``rows``, ``columns``, ``features`` or ``size`` differ (None when unchanged).

    JS: ProjectFiles.js:fingerprintChanges, applyResolvedProject
    """
    parts: List[str] = []
    for k, unit in (("rows", "rows"), ("features", "features")):
        if isinstance(saved.get(k), (int, float)) and not isinstance(saved.get(k), bool) and k in now \
                and int(saved[k]) != int(now[k]):
            parts.append(f"{_fmt_int(saved[k])} → {_fmt_int(now[k])} {unit}")
    if isinstance(saved.get("columns"), list) and "columns" in now:
        old = [str(c) for c in saved["columns"]]
        new = list(now["columns"])
        removed = [c for c in old if c not in new]
        added = [c for c in new if c not in old]
        if removed:
            parts.append("column" + ("s" if len(removed) > 1 else "") + " removed: " + ", ".join(removed))
        if added:
            parts.append("column" + ("s" if len(added) > 1 else "") + " added: " + ", ".join(added))
    if not parts and compare_size and isinstance(saved.get("size"), (int, float)) and "size" in now \
            and int(saved["size"]) != int(now["size"]):
        parts.append(f"size {_fmt_int(saved['size'])} → {_fmt_int(now['size'])} bytes")
    if not parts:
        return None
    return f"{name} has changed since the project was saved ({'; '.join(parts)})."


def _used_fields(key: str, project: dict) -> List[Tuple[Any, str]]:
    """``(value, what it is used as)`` of the settings that name a column of a dataset.

    JS: ProjectFiles.js:SETTING_FIELDS
    """
    def block(name: str) -> dict:
        b = project.get(name)
        return b if isinstance(b, dict) else {}
    if key == "flowData":
        s = block("flowMapFileSettings")
        return [(s.get("origin"), "the origin"), (s.get("destination"), "the destination"),
                (s.get("volume"), "the flow volume")]
    if key == "pointData":
        s = block("pointMapFileSettings")
        f = [(s.get("id"), "the node ID"), (s.get("X"), "X (longitude)"), (s.get("Y"), "Y (latitude)")]
        from .measures import NODE_MEASURES
        v = s.get("volume")
        if s.get("ifMapAttribute") and v and v != "noAttr" and v not in {m["value"] for m in NODE_MEASURES}:
            f.append((v, "the node attribute"))
        return f
    c, b = block("choroplethMapSettings"), block("selfDesignedBaseMapSettings")
    src = b.get("attrSource") or "csv"
    if key == "choroplethMapData":
        f = [(c.get("CSVId"), "the join field")]
        if b.get("ifMapRegionAttribute") and src == "csv":
            f.append((c.get("value"), "the mapped field"))
        return f
    if key == "selfDesignedBaseMapData":
        f = []
        ds = project.get("dataSources") if isinstance(project.get("dataSources"), dict) else {}
        if src == "csv" and (project.get("choroplethMapData") or ds.get("choroplethMapData")):
            f.append((c.get("geoId"), "the join field"))
        if b.get("ifMapRegionAttribute") and src == "polygon":
            f.append((c.get("value"), "the mapped field"))
        return f
    return []


def data_columns(key: str, value: Any) -> List[str]:
    """Columns of a table, property names of polygons/references.

    JS: ProjectFiles.js:dataColumns
    """
    if value is None:
        return []
    if key in TABLE_KEYS:
        return data_fingerprint(key, value).get("columns", [])
    if isinstance(value, dict) and isinstance(value.get("features"), list):
        from .regions import feature_property_names
        return [str(k) for k in feature_property_names(value["features"])]
    return []


def missing_used_columns(key: str, name: str, value: Any, project: dict) -> List[str]:
    """Notices for columns used by the settings that the file read now does not have.

    JS: ProjectFiles.js:resolveDataset
    """
    cols = data_columns(key, value)
    out = []
    for v, label in _used_fields(key, project):
        if v is None or v == "" or isinstance(v, (dict, list)):
            continue
        if str(v) not in cols:
            out.append(f"{name} no longer has the column {v}, which the project uses as {label}; "
                       "please check the field menus.")
    return out


# ---------------------------------------------------------------------- formats
def detect_format(key: str, path: PathLike, value: Any = None) -> str:
    """``csv``, ``geojson``, ``topojson``, ``shapefile``, ``shapefile-zip`` or ``json``."""
    e = _ext(str(path))
    if key in TABLE_KEYS:
        return "csv"
    if e == "zip":
        return "shapefile-zip"
    if e in _SHP_ORDER:
        return "shapefile"
    if e == "topojson":
        return "topojson"
    if key == "refData":
        return "geojson" if e == "geojson" else "json"
    if e == "json" and isinstance(value, dict) and value.get("type") == "Topology":
        return "topojson"
    if e == "json":
        try:
            head = Path(path).read_text(encoding="utf-8-sig", errors="replace")
            obj = json.loads(head)
            if isinstance(obj, dict) and obj.get("type") == "Topology":
                return "topojson"
        except (OSError, ValueError):
            pass
    return "geojson"


def shapefile_set(path: Path) -> List[Path]:
    """The ``.shp`` and its siblings (same folder, same stem, any case), ``.shp`` first.

    JS: ProjectFiles.js:shapefileSiblings
    """
    from .shapefile import _siblings
    files = _siblings(path) or [path]
    return sorted(files, key=lambda p: (_SHP_ORDER.get(_ext(p.name), 9), p.name.lower()))


def make_entry(key: str, path: Union[PathLike, Sequence[PathLike]], value: Any = None, *,
               fmt: Optional[str] = None) -> dict:
    """A ``dataSources`` entry (absolute paths, fingerprints) for a file just read.

    JS: DataFiles.js:fileSource
    """
    if isinstance(path, (list, tuple)):
        files = [Path(p).absolute() for p in path]
        main = next((p for p in files if _ext(p.name) == "shp"), files[0])
        entry: dict = {"files": [_posix(p) for p in files], "format": fmt or "shapefile"}
    else:
        main = Path(path).absolute()
        f = fmt or detect_format(key, main, value)
        if f == "shapefile":
            files = shapefile_set(main)
            main = files[0]
            entry = {"files": [_posix(p) for p in files], "format": f}
        else:
            entry = {"file": _posix(main), "format": f}
    stamp = file_stamp(main) if main.is_file() else {}
    if "size" in stamp and "files" not in entry:   # a shapefile set records no size (as the web app)
        entry["size"] = stamp["size"]
    entry.update(data_fingerprint(key, value))
    if "modified" in stamp:
        entry["modified"] = stamp["modified"]
    return ordered_entry(entry)


# ---------------------------------------------------------------------- reading
def read_dataset(key: str, entry: dict, paths: List[Path], notes: list) -> Any:
    """Read a dataset from its file(s) into the form a project file embeds.

    Tables become lists of row dicts (strings, as ``d3.csv``); polygons a
    prepared GeoJSON FeatureCollection (``__fm_id`` set, as FlowMapper stores
    them); references the reference-point FeatureCollection.

    JS: DataFiles.js:readDataFiles, readCSVDataFile, readReferenceFile, readRegionFiles, readRegionLibrary
    """
    from .data import read_csv, records
    from . import regions as _regions
    if is_library(entry):
        return _regions.load_builtin_region(entry["library"])
    main = paths[0]
    if key in TABLE_KEYS:
        df = read_csv(main, what=KEY_INFO[key]["csv_what"], notices=notes)
        return records(df)
    if key == "selfDesignedBaseMapData":
        if _ext(main.name) in ("shp", "shx", "dbf", "prj", "cpg"):
            data, _notice = _regions.load_region_files(paths)
            return data
        return _regions.read_regions(main)
    if key == "refData":
        return _regions.read_references(main)
    raise KeyError(key)


class Finder:
    """Look up the files of a linked project (lookup order of the specification).

    1. the relative path from the project file's folder;
    2. the bare file name in the project file's folder;
    3. the bare file name anywhere below that folder, case-insensitive (several
       matches: the shortest path, with a notice);
    4. the folders (or files) in ``search``, in order: the name in the folder,
       then anywhere below it.
    """

    def __init__(self, base: Path, search: Optional[Iterable[PathLike]] = None):
        self.base = Path(base)
        self.search = [Path(s) for s in (search or [])]
        self._index: Dict[str, Dict[str, List[Path]]] = {}

    def _below(self, root: Path, name: str) -> List[Path]:
        key = str(root.absolute())
        if key not in self._index:
            idx: Dict[str, List[Path]] = {}
            if root.is_dir():
                for dirpath, dirnames, filenames in os.walk(root):
                    dirnames[:] = sorted(d for d in dirnames if not d.startswith(".") and d not in _SKIP_DIRS)
                    for fn in filenames:
                        idx.setdefault(fn.lower(), []).append(Path(dirpath) / fn)
            self._index[key] = idx
        return list(self._index[key].get(name.lower(), []))

    @staticmethod
    def _rel(root: Path, p: Path) -> str:
        try:
            return p.relative_to(root).as_posix()
        except ValueError:
            return _posix(p)

    def _pick(self, root: Path, name: str, notes: list) -> Optional[Path]:
        """Shortest path among the matches (then alphabetical), with a notice when there are several.

        JS: ProjectFiles.js:pickShortest
        """
        hits = self._below(root, name)
        if not hits:
            return None
        best = sorted(hits, key=lambda p: (len(self._rel(root, p)), self._rel(root, p)))[0]
        if len(hits) > 1:
            notes.append(f"Several files are named {name}; {self._rel(root, best)} was used (the shortest path). "
                         "Use relink() to choose another one.")
        return best

    def find(self, written: str, notes: list) -> Optional[Path]:
        """The file for a written path, or None (``notes`` gets ambiguity/relocation notices).

        JS: ProjectFiles.js:findInPool, findByName
        """
        p = Path(written)
        name = _basename(written)
        cand = p if p.is_absolute() else self.base / p
        if cand.is_file():
            return cand
        if (self.base / name).is_file():
            return self.base / name
        found = self._pick(self.base, name, notes)
        if found is not None:
            return found
        for s in self.search:
            if s.is_file():
                if s.name.lower() == name.lower():
                    notes.append(f"{written} was not found next to the project file; {_posix(s)} was used.")
                    return s
                continue
            hit = s / name if (s / name).is_file() else self._pick(s, name, notes)
            if hit is not None:
                notes.append(f"{written} was not found next to the project file; {_posix(hit)} was used.")
                return hit
        return None


@dataclass
class Resolution:
    """Outcome of resolving the ``dataSources`` of a project object."""
    sources: dict = field(default_factory=dict)
    notes: list = field(default_factory=list)
    missing: list = field(default_factory=list)        # (key, entry)
    missing_files: list = field(default_factory=list)  # file names
    status: dict = field(default_factory=dict)


def _not_found_note(key: str, written: str) -> str:
    where = "next to the project file" if not Path(written).is_absolute() else "at that location"
    return f"{KEY_INFO[key]['missing']}: {written} was not found {where}."


def resolve_sources(obj: dict, project_dir: Optional[Path], search: Optional[Iterable[PathLike]] = None) -> Resolution:
    """Read the linked datasets of a parsed project object (in place).

    For every ``dataSources`` entry whose data key is absent, the file is looked
    up and read, and the data are put into ``obj`` exactly as a self-contained
    project would hold them. Entries whose data are embedded are kept as
    provenance. Missing files are collected, never raised here.

    JS: ProjectFiles.js:linkedKeys, resolveDataset, applyResolvedProject
    """
    res = Resolution()
    ds = obj.get("dataSources")
    if not isinstance(ds, dict):
        return res
    lookup_base = project_dir if project_dir is not None else Path.cwd()
    finder = Finder(lookup_base, search)
    for key, entry in ds.items():
        if not isinstance(entry, dict):
            res.sources[key] = entry
            continue
        if key not in KEY_INFO:  # a data key this version does not know: written back unchanged
            res.sources[key] = dict(entry)
            continue
        if not is_linkable(entry):
            res.sources[key] = absolutize(entry, project_dir)
            continue
        if obj.get(key) is not None:
            res.sources[key] = absolutize(entry, project_dir)
            res.status[key] = {"status": "embedded", "file": main_path(entry) or entry.get("library"),
                               "path": None, "notes": []}
            continue
        notes: list = []
        if is_library(entry):
            try:
                obj[key] = read_dataset(key, entry, [], notes)
            except (KeyError, FileNotFoundError, ValueError) as e:
                res.sources[key] = dict(entry)
                res.missing.append((key, dict(entry)))
                res.missing_files.append(f"built-in region set {entry['library']}")
                res.notes.append(f"{KEY_INFO[key]['missing']}: the built-in region set {entry['library']} "
                                 f"could not be loaded ({e}).")
                res.status[key] = {"status": "missing", "file": entry["library"], "path": None, "notes": []}
                continue
            res.sources[key] = dict(entry)
            res.status[key] = {"status": "library", "file": entry["library"], "path": None, "notes": notes}
            res.notes.extend(notes)
            continue
        written = main_path(entry)
        found = finder.find(written, notes)
        if found is None:
            res.sources[key] = absolutize(entry, project_dir)
            res.missing.append((key, res.sources[key]))
            res.missing_files.append(written)
            res.notes.extend(notes)
            res.notes.append(_not_found_note(key, written))
            res.status[key] = {"status": "missing", "file": written, "path": None, "notes": notes}
            continue
        paths = [found]
        is_shp = _ext(found.name) in ("shp", "shx", "dbf", "prj", "cpg")
        if is_shp:
            paths = shapefile_set(found)
            exts = {_ext(p.name) for p in paths}
            listed = {_ext(f): f for f in entry_paths(entry)}
            if "shp" not in exts or "dbf" not in exts:
                miss = "shp" if "shp" not in exts else "dbf"
                fname = _basename(listed.get(miss) or (Path(found.name).stem + "." + miss))
                res.sources[key] = absolutize(entry, project_dir)
                res.missing.append((key, res.sources[key]))
                res.missing_files.append(fname)
                res.notes.extend(notes)
                res.notes.append(f"{KEY_INFO[key]['missing']}: {fname} was not found next to {found.name} "
                                 f"(a shapefile needs its .{miss} file).")
                res.status[key] = {"status": "missing", "file": fname, "path": None, "notes": notes}
                continue
            if "prj" not in exts:
                fname = _basename(listed.get("prj") or (Path(found.name).stem + ".prj"))
                notes.append(f"{fname} was not found next to {found.name}: coordinates were treated as "
                             "longitude/latitude (WGS84).")
        try:
            value = read_dataset(key, entry, paths, notes)
        except Exception as e:  # noqa: BLE001 - any reader error: the dataset is skipped, the project opens
            res.sources[key] = absolutize(entry, project_dir)
            res.notes.extend(notes)
            res.notes.append(f"{KEY_INFO[key]['missing']}: {_basename(written)} could not be read ({e}).")
            res.status[key] = {"status": "unreadable", "file": written, "path": _posix(found), "notes": notes}
            continue
        obj[key] = value
        now = make_entry(key, paths if is_shp else found, value, fmt=entry.get("format") if not is_shp else "shapefile")
        changed = compare_fingerprints(_basename(written), entry, now, compare_size=not is_shp)
        if changed:
            notes.append(changed)
        gone = missing_used_columns(key, found.name, value, obj)
        notes.extend(gone)
        changed = changed or bool(gone)
        new_entry = dict(entry)
        for k in ("file", "files", "size", "rows", "columns", "features", "modified"):
            new_entry.pop(k, None)
        new_entry.update(now)
        res.sources[key] = ordered_entry(new_entry)
        res.notes.extend(notes)
        res.status[key] = {"status": "changed" if changed else "found", "file": written, "path": _posix(found),
                           "notes": notes}
    return res
