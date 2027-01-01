"""Settings as nested dictionaries: names, checking, short forms and the way back."""
from __future__ import annotations

import json

import pytest

from flowmapper_org import SpecError, json_schema, options
from flowmapper_org import spec as S
from flowmapper_org.project import Project

START = S._start()


def apply(spec, state=START):
    return S.apply_spec(state, spec)


def settings(spec, block="flow_settings"):
    return getattr(apply(spec).project, block)


# ------------------------------------------------------------------ the table of options
def test_every_project_setting_has_a_name():
    """A new setting of the web app must get an option (or be listed here with the reason)."""
    from flowmapper_org._schema import SCHEMA
    from flowmapper_org.project import BLOCK_ATTRS, SYMBOLOGY_DEFAULTS
    known = set()
    for o in S.OPTIONS.values():
        for k in o.key if isinstance(o.key, tuple) else (o.key,):
            known.add((o.attr, k))
            known.add((o.attr, str(k).split(".")[0]))
    not_settings = {("node_settings", "titleWidth"), ("flow_settings", "titleWidth"),   # constants
                    ("flow_settings", "lineCurves"),                                     # curves kept by arrange_lines()
                    ("node_settings", "ifMapAttribute"), ("region_settings", "ifMapRegionAttribute"),   # size.by, color.by
                    ("region_settings", "attrSource"), ("flow_settings", "flowLinGradStops")}   # follow from the column and from color.middle
    keys = {(BLOCK_ATTRS[b], k) for b, block in SCHEMA.items() for k in block}
    assert keys - known - not_settings == set()
    assert {("flow_settings", "symbology." + k) for k in SYMBOLOGY_DEFAULTS} - known == {("flow_settings", "symbology.bundleStrength")}


@pytest.mark.parametrize("o", S.OPTIONS.values(), ids=lambda o: o.path)
def test_reading_gives_what_was_written(o):
    state = START.copy()
    v = o.read(state)
    if v is None or isinstance(o.kind, S.Column):
        return
    assert o.kind.parse(v, state) == v
    o.write(state, v)
    assert o.read(state) == v


@pytest.mark.parametrize("o", [o for o in S.OPTIONS.values() if isinstance(o.kind, S.Choice)], ids=lambda o: o.path)
def test_every_choice(o):
    from flowmapper_org._schema import SCHEMA
    from flowmapper_org.project import BLOCK_ATTRS
    for name, stored in o.kind.names.items():
        state = START.copy()
        for written in (name, str(name).upper(), str(name).replace(" ", "_"), stored):
            assert o.kind.parse(written, state) == name
        o.write(state, name)
        assert o.read(state) == name
    if o.attr and isinstance(o.key, str) and "." not in o.key and o.key != "clrScheme":
        block = {a: b for b, a in BLOCK_ATTRS.items()}[o.attr]
        listed = SCHEMA[block].get(o.key, {}).get("options")
        if listed:
            assert set(o.kind.names.values()) == set(listed)   # the web app's menu


def test_projections_and_basemaps_are_complete():
    from flowmapper_org.projections import NORTH_ARROW_STYLES, PROJECTIONS
    from flowmapper_org.render.layers import BASEMAP_TILES
    assert set(S.PROJECTION_NAMES.values()) == set(PROJECTIONS)
    assert set(S.BASEMAP.names.values()) == set(BASEMAP_TILES)
    assert set(S.OPTIONS["map.north_arrow.style"].kind.names) == set(NORTH_ARROW_STYLES)
    for p in PROJECTIONS.values():
        assert S.PROJECTION.stored(S.PROJECTION.parse(p.label, START)) == p.name


@pytest.mark.parity
def test_ranges_are_those_of_the_web_app(js):
    from flowmapper_org._schema import SCHEMA
    from flowmapper_org.project import BLOCK_ATTRS
    ranges = js.eval("INPUT_RANGES")
    block = {a: b for b, a in BLOCK_ATTRS.items()}
    checked = 0
    for o in S.OPTIONS.values():
        if o.attr not in block or not isinstance(o.kind, (S.Number, S.Range)):
            continue
        for i, k in enumerate(o.key if isinstance(o.key, tuple) else (o.key,)):
            r = ranges.get((SCHEMA[block[o.attr]].get(k) or {}).get("element"))
            if not r or o.path == "flows.top":   # the web app stops at 1000 flows
                continue
            pct = 100 if o.get else 1
            if isinstance(o.kind, S.Range):
                assert (o.kind.low, o.kind.high)[i] == r[i], o.path
            else:
                assert [o.kind.low * pct, o.kind.high * pct] == r[:2], o.path
            checked += 1
    assert checked > 15


def test_json_schema_has_every_option():
    s = json.loads(json.dumps(json_schema()))
    for p in S.OPTIONS:
        node = s["properties"][p.split(".")[0]]
        for k in p.split(".")[1:]:
            node = (node["anyOf"][0] if "anyOf" in node else node)["properties"][k]
        assert node["description"]


def test_json_schema_file_is_current():
    from pathlib import Path
    f = Path(__file__).resolve().parents[1] / "docs" / "flowmap.schema.json"
    assert json.loads(f.read_text(encoding="utf-8")) == json_schema(), "run python -m devtools.gen_option_docs"


def test_options_table():
    t = options("flows.color")
    assert list(t.columns) == ["name", "description", "values", "default", "choices"] and "flows.color.scheme" in set(t["name"])
    assert "Albers USA" in options("map.projection").iloc[0]["choices"] and t.set_index("name").loc["flows.color.reverse", "choices"] is None
    with pytest.raises(SpecError, match="Did you mean 'flows'"):
        options("flws")


# ------------------------------------------------------------------ short forms
@pytest.mark.parametrize("given, stored", [
    ("Reds", dict(clrScheme="Reds", ifFlipColor=False)),
    ("reds_r", dict(clrScheme="Reds", ifFlipColor=True)),
    ("Yellow-Orange-Red", dict(clrScheme="YlOrRd")),
    ("default", dict(clrScheme="Black")),
    ("navy", dict(clrScheme="Custom", minCustomColor="#000080", maxCustomColor="#000080")),
    (["#F00", "black"], dict(clrScheme="Custom", minCustomColor="#ff0000", maxCustomColor="#000000")),
    ({"range": ["red", "blue"]}, dict(clrScheme="Custom", minCustomColor="#ff0000")),
    ({"origin": "red", "destination": "blue"}, dict(clrScheme="LinGrad", originColor="#ff0000", destinationColor="#0000ff", flowLinGradStops="2")),
    ({"middle": "white"}, dict(clrScheme="LinGrad", flowLinGradStops="3", flowLinGradMiddleColor="#ffffff")),
])
def test_flow_colors(given, stored):
    s = settings({"flows": {"color": given}})
    assert {k: s[k] for k in stored} == stored


@pytest.mark.parametrize("given, stored", [
    ("natural breaks", dict(cfMethod="NaturalBreak")), ("jenks", dict(cfMethod="NaturalBreak")), ("Quantiles", dict(cfMethod="Quantile")),
    (7, dict(cfMethod="Quantile", clsNum=7)), ([0, 100, 500, 1000.5], dict(cfMethod="ManualBreak", breakInput="0 100 500 1000.5")),
    ({"method": "equal interval", "count": 4}, dict(cfMethod="EqualInterval", clsNum=4)),
])
def test_classes(given, stored):
    s = settings({"flows": {"classes": given}})
    assert {k: s[k] for k in stored} == stored


def test_other_short_forms():
    s = settings({"flows": {"outline": "red", "width": 5, "opacity": 0.35, "bundle": 0.7, "legend": "Moves"}})
    assert (s["strokeColor"], s["widthMin"], s["widthMax"], s["fillOpacity"], s["legendTitle"]) == ("#ff0000", 5, 5, 35, "Moves")
    assert s["symbology"]["bundle"] is True and s["symbology"]["bundleStrength"] == 70
    assert settings({"flows.outline": False})["strokeWidth"] == 0
    n = settings({"nodes": {"size": "net flow", "color": "RdBu"}}, "node_settings")
    assert (n["ifMapAttribute"], n["volume"], n["clrScheme"]) == (True, "__fm:netflow", "RdBu")
    n = settings({"nodes": {"size": 6, "color": "white"}}, "node_settings")
    assert (n["ifMapAttribute"], n["noAttrRadius"], n["noAttrFillColor"]) == (False, 6, "#ffffff")
    b = settings({"map": {"title": "T", "description": {"text": "d"}, "basemap": "satellite", "north_arrow": "compass"}}, "basemap_settings")
    assert (b["ifAddTitle"], b["title"], b["ifAddDescription"], b["baseMap"], b["ifAddNorthArrow"]) == (True, "T", True, "esriWorldImaginary", True)
    assert settings({"map": {"basemap": False}}, "basemap_settings")["baseMapOpacity"] == 0


def test_dotted_names_and_keywords_are_the_same():
    a = S.read_spec(apply({"flows": {"color": {"scheme": "Blues"}, "top": 9}}), START)
    assert a == S.read_spec(apply({"flows.color.scheme": "Blues", "flows.top": 9}), START)
    assert a == S.read_spec(apply(S.nest_keywords({"flows_color_scheme": "Blues", "flows_top": 9})), START)
    assert a == {"flows": {"top": 9, "color": "Blues"}}


# ------------------------------------------------------------------ messages
@pytest.mark.parametrize("spec, message", [
    ({"flows": {"numTopFlow": 5}}, "Use 'flows.top'"), ({"flows": {"cfMethod": "Quantile"}}, "Use 'flows.classes.method'"),
    ({"flows": {"colour": "Reds"}}, "Use 'flows.color'"), ({"flows": {"stlye": "tapered"}}, "Did you mean 'flows.style'"),
    ({"nodes": {"radiusMax": 5}}, "Use 'nodes.size.range'"), ({"flow": {}}, "Did you mean 'flows'"),
    ({"flows": {"style": "swept arow"}}, "Did you mean 'swept arrow'"), ({"flows": {"color": "Redds"}}, "Did you mean 'Reds'"),
    ({"flows": {"color": "nvy"}}, "Did you mean 'navy'"), ({"map": {"projection": "Albers U"}}, "Did you mean 'Albers USA'"),
    ({"flows": {"opacity": 80}}, "0 to 1"), ({"flows": {"width": [9, 2]}}, "smallest value comes first"), ({"flows": {"top": "many"}}, "not a number"),
    ({"flows": {"top": 2.5}}, "whole number"), ({"flows": {"classes": [5, 3, 2, 1]}}, "must increase"), ({"flows": {"classes": [0, 100]}}, "4 to 12"), ({"flows": {"classes": "manual"}}, "needs breaks"),
    ({"flows": {"color": {"scheme": "Reds"}, "classes": {"method": "quantile", "count": 12}}}, "3 to 9 classes"),
    ({"flows": {"color": {"by": "imbalance"}}}, "'undirected'"), ({"flows": 5}, "not a dictionary"), ({"map": {"dark": "yes"}}, "not True or False"),
    ({"nodes": {"color": "Set2"}}, "for categories"), ({"nodes": {"size": {"by": "inflow"}, "color": {"by": "outflow"}}}, "one column or measure"),
])
def test_messages_say_what_to_do(spec, message):
    with pytest.raises(SpecError) as e:
        apply(spec)
    assert message in str(e.value)


def test_all_problems_at_once_and_nothing_changes():
    before = json.dumps(START.project.to_dict(), default=str)
    with pytest.raises(SpecError) as e:
        apply({"flows": {"top": 5, "style": "x", "width": "y"}, "map": {"titel": 1}})
    assert len(e.value.errors) == 3
    assert json.dumps(START.project.to_dict(), default=str) == before


# ------------------------------------------------------------------ dark mode, as in the web app
def test_dark_mode_reverses_sequential_schemes_once():
    dark = apply({"flows": {"color": "Reds"}, "map": {"dark": True}})
    assert dark.project.flow_settings["ifFlipColor"] is True and dark.project.basemap_settings["baseMap"] == "esriDarkGray"
    light = apply({"map": {"dark": False}}, dark)
    assert light.project.flow_settings["ifFlipColor"] is False and light.project.basemap_settings["baseMap"] == "esriLightGray"
    assert apply({"flows": {"color": "RdBu"}, "map": {"dark": True}}).project.flow_settings["ifFlipColor"] is False
    own = apply({"flows": {"color": {"scheme": "Reds", "reverse": False}}, "map": {"dark": True, "basemap": "streets"}})
    assert own.project.flow_settings["ifFlipColor"] is False and own.project.basemap_settings["baseMap"] == "osm"


@pytest.mark.parametrize("spec", [
    {"flows": {"color": "Reds"}, "map": {"dark": True}},
    {"flows": {"color": {"scheme": "Reds", "reverse": False}}, "map": {"dark": True}},
    {"flows": {"color": "Reds"}, "map": {"dark": True, "basemap": "light gray"}},
])
def test_dark_maps_come_back_the_same(spec):
    a = apply(spec)
    b = S.apply_spec(START, S.read_spec(a, START))
    assert a.project.to_dict() == b.project.to_dict()


# ------------------------------------------------------------------ any settings come back the same
def test_any_settings_come_back_the_same():
    """Random valid settings -> specification -> JSON -> settings with the same effect."""
    import random
    rnd = random.Random(7)

    def value(o):
        k = o.kind
        if isinstance(k, S.Choice):
            return rnd.choice(list(k.names))
        if isinstance(k, S.Flag):
            return rnd.random() < 0.5
        if isinstance(k, S.Range):
            return sorted(rnd.choice((k.low, 1, 3, 7.5, k.high)) for _ in range(2))
        if isinstance(k, S.Breaks):
            return sorted(rnd.sample(range(1000), 4))
        if isinstance(k, S.Number) and k.high is not None:
            return rnd.randint(int(k.low) + 1, int(k.high)) if k.whole else rnd.choice((k.low, k.high, (k.low + k.high) / 2))
        if isinstance(k, S.Number):
            return rnd.randint(1, 500)
        if isinstance(k, S.Color):
            return f"#{rnd.randrange(1 << 24):06x}"
        if isinstance(k, S.ColorPair):
            return [f"#{rnd.randrange(1 << 24):06x}" for _ in range(2)]
        if isinstance(k, S.Bundle):
            return rnd.choice((True, False, 0.25))
        if isinstance(k, S.Text):
            return "text"
        if o.path == "nodes.size.by":
            return rnd.choice((None, *S.MEASURES))
        return None
    done = 0
    for _ in range(400):
        spec = {}
        for o in rnd.sample(list(S.OPTIONS.values()), rnd.randint(1, 25)):
            v = value(o)
            if v is not None or o.path == "nodes.size.by":
                spec[o.path] = v
        try:
            import warnings
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                a = apply(spec)
        except SpecError:
            continue
        done += 1
        for base in (START, None):
            out = json.loads(json.dumps(S.read_spec(a, base)))
            b = S.apply_spec(START, out)
            va, vb = S._values(a), S._values(b)
            diff = {p: (va[p], vb[p]) for p in va if S._active(va, p) and va[p] != vb[p]}
            assert not diff, (spec, out)
    assert done > 100


def test_project_files_of_all_ages_can_be_written_as_a_specification(fm_data_dir):
    files = [f for f in fm_data_dir.rglob("*.json") if f.stat().st_size < 3_000_000][:60]
    n = 0
    for f in files:
        try:
            p = Project.load(f)
        except Exception:  # noqa: BLE001 - not a project file
            continue
        state = S.State(p)
        va = S._values(state)
        base = S.State(Project())
        for a in ("nodes", "flows", "regions", "region_table", "references"):
            setattr(base.project, a, getattr(p, a))
        out = json.loads(json.dumps(S.read_spec(state, base)))
        vb = S._values(S.apply_spec(base, out))
        assert {k: (va[k], vb[k]) for k in va if S._active(va, k) and va[k] != vb[k]} == {}, f
        n += 1
    assert n >= 3
