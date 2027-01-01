"""Flow maps in Python, the same as on FlowMapper.org.

>>> import flowmapper_org as fm
>>> m = fm.FlowMap("flows.csv", nodes="nodes.csv", template="Atlas")         # doctest: +SKIP
>>> m.update({"flows": {"style": "swept arrow", "top": 150, "color": "Reds"},
...           "map": {"projection": "Albers USA", "title": "Moves, 2024"}})  # doctest: +SKIP
>>> m.save("map.html")     # interactive map; or .png, .svg, .pdf            # doctest: +SKIP
>>> m.save("map.json")     # opens on FlowMapper.org                         # doctest: +SKIP

===============================  ==============================================================
``FlowMap``                      the map: data, settings and output
``options``                      every setting, what it does and the values it takes
``list_templates``, ``load_template``  ready-made designs
``normalize_flows``, ``network_measures``, ``flow_pairs``  analysis of flow tables
``matrix_to_flows``, ``coordinates_to_flows``, ``centroids``  tables for a flow map from other data
``tutorial_data``                example data
===============================  ==============================================================

The submodules ``project``, ``classify``, ``colors``, ``geometry``, ``measures``, ``regions``,
``render``, ``interactive`` and others hold the parts of the web app that these functions use. They
follow the code of FlowMapper.org and can change with it. Names of versions before 1.0 work until
2.0, with a warning (``docs/migration.md``).
"""
from importlib import import_module as _import_module
from typing import TYPE_CHECKING

from . import _deprecation
from ._version import FLOWMAPPER_WEB_VERSION, __version__

if TYPE_CHECKING:   # the names below load when they are first used, so that the import stays fast
    from ._deprecation import FlowMapperDeprecationWarning as FlowMapperDeprecationWarning
    from .community import CommunityResult as CommunityResult
    from .flowmap import FlowMap as FlowMap
    from .project import MissingDataError as MissingDataError
    from .project import ProjectFormatError as ProjectFormatError
    from .spec import SpecError as SpecError
    from .spec import json_schema as json_schema
    from .spec import options as options
    from .tables import centroids as centroids
    from .tables import coordinates_to_flows as coordinates_to_flows
    from .tables import flow_pairs as flow_pairs
    from .tables import matrix_to_flows as matrix_to_flows
    from .tables import network_measures as network_measures
    from .tables import normalize_flows as normalize_flows
    from .templates import Template as Template
    from .templates import TemplateError as TemplateError
    from .templates import list_templates as list_templates
    from .templates import load_template as load_template
    from .tutorial import tutorial_data as tutorial_data

_PUBLIC = {
    "FlowMap": "flowmap", "options": "spec", "json_schema": "spec", "SpecError": "spec",
    "list_templates": "templates", "load_template": "templates", "Template": "templates", "TemplateError": "templates",
    "normalize_flows": "tables", "network_measures": "tables", "flow_pairs": "tables", "matrix_to_flows": "tables",
    "coordinates_to_flows": "tables", "centroids": "tables", "tutorial_data": "tutorial", "CommunityResult": "community",
    "ProjectFormatError": "project", "MissingDataError": "project", "FlowMapperDeprecationWarning": "_deprecation",
}
_SUBMODULES = {"project", "data", "colors", "classify", "measures", "tools", "community", "shapefile", "regions", "linked",
               "geometry", "projections", "render", "cli", "extract", "tutorial", "flow_types", "flow_layout", "interactive",
               "flowmap", "spec", "templates", "tables"}

__all__ = [*_PUBLIC, "__version__", "FLOWMAPPER_WEB_VERSION"]


def __getattr__(name):
    if name in _PUBLIC:
        value = getattr(_import_module(f".{_PUBLIC[name]}", __name__), name)
        globals()[name] = value
        return value
    if name in _SUBMODULES:
        return _import_module(f".{name}", __name__)
    return _deprecation.old_attribute(_deprecation.TOP_LEVEL, name, __name__)


def __dir__():
    return sorted({n for n in globals() if n.startswith("__")} | set(_PUBLIC) | _SUBMODULES | {"FLOWMAPPER_WEB_VERSION"})
