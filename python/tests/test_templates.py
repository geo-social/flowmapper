"""Map templates in Python: names, files, use on a map. The rules themselves are in parity/test_templates_parity.py."""
import json

import pytest

import flowmapper_org as fm
from flowmapper_org import templates as T

NODES = [{"id": "A", "lon": -93.5, "lat": 41.6, "pop": 100}, {"id": "B", "lon": -87.6, "lat": 41.9, "pop": 250}, {"id": "C", "lon": -95.4, "lat": 29.8, "pop": 50}]
FLOWS = [{"from": "A", "to": "B", "n": 10}, {"from": "B", "to": "A", "n": 4}, {"from": "A", "to": "C", "n": 7}]
NAMES = fm.list_templates()["name"].tolist()


@pytest.fixture
def m():
    return fm.FlowMap(FLOWS, NODES)


def design(m):
    return T.design_of(m.project)


def test_list():
    t = fm.list_templates()
    assert len(t) == 15 and t["name"].is_unique and list(t.columns) == ["name", "description", "tags"] and (t["description"] != "").all()


@pytest.mark.parametrize("name", NAMES)
def test_built_in_sets_its_design_and_can_be_written_out(name, tmp_path):
    t = fm.load_template(name.upper().replace(" ", "-"))
    m = fm.FlowMap(FLOWS, NODES, template=name)
    assert m.template == t.name == name and name in repr(m)
    d = design(m)
    assert {k: d[k] for k in t.design} == t.design
    again = fm.FlowMap(FLOWS, NODES, **{"template": t}).update(t.to_spec())
    full = m.to_spec(full=True, data=False)
    assert again.to_spec(full=True, data=False) == full
    assert fm.load_template(t.save(tmp_path / "x")).design == t.design
    # without the template, its settings written out give the same design
    assert fm.FlowMap(FLOWS, NODES).update(t.to_spec()).to_spec(full=True, data=False) == full


def test_choices_of_the_user_stay(m):
    m.update(flows_type="undirected", flows_top=33, nodes_size_by="pop")
    m.update(template="Atlas").update(template="Night lights")
    s = m.to_spec(full=True)
    assert (s["flows"]["type"], s["flows"]["top"]) == ("undirected", 33) and m.project.node_settings["volume"] == "pop"


def test_next_template_replaces_the_settings_of_the_last_one(m):
    d = design(fm.FlowMap(FLOWS, NODES, template="Atlas"))
    now = design(m.update(template="Comet trails").update(template="Atlas"))
    assert {k: v for k, v in now.items() if k in T.load_template("Atlas").design} == {k: d[k] for k in T.load_template("Atlas").design}


def test_template_then_settings(m):
    m = fm.FlowMap(FLOWS, NODES, template="Atlas", flows_top=12)
    assert m.to_spec(data=False) == {"template": "Atlas", "flows": {"top": 12}}
    m.update({"template": "Ink", "flows": {"opacity": 0.5}})
    assert m.to_spec(data=False)["flows"]["opacity"] == 0.5 and m.template == "Ink"


def test_own_template(m, tmp_path):
    m.update(flows_color=["#aaccee", "#113355"], flows_classes=[0, 2, 5, 20], nodes_size_by="pop", map_title="Secret title")
    with pytest.warns(UserWarning) as w:
        t = m.to_template("Mine", "for class")
    assert len(w) == 2 and "manual breaks" in str(w[0].message) and "“pop”" in str(w[1].message)
    f = t.save(tmp_path)
    assert f.name == "Mine.fmtemplate.json" and "Secret title" not in f.read_text(encoding="utf-8")
    other = fm.FlowMap(FLOWS, NODES, template=f)
    assert other.template == "Mine" and other.to_spec(data=False, full=True)["flows"]["color"] == ["#aaccee", "#113355"]
    with pytest.warns(UserWarning):
        assert fm.load_template(m.save(tmp_path / "Again.fmtemplate.json")).name == "Again"


def test_specification_names_the_template_file(m, tmp_path):
    f = fm.load_template("Atlas").save(tmp_path / "house")
    m.update(template=f)
    m.save(tmp_path / "map.spec.json")
    assert json.loads((tmp_path / "map.spec.json").read_text(encoding="utf-8"))["template"] == "house.fmtemplate.json"
    assert design(fm.FlowMap.load(tmp_path / "map.spec.json")) == design(m)


def test_template_from_a_project_file(m, tmp_path):
    m.update(flows_color="Greens", map_title="T").save(tmp_path / "p.json")
    t = fm.load_template(tmp_path / "p.json")
    assert t.design[T.FLOW + ".clrScheme"] == "Greens"


def test_errors(tmp_path, m):
    with pytest.raises(T.TemplateError, match="Did you mean 'Night lights'"):
        fm.load_template("nigth lights")
    with pytest.raises(T.TemplateError, match="no template"):
        m.update(template="zzz", flows_top=3)
    assert m.template is None and m.to_spec(data=False).get("flows", {}).get("top") is None     # nothing was changed
    (tmp_path / "a.json").write_text("{", encoding="utf-8")
    with pytest.raises(T.TemplateError, match="could not be read"):
        fm.load_template(tmp_path / "a.json")
    with pytest.raises(FileNotFoundError):
        fm.load_template(tmp_path / "none.json")
    fm.load_template("Ink").save(tmp_path / "t")
    with pytest.raises(ValueError, match="template="):
        fm.FlowMap.load(tmp_path / "t.fmtemplate.json")


@pytest.mark.parametrize("name, dark", [("Night lights", True), ("Comet trails", True), ("Atlas", False)])
def test_images_of_dark_templates_have_a_dark_page(m, name, dark):
    r = m.update(template=name).draw(size=(300, 200), dpi=96)
    assert (sum(r.fig.get_facecolor()[:3]) < 1) is dark
    assert sum(m.draw(size=(300, 200), background="#ffffff").fig.get_facecolor()[:3]) == 3
    assert not m.project.view_settings["darkMode"]
