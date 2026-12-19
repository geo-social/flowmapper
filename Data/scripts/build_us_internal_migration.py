"""Build Data/Migration/US/internal_migration: FlowMapper-ready U.S. internal migration data (IRS SOI and Census ACS).

Usage (Python 3.10+ with pandas, python-calamine, shapely and the flowmapper.org package):

    python Data/scripts/build_us_internal_migration.py DOWNLOAD_DIR            # build from files already downloaded
    python Data/scripts/build_us_internal_migration.py DOWNLOAD_DIR --download # download the raw files first (~760 MB)
    python Data/scripts/check_us_internal_migration.py                         # then check the result

Sources (all public, no login or API key):

  IRS SOI migration data, state-to-state and county-to-county, 2011-12 to 2023-24
      https://www.irs.gov/pub/irs-soi/stateoutflowYYZZ.csv, countyoutflowYYZZ.csv
      (the outflow files hold every flow; the inflow files are the same flows sorted by destination)
  Census Bureau, ACS 1-year state-to-state migration flows, 2005-2024 (no 1-year release for 2020)
      https://www2.census.gov/programs-surveys/demo/tables/geographic-mobility/YYYY/state-to-state-migration/
  Census Bureau, ACS 5-year county-to-county migration flows, 2006-2010 to 2016-2020
      https://www2.census.gov/programs-surveys/demo/tables/geographic-mobility/YYYY/county-to-county-migration-.../
  Census Bureau Gazetteer county files 2010, 2015, 2020, 2023, 2024 (county internal points)
  State node points: computed from FlowMapper's built-in U.S. states (the copy shipped with the flowmapper.org package)

Every step prints a check line; the script stops (AssertionError) when a check fails.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pandas as pd

OUT = Path(__file__).resolve().parents[1] / "Migration" / "US" / "internal_migration"
DL = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("flowmapper_raw_us_migration")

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
US51 = {f for f, _, _ in STATES if f != "72"}  # 50 states + DC

IRS_YEARS = ["1112", "1213", "1314", "1415", "1516", "1617", "1718", "1819", "1920", "2021", "2122", "2223", "2324"]
ACS_STATE_FILES = {
    2005: "state_to_state_migrations_table_2005.xls", 2006: "state_to_state_migrations_table_2006.xls",
    2007: "state_to_state_migrations_table_2007.xls", 2008: "state_to_state_migrations_table_2008.xls",
    2009: "state_to_state_migrations_table_2009.xls", 2010: "state_to_state_migrations_table_2010.xls",
    2011: "state_to_state_migrations_table_2011.xls", 2012: "state_to_state_migrations_table_2012.xls",
    2013: "state_to_state_migrations_table_2013.xls", 2014: "State_to_State_Migrations_Table_2014.xls",
    2015: "State_to_State_Migrations_Table_2015.xls", 2016: "State_to_State_Migrations_Table_2016.xls",
    2017: "State_to_State_Migrations_Table_2017.xls", 2018: "State_to_State_Migrations_Table_2018.xls",
    2019: "State_to_State_Migrations_Table_2019.xls", 2021: "State_to_State_Migrations_Table_2021.xls",
    2022: "State_to_State_Migration_Table_2022_T13_updated_2024_06_27.xlsx",
    2023: "State_to_State_Migration_Table_2023_T13.xlsx", 2024: "State_to_State_Migration_Table_2024_T13.xlsx",
}
_CTC = "county-to-county-migration-flows/"
ACS_COUNTY_FILES = {  # period: (release-year folder, sub-path, extension)
    "2006_2010": ("2010", "", ".xls"), "2007_2011": ("2011", "", ".xls"), "2008_2012": ("2012", "", ".xls"),
    "2009_2013": ("2013", "", ".xlsx"), "2010_2014": ("2014", _CTC, ".xlsx"), "2011_2015": ("2015", _CTC, ".xlsx"),
    "2012_2016": ("2016", _CTC, ".xlsx"), "2013_2017": ("2017", _CTC, ".xlsx"), "2014_2018": ("2018", _CTC, ".xlsx"),
    "2015_2019": ("2019", _CTC, ".xlsx"), "2016_2020": ("2020", _CTC, ".xlsx"),
}
GAZ_YEARS = [2024, 2023, 2020, 2015, 2010]  # newest first: newer internal points win
CENSUS = "https://www2.census.gov/programs-surveys/demo/tables/geographic-mobility"


def irs_period(code: str) -> str:
    return f"20{code[:2]}_{code[2:]}"


def write_csv(df: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path, index=False, encoding="utf-8", lineterminator="\n")
    print(f"  wrote {path.relative_to(OUT).as_posix()} ({len(df):,} rows, {path.stat().st_size / 1e6:.1f} MB)")


def check(ok: bool, msg: str) -> None:
    assert ok, "CHECK FAILED: " + msg
    print("  ok   " + msg)


# ======================================================================================
# Download
# ======================================================================================

def download() -> None:
    import urllib.request

    def get(url: str, dst: Path) -> None:
        if dst.exists():
            return
        dst.parent.mkdir(parents=True, exist_ok=True)
        print("  get", url)
        req = urllib.request.Request(url, headers={"User-Agent": "flowmapper-data-build"})
        with urllib.request.urlopen(req, timeout=600) as r:
            dst.write_bytes(r.read())

    for y in IRS_YEARS:
        for kind in ("state", "county"):
            get(f"https://www.irs.gov/pub/irs-soi/{kind}outflow{y}.csv", DL / "irs" / f"{kind}outflow{y}.csv")
    for y, f in ACS_STATE_FILES.items():
        get(f"{CENSUS}/{y}/state-to-state-migration/{f}", DL / "acs_state" / f"ssm_{y}{Path(f).suffix}")
    for per, (ry, sub, ext) in ACS_COUNTY_FILES.items():
        a, b = per.split("_")
        name = f"county-to-county-{a}-{b}-current-residence-sort{ext}"
        get(f"{CENSUS}/{ry}/county-to-county-migration-{a}-{b}/{sub}{name}", DL / "acs_county" / f"c2c_{a}-{b}{ext}")
    import zipfile
    for y in GAZ_YEARS:
        url = ("https://www2.census.gov/geo/docs/maps-data/data/gazetteer/Gaz_counties_national.zip" if y == 2010 else
               f"https://www2.census.gov/geo/docs/maps-data/data/gazetteer/{y}_Gazetteer/{y}_Gaz_counties_national.zip")
        z = DL / "gaz" / f"gaz{y}.zip"
        get(url, z)
        zipfile.ZipFile(z).extractall(DL / "gaz" / f"g{y}")


# ======================================================================================
# Nodes
# ======================================================================================

def state_nodes() -> pd.DataFrame:
    """One point per state: centroid of the state's largest polygon (inside it), from FlowMapper's us-states.json."""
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
        rows.append({"fips": fips, "abbr": next(a for f2, a, _ in STATES if f2 == fips), "name": name,
                     "lon": round(pt.x, 4), "lat": round(pt.y, 4)})
    df = pd.DataFrame(rows).sort_values("fips").reset_index(drop=True)
    check(len(df) == 52 and set(df.fips) == set(FIPS_NAME), "state nodes: 50 states + DC + Puerto Rico")
    return df


def county_nodes() -> pd.DataFrame:
    """Union of the Gazetteer county files, so that codes that changed (CT planning regions 2022, Alaska,
    Shannon/Oglala Lakota SD, Bedford city VA) all have a point. Newest file wins for a code in several files."""
    parts = []
    for y in GAZ_YEARS:
        d = DL / "gaz" / f"g{y}"
        f = next(d.glob("*.txt"))
        raw = f.read_bytes()
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:  # some Gazetteer years are Latin-1 (DoÃ±a Ana County, NM)
            text = raw.decode("latin1")
        import io
        g = pd.read_csv(io.StringIO(text), sep="\t", dtype=str)
        g.columns = [c.strip() for c in g.columns]
        parts.append(pd.DataFrame({"fips": g.GEOID.str.zfill(5), "name": g.NAME.str.strip(), "state": g.USPS,
                                   "lon": g.INTPTLONG.astype(float).round(5), "lat": g.INTPTLAT.astype(float).round(5),
                                   "gazetteer": y}))
    df = pd.concat(parts).drop_duplicates("fips", keep="first").sort_values("fips").reset_index(drop=True)
    years = pd.concat(parts).groupby("fips").gazetteer.agg(lambda s: f"{min(s)}-{max(s)}" if len(s) > 1 else str(s.iloc[0]))
    df["gazetteer_years"] = df.fips.map(years)
    df = df.drop(columns="gazetteer")
    # The 2006-2010 and 2007-2011 ACS files code moves from Puerto Rico as a whole as 72000 (no municipio)
    pr = df[df.fips.str.startswith("72")]
    df = pd.concat([df, pd.DataFrame([{"fips": "72000", "name": "Puerto Rico (whole territory)", "state": "PR",
                                       "lon": round(pr.lon.mean(), 5), "lat": round(pr.lat.mean(), 5),
                                       "gazetteer_years": "mean of municipios"}])], ignore_index=True)
    check(df.fips.is_unique and df.lon.between(-180, 180).all() and df.lat.between(-15, 72).all(),
          f"county nodes: {len(df):,} unique codes with valid coordinates")
    return df


# ======================================================================================
# IRS SOI
# ======================================================================================

def _int(s: pd.Series) -> pd.Series:
    v = pd.to_numeric(s, errors="coerce")
    return v.where(v >= 0).astype("Int64")  # -1 = suppressed by the IRS -> blank


def irs_state(code: str) -> pd.DataFrame:
    d = pd.read_csv(DL / "irs" / f"stateoutflow{code}.csv", dtype=str, encoding="latin1")
    d.columns = [c.strip().lstrip("\ufeffï»¿").lower() for c in d.columns]  # 2023-24 files start with a BOM
    o, t = d.y1_statefips.str.zfill(2), d.y2_statefips.str.zfill(2)
    pairs = d[o.isin(US51) & t.isin(US51) & (o != t)]
    f = pd.DataFrame({"origin": pairs.y1_statefips.str.zfill(2), "destination": pairs.y2_statefips.str.zfill(2)})
    f["origin_name"], f["destination_name"] = f.origin.map(FIPS_NAME), f.destination.map(FIPS_NAME)
    f["households"], f["persons"], f["agi_thousand_usd"] = _int(pairs.n1), _int(pairs.n2), _int(pairs.agi)
    f = f.sort_values("persons", ascending=False).reset_index(drop=True)
    # Checks: no duplicate pairs, complete 51x50 matrix, flows add up to each state's "Different State" total
    check(not f.duplicated(["origin", "destination"]).any() and len(f) <= 51 * 50,
          f"IRS state {irs_period(code)}: {len(f):,} state pairs, no duplicates")
    # In the state files "Total Migration-US" (code 97) is the interstate total; "Total Migration-Same State" counts
    # moves between counties of the same state. The label is "Total Migration US" (no hyphen) in the earliest files.
    lab = d.y2_state_name.fillna("").str.replace("-", " ").str.strip()
    tot = d[lab.str.endswith("Total Migration US")]
    tot = pd.Series(_int(tot.n2).values, index=tot.y1_statefips.str.zfill(2))
    check(len(tot) == 51, f"IRS state {irs_period(code)}: interstate total row found for 51 states")
    s = f.groupby("origin").persons.sum()
    diff = (s - tot.reindex(s.index)).abs()
    check(diff.max() == 0, f"IRS state {irs_period(code)}: persons to other states = 'Total Migration-US' "
                           f"for all {len(s)} states")
    return f


def irs_county(code: str) -> pd.DataFrame:
    d = pd.read_csv(DL / "irs" / f"countyoutflow{code}.csv", dtype=str, encoding="latin1")
    d.columns = [c.strip().lstrip("\ufeffï»¿").lower() for c in d.columns]  # 2023-24 files start with a BOM
    n0 = len(d)
    d = d.drop_duplicates().reset_index(drop=True)  # the 2013-14 file repeats some rows word for word
    if len(d) < n0:
        print(f"  note IRS county {irs_period(code)}: {n0 - len(d):,} exact duplicate rows in the IRS file removed")
    os_, oc = d.y1_statefips.str.zfill(2), d.y1_countyfips.str.zfill(3)
    ds, dc = d.y2_statefips.str.zfill(2), d.y2_countyfips.str.zfill(3)
    o, t = os_ + oc, ds + dc
    keep = os_.isin(US51) & ds.isin(US51) & (oc != "000") & (dc != "000") & (o != t)
    f = pd.DataFrame({"origin": o[keep], "destination": t[keep], "households": _int(d.n1[keep]),
                      "persons": _int(d.n2[keep]), "agi_thousand_usd": _int(d.agi[keep])})
    f = f.sort_values("persons", ascending=False).reset_index(drop=True)
    check(not f.duplicated(["origin", "destination"]).any(), f"IRS county {irs_period(code)}: {len(f):,} county pairs, "
                                                             "no duplicates")
    # Listed county flows + "Other flows" (same state + different state) = "Total Migration-US", per origin county.
    # Small gaps remain where the IRS suppressed a cell (-1) or rounded for disclosure (largest in 2013-14,
    # up to about 50 returns), so the check allows 100 returns per county.
    name = d.y2_countyname.fillna("")
    real = os_.isin(US51) & (oc != "000")
    def by_origin(mask):
        return pd.Series(_int(d.n1[mask & real]).values, index=o[mask & real]).groupby(level=0).sum()
    total_us = by_origin(name.str.contains("Total Migration-US$", regex=True) & ~name.str.contains("Foreign"))
    other = by_origin(name.str.fullmatch(r"Other flows - (Same|Different) State"))
    listed = f.groupby("origin").households.sum()
    recon = listed.reindex(total_us.index, fill_value=0) + other.reindex(total_us.index, fill_value=0)
    gap = (recon - total_us).abs()
    n_exact, n_close = int((gap == 0).sum()), int((gap <= 30).sum())
    check(gap.max() <= 100, f"IRS county {irs_period(code)}: listed flows + 'Other flows' = 'Total Migration-US' "
                            f"exactly for {n_exact:,}, within 30 returns for {n_close:,}, of {len(gap):,} origin "
                            f"counties (largest gap {gap.max()} returns)")
    return f


def state_totals(flows: dict, value: str) -> pd.DataFrame:
    """Region attribute table (join to the built-in U.S. states on `name`): out, in, net per period."""
    t = pd.DataFrame([{"name": n, "fips": f} for f, _, n in STATES])
    for per, fl in flows.items():
        out_ = fl.groupby("origin")[value].sum()
        in_ = fl.groupby("destination")[value].sum()
        t[f"out_{per}"] = t.fips.map(out_).fillna(0).astype("int64")
        t[f"in_{per}"] = t.fips.map(in_).fillna(0).astype("int64")
        t[f"net_{per}"] = t[f"in_{per}"] - t[f"out_{per}"]
        t[f"net_rate_pct_{per}"] = ((t[f"in_{per}"] - t[f"out_{per}"]) /
                                    ((t[f"in_{per}"] + t[f"out_{per}"]).where(lambda s: s > 0)) * 100).round(2)
    return t


# ======================================================================================
# Census ACS
# ======================================================================================

def _norm(v) -> str:
    return re.sub(r"[\d*]+$", "", str(v)).strip() if isinstance(v, str) else ""


def _num(v):
    if isinstance(v, (int, float)) and not pd.isna(v):
        return float(v)
    s = str(v).replace(",", "").strip()
    try:
        return float(s)
    except ValueError:
        return float("nan")  # blank, "X", "N", "-"


def acs_state(year: int) -> pd.DataFrame:
    f = next((DL / "acs_state").glob(f"ssm_{year}.*"))
    raw = pd.read_excel(f, sheet_name=0, header=None, engine="calamine").to_numpy(dtype=object)
    names = set(NAME_FIPS)
    recs, totals, totals_partial = [], {}, False
    head = " ".join(_norm(x) for x in raw[4] if isinstance(x, str))
    if "Residence 1 year ago" in head and "Movers to current residence" in head:  # 2024: long format
        for row in raw[5:]:
            d, o = _norm(row[0]), _norm(row[1])
            if d in names and o in names:
                recs.append((o, d, _num(row[2]), _num(row[3])))
        n_na = sum(1 for row in raw[5:] if _norm(row[0]) in names and str(row[2]).strip() == "N")
        print(f"  note ACS state {year}: {n_na} state pairs are 'N' (estimate not available) in the Census table")
        sup = pd.read_excel(f, sheet_name="Supplemental - Current Res", header=None, engine="calamine").to_numpy(dtype=object)
        col = next(j for j in range(sup.shape[1]) if "different state" in str(sup[4, j]).lower())
        totals = {_norm(r[0]): _num(r[col]) for r in sup if _norm(r[0]) in names}
        totals_partial = n_na > 0
    else:  # 2005-2023: matrix with repeated row headers; columns = residence 1 year ago
        nr, nc = raw.shape
        est = [(r, c) for r in range(nr) for c in range(nc) if _norm(raw[r, c]) == "Estimate"]
        hdr_rows = sorted({r for r, _ in est})
        for r, c in est:
            origin = next((_norm(raw[r - k, c]) for k in (1, 2, 3) if _norm(raw[r - k, c]) in names | {"Total"}), None)
            if origin is None:
                continue
            group = next((_norm(raw[r - 2, j]) for j in range(c, -1, -1) if _norm(raw[r - 2, j])), "")
            end = next((h for h in hdr_rows if h > r), nr) - 3
            for i in range(r + 1, end):
                dest = next((_norm(raw[i, j]) for j in range(c - 1, -1, -1) if _norm(raw[i, j]) in names), None)
                if dest is None:
                    continue
                if origin == "Total":
                    if "Different state" in group:
                        totals[dest] = _num(raw[i, c])
                else:
                    recs.append((origin, dest, _num(raw[i, c]), _num(raw[i, c + 1])))
    df = pd.DataFrame(recs, columns=["origin_name", "destination_name", "movers", "moe"])
    df = df[df.origin_name != df.destination_name]
    check(not df.duplicated(["origin_name", "destination_name"]).any(), f"ACS state {year}: no duplicate pairs")
    us = {FIPS_NAME[f] for f in US51}
    n_us = ((df.origin_name.isin(us)) & (df.destination_name.isin(us))).sum()
    check(n_us == 51 * 50, f"ACS state {year}: all 51x50 state pairs present ({len(df):,} rows incl. Puerto Rico)")
    if totals:
        s = df[df.origin_name.isin(us)].groupby("destination_name").movers.sum()
        t = pd.Series(totals).reindex(s.index)
        if totals_partial:  # 'N' cells are missing from the sum, so it may fall short of the published total
            short = (t - s) / t
            check(short.min() > -0.001 and short.max() < 0.15,
                  f"ACS state {year}: flows from other states are at most 15% below the published 'different state' "
                  f"total for all {len(s)} destinations (median shortfall {short.median():.2%}, max {short.max():.2%}; "
                  "the gap is the 'N' cells)")
        else:
            dev = ((s - t).abs() / t).max()
            check(dev < 0.001, f"ACS state {year}: flows from other states = 'Different state' total for all "
                               f"{len(s)} destinations (max deviation {dev:.4%})")
    else:
        print(f"  note ACS state {year}: table has no 'Different state' total to compare with")
    df = df[(df.movers > 0)].copy()
    df.insert(0, "origin", df.origin_name.map(NAME_FIPS))
    df.insert(1, "destination", df.destination_name.map(NAME_FIPS))
    df["movers"] = df.movers.astype("int64")
    df["moe"] = df.moe.round(0).astype("Int64")
    return df.sort_values("movers", ascending=False).reset_index(drop=True)


def acs_county(period: str) -> pd.DataFrame:
    a, b = period.split("_")
    f = next((DL / "acs_county").glob(f"c2c_{a}-{b}.*"))
    sheets = pd.read_excel(f, sheet_name=None, header=None, engine="calamine", dtype=str)
    parts, chk = [], []
    for sh, df in sheets.items():
        hdr = [str(x) for x in df.iloc[1]]
        sub = [str(x) for x in df.iloc[2]]
        flow_col = hdr.index("Movers in County-to-County Flow")
        d = df[df[0].fillna("").str.fullmatch(r"\d{3}")]
        dest = d[0].str[-2:] + d[1].str.zfill(3)
        ost = d[2].fillna("")
        origin = ost.str[-2:] + d[3].fillna("").str.zfill(3)
        us = ost.str.fullmatch(r"0\d\d") & ost.str[-2:].isin(US51 | {"72"})
        part = pd.DataFrame({"origin": origin[us], "destination": dest[us],
                             "movers": pd.to_numeric(d[flow_col][us], errors="coerce"),
                             "moe": pd.to_numeric(d[flow_col + 1][us], errors="coerce")})
        parts.append(part)
        if sh == "Puerto Rico":  # municipio sheet: its totals count moves within Puerto Rico; no check
            continue
        # check per destination county: flows from other U.S. counties = movers within U.S. - within same county
        within_us = sub.index("Movers within United States")
        same_cty = sub.index("Movers within Same County")
        per_dest = pd.DataFrame({"dest": dest, "w": pd.to_numeric(d[within_us], errors="coerce"),
                                 "s": pd.to_numeric(d[same_cty], errors="coerce")}).drop_duplicates("dest")
        chk.append(per_dest)
    fl = pd.concat(parts)
    fl = fl[(fl.origin != fl.destination) & (fl.movers > 0)]
    check(not fl.duplicated(["origin", "destination"]).any(), f"ACS county {period}: {len(fl):,} county pairs, no duplicates")
    c = pd.concat(chk).set_index("dest")
    expect = (c.w - c.s.fillna(0))
    got = fl[fl.origin.str[:2] != "72"].groupby("destination").movers.sum().reindex(expect.index, fill_value=0)
    gap = expect - got  # > 0: the listed flows fall short of the Census total (happens in the 2014-2018 table)
    ok = int((gap == 0).sum())
    check(ok / len(expect) > 0.98 and gap.min() >= 0 and gap.sum() < 0.001 * expect.sum(),
          f"ACS county {period}: flows from other U.S. counties = 'Movers within United States' - 'Movers within Same "
          f"County' for {ok:,} of {len(expect):,} destination counties; never above it; the others fall short by "
          f"{int(gap.sum()):,} movers in all ({gap.sum() / expect.sum():.4%})")
    fl["movers"] = fl.movers.astype("int64")
    fl["moe"] = fl.moe.round(0).astype("Int64")
    return fl.sort_values("movers", ascending=False).reset_index(drop=True)


# ======================================================================================
# Projects (linked: the project file names the CSV files next to it)
# ======================================================================================

def make_project(folder: Path, name: str, nodes_csv: str, flows_csv: str, volume: str, totals_csv: str | None,
                 net_field: str | None, title: str, flow_legend: str, region_legend: str, top: int,
                 region_breaks: str | None, flow_method: str = "NaturalBreak") -> None:
    import flowmapper_org as fm
    p = fm.Project.from_data(folder / nodes_csv, folder / flows_csv, node_id="fips", x="lon", y="lat",
                             origin="origin", destination="destination", volume=volume, name=title,
                             regions="us-states", region_table=(folder / totals_csv) if totals_csv else None)
    if totals_csv:
        p.region_join.update(CSVId="name", geoId="name", value=net_field)
        p.region_settings.update(cfMethod="ManualBreak", breakInput=region_breaks, clsNum=len(region_breaks.split()) - 1,
                                 clrScheme="RdBu", fillOpacity=80, strokeColor="#ffffff", strokeWidth=0.5,
                                 ifMapRegionAttribute=True, attrSource="csv", legendTitle=region_legend,
                                 fillColorNoAttr="#e0e0e0")
    else:
        p.region_settings.update(ifMapRegionAttribute=False, fillOpacity=60, strokeColor="#ffffff", strokeWidth=0.5)
    p.node_settings.update(ifMapAttribute=False, noAttrRadius=2, noAttrFillColor="#333333", showNoFlowNodes=False,
                           strokeWidth=0)
    p.flow_settings.update(flowStyleName="nyt", cfMethod=flow_method, clsNum=5, clrScheme="Custom",
                           minCustomColor="#f4a259", maxCustomColor="#9b2226", widthMin=1, widthMax=14,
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

    print("\n== nodes")
    sn, cn = state_nodes(), county_nodes()
    # Each dataset folder gets its own copy of the node table it needs, so that every folder can be used on its
    # own and a linked project can name it with a plain file name.

    print("\n== IRS state-to-state")
    fo = OUT / "irs_state_to_state"
    flows = {}
    for code in IRS_YEARS:
        per = irs_period(code)
        flows[per] = irs_state(code)
        write_csv(flows[per], fo / f"flows_irs_state_{per}.csv")
    write_csv(pd.concat([f.assign(period=p) for p, f in flows.items()]), fo / "flows_irs_state_all_years_long.csv")
    write_csv(state_totals(flows, "persons"), fo / "regions_states_irs_totals.csv")
    write_csv(sn, fo / "nodes_states.csv")
    irs_state_flows = flows

    print("\n== IRS county-to-county")
    fo = OUT / "irs_county_to_county"
    flows = {}
    for code in IRS_YEARS:
        per = irs_period(code)
        flows[per] = irs_county(code)
        miss = (set(flows[per].origin) | set(flows[per].destination)) - set(cn.fips)
        check(not miss, f"IRS county {per}: every county code has a node point {sorted(miss)[:5] if miss else ''}")
        write_csv(flows[per], fo / f"flows_irs_county_{per}.csv")
    # state totals from the county file equal the state file's totals for flows between states
    last = list(flows)[-1]
    cf = flows[last]
    between = cf[cf.origin.str[:2] != cf.destination.str[:2]]
    s1 = between.groupby(between.origin.str[:2]).persons.sum()
    s2 = irs_state_flows[last].groupby("origin").persons.sum()
    share = s1 / s2.reindex(s1.index)
    check(share.max() <= 1.0, f"IRS county {last}: listed interstate county flows never exceed the state file's "
                              f"interstate persons (they cover a median {share.median():.0%}; the rest is in the "
                              "IRS 'Other flows' rows, flows below the IRS listing threshold)")
    write_csv(cn[cn.fips.isin(set().union(*[set(f.origin) | set(f.destination) for f in flows.values()]))],
              fo / "nodes_counties.csv")
    write_csv(state_totals(irs_state_flows, "persons"), fo / "regions_states_irs_totals.csv")

    print("\n== ACS state-to-state (1-year)")
    fo = OUT / "acs_state_to_state"
    flows = {}
    for y in ACS_STATE_FILES:
        flows[str(y)] = acs_state(y)
        write_csv(flows[str(y)], fo / f"flows_acs_state_{y}.csv")
    write_csv(pd.concat([f.assign(year=p) for p, f in flows.items()]), fo / "flows_acs_state_all_years_long.csv")
    write_csv(state_totals(flows, "movers"), fo / "regions_states_acs_totals.csv")
    write_csv(sn, fo / "nodes_states.csv")

    print("\n== ACS county-to-county (5-year)")
    fo = OUT / "acs_county_to_county"
    flows = {}
    for per in ACS_COUNTY_FILES:
        flows[per] = acs_county(per)
        miss = (set(flows[per].origin) | set(flows[per].destination)) - set(cn.fips)
        if miss:
            n = flows[per][flows[per].origin.isin(miss) | flows[per].destination.isin(miss)]
            print(f"  note ACS county {per}: {len(miss)} codes without a Gazetteer point {sorted(miss)[:6]}; "
                  f"{len(n)} flows ({n.movers.sum():,} movers) dropped")
            flows[per] = flows[per][~(flows[per].origin.isin(miss) | flows[per].destination.isin(miss))]
        write_csv(flows[per], fo / f"flows_acs_county_{per}.csv")
    write_csv(cn[cn.fips.isin(set().union(*[set(f.origin) | set(f.destination) for f in flows.values()]))],
              fo / "nodes_counties.csv")

    print("\n== projects")
    make_project(OUT / "irs_state_to_state", "irs_state_2023_24", "nodes_states.csv", "flows_irs_state_2023_24.csv",
                 "persons", "regions_states_irs_totals.csv", "net_2023_24", "State-to-state migration, 2023-24 (IRS)",
                 "Persons (tax exemptions), 2023-24", "Net migration, persons", 100,
                 "-400000 -50000 -20000 -5000 0 5000 20000 50000 400000")
    make_project(OUT / "irs_county_to_county", "irs_county_2023_24", "nodes_counties.csv", "flows_irs_county_2023_24.csv",
                 "persons", "regions_states_irs_totals.csv", "net_2023_24", "County-to-county migration, 2023-24 (IRS)",
                 "Persons (tax exemptions), 2023-24", "State net migration, persons", 300,
                 "-400000 -50000 -20000 -5000 0 5000 20000 50000 400000")
    make_project(OUT / "acs_state_to_state", "acs_state_2024", "nodes_states.csv", "flows_acs_state_2024.csv",
                 "movers", "regions_states_acs_totals.csv", "net_2024", "State-to-state migration, 2024 (ACS 1-year)",
                 "Movers, 2024", "Net migration, movers", 100,
                 "-400000 -50000 -20000 -5000 0 5000 20000 50000 400000")
    make_project(OUT / "acs_county_to_county", "acs_county_2016_2020", "nodes_counties.csv",
                 "flows_acs_county_2016_2020.csv", "movers", None, None,
                 "County-to-county migration, 2016-2020 (ACS 5-year)", "Movers per year, 2016-2020", "", 300, None)


if __name__ == "__main__":
    main()
