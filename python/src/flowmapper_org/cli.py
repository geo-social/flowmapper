"""``flowmapper-org`` command line.

::

    flowmapper-org render projectfile.json -o map.png [--width 1200 --height 800 --dpi 96]
    flowmapper-org info projectfile.json
    flowmapper-org convert --nodes nodes.csv --flows flows.csv [--regions states.geojson] [--linked] -o projectfile.json
    flowmapper-org bundle projectfile.json -o out.json --embed | --link [--on-exists error|replace|rename]
    flowmapper-org check projectfile.json [--search DIR ...]
    flowmapper-org extract projectfile.json [--out DIR] [--on-exists error|replace|rename]
    flowmapper-org measures projectfile.json -o node_measures.csv
    flowmapper-org tools matrix-to-list matrix.csv -o flow_list.csv
    flowmapper-org tools coords-to-nodes flows_xy.csv --nodes-out nodes.csv --flows-out flows.csv
    flowmapper-org tools centroids regions.geojson -o centroids.csv
    flowmapper-org tools normalize flows.csv --model gravity_doubly --nodes nodes.csv -o normalized.csv
    flowmapper-org tools pairs flows.csv -o pairs.csv
    flowmapper-org tools network-measures flows.csv -o nodemeasures.csv
    flowmapper-org tools communities projectfile.json --project-out regions_project.json
    flowmapper-org --version

Every command mirrors a FlowMapper.org feature: ``render`` the map export,
``convert`` loading files and saving a project, ``bundle`` *Save Project (data
included)* / *Save Project (linked to data files)*, ``check`` the missing-files
check of a linked project, ``extract`` *File > Project > Extract data files...*, ``measures`` the node measures
calculated from flows, ``tools`` the Tools menu (with the same options as the
web tools).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, List, Optional, Sequence

from ._version import FLOWMAPPER_WEB_VERSION, __version__

__all__ = ["main", "build_parser"]


def _write_text(path: Optional[str], text: str) -> None:
    if path in (None, "-"):
        sys.stdout.write(text)
        if not text.endswith("\n"):
            sys.stdout.write("\n")
        return
    Path(path).write_text(text, encoding="utf-8", newline="")


def _write_frame(path: Optional[str], df) -> None:
    from .data import to_csv_string
    _write_text(path, to_csv_string(df))


def _load(path: str, search: Optional[Sequence[str]] = None, missing: str = "warn"):
    from .project import Project
    return Project.load(path, search=search or None, missing=missing)


def _flow_style_arg(v: str) -> str:
    """``--flow-style``: FlowMapper's value, or a style name / short name (also the former names)."""
    from .geometry import resolve_flow_style
    return resolve_flow_style(v)


def _flow_type_settings(p, a: argparse.Namespace) -> None:
    """``--flow-type``, ``--line-layout``, ``--line-style``, ``--color-by``, ``--legend-share``: settings of the project."""
    fs = p.flow_settings
    for key, v in (("flowDirection", a.flow_type), ("flowLayout", a.line_layout), ("lineStyle", a.line_style),
                   ("flowColorBy", a.color_by)):
        if v is not None:
            fs[key] = v
    if a.legend_share is not None:
        fs["legendShare"] = a.legend_share
    if a.arrange:
        from .flow_layout import arrange_flows
        arrange_flows(p, a.projection)


def _add_flow_type_args(parser: argparse.ArgumentParser) -> None:
    from .flow_layout import LINE_LAYOUTS
    from .flow_types import FLOW_TYPES
    from .geometry import LINE_STYLES
    g = parser.add_argument_group("flow type")
    g.add_argument("--flow-type", choices=list(FLOW_TYPES), help="directed (one line per row), undirected (one line per "
                   "pair, both directions added) or net (the difference, toward the larger receiver)")
    g.add_argument("--line-layout", choices=list(LINE_LAYOUTS), help="curves of undirected and net flows")
    g.add_argument("--line-style", choices=list(LINE_STYLES), help="undirected flows: tapered ends or a plain line")
    g.add_argument("--color-by", choices=["volume", "imbalance"], help="colors of undirected flows")
    g.add_argument("--legend-share", action=argparse.BooleanOptionalAction, default=None,
                   help="how many flows are shown, and their share of the total, in the legend")
    g.add_argument("--arrange", action="store_true", help="arrange up to 500 lines (automatic only up to 200)")


def _print_notices(notes: Sequence[str], prefix: str = "Notice") -> None:
    for n in notes:
        print(f"{prefix}: {n}", file=sys.stderr)


def source_report(p) -> List[dict]:
    """One row per data source: key, dataset, file, status, path, notes (``info``/``check``)."""
    from .linked import KEY_INFO, is_library, main_path
    rows = []
    for key, src in p.sources.items():
        if not isinstance(src, dict):
            continue
        st = dict(p.source_status.get(key) or {})
        name = (f"built-in region set {src['library']}" if is_library(src) else (main_path(src) or "?"))
        status = st.get("status")
        if status is None:
            status = "missing" if any(k == key for k, _ in p.missing_sources) else "found"
        rows.append({"key": key, "dataset": KEY_INFO.get(key, {}).get("what", key), "file": st.get("file") or name,
                     "status": status, "path": st.get("path") or (None if is_library(src) else name),
                     "notes": list(st.get("notes") or [])})
    return rows


# ---------------------------------------------------------------------------- render
def cmd_render(a: argparse.Namespace) -> int:
    _old_command("render", "flowmapper-org map projectfile.json -o map.png")
    import matplotlib
    matplotlib.use("Agg", force=False)
    from .render.export import save_map
    from .render.export import format_from_path
    p = _load(a.project)
    if a.top_flows is not None:
        p.flow_settings["numTopFlows"] = a.top_flows
    _flow_type_settings(p, a)
    out = a.output or str(Path(a.project).with_suffix("." + (a.format or "png")))
    fmt = format_from_path(out, a.format)
    kw: dict = dict(width=a.width, height=a.height, dpi=a.dpi)
    if a.extent:
        kw["extent"] = a.extent
    if a.scale:
        kw["scale"] = a.scale
    if a.projection:
        kw["projection"] = a.projection
    if a.dark is not None:
        kw["dark"] = a.dark
    if a.no_legend:
        kw["legend"] = False
    if a.no_title:
        kw["title"] = False
    if a.title is not None:
        kw["title"] = a.title
    if a.drawing_order:
        kw["drawing_order"] = a.drawing_order
    if a.basemap:
        kw["basemap"] = a.basemap
    if a.north_arrow:
        kw["north_arrow"] = True
    if a.projection_label:
        kw["projection_label"] = True
    if a.no_scale_bar:
        kw["scale_bar"] = False
    if a.fit:
        kw["fit"] = a.fit
    path = save_map(p, out, fmt, **kw)
    print(f"Map written to {path}")
    return 0


# ---------------------------------------------------------------------------- map, options, templates
def _setting(text: str) -> tuple:
    """``name=value`` of ``--set``. The value is read as JSON when it is JSON, otherwise as text."""
    name, eq, value = text.partition("=")
    if not eq or "." not in name:
        raise argparse.ArgumentTypeError(f"{text!r}: write SECTION.NAME=VALUE, for example flows.top=150 or flows.style=\"swept arrow\"")
    def read(v: str):
        v = v.strip()
        try:
            return json.loads(v)
        except ValueError:
            pass
        if v[:1] == "[" and v[-1:] == "]":   # some shells remove the quotes: [#ffffff, #000000]
            return [read(x) for x in v[1:-1].split(",")]
        return {"true": True, "false": False, "none": None}.get(v.lower(), v)
    return name.strip(), read(value)


def cmd_map(a: argparse.Namespace) -> int:
    """Make a map from tables, a project file or a specification."""
    import warnings

    from .flowmap import FlowMap
    spec = dict(a.set or ())
    # names of columns are needed to read the tables; the other settings come after the template
    data = {k: getattr(a, k) for k in ("nodes", "regions", "region_table", "labels") if getattr(a, k)}
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        if str(a.input).lower().endswith(".json"):
            m = FlowMap.load(a.input, search=a.search)
            if data:
                m = m.with_data(**data)
        else:
            m = FlowMap(a.input, data.pop("nodes", None), **data, **{k.replace(".", "_"): v for k, v in spec.items()
                                                                     if k in _COLUMN_SETTINGS})
        extra = json.loads(Path(a.spec).read_text(encoding="utf-8-sig")) if a.spec else {}
        for k in ("$schema", "data"):
            extra.pop(k, None)
        if a.template:
            extra["template"] = a.template
        if extra:
            m.update(extra)
        if spec:
            m.update(spec)
        outputs = a.output or [str(Path(a.input).with_suffix(".html"))]
        for o in outputs:
            out = m.save(o, **({"linked": True} if a.linked and str(o).lower().endswith(".json") else {}))
            print(f"Written: {out}")
    for n in dict.fromkeys([*m.notices, *(str(w.message) for w in caught)]):
        print("Note: " + n.replace("\u2212", "-"), file=sys.stderr)
    return 0


_COLUMN_SETTINGS = ("flows.origin", "flows.destination", "flows.value", "nodes.id", "nodes.longitude", "nodes.latitude")


def _print_rows(rows, columns) -> None:
    import textwrap
    for r in rows:
        print(r[columns[0]])
        for c in columns[1:]:
            v = r[c]
            if v in (None, ""):
                continue
            v = v if isinstance(v, str) else json.dumps(v)
            print(textwrap.fill(v if c == "description" else f"{c}: {v}", 110, initial_indent="    ", subsequent_indent="        "))


def cmd_options(a: argparse.Namespace) -> int:
    from .spec import describe, json_schema, options
    if a.schema:
        print(json.dumps(json_schema(), indent=2))
        return 0
    options(a.section)   # says what was meant when there is no such setting
    _print_rows(describe(a.section), ("name", "description", "values", "default"))
    return 0


def cmd_templates(a: argparse.Namespace) -> int:
    from .flowmap import json_text
    from .templates import list_templates, load_template
    if a.name:
        t = load_template(a.name)
        if a.output:
            print(f"Written: {t.save(a.output)}")
        else:
            print(json_text(t.to_spec()))
        return 0
    _print_rows(list_templates().to_dict("records"), ("name", "description", "tags"))
    return 0


def _old_command(old: str, new: str) -> None:
    print(f"Note: '{old}' is an old command and will be removed in version 2.0. Use: {new}", file=sys.stderr)


# ---------------------------------------------------------------------------- info
def project_info(p) -> dict:
    """Layers, counts, key settings and notices of a project (``flowmapper-org info``)."""
    from .measures import MapDataError, prepare_map_data
    from .projections import PROJECTIONS
    info: dict = {"name": p.name, "date": p.date, "layers": {}, "settings": {}, "notices": []}
    info["project_type"] = p.project_type
    if p.sources:
        info["sources"] = source_report(p)
    if p.missing_sources:
        from .linked import is_library, main_path
        info["missing"] = [(p.source_status.get(k) or {}).get("file") or main_path(s)
                           or (f"built-in region set {s.get('library')}" if is_library(s) else k)
                           for k, s in p.missing_sources]
    info["notices"].extend(p.load_notices)
    feats = []
    if p.regions is not None:
        from .render.layers import region_features
        feats = region_features(p.regions)
        info["layers"]["regions"] = {"features": len(feats)}
        if p.region_table is not None:
            info["layers"]["regions"]["table_rows"] = len(p.region_table)
    if p.nodes is not None:
        info["layers"]["nodes"] = {"rows": len(p.nodes), "columns": list(map(str, p.nodes.columns))}
    if p.flows is not None:
        info["layers"]["flows"] = {"rows": len(p.flows), "columns": list(map(str, p.flows.columns))}
    if p.references:
        info["layers"]["references"] = {"features": len(p.references.get("features") or [])}
    bs, rs, rj, ns, fs = p.basemap_settings, p.region_settings, p.region_join, p.node_settings, p.flow_settings
    proj = bs.str("projection")
    info["settings"]["map"] = {"projection": proj, "projection_label": PROJECTIONS[proj].label if proj in PROJECTIONS else "?",
                               "basemap": bs.str("baseMap"), "title": bs.str("title") if bs.bool("ifAddTitle") else None}
    if p.regions is not None:
        info["settings"]["regions"] = {"map_attribute": rs.bool("ifMapRegionAttribute"), "join": rj.saved(),
                                       "method": rs.get("cfMethod"), "scheme": rs.get("clrScheme"),
                                       "classes": rs.get("clsNum")}
    info["settings"]["nodes"] = {k: ns.get(k) for k in ("id", "X", "Y", "volume", "ifMapAttribute", "cfMethod",
                                                         "clrScheme", "radiusMin", "radiusMax")}
    info["settings"]["flows"] = {k: fs.get(k) for k in ("origin", "destination", "volume", "flowStyleName",
                                                         "cfMethod", "clrScheme", "numTopFlows", "widthMin",
                                                         "widthMax")}
    if fs.str("flowDirection", "directed") != "directed":
        info["settings"]["flows"].update({k: fs.get(k) for k in ("flowDirection", "flowLayout", "lineStyle",
                                                                 "flowColorBy")})
    sym = fs.get("symbology")
    if isinstance(sym, dict) and sym.get("bundle"):
        info["settings"]["flows"]["bundle"] = True
    vs = p.view_settings
    info["settings"]["view"] = {k: vs.get(k) for k in ("drawingOrder", "darkMode", "legendVisibility") if vs.is_set(k)}
    if p.nodes is not None:
        try:
            md = prepare_map_data(p)
            info["map"] = {"drawn_nodes": len(md.node_ids), "shown_nodes": int(sum(md.node_visible)),
                           "selected_flows": int(len(md.flows)), "displayed_flows": int(len(md.displayed_flows)),
                           "threshold": md.threshold}
            info["notices"].extend(md.notices)
        except MapDataError as e:
            info["notices"].append(str(e))
    if feats:
        try:
            from .regions import join_project
            jr = join_project(p)
            if jr.map_attribute:
                info["map"] = dict(info.get("map", {}), regions_joined=jr.num_joint, regions_not_joined=jr.num_disjoint)
        except Exception as e:  # noqa: BLE001
            info["notices"].append(f"Region join: {e}")
    return info


def cmd_info(a: argparse.Namespace) -> int:
    p = _load(a.project, a.search)
    info = project_info(p)
    if a.json:
        print(json.dumps(info, indent=2, default=str))
        return 0
    print(f"Project: {info['name']} ({info['date']}), {info['project_type']} project")
    if info.get("sources"):
        print("Data sources:")
        for r in info["sources"]:
            where = f" -> {r['path']}" if r["path"] and r["status"] in ("found", "changed") else ""
            print(f"  {r['dataset']}: {r['file']} [{r['status']}]{where}")
    for f in info.get("missing", []):
        print(f"Missing: {f}")
    print("Layers:")
    for k, v in info["layers"].items():
        cnt = v.get("rows", v.get("features"))
        extra = f", columns: {', '.join(v['columns'])}" if "columns" in v else ""
        print(f"  {k}: {cnt}{extra}")
    if not info["layers"]:
        print("  (none)")
    for blk, vals in info["settings"].items():
        shown = ", ".join(f"{k}={v}" for k, v in vals.items() if v not in (None, "", {}))
        print(f"{blk.capitalize()}: {shown}")
    if "map" in info:
        print("Map: " + ", ".join(f"{k}={v}" for k, v in info["map"].items()))
    for n in info["notices"]:
        print(f"Notice: {n}")
    return 0


# ---------------------------------------------------------------------------- convert
def cmd_convert(a: argparse.Namespace) -> int:
    _old_command("convert", "flowmapper-org map flows.csv --nodes nodes.csv -o map.json")
    from .project import Project
    p = Project.from_data(a.nodes, a.flows, node_id=a.id, x=a.x, y=a.y, node_value=a.node_value,
                          origin=a.origin, destination=a.destination, volume=a.volume, regions=a.regions or None,
                          region_table=a.region_table, references=a.references or None,
                          name=a.name or "flowmapper project", guess_fields=not a.no_guess)
    regions = p.regions
    if a.top_flows is not None:
        p.flow_settings["numTopFlows"] = a.top_flows
    if a.flow_style:
        p.flow_settings["flowStyleName"] = a.flow_style
    if a.projection:
        p.basemap_settings["projection"] = a.projection
    _flow_type_settings(p, a)
    if a.title:
        p.basemap_settings["title"] = a.title
        p.basemap_settings["ifAddTitle"] = True
    if regions is not None:
        rj, rs = p.region_join, p.region_settings
        csv_id, geo_id = a.region_csv_id, a.region_geo_id
        if p.region_table is not None and not (csv_id and geo_id):
            from .tools.fields import guess_region_join
            g = guess_region_join(p.region_table, regions)
            if g:
                csv_id = csv_id or g[0]
                geo_id = geo_id or g[1]
        if a.region_value:
            if p.region_table is None:
                rs["attrSource"] = "polygon"
            rj["value"] = a.region_value
            rs["ifMapRegionAttribute"] = True
        if csv_id:
            rj["CSVId"] = csv_id
        if geo_id:
            rj["geoId"] = geo_id
    for k, v in (("id", p.node_settings.get("id")), ("X", p.node_settings.get("X")), ("Y", p.node_settings.get("Y"))):
        if p.nodes is not None and not v:
            print(f"Warning: could not guess the node {k} field; set it with --{k.lower()}.", file=sys.stderr)
    if p.flows is not None and not all(p.flow_settings.get(k) for k in ("origin", "destination", "volume")):
        print("Warning: could not guess all flow fields; set --origin/--destination/--volume.", file=sys.stderr)
    out = p.save(a.output, data="linked" if a.linked else "embedded")
    _print_notices(p.save_notices)
    ns, fs = p.node_settings, p.flow_settings
    kind = "linked" if a.linked else "self-contained"
    print(f"Project ({kind}) written to {out} (nodes: id={ns.get('id')}, x={ns.get('X')}, y={ns.get('Y')}; "
          f"flows: origin={fs.get('origin')}, destination={fs.get('destination')}, volume={fs.get('volume')})")
    return 0


# ---------------------------------------------------------------------------- bundle / check
def cmd_bundle(a: argparse.Namespace) -> int:
    """Re-save a project as self-contained (``--embed``) or linked (``--link``)."""
    if a.embed:
        p = _load(a.project, a.search, missing="error")
        p.embed()
        out = p.save(a.output, data="embedded")
        _print_notices(p.save_notices)
        print(f"Self-contained project written to {out}")
        return 0
    p = _load(a.project, a.search)
    _print_notices(p.load_notices)
    out = Path(a.output)
    if a.no_extract:
        p.link(out.parent, write_tables=False)
        out = p.save(out, data="linked")
    elif a.data_dir:
        # data files in another folder, still named after the project file
        name = out.name
        stem = name[:-5] if name.lower().endswith(".json") else name
        final, _ = p._extract(Path(a.data_dir), stem, a.on_exists, out.absolute().parent)
        out = p.save(out.with_name(final + (name[len(stem):] or ".json")), data="linked")
    else:
        out = p.save(out, data="linked", extract=True, on_exists=a.on_exists)
    for w in p.extracted_files:
        print(f"Data written to {w}")
    _print_notices(p.save_notices)
    print(f"Linked project written to {out}")
    return 0


def cmd_extract(a: argparse.Namespace) -> int:
    """Write the tables stored in a project file as data files plus ``<stem>_linked.json``."""
    from .extract import extract_project
    try:
        r = extract_project(a.project, a.out, on_exists=a.on_exists)
    except FileExistsError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    _print_notices(r.notes)
    if r.project_file is None:
        return 0
    for w in r.data_files:
        print(f"Data written to {w}")
    for k in r.kept:
        print(f"Kept the link to the existing data file(s) of {k}")
    print(f"Linked project written to {r.project_file}")
    return 0


def cmd_check(a: argparse.Namespace) -> int:
    """Report found / missing / changed data files of a project (exit code 1 when any is missing)."""
    p = _load(a.project, a.search)
    rows = source_report(p)
    if a.json:
        print(json.dumps({"project_type": p.project_type, "sources": rows, "notices": p.load_notices},
                         indent=2, default=str))
    else:
        print(f"{a.project}: {p.project_type} project")
        if not rows:
            print("  no data sources (all data are stored inside the project file)")
        for r in rows:
            where = f" -> {r['path']}" if r["path"] and r["status"] in ("found", "changed") else ""
            print(f"  {r['status']:<10} {r['dataset']}: {r['file']}{where}")
            for n in r["notes"]:
                print(f"             {n}")
        for n in p.load_notices:
            if not any(n in r["notes"] for r in rows):
                print(f"Notice: {n}")
    return 1 if p.missing_sources else 0


# ---------------------------------------------------------------------------- measures
def cmd_measures(a: argparse.Namespace) -> int:
    from .measures import node_measures
    if a.project:
        p = _load(a.project)
        fs, ns = p.flow_settings, p.node_settings
        if p.flows is None:
            print("The project has no flows.", file=sys.stderr)
            return 2
        df = node_measures(p.flows, fs.get("origin"), fs.get("destination"), fs.get("volume"),
                           nodes=p.nodes if (p.nodes is not None and not a.from_flows) else None,
                           id_field=ns.get("id"))
    else:
        if not a.flows:
            print("Give a project or --flows FLOWS.csv", file=sys.stderr)
            return 2
        from .data import read_csv
        flows = read_csv(a.flows)
        cols = list(flows.columns)
        df = node_measures(flows, a.origin or cols[0], a.destination or cols[1], a.volume or cols[2])
    _write_frame(a.output, df)
    return 0


# ---------------------------------------------------------------------------- tools
def cmd_matrix(a: argparse.Namespace) -> int:
    from .tools.matrix import convert_flow_matrix_to_flow_list
    _write_text(a.output, convert_flow_matrix_to_flow_list(Path(a.matrix), a.orientation))
    return 0


def cmd_coords(a: argparse.Namespace) -> int:
    from .data import read_csv
    from .tools.coords import convert_flow_coordinates_to_nodes
    rows = read_csv(a.flows)
    cols = None
    if any((a.ox, a.oy, a.dx, a.dy, a.vol)):
        from .tools.coords import guess_flow_coord_columns
        from .tools._js import table_columns, table_rows
        cols = guess_flow_coord_columns(table_columns(rows), table_rows(rows))
        for k in ("ox", "oy", "dx", "dy", "vol"):
            if getattr(a, k):
                cols[k] = getattr(a, k)
    res = convert_flow_coordinates_to_nodes(rows, cols, precision=a.precision, aggregate=not a.no_aggregate)
    print(res.summary(), file=sys.stderr)
    _write_text(a.nodes_out, res.nodes_csv())
    _write_text(a.flows_out, res.flows_csv())
    return 0 if res.flows else 1


def cmd_pairs(a: argparse.Namespace) -> int:
    """Undirected and net flows of a flow table."""
    from .data import read_csv
    from .flow_types import pair_table
    flows = read_csv(a.flows)
    cols = [a.origin, a.destination, a.volume]
    if not all(cols):
        from .tools.fields import guess_flow_fields
        g = guess_flow_fields(flows) or {}
        cols = [v or g.get(k) for v, k in zip(cols, ("origin", "destination", "volume"))]
        if not all(cols):
            raise ValueError("could not guess the flow fields; set --origin, --destination and --volume")
    _write_frame(a.output, pair_table(flows, *cols, pair_rows=a.pair_rows))
    return 0


def cmd_centroids(a: argparse.Namespace) -> int:
    from .tools.centroids import generate_centroids_csv
    _write_text(a.output, generate_centroids_csv(Path(a.regions), a.projection, js_compat=a.js_compat))
    return 0


def cmd_normalize(a: argparse.Namespace) -> int:
    from .data import read_csv
    if a.legacy or a.all_rows:   # the servlet of FlowMapper.org up to 2.3
        if a.model != "flow_adjusted" or a.nodes or a.include_zero:
            print("--legacy and --all-rows only work with the flow_adjusted model.", file=sys.stderr)
            return 2
        from .tools.normalize import modularity_flows, normalize_flows_csv
        if a.origin or a.destination or a.volume:
            _write_frame(a.output, modularity_flows(read_csv(a.flows), a.origin, a.destination, a.volume))
        else:
            _write_text(a.output, normalize_flows_csv(Path(a.flows), skip_first_record=not a.all_rows))
        return 0
    from .tools.expectation import columns_to_csv, normalize_flows
    df = normalize_flows(read_csv(a.flows), a.origin, a.destination, a.volume, model=a.model,
                         nodes=read_csv(a.nodes) if a.nodes else None, node_id=a.node_id, x=a.x, y=a.y, size=a.size,
                         deterrence=a.deterrence, bins=a.bins, include_zero=a.include_zero)
    _write_text(a.output, columns_to_csv(df))
    s = df.attrs["stats"]
    fitted = "".join(f", {k} = {s[k]:.4g}" for k in ("beta", "alpha", "gamma") if k in s)
    print(f"{s['model']}: {s['pairs']} flows between {s['nodes']} places{fitted}, CPC = {s['cpc']:.3f}", file=sys.stderr)
    if not s.get("converged", True):
        print("The fit did not converge; use the results with care.", file=sys.stderr)
    if s["missing_nodes"]:
        print(f"{s['missing_nodes']} places have no usable node row; {s['missing_rows']} of their flows were left out.",
              file=sys.stderr)
    return 0


def cmd_network(a: argparse.Namespace) -> int:
    if a.legacy:
        from .tools.network import node_measures_csv
        _write_text(a.output, node_measures_csv(Path(a.flows)))
        return 0
    from .data import read_csv
    from .tools.expectation import columns_to_csv
    from .tools.network import network_node_measures
    _write_text(a.output, columns_to_csv(network_node_measures(read_csv(a.flows), a.origin, a.destination, a.volume)))
    return 0


def cmd_communities(a: argparse.Namespace) -> int:
    from .community import detect_communities
    p = _load(a.project)
    res = detect_communities(p, method=a.method, resolution=a.resolution, runs=a.runs, seed=a.seed, theta=a.theta,
                             min_size=a.min_size, size_field=a.size_field, boundary=a.boundary,
                             polygon_field=a.polygon_field, placement=a.placement)
    print(res.summary())
    wrote = False
    if a.membership:
        _write_frame(a.membership, res.membership)
        wrote = True
    if a.region_nodes:
        _write_frame(a.region_nodes, res.region_nodes)
        wrote = True
    if a.region_flows:
        _write_frame(a.region_flows, res.region_flows)
        wrote = True
    if a.regions_out:
        Path(a.regions_out).write_text(json.dumps(res.regions), encoding="utf-8")
        wrote = True
    if a.project_out:
        res.to_project().save(a.project_out)
        wrote = True
    if not wrote:
        _write_frame("-", res.membership)
    return 0


# ---------------------------------------------------------------------------- parser
def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="flowmapper-org", description="Flow maps from the command line, the same as on FlowMapper.org.")
    ap.add_argument("--version", action="version",
                    version=f"flowmapper.org {__version__} (FlowMapper.org {FLOWMAPPER_WEB_VERSION})")
    sub = ap.add_subparsers(dest="command", metavar="COMMAND")

    q = sub.add_parser("map", help="make a map from tables, a project file or a specification",
                       description="Make a flow map. The ending of each output file decides what is written: .html (interactive map), "
                       ".png, .jpg, .tif, .svg, .pdf, .json (project for FlowMapper.org), .spec.json (settings), .fmtemplate.json (template).",
                       epilog='Example: flowmapper-org map flows.csv --nodes nodes.csv --template Atlas --set flows.top=150 '
                       '--set flows.style="swept arrow" -o map.html -o map.json')
    q.add_argument("input", help="flow table (CSV), FlowMapper project (.json) or specification (.spec.json)")
    q.add_argument("-o", "--output", action="append", metavar="FILE", help="file to write; repeat for more (default: INPUT.html)")
    q.add_argument("--nodes", help="node table (CSV)")
    q.add_argument("--regions", help="GeoJSON, TopoJSON or shapefile (.zip/.shp), or us-states")
    q.add_argument("--region-table", help="table joined to the regions (CSV)")
    q.add_argument("--labels", help="GeoJSON of points with your own labels")
    q.add_argument("--template", help="name of a template (see: flowmapper-org templates), or a template file")
    q.add_argument("--spec", metavar="FILE", help="JSON file with settings to use on top")
    q.add_argument("--set", action="append", type=_setting, metavar="NAME=VALUE", help="one setting, for example flows.top=150 "
                   "(see: flowmapper-org options); repeat for more")
    q.add_argument("--linked", action="store_true", help="projects hold the names of the data files instead of the data")
    q.add_argument("--search", action="append", metavar="DIR", help="extra folder to look in for linked data files")
    q.set_defaults(func=cmd_map)

    q = sub.add_parser("options", help="list the settings, what they do and the values they take")
    q.add_argument("section", nargs="?", default="", help="for example flows, nodes.size or map.title")
    q.add_argument("--schema", action="store_true", help="print the JSON Schema of specifications")
    q.set_defaults(func=cmd_options)

    q = sub.add_parser("templates", help="list the map templates, or show or save one")
    q.add_argument("name", nargs="?")
    q.add_argument("-o", "--output", help="write the template to a file (.fmtemplate.json)")
    q.set_defaults(func=cmd_templates)

    r = sub.add_parser("render", help="old name of: map")
    r.add_argument("project")
    r.add_argument("-o", "--output", help="output file (default: PROJECT with the format's extension)")
    r.add_argument("--format", choices=["png", "jpg", "jpeg", "tif", "tiff", "svg", "pdf"])
    r.add_argument("--width", type=float, default=1200, help="map width in FlowMapper pixels (default 1200)")
    r.add_argument("--height", type=float, default=800, help="map height in FlowMapper pixels (default 800)")
    r.add_argument("--dpi", type=float, default=96, help="96 = one image pixel per FlowMapper pixel")
    r.add_argument("--extent", type=float, nargs=4, metavar=("WEST", "SOUTH", "EAST", "NORTH"))
    r.add_argument("--scale", type=float, help="map scale denominator (1 : N)")
    r.add_argument("--projection", help="FlowMapper projection name, e.g. abEqAreaUS, laeaEurope")
    g = r.add_mutually_exclusive_group()
    g.add_argument("--dark", dest="dark", action="store_true", default=None)
    g.add_argument("--light", dest="dark", action="store_false")
    r.add_argument("--no-legend", action="store_true")
    r.add_argument("--no-title", action="store_true")
    r.add_argument("--title")
    r.add_argument("--top-flows", type=float, help="Show top flows")
    r.add_argument("--drawing-order", choices=["flows", "nodes"], help="layer on top")
    r.add_argument("--basemap", help="'auto' or a base map name (needs contextily and network)")
    r.add_argument("--north-arrow", action="store_true")
    r.add_argument("--projection-label", action="store_true")
    r.add_argument("--no-scale-bar", action="store_true")
    r.add_argument("--fit", choices=["symbols", "flowmapper"])
    _add_flow_type_args(r)
    r.set_defaults(func=cmd_render)

    i = sub.add_parser("info", help="layers, counts, key settings and notices of a project")
    i.add_argument("project")
    i.add_argument("--json", action="store_true")
    i.add_argument("--search", action="append", metavar="DIR", help="extra folder to look in for linked data files")
    i.set_defaults(func=cmd_info)

    b = sub.add_parser("bundle", help="re-save a project as self-contained (--embed) or linked (--link)")
    b.add_argument("project")
    b.add_argument("-o", "--output", required=True)
    g = b.add_mutually_exclusive_group(required=True)
    g.add_argument("--embed", action="store_true", help="store every dataset inside the project file")
    g.add_argument("--link", action="store_true", help="store only the names of the data files")
    b.add_argument("--on-exists", choices=["error", "replace", "rename"], default="error",
                   help="with --link, when the project file or a data file to be written exists: stop (default), "
                   "replace them, or save the whole set as <stem>_2, <stem>_3 ...")
    b.add_argument("--no-extract", action="store_true", help="with --link: keep tables that have no data file "
                   "inside the project file instead of writing <stem>_flows.csv etc. next to it")
    b.add_argument("--data-dir", metavar="DIR", help="with --link: write the extracted data files into DIR instead "
                   "of next to the project file (override; they are still named after the project file)")
    b.add_argument("--search", action="append", metavar="DIR", help="extra folder to look in for linked data files")
    b.set_defaults(func=cmd_bundle)

    e = sub.add_parser("extract", help="write the tables stored in a project file as data files plus a linked "
                       "project <stem>_linked.json (the project file is not changed)")
    e.add_argument("project")
    e.add_argument("--out", metavar="DIR", help="folder to write into (default: the project file's folder)")
    e.add_argument("--on-exists", choices=["error", "replace", "rename"], default="error",
                   help="when <stem>_linked.json or a data file exists: stop (default), replace them, or write the "
                   "whole set as <stem>_2, <stem>_3 ...")
    e.set_defaults(func=cmd_extract)

    k = sub.add_parser("check", help="report found / missing / changed data files of a project")
    k.add_argument("project")
    k.add_argument("--search", action="append", metavar="DIR", help="extra folder to look in for linked data files")
    k.add_argument("--json", action="store_true")
    k.set_defaults(func=cmd_check)

    c = sub.add_parser("convert", help="old name of: map ... -o map.json")
    c.add_argument("--nodes", required=True)
    c.add_argument("--flows")
    c.add_argument("--regions", help="GeoJSON, TopoJSON or shapefile (.zip/.shp), or a built-in region set id "
                   "(e.g. us-states)")
    c.add_argument("--region-table", help="attribute CSV joined to the regions")
    c.add_argument("--references", help="reference-point GeoJSON (custom labels)")
    c.add_argument("--linked", action="store_true", help="write a linked project (names of the data files, "
                   "relative to the project file) instead of a self-contained one")
    c.add_argument("--region-csv-id")
    c.add_argument("--region-geo-id")
    c.add_argument("--region-value", help="field to map on the regions (choropleth)")
    c.add_argument("--id")
    c.add_argument("--x")
    c.add_argument("--y")
    c.add_argument("--node-value")
    c.add_argument("--origin")
    c.add_argument("--destination")
    c.add_argument("--volume")
    c.add_argument("--no-guess", action="store_true", help="do not guess missing field names")
    c.add_argument("--top-flows", type=float)
    c.add_argument("--flow-style", type=_flow_style_arg,
                   choices=["nyt", "curve", "strtHfArw", "tapered", "tearDrop", "curveFull", "strtFull", "swept"],
                   help="FlowMapper's value, or a style name / short name (\"Tapered Fading Full Arrow\", TAF, SA ...)")
    _add_flow_type_args(c)
    c.add_argument("--projection")
    c.add_argument("--title")
    c.add_argument("--name")
    c.add_argument("-o", "--output", default="projectfile.json")
    c.set_defaults(func=cmd_convert)

    m = sub.add_parser("measures", help="node measures calculated from flows (in, out, gross, net, ratio)")
    m.add_argument("project", nargs="?")
    m.add_argument("--flows", help="flow CSV instead of a project")
    m.add_argument("--origin")
    m.add_argument("--destination")
    m.add_argument("--volume")
    m.add_argument("--from-flows", action="store_true", help="one row per id in the flows, not per node")
    m.add_argument("-o", "--output", default="-")
    m.set_defaults(func=cmd_measures)

    t = sub.add_parser("tools", help="FlowMapper's Tools menu")
    ts = t.add_subparsers(dest="tool", metavar="TOOL")
    x = ts.add_parser("matrix-to-list", help="Flow Matrix to Flow List")
    x.add_argument("matrix")
    x.add_argument("--orientation", choices=["row-origin", "column-origin"], default="row-origin")
    x.add_argument("-o", "--output", default="-")
    x.set_defaults(func=cmd_matrix)
    x = ts.add_parser("coords-to-nodes", help="Flow Coordinates to Nodes")
    x.add_argument("flows")
    for k in ("ox", "oy", "dx", "dy", "vol"):
        x.add_argument(f"--{k}")
    x.add_argument("--precision", type=int, default=4)
    x.add_argument("--no-aggregate", action="store_true")
    x.add_argument("--nodes-out", default="nodes.csv")
    x.add_argument("--flows-out", default="flows.csv")
    x.set_defaults(func=cmd_coords)
    x = ts.add_parser("pairs", help="undirected and net flows: one row per pair of places")
    x.add_argument("flows")
    x.add_argument("--origin")
    x.add_argument("--destination")
    x.add_argument("--volume")
    x.add_argument("--pair-rows", choices=["auto", "sum", "once"], default="auto",
                   help="when both rows of a pair have the same volume: add them or count them once")
    x.add_argument("-o", "--output", default="-")
    x.set_defaults(func=cmd_pairs)
    x = ts.add_parser("centroids", help="Polygons to Points")
    x.add_argument("regions")
    x.add_argument("--projection", default="EPSG:3857")
    x.add_argument("--js-compat", action="store_true")
    x.add_argument("-o", "--output", default="-")
    x.set_defaults(func=cmd_centroids)
    x = ts.add_parser("normalize", help="Normalize Flows (observed against expected flows)")
    x.add_argument("flows")
    x.add_argument("--origin")
    x.add_argument("--destination")
    x.add_argument("--volume")
    x.add_argument("--model", default="flow_adjusted", help="expectation model: flow_adjusted (default), configuration, "
                   "quasi_independence, population, gravity, gravity_production, gravity_attraction, gravity_doubly, "
                   "distance_binned, radiation, radiation_extended, opportunities, pwo")
    x.add_argument("--nodes", help="node CSV (all models except the first three)")
    x.add_argument("--node-id")
    x.add_argument("--x", help="longitude column")
    x.add_argument("--y", help="latitude column")
    x.add_argument("--size", help="node column with the population or another size (default: flow totals)")
    x.add_argument("--deterrence", choices=("power", "exponential"), default="power")
    x.add_argument("--bins", type=int, default=50, help="distance classes of distance_binned")
    x.add_argument("--include-zero", action="store_true", help="also write the pairs without flow")
    x.add_argument("--legacy", action="store_true", help="results of FlowMapper.org up to 2.3 (skips the first data row)")
    x.add_argument("--all-rows", action="store_true", help="like --legacy, without skipping the first data row")
    x.add_argument("-o", "--output", default="-")
    x.set_defaults(func=cmd_normalize)
    x = ts.add_parser("network-measures", help="Calculate Node Measures")
    x.add_argument("flows")
    x.add_argument("--origin")
    x.add_argument("--destination")
    x.add_argument("--volume")
    x.add_argument("--legacy", action="store_true", help="results of FlowMapper.org up to 2.3")
    x.add_argument("-o", "--output", default="-")
    x.set_defaults(func=cmd_network)
    x = ts.add_parser("communities", help="Regionalization (community detection)")
    x.add_argument("project")
    x.add_argument("--method", choices=["scleiden", "leiden", "sclouvain", "louvain"], default="scleiden")
    x.add_argument("--resolution", type=float, default=1.0)
    x.add_argument("--runs", type=float, default=10)
    x.add_argument("--seed", type=float, default=1)
    x.add_argument("--theta", type=float, default=0.01)
    x.add_argument("--min-size", type=float, default=2)
    x.add_argument("--size-field")
    x.add_argument("--boundary", choices=["auto", "polygons", "voronoi"], default="auto")
    x.add_argument("--polygon-field")
    x.add_argument("--placement", choices=["inside", "medoid", "centroid"], default="inside")
    x.add_argument("--membership")
    x.add_argument("--region-nodes")
    x.add_argument("--region-flows")
    x.add_argument("--regions-out", help="region boundaries GeoJSON")
    x.add_argument("--project-out", help="the regions as a new FlowMapper project")
    x.set_defaults(func=cmd_communities)
    ap._tools_parser = t  # type: ignore[attr-defined]
    return ap


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = build_parser()
    a = ap.parse_args(None if argv is None else list(argv))
    for stream in (sys.stdout, sys.stderr):   # consoles that lack a character show its code instead of an error
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="backslashreplace")
    if not getattr(a, "func", None):
        (ap._tools_parser if a.command == "tools" else ap).print_help()  # type: ignore[attr-defined]
        return 2
    try:
        return int(a.func(a) or 0)
    except (FileNotFoundError, FileExistsError, ValueError, KeyError) as e:
        print(f"flowmapper-org: error: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
