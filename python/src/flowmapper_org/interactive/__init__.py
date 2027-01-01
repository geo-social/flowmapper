"""Interactive (dynamic) flow maps: notebooks and standalone HTML.

FlowMapper draws flows in screen pixels at the current zoom, so outlines change
on every zoom/pan. The interactive map therefore recomputes them in the
browser, with FlowMapper.org's own JavaScript geometry (extracted at build time
into ``_static/flowgeom.js`` by ``devtools/gen_widget_assets.py``) on an
OpenLayers map with FlowMapper's projections and base maps - identical to
flowmapper.org. Everything analytical (displayed flows and nodes, classes,
colours, widths, radii, gradients, legends) is computed in Python with the
parity-tested modules and sent once.

>>> from flowmapper_org import FlowMap                 # doctest: +SKIP
>>> m = FlowMap("flows.csv", nodes="nodes.csv")        # doctest: +SKIP
>>> m                                                  # doctest: +SKIP  (in a notebook; needs anywidget)
>>> m.update(flows_style="curved arrow")               # doctest: +SKIP  (the map in the notebook changes)
>>> m.save("map.html")                                 # doctest: +SKIP  (no anywidget needed)

Interactions: pan/zoom; hover tooltips (flow origin -> destination and volume;
node id, value and flow totals; region name and value); click a node to show its
outgoing / incoming / all of its flows; layer toggles; legends; base map and
projection switchers; title; dark mode.
"""
from __future__ import annotations

from .bundle import asset_info
from .payload import VIEW_OPTIONS, build_payload

__all__ = ["build_payload", "FlowMapWidget", "VIEW_OPTIONS", "asset_info",
           "anywidget_available"]


def anywidget_available() -> bool:
    try:
        import anywidget  # noqa: F401
    except Exception:  # noqa: BLE001
        return False
    return True


def __getattr__(name: str):
    if name == "FlowMapWidget":
        try:
            from .widget import FlowMapWidget
        except ImportError as e:
            from ._old import _HINT
            raise ImportError(_HINT) from e
        return FlowMapWidget
    from .._deprecation import INTERACTIVE, old_attribute
    return old_attribute(INTERACTIVE, name, __name__)
