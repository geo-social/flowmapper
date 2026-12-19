"""Check that every flow file in this folder is ready for FlowMapper.org.

Usage (with the flowmapper.org Python package installed):  python Data/scripts/check_us_commodity_flows.py

For each flow file it reads the CSV the way FlowMapper does (flowmapper_org.data.read_csv), then checks that:
  * the columns origin and destination exist, and the node table has the id column, lon and lat;
  * every origin and destination code matches exactly one node (codes keep their leading zeros);
  * every value column holds numbers >= 0 with no blanks, no self-flows, no duplicate pairs;
  * FlowMapper's map preparation (flowmapper_org.measures.prepare_map_data_from_tables, which mirrors Map.js)
    places all of the top 500 flows on the map;
  * the state totals tables join to the built-in U.S. states on `name`, and the zone totals join to every
    feature of regions_faf5_zones.geojson on `faf_zone`;
  * every flowmapper_*.json opens as a linked project whose data files are all found.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd
import flowmapper_org as fm
from flowmapper_org.data import read_csv
from flowmapper_org.measures import prepare_map_data_from_tables
from flowmapper_org.regions import builtin_region_path

HERE = Path(__file__).resolve().parents[1] / "CommodityFlows"
DATASETS = {  # folder: (node file per flow file, id column, flow-file glob, volume column)
    "faf5_zone_to_zone": (lambda f: "nodes_faf5_zones.csv", "faf_zone", "flows_faf5_zone_*.csv", "tons_k"),
    "faf5_state_to_state": (lambda f: "nodes_states.csv", "fips", "flows_faf5_state_*.csv", "tons_k"),
    "cfs_area_to_area": (lambda f: f"nodes_cfs_areas_{f.stem[-4:]}.csv", "cfs_area", "flows_cfs_area_*.csv",
                         "value_musd"),
    "cfs_state_to_state": (lambda f: "nodes_states.csv", "fips", "flows_cfs_state_*.csv", "value_musd"),
}

failures: list[str] = []


def check(ok: bool, msg: str) -> None:
    print(("  ok   " if ok else "  FAIL ") + msg)
    if not ok:
        failures.append(msg)


def numeric_ok(s: pd.Series) -> bool:
    s = s.fillna("")
    return (s != "").all() and s.str.fullmatch(r"\d+(\.\d+)?").all()


def main() -> int:
    states = json.loads(builtin_region_path("us-states").read_text(encoding="utf-8"))
    state_names = {f["properties"]["name"] for f in states["features"]}
    n_files = 0
    for folder, (node_of, id_col, pattern, vol) in DATASETS.items():
        d = HERE / folder
        print(f"\n== {folder}")
        files = sorted(f for f in d.glob(pattern) if not f.stem.endswith("_long"))
        check(len(files) > 0, f"{len(files)} flow files match {pattern}")
        node_cache: dict = {}
        for f in files:
            n_files += 1
            nf = node_of(f)
            if nf not in node_cache:
                nodes = read_csv(d / nf)
                nid = id_col
                check({nid, "lon", "lat"} <= set(nodes.columns) and nodes[nid].is_unique,
                      f"{nf}: {len(nodes):,} nodes, unique {nid}, lon/lat columns")
                node_cache[nf] = (nodes, nid)
            nodes, nid = node_cache[nf]
            fl = read_csv(f)
            num = [c for c in fl.columns if c not in ("origin", "destination", "origin_name", "destination_name")]
            # by-commodity files have one column per commodity (no total): FlowMapper draws the first one
            cols_ok = {"origin", "destination"} <= set(fl.columns) and (vol in num or "by_commodity" in f.stem)
            miss = (set(fl.origin) | set(fl.destination)) - set(nodes[nid])
            nums_ok = all(numeric_ok(fl[c]) for c in num)
            clean = (fl.origin != fl.destination).all() and not fl.duplicated(["origin", "destination"]).any()
            v_col = vol if vol in fl.columns else num[0]
            md = prepare_map_data_from_tables(nodes, fl, id_field=nid, x_field="lon", y_field="lat",
                                              origin="origin", destination="destination", volume=v_col,
                                              num_top_flows=500)
            drawn = int(md.displayed_flows.shape[0])
            v = pd.to_numeric(fl[v_col], errors="coerce").dropna()
            v = v[v > 0].sort_values(ascending=False)
            want = int((v >= v.iloc[min(500, len(v)) - 1]).sum())  # FlowMapper also draws ties with the 500th flow
            check(cols_ok and not miss and nums_ok and clean and drawn == want,
                  f"{f.name}: {len(fl):,} flows x {len(num)} value columns, all codes matched"
                  f"{'' if not miss else ' (missing ' + str(sorted(miss)[:5]) + ')'}"
                  f", numbers >= 0, no self-flows/duplicates; FlowMapper draws {drawn} of the top {want} by {v_col}")
        for t in d.glob("regions_*_totals.csv"):
            tt = read_csv(t)
            if "faf_zone" in tt.columns:
                gj = json.loads((d / "regions_faf5_zones.geojson").read_text(encoding="utf-8"))
                ids = {f["properties"]["faf_zone"] for f in gj["features"]}
                check(set(tt.faf_zone) == ids and len(ids) == 132,
                      f"{t.name}: joins to all {len(ids)} features of regions_faf5_zones.geojson on faf_zone")
            else:
                check(set(tt.name) <= state_names and len(tt) == 51,
                      f"{t.name}: all 51 rows join to FlowMapper's built-in U.S. states on name")
        for pj in d.glob("flowmapper_*.json"):
            p = fm.Project.load(pj)
            proj = json.loads(pj.read_text(encoding="utf-8"))
            check(proj.get("projectType") == "linked" and p.nodes is not None and p.flows is not None,
                  f"{pj.name}: linked project opens with its data files "
                  f"({', '.join(v.get('file', v.get('library', '?')) for v in proj['dataSources'].values())})")
    print(f"\n{n_files} flow files checked, {len(failures)} failures")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
