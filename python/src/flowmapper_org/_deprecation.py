"""Names of earlier versions: they work until version 2.0 and say what to use instead."""
from __future__ import annotations

import warnings
from importlib import import_module
from typing import Any, Dict, Tuple

__all__ = ["FlowMapperDeprecationWarning"]

REMOVED_IN = "2.0"


class FlowMapperDeprecationWarning(FutureWarning):
    """A name of an earlier version was used. Shown to everybody, also outside of tests."""


def warn(old: str, new: str, stacklevel: int = 3) -> None:
    warnings.warn(f"{old} is an old name and will be removed in flowmapper.org {REMOVED_IN}. Use {new}.",
                  FlowMapperDeprecationWarning, stacklevel=stacklevel)


#: ``flowmapper_org.<old name>``: (module, name there, what to use)
TOP_LEVEL: Dict[str, Tuple[str, str, str]] = {
    "Project": ("project", "Project", "FlowMap(flows, nodes) or FlowMap.load(path)"),
    "Settings": ("project", "Settings", "FlowMap.update()"),
    "load_project": ("project", "load_project", "FlowMap.load(path)"),
    "read_csv": ("data", "read_csv", "pandas.read_csv(path), or give the path to FlowMap"),
    "render_map": ("render.core", "render", "FlowMap.draw()"),
    "save_map": ("render.export", "save_map", "FlowMap.save(path)"),
    "node_measures": ("measures", "node_measures", "network_measures(flows)"),
    "top_flows": ("measures", "top_flows", "FlowMap.shown_flows()"),
    "prepare_map_data": ("measures", "prepare_map_data", "FlowMap.shown_flows()"),
    "pair_table": ("flow_types", "pair_table", "flow_pairs(flows)"),
    "arrange_flows": ("flow_layout", "arrange_flows", "FlowMap.arrange_lines()"),
    "detect_communities": ("community", "detect_communities", "FlowMap.communities()"),
    "extract_project": ("extract", "extract_project", "FlowMap.load(path).save(new_path, linked=True)"),
    "read_shapefile": ("shapefile", "read_shapefile", "FlowMap(regions=path)"),
    "read_regions": ("regions", "read_regions", "FlowMap(regions=path)"),
    "load_builtin_region": ("regions", "load_builtin_region", 'FlowMap(regions="us-states")'),
    "join_attributes": ("regions", "join_attributes", "FlowMap(regions=..., region_table=...)"),
    # for work on single parts of a map: still there, in their modules
    "classify_values": ("classify", "classify", "flowmapper_org.classify.classify"),
    "region_styles": ("classify", "region_styles", "flowmapper_org.classify.region_styles"),
    "node_styles": ("classify", "node_styles", "flowmapper_org.classify.node_styles"),
    "flow_styles": ("classify", "flow_styles", "flowmapper_org.classify.flow_styles"),
    "get_color_range": ("colors", "get_color_range", "flowmapper_org.colors.get_color_range"),
    "flow_path": ("geometry", "flow_path", "flowmapper_org.geometry.flow_path"),
    "bundle_flows": ("geometry", "bundle_flows", "flowmapper_org.geometry.bundle_flows"),
    "get_projection": ("projections", "get_projection", "flowmapper_org.projections.get_projection"),
}

#: ``flowmapper_org.tools.<old name>``
TOOLS: Dict[str, Tuple[str, str, str]] = {
    "normalize_flows": ("tools.expectation", "normalize_flows", "flowmapper_org.normalize_flows(flows, model, nodes=...)"),
    "network_node_measures": ("tools.network", "network_node_measures", "flowmapper_org.network_measures(flows)"),
    "convert_flow_matrix_to_flow_list": ("tools.matrix", "convert_flow_matrix_to_flow_list", "flowmapper_org.matrix_to_flows(matrix)"),
    "convert_flow_coordinates_to_nodes": ("tools.coords", "convert_flow_coordinates_to_nodes", "flowmapper_org.coordinates_to_flows(trips)"),
    "polygon_centroids": ("tools.centroids", "polygon_centroids", "flowmapper_org.centroids(regions)"),
}
RENDER: Dict[str, Tuple[str, str, str]] = {
    "render": ("render.core", "render", "FlowMap.draw()"),
    "save_map": ("render.export", "save_map", "FlowMap.save(path)"),
}
INTERACTIVE: Dict[str, Tuple[str, str, str]] = {
    "flowmap": ("interactive._old", "flowmap", "FlowMap.show() or FlowMap.widget()"),
    "to_html": ("interactive.html", "to_html", 'FlowMap.save("map.html")'),
}


def old_attribute(table: Dict[str, Tuple[str, str, str]], name: str, module: str) -> Any:
    """The object behind an old name, with a warning. Raises AttributeError for other names."""
    if name not in table:
        raise AttributeError(f"module {module!r} has no attribute {name!r}")
    mod, attr, new = table[name]
    warn(f"{module}.{name}", new, stacklevel=4)
    return getattr(import_module(f"flowmapper_org.{mod}"), attr)
