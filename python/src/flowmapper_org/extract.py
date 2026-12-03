"""The *Extract data files* tool: a project **file** -> data files + a linked project.

FlowMapper.org 2.3, *File > Project > Extract data files...* (``docs/PROJECT_FILES.md`` in
the FlowMapper repository, section "Extract data files tool"). The tool works on the
file alone and never changes it. For ``<stem>.json`` it writes the tables stored
inside the file as ``<stem>_flows.csv``, ``<stem>_nodes.csv``,
``<stem>_region_attributes.csv``, ``<stem>_regions.geojson``,
``<stem>_references.geojson`` and a linked project ``<stem>_linked.json`` that uses
them. Datasets the file already links (data key absent, ``dataSources`` entry with a
file) keep their links. The bytes equal those the web app writes.

>>> from flowmapper_org import extract_project
>>> r = extract_project("map.json")                       # doctest: +SKIP
>>> r.project_file, r.data_files                          # doctest: +SKIP
"""
from __future__ import annotations

import copy
import datetime as _dt
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Union

from . import linked as _linked
from .data import CSVTableError, js_json_stringify, parse_csv_table
from .project import (DEFAULT_PROJECT_NAME, TOP_ORDER, ProjectFormatError, extracted_file_text,
                      normalize_project_data, project_file_stem)

__all__ = ["extract_project", "ExtractResult", "plan_file_extraction", "file_extraction_files",
           "file_extraction_names", "linked_project_from_file", "extraction_file", "LINKED_PROJECT_SUFFIX",
           "EXTRACT_ORDER", "EXTRACT_SUFFIX"]

PathLike = Union[str, Path]

#: ProjectFiles.js:EXTRACT_ORDER
EXTRACT_ORDER = ["flowData", "pointData", "choroplethMapData", "selfDesignedBaseMapData", "refData"]
#: ProjectFiles.js:EXTRACT_SUFFIX
EXTRACT_SUFFIX = {"flowData": "_flows.csv", "pointData": "_nodes.csv", "choroplethMapData": "_region_attributes.csv",
                  "selfDesignedBaseMapData": "_regions.geojson", "refData": "_references.geojson"}
#: ProjectFiles.js:LINKED_PROJECT_SUFFIX - keeps <stem>_linked.json from replacing <stem>.json
LINKED_PROJECT_SUFFIX = "_linked"


def _today() -> str:
    """``getDate()``: today as MM/DD/YYYY (local time)."""
    return _dt.date.today().strftime("%m/%d/%Y")


def _is_project_object(obj: Any) -> bool:
    """JS: LoadProject.js:isProjectObject (truthy settings blocks)."""
    from .project import _truthy
    return isinstance(obj, dict) and all(_truthy(obj.get(k)) for k in
                                         ("onlineBaseMapSettings", "pointMapFileSettings", "flowMapFileSettings"))


def extraction_file(key: str, value: Any, stem: str) -> Dict[str, Any]:
    """One extracted data file: ``{"key", "name", "text", "source"}``.

    ``source`` is the ``dataSources`` entry without ``modified`` (added once the file
    is written). For a table, ``rows``/``columns`` are what FlowMapper's CSV reader
    gets back from the text (it drops rows whose cells are all blank).

    JS: ProjectFiles.js:extractionFile
    """
    name = stem + EXTRACT_SUFFIX[key]
    text = extracted_file_text(key, value)
    size = len(text.encode("utf-8"))
    if key in ("flowData", "pointData", "choroplethMapData"):
        from .data import records
        import pandas as pd
        rows = records(value) if isinstance(value, pd.DataFrame) else list(value)
        try:
            back, cols = parse_csv_table(text, "data", [])
            n, columns = len(back), list(cols)
        except CSVTableError:   # parseCSVTable returned nothing: the table's own count and columns
            n = len(rows)
            columns = _linked.data_fingerprint(key, rows).get("columns", [])
            if isinstance(value, pd.DataFrame) and not rows:
                columns = [str(c) for c in value.columns]
        source = {"file": name, "format": "csv", "size": size, "rows": n, "columns": columns}
    else:
        feats = value.get("features") if isinstance(value, dict) else None
        source = {"file": name, "format": "geojson", "size": size,
                  "features": len(feats) if isinstance(feats, list) else 0}
    return {"key": key, "name": name, "text": text, "source": source}


def plan_file_extraction(project: dict, file_name: Optional[str]) -> Dict[str, Any]:
    """What the tool does with a parsed project file.

    Returns ``{"project", "fileName", "stem", "tables", "kept", "notes"}``: the tables
    stored inside (after the loader's checks, on a copy), the keys whose links are
    kept, and the loader's notes about skipped parts.

    JS: ProjectFiles.js:planFileExtraction
    """
    cp = copy.deepcopy(project)
    notes = normalize_project_data(cp) or []
    declared = project.get("dataSources") if isinstance(project.get("dataSources"), dict) else {}
    tables: Dict[str, Any] = {}
    kept: List[str] = []
    from .project import _truthy
    for key in EXTRACT_ORDER:
        if _truthy(cp.get(key)):
            tables[key] = cp[key]
        elif project.get(key) is None and _truthy(declared.get(key)) and _linked.is_linkable(declared.get(key)):
            kept.append(key)
    notes = [n for n in notes if "flows but no nodes" not in n]
    import re
    base = re.sub(r"\.json$", "", str(file_name or ""), flags=re.I)
    name = project.get("projectName")
    stem = project_file_stem(base or (name if _truthy(name) else None) or DEFAULT_PROJECT_NAME)
    return {"project": project, "fileName": file_name, "stem": stem, "tables": tables, "kept": kept, "notes": notes}


def file_extraction_files(job: Dict[str, Any], stem: str) -> List[Dict[str, Any]]:
    """The data files of the plan for ``stem``.

    JS: ProjectFiles.js:fileExtractionFiles
    """
    return [extraction_file(k, job["tables"][k], stem) for k in EXTRACT_ORDER if k in job["tables"]]


def file_extraction_names(job: Dict[str, Any]) -> Callable[[str], List[str]]:
    """``stem -> [<stem>_linked.json, data file names...]`` (the set checked for conflicts).

    JS: ProjectFiles.js:fileExtractionNames
    """
    def names(stem: str) -> List[str]:
        return [stem + LINKED_PROJECT_SUFFIX + ".json"] + [stem + EXTRACT_SUFFIX[k] for k in EXTRACT_ORDER
                                                          if k in job["tables"]]
    return names


def linked_project_from_file(job: Dict[str, Any], files: List[Dict[str, Any]], *,
                             date: Optional[str] = None, app_version: Optional[str] = None) -> dict:
    """The linked project: the file's own settings blocks unchanged (no migrations), the
    extracted tables replaced by links, links the file already had kept.

    Keys in ``TOP_ORDER``, then the file's other keys in their original order.
    ``date`` defaults to today, ``app_version`` to ``"python-<version>"``.

    JS: ProjectFiles.js:linkedProjectFromFile, PROJECT_TOP_ORDER
    """
    from .tools._js import js_object_keys, js_trim
    src = job["project"]
    declared = src.get("dataSources") if isinstance(src.get("dataSources"), dict) else {}
    sources: dict = {}
    by_key = {f["key"]: f for f in files}
    for key in EXTRACT_ORDER:
        if key in by_key:
            sources[key] = by_key[key]["source"]
        elif key in job["kept"]:
            sources[key] = copy.deepcopy(declared[key])
    # entries for keys this version does not know are kept as they are
    for key in js_object_keys(declared):
        if key not in EXTRACT_ORDER:
            sources[key] = copy.deepcopy(declared[key])
    name = js_trim(src["projectName"]) if isinstance(src.get("projectName"), str) else ""
    head: dict = {
        "projectName": name if (name and name != "test project") else job["stem"],
        "date": date if date is not None else _today(),
        "formatVersion": _linked.FORMAT_VERSION,
        "projectType": _linked.LINKED,
        "appVersion": app_version if app_version is not None else _linked.APP_VERSION,
    }
    if sources:
        head["dataSources"] = sources
    out: dict = {}
    for k in TOP_ORDER:
        if k in head:
            out[k] = head[k]
        elif k not in EXTRACT_ORDER and k in src:
            out[k] = src[k]
    for k in js_object_keys(src):
        if k not in out and k not in head and k not in EXTRACT_ORDER:
            out[k] = src[k]
    return out


@dataclass
class ExtractResult:
    """What :func:`extract_project` did.

    Attributes
    ----------
    project_file : Path or None
        The linked project written (``<stem>_linked.json``); None when there was
        nothing to extract.
    data_files : list of Path
        The data files written, in ``EXTRACT_ORDER``.
    kept : list of str
        Data keys whose existing links were copied unchanged.
    notes : list of str
        The loader's notes about parts of the file that were skipped, and other remarks.
    stem : str
        The ``<stem>`` used (``<stem>_N`` after ``on_exists="rename"``).
    project : dict or None
        The linked project object written.
    """
    project_file: Optional[Path]
    data_files: List[Path] = field(default_factory=list)
    kept: List[str] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)
    stem: str = ""
    project: Optional[dict] = None

    @property
    def written(self) -> List[Path]:
        """Every file written: the data files, then the linked project."""
        return list(self.data_files) + ([self.project_file] if self.project_file else [])


def extract_project(path: PathLike, folder: Optional[PathLike] = None, *, on_exists: str = "error") -> ExtractResult:
    """Convert a project file into data files plus a linked project (FlowMapper.org's
    *File > Project > Extract data files...*).

    The tables stored inside ``path`` (after the loader's checks: non-table values
    and empty rows dropped, TopoJSON regions converted, features without geometry
    dropped) are written as ``<stem>_flows.csv`` ... ``<stem>_references.geojson``,
    and ``<stem>_linked.json`` links to them; ``<stem>`` is the file's name without
    ``.json``, made safe like FlowMapper's project file names. Datasets the file
    already links keep their links (copied unchanged: keep the new project where
    those paths still work). ``path`` is never changed.

    Parameters
    ----------
    path
        The project file (.json).
    folder
        Where to write (created if needed); default: the project file's folder.
    on_exists
        When ``<stem>_linked.json`` or one of the data files already exists in
        ``folder``: ``"error"`` (default, :class:`FileExistsError` naming them),
        ``"replace"`` (overwrite them), or ``"rename"`` (the whole set takes the next
        free ``<stem>_N``: ``<stem>_N_flows.csv``..., ``<stem>_N_linked.json``).

    Returns
    -------
    ExtractResult
        ``project_file`` is None (and nothing is written) when the file holds no
        tables ("There is nothing to extract", in :attr:`ExtractResult.notes`).

    Raises
    ------
    ProjectFormatError
        The file is not a FlowMapper project file (nothing is written).

    JS: ProjectFiles.js:startFileExtraction, writeExtractionFolder, nextFreeStem, attempt, LINKED_PROJECT_SUFFIX
    """
    if on_exists not in ("error", "replace", "rename"):
        raise ValueError("on_exists must be 'error', 'replace' or 'rename'")
    path = Path(path)
    text = path.read_bytes().decode("utf-8-sig", errors="replace")
    try:
        project = json.loads(text)
    except ValueError:
        project = None
    if not _is_project_object(project):
        raise ProjectFormatError(f"{path.name} is not a FlowMapper project file. Choose a project file (.json) "
                                 "saved by FlowMapper.")
    job = plan_file_extraction(project, path.name)
    out_dir = Path(folder) if folder is not None else path.absolute().parent
    notes = list(job["notes"])
    if not job["tables"]:
        if job["kept"]:
            what = ", ".join(", ".join(_linked.entry_paths(project["dataSources"][k]) or
                                       [str(project["dataSources"][k].get("library"))]) for k in job["kept"])
            notes.append(f"There is nothing to extract. This project is already linked: its data are in {what}.")
        else:
            notes.append("There is nothing to extract. The project file holds no data tables.")
        return ExtractResult(None, [], list(job["kept"]), notes, job["stem"], None)

    names_for = file_extraction_names(job)

    def existing(stem: str) -> List[Path]:
        return [out_dir / n for n in names_for(stem) if (out_dir / n).exists()]
    stem = job["stem"]
    clash = existing(stem)
    if clash and on_exists == "error":
        n = 2
        while existing(f"{stem}_{n}"):
            n += 1
        e = FileExistsError("These files already exist: " + ", ".join(c.as_posix() for c in clash) +
                            ". Use on_exists='replace' to overwrite them, or 'rename' to write the project and its "
                            f"data files as {stem}_{n}.")
        e.filenames = [c.as_posix() for c in clash]  # type: ignore[attr-defined]
        raise e
    if clash and on_exists == "rename":
        n = 2
        while existing(f"{stem}_{n}"):
            n += 1
        stem = f"{stem}_{n}"

    out_dir.mkdir(parents=True, exist_ok=True)
    files = file_extraction_files(job, stem)
    written: List[Path] = []
    for f in files:
        target = out_dir / f["name"]
        target.write_bytes(f["text"].encode("utf-8"))
        f["source"]["modified"] = _linked.file_stamp(target)["modified"]
        written.append(target)
    linked = linked_project_from_file(job, files)
    pfile = out_dir / (stem + LINKED_PROJECT_SUFFIX + ".json")
    pfile.write_bytes(js_json_stringify(linked, indent=2).encode("utf-8"))
    if job["kept"] and out_dir.absolute() != path.absolute().parent:
        notes.append("The links to " + ", ".join(job["kept"]) + " were copied unchanged; they are relative to "
                     f"{path.absolute().parent}, so keep the new project where those files can be found.")
    return ExtractResult(pfile, written, list(job["kept"]), notes, stem, linked)
