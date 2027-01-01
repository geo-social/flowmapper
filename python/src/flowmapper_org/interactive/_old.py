"""``flowmap(project, **options)`` of earlier versions; ``FlowMap.widget()`` replaces it."""
from __future__ import annotations

from typing import Any

_HINT = ("The notebook widget needs the optional package 'anywidget' (pip install flowmapper.org[interactive]). "
         "FlowMap.save('map.html') works without it.")


def flowmap(project: Any, **options: Any):
    """Interactive map of a FlowMapper project in a Jupyter / VS Code notebook.

    Parameters
    ----------
    project : :class:`flowmapper_org.Project` or a path to a project file
    **options
        View options (see :data:`VIEW_OPTIONS`): ``projection``, ``basemap``,
        ``basemap_opacity``, ``basemap_references``, ``dark``, ``title``,
        ``width``, ``height``, ``drawing_order``, ``legend``, ``references``,
        ``symbology``, ``bundle``, ``bundle_strength``, ``controls``,
        ``filter_mode``; and FlowMapper settings in snake_case - flow settings
        unprefixed (``flow_style``, ``num_top_flows``, ``cf_method``,
        ``clr_scheme``, ``cls_num``, ``width_min``, ``width_max``,
        ``fill_opacity``...), other blocks with ``node_`` / ``region_`` /
        ``basemap_`` / ``view_`` (``node_cf_method``, ``region_clr_scheme``...).

    Returns
    -------
    FlowMapWidget
        Display it as the last expression of a cell; ``update(**options)``
        redraws with new settings.
    """
    try:
        from .widget import FlowMapWidget
    except ImportError as e:   # anywidget missing
        raise ImportError(_HINT) from e
    return FlowMapWidget(project, **options)
