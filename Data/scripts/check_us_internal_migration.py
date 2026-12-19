"""Check that every flow file in Data/Migration/US/internal_migration is ready for FlowMapper.org.

Usage (with the flowmapper.org Python package installed):  python Data/scripts/check_us_internal_migration.py

For each flow file it reads the CSV the way FlowMapper does (flowmapper_org.data.read_csv), then checks that:
  * the columns origin, destination and the volume column exist, and the node table has fips, lon, lat;
  * every origin and destination code matches exactly one node (codes keep their leading zeros);
  * every volume is a whole number >= 0 (blank only where the source suppressed it), no self-flows, no duplicates;
  * FlowMapper's map preparation (flowmapper_org.measures.prepare_map_data_from_tables, which mirrors Map.js)
    places all of the top 500 flows on the map;
  * the state totals tables join to all 52 features of FlowMapper's built-in U.S. states on `name`;
  * every flowmapper_*.json project opens as a linked project whose data files are all found.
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

HERE = Path(__file__).resolve().parents[1] / "Migration" / "US" / "internal_migration"
DATASETS = {  # folder: (node file, flow-file glob, volume column, other numeric columns)
    "irs_state_to_state": ("nodes_states.csv", "flows_irs_state_20??_??.csv", "persons", ["households", "agi_thousand_usd"]),
    "irs_county_to_county": ("nodes_counties.csv", "flows_irs_county_*.csv", "persons", ["households", "agi_thousand_usd"]),
    "acs_state_to_state": ("nodes_states.csv", "flows_acs_state_20??.csv", "movers", ["moe"]),
    "acs_county_to_county": ("nodes_counties.csv", "flows_acs_county_*.csv", "movers", ["moe"]),
}

failures: list[str] = []


def check(ok: bool, msg: str) -> None:
    print(("  ok   " if ok else "  FAIL ") + msg)
    if not ok:
        failures.append(msg)


def whole(s: pd.Series, allow_blank: bool) -> bool:
    s = s.fillna("")
    blank = s == ""
    return (allow_blank or not blank.any()) and s[~blank].str.fullmatch(r"\d+").all()


def main() -> int:
    states = json.loads(builtin_region_path("us-states").read_text(encoding="utf-8"))
    state_names = {f["properties"]["name"] for f in states["features"]}
    n_files = 0
    for folder, (node_file, pattern, vol, others) in DATASETS.items():
        d = HERE / folder
        print(f"\n== {folder}")
        nodes = read_csv(d / node_file)
        check({"fips", "lon", "lat"} <= set(nodes.columns) and nodes.fips.is_unique,
              f"{node_file}: {len(nodes):,} nodes, unique fips, lon/lat columns")
        check(nodes.fips.str.fullmatch(r"\d{2}|\d{5}").all(), f"{node_file}: codes keep their leading zeros")
        ids = set(nodes.fips)
        files = sorted(d.glob(pattern))
        check(len(files) > 0, f"{len(files)} flow files match {pattern}")
        for f in files:
            n_files += 1
            fl = read_csv(f)
            cols_ok = {"origin", "destination", vol} <= set(fl.columns)
            miss = (set(fl.origin) | set(fl.destination)) - ids
            nums_ok = whole(fl[vol], allow_blank=folder.startswith("irs")) and all(
                whole(fl[c], allow_blank=True) for c in others)
            clean = (fl.origin != fl.destination).all() and not fl.duplicated(["origin", "destination"]).any()
            md = prepare_map_data_from_tables(nodes, fl, id_field="fips", x_field="lon", y_field="lat",
                                              origin="origin", destination="destination", volume=vol,
                                              num_top_flows=500)
            drawn = int(md.displayed_flows.shape[0])
            v = pd.to_numeric(fl[vol], errors="coerce").dropna().sort_values(ascending=False)
            want = int((v >= v.iloc[min(500, len(v)) - 1]).sum())  # FlowMapper also draws ties with the 500th flow
            check(cols_ok and not miss and nums_ok and clean and drawn == want,
                  f"{f.name}: {len(fl):,} flows, all codes matched{'' if not miss else ' (missing ' + str(sorted(miss)[:5]) + ')'}"
                  f", whole numbers, no self-flows/duplicates; FlowMapper draws {drawn} of the top {want}")
        for t in d.glob("regions_*_totals.csv"):
            tt = read_csv(t)
            check(set(tt.name) == state_names, f"{t.name}: joins to all {len(state_names)} built-in U.S. states on name")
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
