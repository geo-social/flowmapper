"""Build FlowMapper-ready U.S. commodity flow data (FAF5 and the Commodity Flow Survey) in this folder.

Usage (Python 3.10+ with pandas, python-calamine, shapely, pyshp and the flowmapper.org package):

    python Data/scripts/build_us_commodity_flows.py DOWNLOAD_DIR             # build from files already downloaded
    python Data/scripts/build_us_commodity_flows.py DOWNLOAD_DIR --download  # download the raw files first (~1.4 GB)
    python Data/scripts/check_us_commodity_flows.py                          # then check the result

The zip files are extracted into DOWNLOAD_DIR next to each archive (about 5.3 GB once extracted).

Sources (all public, no login or API key):

  Freight Analysis Framework, version 5.7.1 (BTS and FHWA, produced by ORNL)   https://faf.ornl.gov/faf5/
      FAF5.7.1.zip                                  regional database: 132 FAF zones, 2017-2024, forecasts 2030-2050
      FAF5.7.1_State.zip                            state database: 2017-2024, forecasts 2030-2050
      FAF5.7.1_Reprocessed_1997-2012_State.zip      state database: 1997, 2002, 2007, 2012
      2017_CFS_Metro_Areas_with_FAF.zip             FAF zone polygons (= 2017 CFS areas)
      FAF5_metadata.xlsx, CFS area code - FAF5 zone id.xlsx
  Census Bureau, Commodity Flow Survey public use microdata (shipment records with expansion weights)
      https://www2.census.gov/programs-surveys/cfs/datasets/  2012, 2017, 2022 (+ data dictionary for 2022)
  Census Bureau 2023 Gazetteer county file (points for the three CFS areas that are new in 2022)
  State node points: computed from FlowMapper's built-in U.S. states (shipped with the flowmapper.org package)

Units: FAF tons in thousand tons, value in million 2017 dollars, ton-miles in million ton-miles.
CFS: same units, value in current dollars of the survey year; ton-miles use the great-circle distance.

Flows that start and end in the same zone/area/state (the largest share of all freight) are not in the flow
files, since FlowMapper never draws them; they are the `within_*` columns of the totals tables.

Every step prints a check line; the script stops (AssertionError) when a check fails.
"""
from __future__ import annotations

import io
import json
import re
import sys
import zipfile
from pathlib import Path

import pandas as pd

OUT = Path(__file__).resolve().parents[1] / "CommodityFlows"
DL = Path(sys.argv[1]) if len(sys.argv) > 1 and not sys.argv[1].startswith("--") else Path("flowmapper_raw_us_commodity")

FAF = "https://faf.ornl.gov/faf5"
CFS = "https://www2.census.gov/programs-surveys/cfs/datasets"
FILES = {  # local name: url
    "faf5/FAF5_metadata.xlsx": f"{FAF}/data/FAF5_metadata.xlsx",
    "faf5/faf5_zone_ids.xlsx": f"{FAF}/data/CFS%20area%20code%20-%20FAF5%20zone%20id.xlsx",
    "faf5/faf5_zones_shp.zip": f"{FAF}/data/2017_CFS_Metro_Areas_with_FAF.zip",
    "faf5/faf_regional.zip": f"{FAF}/Data/Download_Files/FAF5.7.1.zip",
    "faf5/faf_state.zip": f"{FAF}/Data/Download_Files/FAF5.7.1_State.zip",
    "faf5/faf_state_1997_2012.zip": f"{FAF}/Data/Download_Files/FAF5.7.1_Reprocessed_1997-2012_State.zip",
    "cfs_pums/cfs2012.zip": f"{CFS}/2012/2012-pums-files/cfs-2012-pumf-csv.zip",
    "cfs_pums/cfs2017.zip": f"{CFS}/2017/CFS%202017%20PUF%20CSV.zip",
    "cfs_pums/cfs2022.zip": f"{CFS}/2022/cfs_2022_pums.zip",
    "cfs_pums/cfs2022_dict.xlsx": f"{CFS}/2022/cfs_2022_pums_data_dictionary.xlsx",
    "gaz/gaz2023.zip": "https://www2.census.gov/geo/docs/maps-data/data/gazetteer/2023_Gazetteer/"
                       "2023_Gaz_counties_national.zip",
}

STATES = [  # fips, USPS, name
    ("01", "AL", "Alabama"), ("02", "AK", "Alaska"), ("04", "AZ", "Arizona"), ("05", "AR", "Arkansas"),
    ("06", "CA", "California"), ("08", "CO", "Colorado"), ("09", "CT", "Connecticut"), ("10", "DE", "Delaware"),
    ("11", "DC", "District of Columbia"), ("12", "FL", "Florida"), ("13", "GA", "Georgia"), ("15", "HI", "Hawaii"),
    ("16", "ID", "Idaho"), ("17", "IL", "Illinois"), ("18", "IN", "Indiana"), ("19", "IA", "Iowa"),
    ("20", "KS", "Kansas"), ("21", "KY", "Kentucky"), ("22", "LA", "Louisiana"), ("23", "ME", "Maine"),
    ("24", "MD", "Maryland"), ("25", "MA", "Massachusetts"), ("26", "MI", "Michigan"), ("27", "MN", "Minnesota"),
    ("28", "MS", "Mississippi"), ("29", "MO", "Missouri"), ("30", "MT", "Montana"), ("31", "NE", "Nebraska"),
    ("32", "NV", "Nevada"), ("33", "NH", "New Hampshire"), ("34", "NJ", "New Jersey"), ("35", "NM", "New Mexico"),
    ("36", "NY", "New York"), ("37", "NC", "North Carolina"), ("38", "ND", "North Dakota"), ("39", "OH", "Ohio"),
    ("40", "OK", "Oklahoma"), ("41", "OR", "Oregon"), ("42", "PA", "Pennsylvania"), ("44", "RI", "Rhode Island"),
    ("45", "SC", "South Carolina"), ("46", "SD", "South Dakota"), ("47", "TN", "Tennessee"), ("48", "TX", "Texas"),
    ("49", "UT", "Utah"), ("50", "VT", "Vermont"), ("51", "VA", "Virginia"), ("53", "WA", "Washington"),
    ("54", "WV", "West Virginia"), ("55", "WI", "Wisconsin"), ("56", "WY", "Wyoming"), ("72", "PR", "Puerto Rico"),
]
FIPS_NAME = {f: n for f, _, n in STATES}
NAME_FIPS = {n: f for f, _, n in STATES}
US51 = {f for f, _, _ in STATES if f != "72"}

FAF_YEARS = ["2017", "2018", "2019", "2020", "2021", "2022", "2023", "2024", "2030", "2035", "2040", "2045", "2050"]
FAF_HIST_YEARS = ["1997", "2002", "2007", "2012"]
FAF_MODES = {"1": "truck", "2": "rail", "3": "water", "4": "air", "5": "multiple", "6": "pipeline", "7": "other",
             "8": "no_domestic_mode"}
FAF_TRADE = {"1": "domestic", "2": "import", "3": "export"}
CFS_YEARS = [2012, 2017, 2022]
# CFS mode codes -> mode groups (2012 and 2017 share one code list; 2022 has a new one)
CFS_MODES_1217 = {"truck": ["03", "04", "05"], "rail": ["06"], "water": ["07", "08", "09", "10", "101"],
                  "air": ["11"], "pipeline": ["12"], "parcel": ["14"],
                  "multiple": ["13", "15", "16", "17", "18", "20"], "other": ["02", "19", "00"]}
CFS_MODES_2022 = {"truck": ["111", "112", "113"], "rail": ["12"], "water": ["131", "132", "133"], "air": ["14"],
                  "pipeline": ["15"], "parcel": ["21"], "multiple": ["22", "23", "24", "25"], "other": ["16", "30"]}
# CFS areas whose code differs from the 2017 (= FAF5 zone) code; same metro area, point of the 2017 zone used
CFS_SAME_AREA = {"22-29340": "22-324",  # 2012 Lake Charles, LA
                 "04-429": "04-38060", "47-315": "47-314", "48-484": "48-41700"}  # 2022 Phoenix, Knoxville, San Antonio
# CFS areas new in 2022: point = Gazetteer internal point of the principal county
CFS_NEW_2022 = {"19-218": "19153",    # Des Moines-Ames-West Des Moines, IA: Polk County
                "39-534": "39095",    # Toledo-Findlay-Tiffin, OH: Lucas County
                "42-10900": "42077"}  # Allentown-Bethlehem-Easton, PA: Lehigh County


def write_csv(df: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path, index=False, encoding="utf-8", lineterminator="\n")
    print(f"  wrote {path.relative_to(OUT).as_posix()} ({len(df):,} rows, {path.stat().st_size / 1e6:.1f} MB)")


def check(ok: bool, msg: str) -> None:
    assert ok, "CHECK FAILED: " + msg
    print("  ok   " + msg)


def slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", s.lower().replace("prods.", "products").replace("&", "and")).strip("_")


# ======================================================================================
# Download and extract
# ======================================================================================

def download() -> None:
    import urllib.request
    for name, url in FILES.items():
        dst = DL / name
        if dst.exists():
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        print("  get", url)
        req = urllib.request.Request(url, headers={"User-Agent": "flowmapper-data-build"})
        with urllib.request.urlopen(req, timeout=1800) as r, open(dst, "wb") as f:
            while chunk := r.read(1 << 22):
                f.write(chunk)


def extract() -> None:
    for z in sorted(DL.glob("*/*.zip")):
        d = z.with_suffix("")
        if not d.is_dir():
            print("  extract", z.relative_to(DL).as_posix())
            zipfile.ZipFile(z).extractall(d)


# ======================================================================================
# Lookups and nodes
# ======================================================================================

def faf_lookups() -> tuple[pd.DataFrame, dict]:
    meta = pd.read_excel(DL / "faf5/FAF5_metadata.xlsx", sheet_name=None, engine="calamine", dtype=str)
    zones = meta["FAF Zone (Domestic)"].rename(columns={"Numeric Label": "faf_zone", "Short Description": "name",
                                                        "Long Description": "long_name"})
    zones["faf_zone"] = zones.faf_zone.str.zfill(3)
    ids = pd.read_excel(DL / "faf5/faf5_zone_ids.xlsx", engine="calamine", dtype=str)
    ids["faf_zone"] = ids.FAF.str.zfill(3)
    zones = zones.merge(ids[["faf_zone", "ST_MA", "STPOSTAL"]].rename(columns={"ST_MA": "cfs_area",
                                                                               "STPOSTAL": "state"}), on="faf_zone")
    zones["name"] = zones.name.str.replace(r"\s+", " ", regex=True).str.strip()
    zones["long_name"] = zones.long_name.str.replace(r"\s+", " ", regex=True).str.strip()
    check(len(zones) == 132 and zones.faf_zone.is_unique and zones.cfs_area.is_unique,
          "FAF5 zones: 132 domestic zones, each with one 2017 CFS area code")
    com = meta["Commodity (SCTG2)"]
    sctg = {str(c).zfill(2): f"sctg{str(c).zfill(2)}_{slug(d)}" for c, d in zip(com["Numeric Label"], com["Description"])}
    check(len(sctg) == 42, "FAF5 commodities: 42 SCTG 2-digit classes")
    return zones, sctg


def zone_geometry(zones: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Zone points (Census internal point of each zone) and a simplified zone GeoJSON for the base map."""
    import shapefile
    from shapely.geometry import shape, mapping, MultiPolygon, Polygon, box
    r = shapefile.Reader(str(next((DL / "faf5/faf5_zones_shp").glob("*.shp"))))
    feats, pts = [], {}
    west = box(-180, -90, 0, 90)  # drop the few Aleutian islands east of the 180th meridian
    for sr in r.iterShapeRecords():
        rec = sr.record.as_dict()
        z = rec["FAF_Zone"].zfill(3)
        g = shape(sr.shape.__geo_interface__).buffer(0).intersection(west)
        g = g.simplify(0.01, preserve_topology=True)
        polys = [p for p in (g.geoms if hasattr(g, "geoms") else [g]) if isinstance(p, Polygon) and p.area > 1e-5]
        g = MultiPolygon(polys) if len(polys) > 1 else polys[0]
        pts[z] = (round(float(rec["INTPTLON"]), 5), round(float(rec["INTPTLAT"]), 5))
        gm = json.loads(json.dumps(mapping(g)), parse_float=lambda s: round(float(s), 4))
        feats.append({"type": "Feature", "properties": {"faf_zone": z}, "geometry": gm})
    zz = zones.set_index("faf_zone")
    for f in feats:
        z = f["properties"]["faf_zone"]
        f["properties"].update(cfs_area=zz.at[z, "cfs_area"], name=zz.at[z, "name"])
    nodes = zones.assign(lon=zones.faf_zone.map(lambda z: pts[z][0]), lat=zones.faf_zone.map(lambda z: pts[z][1]))
    check(set(pts) == set(zones.faf_zone) and nodes.lon.between(-180, -60).all() and nodes.lat.between(17, 72).all(),
          "FAF5 zone shapefile: one polygon and internal point for each of the 132 zones")
    gj = {"type": "FeatureCollection", "features": sorted(feats, key=lambda f: f["properties"]["faf_zone"])}
    return nodes[["faf_zone", "cfs_area", "state", "name", "long_name", "lon", "lat"]].sort_values("faf_zone"), gj


def state_nodes() -> pd.DataFrame:
    """One point per state: centroid of the state's largest polygon (inside it), from FlowMapper's us-states.json
    (same method as Data/Migration/US/internal_migration)."""
    from shapely.geometry import shape
    from flowmapper_org.regions import builtin_region_path
    gj = json.loads(builtin_region_path("us-states").read_text(encoding="utf-8"))
    rows = []
    for f in gj["features"]:
        name = f["properties"]["name"]
        g = shape(f["geometry"])
        part = max(g.geoms, key=lambda p: p.area) if g.geom_type == "MultiPolygon" else g
        pt = part.centroid if part.contains(part.centroid) else part.representative_point()
        fips = NAME_FIPS[name]
        if fips not in US51:
            continue  # FAF and CFS cover the 50 states and DC
        rows.append({"fips": fips, "abbr": next(a for f2, a, _ in STATES if f2 == fips), "name": name,
                     "lon": round(pt.x, 4), "lat": round(pt.y, 4)})
    df = pd.DataFrame(rows).sort_values("fips").reset_index(drop=True)
    check(len(df) == 51 and set(df.fips) == US51, "state nodes: 50 states + DC")
    return df


# ======================================================================================
# FAF5
# ======================================================================================

def faf_aggregate(path: Path, o: str, d: str, years: list[str]) -> dict:
    """Sum the FAF database to origin-destination pairs: totals, tons by mode and trade type, tons and value by
    commodity. Returns DataFrames indexed by (origin, destination[, key])."""
    meas = [f"{m}_{y}" for m in ("tons", "value", "tmiles") for y in years]
    keys = [o, d, "dms_mode", "trade_type", "sctg2"]
    parts = {"tot": [], "mode": [], "trade": [], "sctg": []}
    raw_total = pd.Series(0.0, index=meas)
    for c in pd.read_csv(path, usecols=keys + meas, dtype={k: str for k in keys}, chunksize=500_000):
        raw_total += c[meas].sum()
        parts["tot"].append(c.groupby([o, d])[meas].sum())
        tons = [f"tons_{y}" for y in years]
        parts["mode"].append(c.groupby([o, d, "dms_mode"])[tons].sum())
        parts["trade"].append(c.groupby([o, d, "trade_type"])[tons].sum())
        parts["sctg"].append(c.groupby([o, d, "sctg2"])[tons + [f"value_{y}" for y in years]].sum())
    res = {k: pd.concat(v).groupby(level=list(range(v[0].index.nlevels))).sum() for k, v in parts.items()}
    res["raw_total"] = raw_total
    return res


def faf_flow_tables(agg: dict, year: str, names: dict, sctg: dict) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Per-year flow tables (self-flows left out): main table, tons by commodity, value by commodity."""
    t = agg["tot"][[f"tons_{year}", f"value_{year}", f"tmiles_{year}"]]
    t.columns = ["tons_k", "value_musd", "tonmiles_m"]
    tr = agg["trade"][f"tons_{year}"].unstack(fill_value=0).reindex(columns=list(FAF_TRADE), fill_value=0)
    tr.columns = [f"tons_{FAF_TRADE[c]}_k" for c in tr.columns]
    mo = agg["mode"][f"tons_{year}"].unstack(fill_value=0).reindex(columns=list(FAF_MODES), fill_value=0)
    mo.columns = [f"tons_{FAF_MODES[c]}_k" for c in mo.columns]
    main = t.join(tr).join(mo).fillna(0)
    sc = agg["sctg"]
    st = sc[f"tons_{year}"].unstack(fill_value=0).reindex(columns=list(sctg), fill_value=0).rename(columns=sctg)
    sv = sc[f"value_{year}"].unstack(fill_value=0).reindex(columns=list(sctg), fill_value=0).rename(columns=sctg)
    # checks before rounding: the parts add up to the totals
    for lab, part, col in [("trade types", tr, "tons_k"), ("modes", mo, "tons_k"), ("commodities (tons)", st, "tons_k"),
                           ("commodities (value)", sv, "value_musd")]:
        dev = (part.sum(axis=1) - main[col].reindex(part.index)).abs().max()
        check(dev < 1e-6 * max(1.0, main[col].max()), f"FAF {year}: {lab} add up to {col} for every pair")
    out = []
    for df in (main, st, sv):
        df = df.reset_index()
        df.columns = ["origin", "destination"] + list(df.columns[2:])
        df = df[df.origin != df.destination]
        num = df.columns[2:]
        df[num] = df[num].round(3)
        df = df[(df[num] > 0).any(axis=1)]
        df.insert(2, "origin_name", df.origin.map(names))
        df.insert(3, "destination_name", df.destination.map(names))
        out.append(df.sort_values(num[0], ascending=False).reset_index(drop=True))
    main, st, sv = out
    return main, st, sv


def faf_totals(agg: dict, ids: pd.DataFrame, id_col: str, years: list[str]) -> pd.DataFrame:
    """Region table: out, in, within and net tons per year (thousand tons), joined on the region code or name."""
    t = ids.copy()
    tot = agg["tot"]
    for y in years:
        s = tot[f"tons_{y}"].reset_index()
        s.columns = ["o", "d", "v"]
        between = s[s.o != s.d]
        t[f"out_{y}"] = t[id_col].map(between.groupby("o").v.sum()).fillna(0).round(3)
        t[f"in_{y}"] = t[id_col].map(between.groupby("d").v.sum()).fillna(0).round(3)
        t[f"within_{y}"] = t[id_col].map(s[s.o == s.d].set_index("o").v).fillna(0).round(3)
        t[f"net_{y}"] = (t[f"in_{y}"] - t[f"out_{y}"]).round(3)
    return t


def build_faf(zones: pd.DataFrame, zone_gj: dict, sctg: dict, sn: pd.DataFrame) -> None:
    com = pd.DataFrame([{"sctg2": k, "column": v} for k, v in sctg.items()])

    print("\n== FAF5 zone-to-zone (regional database)")
    fo = OUT / "faf5_zone_to_zone"
    agg = faf_aggregate(next((DL / "faf5/faf_regional").glob("FAF5*.csv")), "dms_orig", "dms_dest", FAF_YEARS)
    check(set(agg["tot"].index.get_level_values(0)) | set(agg["tot"].index.get_level_values(1)) <= set(zones.faf_zone),
          "FAF regional: every origin and destination is one of the 132 zones")
    names = zones.set_index("faf_zone").name.to_dict()
    for y in FAF_YEARS:
        tot = agg["tot"][f"tons_{y}"].sum()
        check(abs(tot - agg["raw_total"][f"tons_{y}"]) < 1e-6 * tot,
              f"FAF regional {y}: zone pairs hold all {tot / 1e6:,.2f} billion tons of the database")
        main, st, sv = faf_flow_tables(agg, y, names, sctg)
        write_csv(main, fo / f"flows_faf5_zone_{y}.csv")
        write_csv(st, fo / f"flows_faf5_zone_{y}_tons_by_commodity.csv")
        write_csv(sv, fo / f"flows_faf5_zone_{y}_value_by_commodity.csv")
    write_csv(faf_totals(agg, zones[["faf_zone", "cfs_area", "name"]], "faf_zone", FAF_YEARS),
              fo / "regions_faf5_zone_totals.csv")
    write_csv(zones, fo / "nodes_faf5_zones.csv")
    (fo / "regions_faf5_zones.geojson").write_text(json.dumps(zone_gj, separators=(",", ":")), encoding="utf-8")
    print(f"  wrote faf5_zone_to_zone/regions_faf5_zones.geojson "
          f"({(fo / 'regions_faf5_zones.geojson').stat().st_size / 1e6:.1f} MB)")
    write_csv(com, fo / "commodity_codes.csv")
    zone_state = zones.set_index("faf_zone").cfs_area.str[:2]
    reg_by_state = agg["tot"].groupby([agg["tot"].index.get_level_values(0).map(zone_state),
                                       agg["tot"].index.get_level_values(1).map(zone_state)]).sum()

    print("\n== FAF5 state-to-state (state database 2017-2050 + reprocessed 1997-2012)")
    fo = OUT / "faf5_state_to_state"
    agg_s = faf_aggregate(next((DL / "faf5/faf_state").glob("FAF5*.csv")), "dms_origst", "dms_destst", FAF_YEARS)
    agg_h = faf_aggregate(next((DL / "faf5/faf_state_1997_2012").glob("FAF5*.csv")), "dms_origst", "dms_destst",
                          FAF_HIST_YEARS)
    check(set(agg_s["tot"].index.get_level_values(0)) <= US51 and set(agg_h["tot"].index.get_level_values(0)) <= US51,
          "FAF state databases: every origin and destination is one of the 50 states + DC")
    for y in FAF_YEARS:
        a, b = agg_s["tot"][f"tons_{y}"], reg_by_state[f"tons_{y}"].reindex(agg_s["tot"].index, fill_value=0)
        dev = (a - b).abs().sum() / a.sum()
        check(dev < 0.01, f"FAF state {y}: state pairs agree with the regional database summed to states "
                          f"(total absolute difference {dev:.4%} of {a.sum() / 1e6:,.2f} billion tons)")
    flows, long = {}, []
    for agg_, years in ((agg_h, FAF_HIST_YEARS), (agg_s, FAF_YEARS)):
        for y in years:
            check(abs(agg_["tot"][f"tons_{y}"].sum() - agg_["raw_total"][f"tons_{y}"]) < 1e-3,
                  f"FAF state {y}: state pairs hold all {agg_['raw_total'][f'tons_{y}'] / 1e6:,.2f} billion tons")
            main, st, sv = faf_flow_tables(agg_, y, FIPS_NAME, sctg)
            flows[y] = main
            write_csv(main, fo / f"flows_faf5_state_{y}.csv")
            write_csv(st, fo / f"flows_faf5_state_{y}_tons_by_commodity.csv")
            write_csv(sv, fo / f"flows_faf5_state_{y}_value_by_commodity.csv")
            long.append(main[["origin", "destination", "origin_name", "destination_name", "tons_k", "value_musd",
                              "tonmiles_m"]].assign(year=y))
    write_csv(pd.concat(long, ignore_index=True), fo / "flows_faf5_state_all_years_long.csv")
    ids = pd.DataFrame([{"name": n, "fips": f} for f, _, n in STATES if f in US51])
    th = faf_totals(agg_h, ids, "fips", FAF_HIST_YEARS)
    ts = faf_totals(agg_s, ids, "fips", FAF_YEARS)
    write_csv(th.merge(ts, on=["name", "fips"]), fo / "regions_states_faf5_totals.csv")
    write_csv(sn, fo / "nodes_states.csv")
    write_csv(com, fo / "commodity_codes.csv")


# ======================================================================================
# Commodity Flow Survey public use microdata
# ======================================================================================

def cfs_aggregate(year: int) -> dict:
    """Weighted sums of the shipment records by origin-destination CFS area and state."""
    f = next((DL / "cfs_pums").glob(f"cfs{year}/*.*"))
    dist = "SHIPMT_DIST_GC"
    cols = ["ORIG_STATE", "ORIG_CFS_AREA", "DEST_STATE", "DEST_CFS_AREA", "MODE", "SHIPMT_VALUE", "SHIPMT_WGHT",
            dist, "WGT_FACTOR"]
    modes = CFS_MODES_2022 if year == 2022 else CFS_MODES_1217
    mode_group = {c: g for g, cs in modes.items() for c in cs}
    area, state, n_rec, tot = [], [], 0, pd.Series(0.0, index=["value", "tons", "tmiles"])
    unknown = set()
    for c in pd.read_csv(f, usecols=cols, dtype={k: str for k in cols[:5]}, chunksize=2_000_000):
        n_rec += len(c)
        w = c.WGT_FACTOR.astype(float)
        c["value_musd"] = c.SHIPMT_VALUE.astype(float) * w / 1e6
        c["tons_k"] = c.SHIPMT_WGHT.astype(float) * w / 2000 / 1e3
        c["tonmiles_gc_m"] = c.SHIPMT_WGHT.astype(float) * w / 2000 * c[dist].astype(float) / 1e6
        c["shipments_k"] = w / 1e3
        c["records"] = 1
        g = c.MODE.map(mode_group)
        unknown |= set(c.MODE[g.isna()])
        for m in modes:
            c[f"tons_{m}_k"] = c.tons_k.where(g == m, 0.0)
        v = ["value_musd", "tons_k", "tonmiles_gc_m", "shipments_k", "records"] + [f"tons_{m}_k" for m in modes]
        tot += [c.value_musd.sum(), c.tons_k.sum(), c.tonmiles_gc_m.sum()]
        area.append(c.groupby(["ORIG_CFS_AREA", "DEST_CFS_AREA"])[v].sum())
        state.append(c.groupby(["ORIG_STATE", "DEST_STATE"])[v].sum())
    check(not unknown, f"CFS {year}: every mode code is in a mode group")
    area = pd.concat(area).groupby(level=[0, 1]).sum()
    state = pd.concat(state).groupby(level=[0, 1]).sum()
    print(f"  CFS {year}: {n_rec:,} shipment records; weighted totals ${tot.value / 1e6:,.2f} trillion, "
          f"{tot.tons / 1e6:,.2f} billion tons, {tot.tmiles / 1e6:,.2f} trillion ton-miles (great-circle)")
    check(10 < tot.value / 1e6 < 25 and 8 < tot.tons / 1e6 < 20,
          f"CFS {year}: national totals in the range of the published CFS estimates")
    return {"area": area, "state": state, "n": n_rec, "tot": tot}


def cfs_area_nodes(year: int, zones: pd.DataFrame, codes: set) -> pd.DataFrame:
    z = zones.set_index("cfs_area")
    rows = []
    gaz = None
    names22 = {}
    if year == 2022:
        d = pd.read_excel(DL / "cfs_pums/cfs2022_dict.xlsx", engine="calamine", dtype=str)
        a = d[d.VARIABLE == "ORIG_CFS_AREA"]
        names22 = dict(zip(a.VALUE_CODE, a.VALUE_LABEL.str.strip()))
        zf = zipfile.ZipFile(next((DL / "gaz").glob("gaz2023.zip")))
        gaz = pd.read_csv(zf.open(zf.namelist()[0]), sep="\t", dtype=str)
        gaz.columns = [c.strip() for c in gaz.columns]
        gaz = gaz.set_index("GEOID")
    for code in sorted(codes):
        src = CFS_SAME_AREA.get(code, code)
        if src in z.index:
            lon, lat, name, how = z.at[src, "lon"], z.at[src, "lat"], z.at[src, "long_name"], "FAF5 zone point"
            if src != code:
                how = f"FAF5 zone point of {src} (same metro area, new code)"
        elif code in CFS_NEW_2022:
            cty = CFS_NEW_2022[code]
            lon, lat = round(float(gaz.at[cty, "INTPTLONG"]), 5), round(float(gaz.at[cty, "INTPTLAT"]), 5)
            name, how = names22[code], f"internal point of principal county {cty} (2023 Gazetteer)"
        else:
            raise AssertionError(f"CFS {year}: no point for CFS area {code}")
        if year == 2022 and code in names22:
            name = names22[code]
        rows.append({"cfs_area": code, "state": code[:2], "name": re.sub(r"\s+", " ", name).strip(),
                     "lon": lon, "lat": lat, "point_source": how})
    df = pd.DataFrame(rows)
    check(df.cfs_area.is_unique and len(df) == len(codes), f"CFS {year}: {len(df)} CFS areas, each with a point")
    return df


def build_cfs(zones: pd.DataFrame, sn: pd.DataFrame) -> None:
    print("\n== CFS public use microdata (area-to-area and state-to-state)")
    fa, fs = OUT / "cfs_area_to_area", OUT / "cfs_state_to_state"
    totals = pd.DataFrame([{"name": n, "fips": f} for f, _, n in STATES if f in US51])
    long = []
    for y in CFS_YEARS:
        agg = cfs_aggregate(y)
        a = agg["area"].reset_index().rename(columns={"ORIG_CFS_AREA": "origin", "DEST_CFS_AREA": "destination"})
        supp = a.origin.str.endswith("-00000") | a.destination.str.endswith("-00000")
        share = a[supp].value_musd.sum() / a.value_musd.sum()
        print(f"  note CFS {y}: {share:.2%} of shipment value has a suppressed CFS area (code ST-00000 or 00-00000); "
              "it is left out of the area flows and kept in the state flows where the state is known")
        a = a[~supp]
        within = a[a.origin == a.destination]
        a = a[a.origin != a.destination]
        nodes = cfs_area_nodes(y, zones, set(a.origin) | set(a.destination) | set(within.origin))
        names = nodes.set_index("cfs_area").name.to_dict()
        s = agg["state"].reset_index().rename(columns={"ORIG_STATE": "origin", "DEST_STATE": "destination"})
        s = s[s.origin.isin(US51) & s.destination.isin(US51)]
        # area flows between two states never exceed the state flow (suppressed areas only take away)
        ab = a[a.origin.str[:2] != a.destination.str[:2]]
        ab = ab.groupby([ab.origin.str[:2], ab.destination.str[:2]]).value_musd.sum()
        sv = s.set_index(["origin", "destination"]).value_musd.reindex(ab.index)
        check((ab <= sv * (1 + 1e-9)).all(), f"CFS {y}: area flows summed to states never exceed the state flows")
        s_within = s[s.origin == s.destination].set_index("origin")
        s = s[s.origin != s.destination]
        for t_col in ("value_musd", "tons_k"):
            u = t_col.replace("_musd", "").replace("_k", "")
            totals[f"out_{u}_{y}"] = totals.fips.map(s.groupby("origin")[t_col].sum()).fillna(0).round(3)
            totals[f"in_{u}_{y}"] = totals.fips.map(s.groupby("destination")[t_col].sum()).fillna(0).round(3)
            totals[f"within_{u}_{y}"] = totals.fips.map(s_within[t_col]).fillna(0).round(3)
            totals[f"net_{u}_{y}"] = (totals[f"in_{u}_{y}"] - totals[f"out_{u}_{y}"]).round(3)
        for df, nm, path in ((a, names, fa / f"flows_cfs_area_{y}.csv"), (s, FIPS_NAME, fs / f"flows_cfs_state_{y}.csv")):
            df = df.copy()
            num = [c for c in df.columns[2:]]
            df[num] = df[num].round(3)
            df["records"] = df.records.astype("int64")
            df.insert(2, "origin_name", df.origin.map(nm))
            df.insert(3, "destination_name", df.destination.map(nm))
            check(df.origin_name.notna().all() and df.destination_name.notna().all(), f"{path.name}: every code named")
            df = df.sort_values("value_musd", ascending=False).reset_index(drop=True)
            write_csv(df, path)
            if nm is FIPS_NAME:
                long.append(df[["origin", "destination", "origin_name", "destination_name", "value_musd", "tons_k",
                                "tonmiles_gc_m"]].assign(year=y))
        nodes = nodes.merge(within[["origin", "value_musd", "tons_k"]].rename(
            columns={"origin": "cfs_area", "value_musd": "within_value_musd", "tons_k": "within_tons_k"}),
            on="cfs_area", how="left").fillna({"within_value_musd": 0, "within_tons_k": 0})
        nodes[["within_value_musd", "within_tons_k"]] = nodes[["within_value_musd", "within_tons_k"]].round(3)
        write_csv(nodes, fa / f"nodes_cfs_areas_{y}.csv")
    write_csv(pd.concat(long, ignore_index=True), fs / "flows_cfs_state_all_years_long.csv")
    write_csv(totals, fs / "regions_states_cfs_totals.csv")
    write_csv(sn, fs / "nodes_states.csv")


# ======================================================================================
# Projects (linked: the project file names the CSV files next to it)
# ======================================================================================

def make_project(folder: Path, name: str, nodes_csv: str, node_id: str, flows_csv: str, volume: str, title: str,
                 flow_legend: str, top: int, regions, totals_csv: str | None = None, join: tuple | None = None,
                 net_field: str | None = None, region_legend: str = "", region_breaks: str | None = None) -> None:
    import flowmapper_org as fm
    p = fm.Project.from_data(folder / nodes_csv, folder / flows_csv, node_id=node_id, x="lon", y="lat",
                             origin="origin", destination="destination", volume=volume, name=title,
                             regions=regions, region_table=(folder / totals_csv) if totals_csv else None)
    if totals_csv:
        p.region_join.update(CSVId=join[0], geoId=join[1], value=net_field)
        p.region_settings.update(cfMethod="ManualBreak", breakInput=region_breaks, clsNum=len(region_breaks.split()) - 1,
                                 clrScheme="RdBu", fillOpacity=80, strokeColor="#ffffff", strokeWidth=0.5,
                                 ifMapRegionAttribute=True, attrSource="csv", legendTitle=region_legend,
                                 fillColorNoAttr="#e0e0e0")
    else:
        p.region_settings.update(ifMapRegionAttribute=False, fillOpacity=60, strokeColor="#ffffff", strokeWidth=0.5)
    p.node_settings.update(ifMapAttribute=False, noAttrRadius=2, noAttrFillColor="#333333", showNoFlowNodes=False,
                           strokeWidth=0)
    p.flow_settings.update(flowStyleName="nyt", cfMethod="NaturalBreak", clsNum=5, clrScheme="Custom",
                           minCustomColor="#94d2bd", maxCustomColor="#005f73", widthMin=1, widthMax=14,
                           numTopFlows=top, fillOpacity=85, strokeWidth=0.3, legendTitle=flow_legend)
    p.basemap_settings.update(projection="abEqAreaUS", baseMap="esriLightGray", ifAddTitle=True, title=title,
                              titleSize=22)
    dst = folder / f"flowmapper_{name}.json"
    p.save(dst, data="linked", indent=2)
    notices = getattr(p, "save_notices", None)
    check(not notices, f"{dst.relative_to(OUT).as_posix()}: linked project, every dataset is a file ({notices or 'no notices'})")
    try:
        p.save_map(dst.with_suffix(".png"), width=1400, height=900, dpi=110)
        print(f"  wrote {dst.with_suffix('.png').relative_to(OUT).as_posix()}")
    except Exception as e:  # preview only
        print(f"  (preview not rendered: {e})")


# ======================================================================================

def main() -> None:
    if "--download" in sys.argv:
        print("== download ->", DL)
        download()
    extract()

    print("\n== lookups and nodes")
    zones, sctg = faf_lookups()
    zones, zone_gj = zone_geometry(zones)
    sn = state_nodes()

    if "--projects-only" not in sys.argv:
        build_faf(zones, zone_gj, sctg, sn)
        build_cfs(zones, sn)

    print("\n== projects")
    breaks = "-500000 -100000 -25000 -5000 0 5000 25000 100000 500000"
    make_project(OUT / "faf5_zone_to_zone", "faf5_zone_2024", "nodes_faf5_zones.csv", "faf_zone",
                 "flows_faf5_zone_2024.csv", "tons_k", "Freight flows between FAF zones, 2024 (FAF5.7.1)",
                 "Thousand tons, 2024", 300, OUT / "faf5_zone_to_zone" / "regions_faf5_zones.geojson",
                 "regions_faf5_zone_totals.csv", ("faf_zone", "faf_zone"), "net_2024", "Net inflow, thousand tons",
                 breaks)
    make_project(OUT / "faf5_state_to_state", "faf5_state_2024", "nodes_states.csv", "fips",
                 "flows_faf5_state_2024.csv", "tons_k", "Freight flows between states, 2024 (FAF5.7.1)",
                 "Thousand tons, 2024", 150, "us-states", "regions_states_faf5_totals.csv", ("name", "name"),
                 "net_2024", "Net inflow, thousand tons", breaks)
    make_project(OUT / "cfs_area_to_area", "cfs_area_2022", "nodes_cfs_areas_2022.csv", "cfs_area",
                 "flows_cfs_area_2022.csv", "value_musd", "Shipments between CFS areas, 2022 (Commodity Flow Survey)",
                 "Shipment value, million dollars, 2022", 300, "us-states")
    make_project(OUT / "cfs_state_to_state", "cfs_state_2022", "nodes_states.csv", "fips", "flows_cfs_state_2022.csv",
                 "value_musd", "Shipments between states, 2022 (Commodity Flow Survey)",
                 "Shipment value, million dollars, 2022", 150, "us-states", "regions_states_cfs_totals.csv",
                 ("name", "name"), "net_value_2022", "Net inflow, million dollars",
                 "-1000000 -100000 -25000 -5000 0 5000 25000 100000 1000000")

if __name__ == "__main__":
    main()
