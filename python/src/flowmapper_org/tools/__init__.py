"""FlowMapper's Tools menu and field auto-fill, as ported from the web app.

For your own work use the functions of :mod:`flowmapper_org.tables`, which have the same names for the
same things: ``fm.normalize_flows``, ``fm.network_measures``, ``fm.matrix_to_flows`` ...

=====================================  ================================================
:mod:`~flowmapper_org.tools.centroids`     Polygons to Points (centroids as FlowMapper draws them)
:mod:`~flowmapper_org.tools.matrix`        Flow Matrix to Flow List
:mod:`~flowmapper_org.tools.coords`        Flow Coordinates to Nodes (T-39)
:mod:`~flowmapper_org.tools.expectation`   Normalize Flows (13 expectation models)
:mod:`~flowmapper_org.tools.network`       Calculate Node Measures
:mod:`~flowmapper_org.tools.normalize`     Normalize Flows as in FlowMapper.org up to 2.3 (Java servlet)
:mod:`~flowmapper_org.tools.fields`        field guessing after a file is loaded
=====================================  ================================================
"""
from .centroids import generate_centroids_csv, path_centroid, topojson_features
from .coords import FLOW_COORD_PATTERNS, FlowCoordsResult, guess_flow_coord_columns
from .expectation import EXPECTATION_MODELS
from .fields import (FIELD_HINTS, column_range, column_values, guess_flow_fields, guess_node_fields,
                     guess_region_join, is_numeric_column, overlap_share, region_field_names)
from .matrix import flow_matrix_to_flow_list
from .network import NETWORK_MEASURES, node_measures_csv
from .normalize import modularity_flows, normalize_flows_csv

__all__ = [
    "generate_centroids_csv", "path_centroid", "topojson_features",
    "FLOW_COORD_PATTERNS", "FlowCoordsResult", "guess_flow_coord_columns",
    "FIELD_HINTS", "column_range", "column_values", "guess_flow_fields", "guess_node_fields",
    "guess_region_join", "is_numeric_column", "overlap_share", "region_field_names",
    "flow_matrix_to_flow_list", "EXPECTATION_MODELS", "NETWORK_MEASURES", "node_measures_csv",
    "modularity_flows", "normalize_flows_csv",
]


def __getattr__(name):
    from .._deprecation import TOOLS, old_attribute
    return old_attribute(TOOLS, name, __name__)
