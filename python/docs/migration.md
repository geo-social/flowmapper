# From version 0.x to 1.0

Version 1.0 has one object, `FlowMap`, for the data, the settings and the output. Settings are plain nested dictionaries
with readable names, the same in Python, in JSON files and on the command line.

**Old code still runs.** The old names work in all versions 1.x and show a warning that says what to use. They will be
removed in version 2.0. Project files, old and new, always open.

## The same map, before and now

```python
# before
p = fm.Project.from_data("nodes.csv", "flows.csv", node_value="__fm:grossflow")
p.flow_settings["flowStyleName"] = "strtHfArw"
p.flow_settings["cfMethod"] = "NaturalBreak"
p.flow_settings["numTopFlows"] = 200
p.node_settings.update(radiusMin=3, radiusMax=14, fillOpacity=30)
p.basemap_settings.update(ifAddTitle=True, title="Moves")
p.save_map("map.png", dpi=192)
p.to_html("map.html")
p.save("projectfile.json")
```

```python
# now
m = fm.FlowMap("flows.csv", nodes="nodes.csv")
m.update({
    "flows": {"style": "straight half arrow", "classes": "natural breaks", "top": 200},
    "nodes": {"size": {"by": "gross flow", "range": [3, 14]}, "opacity": 0.3},
    "map":   {"title": "Moves"},
})
m.save("map.png")
m.save("map.html")
m.save("projectfile.json")
```

To see how an old project is written now, open it and print its settings:

```python
fm.FlowMap.load("projectfile.json").to_spec(data=False)
```

`fm.FlowMap.from_project(p)` turns a `Project` object into a map, and `m.project` gives one back.

What else is different:

- **The flow table comes first:** `FlowMap(flows, nodes)`, before `Project.from_data(nodes, flows)`.
- **Names and values are checked at once.** A wrong name raises `SpecError` with a suggestion. Before, a misspelled key was
  stored and had no effect.
- **Numbers are numbers.** `m.flows` and `m.nodes` have numeric columns. Names and codes of places stay text, so that `"01"`
  is not changed to 1. `fm.read_csv` returned text in every column.
- **Images are sharper by default:** 192 dpi, before 96. `m.save("map.png", dpi=96)` gives the old size in pixels.
- **Opacity is 0 to 1** in every setting. Project files still hold 0 to 100.

## Functions

<!-- functions:start -->
| Before | Now |
|---|---|
| `fm.Project` | `FlowMap(flows, nodes) or FlowMap.load(path)` |
| `fm.Settings` | `FlowMap.update()` |
| `fm.load_project` | `FlowMap.load(path)` |
| `fm.read_csv` | `pandas.read_csv(path), or give the path to FlowMap` |
| `fm.render_map` | `FlowMap.draw()` |
| `fm.save_map` | `FlowMap.save(path)` |
| `fm.node_measures` | `network_measures(flows)` |
| `fm.top_flows` | `FlowMap.shown_flows()` |
| `fm.prepare_map_data` | `FlowMap.shown_flows()` |
| `fm.pair_table` | `flow_pairs(flows)` |
| `fm.arrange_flows` | `FlowMap.arrange_lines()` |
| `fm.detect_communities` | `FlowMap.communities()` |
| `fm.extract_project` | `FlowMap.load(path).save(new_path, linked=True)` |
| `fm.read_shapefile` | `FlowMap(regions=path)` |
| `fm.read_regions` | `FlowMap(regions=path)` |
| `fm.load_builtin_region` | `FlowMap(regions="us-states")` |
| `fm.join_attributes` | `FlowMap(regions=..., region_table=...)` |
| `fm.classify_values` | `flowmapper_org.classify.classify` |
| `fm.region_styles` | `flowmapper_org.classify.region_styles` |
| `fm.node_styles` | `flowmapper_org.classify.node_styles` |
| `fm.flow_styles` | `flowmapper_org.classify.flow_styles` |
| `fm.get_color_range` | `flowmapper_org.colors.get_color_range` |
| `fm.flow_path` | `flowmapper_org.geometry.flow_path` |
| `fm.bundle_flows` | `flowmapper_org.geometry.bundle_flows` |
| `fm.get_projection` | `flowmapper_org.projections.get_projection` |
| `flowmapper_org.tools.normalize_flows` | `flowmapper_org.normalize_flows(flows, model, nodes=...)` |
| `flowmapper_org.tools.network_node_measures` | `flowmapper_org.network_measures(flows)` |
| `flowmapper_org.tools.convert_flow_matrix_to_flow_list` | `flowmapper_org.matrix_to_flows(matrix)` |
| `flowmapper_org.tools.convert_flow_coordinates_to_nodes` | `flowmapper_org.coordinates_to_flows(trips)` |
| `flowmapper_org.tools.polygon_centroids` | `flowmapper_org.centroids(regions)` |
| `flowmapper_org.render.render` | `FlowMap.draw()` |
| `flowmapper_org.render.save_map` | `FlowMap.save(path)` |
| `flowmapper_org.interactive.flowmap` | `FlowMap.show() or FlowMap.widget()` |
| `flowmapper_org.interactive.to_html` | `FlowMap.save("map.html")` |
<!-- functions:end -->

On the command line, `render` and `convert` are now `map`:

```bash
flowmapper-org map projectfile.json -o map.png
flowmapper-org map flows.csv --nodes nodes.csv -o projectfile.json
```

## Settings

<!-- settings:start -->
| Before (`p.<block>["<key>"]`) | Now |
|---|---|
| `basemap_settings["projection"]` | `map.projection` |
| `basemap_settings["baseMap"]` | `map.basemap.name` |
| `basemap_settings["baseMapOpacity"]` | `map.basemap.opacity` |
| `basemap_settings["ifDisplayReferences"]` | `map.basemap.labels` |
| `basemap_settings["ifAddTitle"]` | `map.title.show` |
| `basemap_settings["title"]` | `map.title.text` |
| `basemap_settings["titleColor"]` | `map.title.color` |
| `basemap_settings["titleSize"]` | `map.title.size` |
| `basemap_settings["ifAddDescription"]` | `map.description.show` |
| `basemap_settings["description"]` | `map.description.text` |
| `basemap_settings["ifAddNorthArrow"]` | `map.north_arrow.show` |
| `basemap_settings["ifAddProjectionLabel"]` | `map.projection_label` |
| `basemap_settings["ifUploadReferences"]` | `labels.show` |
| `basemap_settings["referenceField"]` | `labels.field` |
| `basemap_settings["labelFontSize"]` | `labels.size` |
| `basemap_settings["refColor"]` | `labels.color` |
| `basemap_settings["refOpacity"]` | `labels.opacity` |
| `basemap_settings["refRadius"]` | `labels.dot` |
| `basemap_settings["ifRefTop"]` | `labels.on_top` |
| `region_settings["clrScheme"]` | `regions.color.scheme` |
| `region_settings["minCustomColor"]` | `regions.color.range` |
| `region_settings["maxCustomColor"]` | `regions.color.range` |
| `region_settings["ifFlipColor"]` | `regions.color.reverse` |
| `region_settings["fillColorNoAttr"]` | `regions.color.fill` |
| `region_settings["cfMethod"]` | `regions.classes.method` |
| `region_settings["clsNum"]` | `regions.classes.count` |
| `region_settings["breakInput"]` | `regions.classes.breaks` |
| `region_settings["fillOpacity"]` | `regions.opacity` |
| `region_settings["strokeColor"]` | `regions.outline.color` |
| `region_settings["strokeWidth"]` | `regions.outline.width` |
| `region_settings["ifHideNull"]` | `regions.hide_missing` |
| `region_settings["legendTitle"]` | `regions.legend.title` |
| `region_settings["decimalPlaces"]` | `regions.legend.decimals` |
| `region_join["CSVId"]` | `regions.join.table` |
| `region_join["geoId"]` | `regions.join.regions` |
| `region_join["value"]` | `regions.color.by` |
| `node_settings["id"]` | `nodes.id` |
| `node_settings["X"]` | `nodes.longitude` |
| `node_settings["Y"]` | `nodes.latitude` |
| `node_settings["volume"]` | `nodes.size.by` |
| `node_settings["radiusMin"]` | `nodes.size.range` |
| `node_settings["radiusMax"]` | `nodes.size.range` |
| `node_settings["noAttrRadius"]` | `nodes.size.radius` |
| `node_settings["clrScheme"]` | `nodes.color.scheme` |
| `node_settings["minCustomColor"]` | `nodes.color.range` |
| `node_settings["maxCustomColor"]` | `nodes.color.range` |
| `node_settings["ifFlipColor"]` | `nodes.color.reverse` |
| `node_settings["noAttrFillColor"]` | `nodes.color.fill` |
| `node_settings["cfMethod"]` | `nodes.classes.method` |
| `node_settings["clsNum"]` | `nodes.classes.count` |
| `node_settings["breakInput"]` | `nodes.classes.breaks` |
| `node_settings["fillOpacity"]` | `nodes.opacity` |
| `node_settings["strokeColor"]` | `nodes.outline.color` |
| `node_settings["strokeWidth"]` | `nodes.outline.width` |
| `node_settings["isDisplayedAsAbs"]` | `nodes.absolute` |
| `node_settings["showNoFlowNodes"]` | `nodes.show_unconnected` |
| `node_settings["legendTitle"]` | `nodes.legend.title` |
| `node_settings["decimalPlaces"]` | `nodes.legend.decimals` |
| `flow_settings["origin"]` | `flows.origin` |
| `flow_settings["destination"]` | `flows.destination` |
| `flow_settings["volume"]` | `flows.value` |
| `flow_settings["flowDirection"]` | `flows.type` |
| `flow_settings["pairRows"]` | `flows.pair_rows` |
| `flow_settings["numTopFlows"]` | `flows.top` |
| `flow_settings["isDisplayedAsAbs"]` | `flows.absolute` |
| `flow_settings["flowStyleName"]` | `flows.style` |
| `flow_settings["lineStyle"]` | `flows.line_style` |
| `flow_settings["flowLayout"]` | `flows.layout` |
| `flow_settings["widthMin"]` | `flows.width` |
| `flow_settings["widthMax"]` | `flows.width` |
| `flow_settings["flowColorBy"]` | `flows.color.by` |
| `flow_settings["clrScheme"]` | `flows.color.scheme` |
| `flow_settings["minCustomColor"]` | `flows.color.range` |
| `flow_settings["maxCustomColor"]` | `flows.color.range` |
| `flow_settings["ifFlipColor"]` | `flows.color.reverse` |
| `flow_settings["originColor"]` | `flows.color.origin` |
| `flow_settings["flowLinGradMiddleColor"]` | `flows.color.middle` |
| `flow_settings["flowLinGradMidFillOpacity"]` | `flows.color.middle_opacity` |
| `flow_settings["destinationColor"]` | `flows.color.destination` |
| `flow_settings["cfMethod"]` | `flows.classes.method` |
| `flow_settings["clsNum"]` | `flows.classes.count` |
| `flow_settings["breakInput"]` | `flows.classes.breaks` |
| `flow_settings["fillOpacity"]` | `flows.opacity` |
| `flow_settings["strokeColor"]` | `flows.outline.color` |
| `flow_settings["strokeWidth"]` | `flows.outline.width` |
| `flow_settings["symbology"]["bundle"]` | `flows.bundle` |
| `flow_settings["symbology"]["curvature"]` | `flows.shape.curvature` |
| `flow_settings["symbology"]["bend"]` | `flows.shape.bend` |
| `flow_settings["symbology"]["headLength"]` | `flows.shape.head_length` |
| `flow_settings["symbology"]["headWidth"]` | `flows.shape.head_width` |
| `flow_settings["symbology"]["endWidth"]` | `flows.shape.end_width` |
| `flow_settings["symbology"]["taperLength"]` | `flows.shape.taper_length` |
| `flow_settings["legendTitle"]` | `flows.legend.title` |
| `flow_settings["decimalPlaces"]` | `flows.legend.decimals` |
| `flow_settings["legendShare"]` | `flows.legend.share` |
| `view_settings["legendVisibility"]["flows"]` | `flows.legend.show` |
| `view_settings["legendVisibility"]["nodes"]` | `nodes.legend.show` |
| `view_settings["legendVisibility"]["regions"]` | `regions.legend.show` |
| `view_settings["northArrow"]["style"]` | `map.north_arrow.style` |
| `view_settings["northArrow"]["size"]` | `map.north_arrow.size` |
| `view_settings["northArrow"]["trueNorth"]` | `map.north_arrow.true_north` |
| `view_settings["northArrow"]["position"]` | `map.north_arrow.position` |
| `view_settings["drawingOrder"]` | `map.top_layer` |
| `view_settings["darkMode"]` | `map.dark` |
<!-- settings:end -->

## Values

<!-- values:start -->
| Setting | Before | Now |
|---|---|---|
| `flows.style` | `nyt` | `tapered fading arrow` |
| `flows.style` | `curve` | `curved half arrow` |
| `flows.style` | `strtHfArw` | `straight half arrow` |
| `flows.style` | `curveFull` | `curved arrow` |
| `flows.style` | `strtFull` | `straight arrow` |
| `flows.style` | `swept` | `swept arrow` |
| `flows.style` | `tearDrop` | `teardrop` |
| `flows.line_style` | `taperedEnds` | `tapered ends` |
| `nodes.classes.method` | `Proportional` | `proportional` |
| `nodes.classes.method` | `Quantile` | `quantile` |
| `nodes.classes.method` | `EqualInterval` | `equal interval` |
| `nodes.classes.method` | `NaturalBreak` | `natural breaks` |
| `nodes.classes.method` | `ManualBreak` | `manual` |
| `nodes.classes.method` | `Categorical` | `categories` |
| `regions.classes.method` | `Linear` | `linear` |
| `regions.classes.method` | `Quantile` | `quantile` |
| `regions.classes.method` | `EqualInterval` | `equal interval` |
| `regions.classes.method` | `NaturalBreak` | `natural breaks` |
| `regions.classes.method` | `ManualBreak` | `manual` |
| `regions.classes.method` | `Categorical` | `categories` |
| `map.projection` | `abEqAreaUS` | `Albers USA` |
| `map.projection` | `laeaNA` | `Lambert North America` |
| `map.projection` | `lccCanada` | `Lambert Canada` |
| `map.projection` | `abEqAreaAk` | `Albers Alaska` |
| `map.projection` | `abEqAreaEu` | `Albers Europe` |
| `map.projection` | `laeaEurope` | `Lambert Europe` |
| `map.projection` | `ukBNG` | `British National Grid` |
| `map.projection` | `lccTurkey` | `Lambert Turkey` |
| `map.projection` | `abEqAreaME` | `Albers Middle East` |
| `map.projection` | `abEqAreaRu` | `Albers Russia` |
| `map.projection` | `abEqAreaCn` | `Albers China` |
| `map.projection` | `abEqAreaIn` | `Albers India` |
| `map.projection` | `abEqAreaAfc` | `Albers Africa` |
| `map.projection` | `abEqAreaAs` | `Albers Australia` |
| `map.projection` | `abEqAreaSthAm` | `Albers South America` |
| `map.projection` | `laeaArctic` | `Lambert Arctic` |
| `map.projection` | `psAntarctic` | `Stereographic Antarctica` |
| `map.projection` | `eqEarth` | `Equal Earth` |
| `map.projection` | `robin` | `Robinson` |
| `map.projection` | `moll` | `Mollweide` |
| `map.projection` | `gall` | `Gall-Peters` |
| `map.projection` | `webMct` | `Web Mercator` |
| `map.basemap.name` | `esriLightGray` | `light gray` |
| `map.basemap.name` | `esriDarkGray` | `dark gray` |
| `map.basemap.name` | `osm` | `streets` |
| `map.basemap.name` | `esriWorldImaginary` | `satellite` |
| `map.basemap.name` | `esriWorldPhysical` | `physical` |
| `map.basemap.name` | `esriTerrain` | `terrain` |
| `map.basemap.name` | `esriTopographic` | `topographic` |
| `nodes.size.by` | `__fm:inflow` | `inflow` |
| `nodes.size.by` | `__fm:outflow` | `outflow` |
| `nodes.size.by` | `__fm:grossflow` | `gross flow` |
| `nodes.size.by` | `__fm:netflow` | `net flow` |
| `nodes.size.by` | `__fm:netflowratio` | `net flow ratio` |
| `flows.color`, `nodes.color` | `Black` | `default` |
| `flows.color` | `LinGrad` | `{"origin": ..., "destination": ...}` |
| `*.color` | `Custom` with `minCustomColor`, `maxCustomColor` | `[low, high]` |
| `*.opacity` | 0 to 100 | 0 to 1 |
<!-- values:end -->
