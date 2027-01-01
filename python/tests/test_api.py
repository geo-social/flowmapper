"""The public names of the package, and the old names that still work."""
from __future__ import annotations

import importlib
import subprocess
import sys
import warnings

import pytest

import flowmapper_org as fm
from flowmapper_org import _deprecation as D


def test_version_strings():
    assert fm.__version__ and fm.FLOWMAPPER_WEB_VERSION


@pytest.mark.parametrize("name", fm.__all__)
def test_public_names_resolve_without_warning(name):
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        assert getattr(fm, name) is not None


def test_public_names_do_not_shadow_submodules():
    assert not set(fm.__all__) & fm._SUBMODULES
    assert not set(D.TOP_LEVEL) & (fm._SUBMODULES | set(fm.__all__))


@pytest.mark.parametrize("name", sorted(fm._SUBMODULES))
def test_submodules_import(name):
    assert importlib.import_module(f"flowmapper_org.{name}")


def test_unknown_attribute():
    for m in ("", ".tools", ".render", ".interactive"):
        with pytest.raises(AttributeError, match="no_such_thing"):
            importlib.import_module("flowmapper_org" + m).no_such_thing


@pytest.mark.parametrize("module, table", [("", D.TOP_LEVEL), (".tools", D.TOOLS), (".render", D.RENDER), (".interactive", D.INTERACTIVE)])
def test_old_names_work_and_name_the_new_one(module, table):
    m = importlib.import_module("flowmapper_org" + module)
    for name, (_, _, new) in table.items():
        with pytest.warns(FutureWarning) as rec:
            assert callable(getattr(m, name)), name
        assert len(rec) == 1 and name in str(rec[0].message) and new in str(rec[0].message) and "2.0" in str(rec[0].message)
        assert rec[0].filename == __file__   # the line of the user's code


def test_old_names_are_hidden():
    assert not set(D.TOP_LEVEL) & set(dir(fm))


def test_import_is_light_and_quiet():
    code = ("import sys, warnings; warnings.simplefilter('error'); import flowmapper_org; "
            "assert not {'pandas', 'matplotlib', 'shapely'} & set(sys.modules)")
    subprocess.run([sys.executable, "-c", code], check=True)


def test_has_type_marker():
    from pathlib import Path
    assert (Path(fm.__file__).parent / "py.typed").exists()


@pytest.mark.parametrize("name", ["flowmap", "spec", "templates", "tables"])
def test_examples_in_the_docstrings(name):
    import doctest
    r = doctest.testmod(importlib.import_module(f"flowmapper_org.{name}"), optionflags=doctest.ELLIPSIS)
    assert r.failed == 0
