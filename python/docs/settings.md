# Settings of a flow map

<!-- made by devtools/gen_option_docs.py from flowmapper_org/spec.py; do not edit -->

Write settings as a nested dictionary, as keyword arguments, in a JSON file, or on the command line. These do the same:

```python
m.update({"flows": {"style": "swept arrow", "width": [2, 16]}})
m.update(flows_style="swept arrow", flows_width=[2, 16])
```
```bash
flowmapper-org map flows.csv --nodes nodes.csv --set flows.style="swept arrow" --set flows.width="[2, 16]"
```

`fm.options()` gives the same tables in Python, and `fm.options("flows.color")` a part of them. Upper and lower case, spaces and hyphens do not matter in values: `"Swept Arrow"` and `"swept-arrow"` are the same.

## flows

Flow lines and the columns of the flow table.

Short forms:

| Setting | Short form |
|---|---|
| `flows.color` | a color, [low, high], or a scheme such as "Reds" |
| `flows.classes` | a method, a number of classes, or a list of breaks |
| `flows.outline` | a color, a width, [color, width], or False |
| `flows.legend` | True, False, or a title |

| Setting | What it does | Values | Default |
|---|---|---|---|
| `flows.origin` | Column with the place where a flow starts (found automatically) | a column of the flow table |  |
| `flows.destination` | Column with the place where it ends (found automatically) | a column of the flow table |  |
| `flows.value` | Column with the size of the flow (found automatically) | a column of the flow table |  |
| `flows.type` | Directed flows, one line for each pair of places with both directions added, or net flows | "directed", "undirected", "net" | `"directed"` |
| `flows.pair_rows` | When both rows of a pair have the same value: add them, or count them once (undirected and net flows) | "auto", "sum", "once" | `"auto"` |
| `flows.top` | Show this many of the largest flows | a whole number, or "all" | `100` |
| `flows.absolute` | Use values without their sign | True or False | `false` |
| `flows.style` | Shape of directed and net flows | "tapered fading arrow", "curved half arrow", "straight half arrow", "curved arrow", "straight arrow", "swept arrow", "teardrop", "tapered" | `"tapered fading arrow"` |
| `flows.line_style` | Shape of undirected flows | "tapered ends", "plain" | `"tapered ends"` |
| `flows.layout` | How undirected and net flows are curved | "auto", "uniform", "straight", "bundled" | `"auto"` |
| `flows.width` | Width of the smallest and the largest flow | [smallest, largest], 0.5 to 40 pixels | `[4, 14]` |
| `flows.color.by` | What the color shows; imbalance is for undirected flows | "value", "imbalance" | `"value"` |
| `flows.color.scheme` | Color scheme | a ColorBrewer name such as "Blues", "YlOrRd" or "RdBu", "gradient", or "default" (FlowMapper's own: dark blue arrows, otherwise black) | `"default"` |
| `flows.color.range` | Two colors of your own, for low and high values | [color of low values, color of high values] | `["#000000", "#000000"]` |
| `flows.color.reverse` | Reverse the color scheme | True or False | `false` |
| `flows.color.origin` | Gradient: color at the origin | a color: "#1e3a8a" or a CSS name such as "navy" | `"#0571b0"` |
| `flows.color.middle` | Gradient: color in the middle, or None | a color: "#1e3a8a" or a CSS name such as "navy" |  |
| `flows.color.middle_opacity` | Gradient: opacity in the middle | 0 to 1 | `1` |
| `flows.color.destination` | Gradient: color at the destination | a color: "#1e3a8a" or a CSS name such as "navy" | `"#ca0020"` |
| `flows.classes.method` | How values become widths and colors | "proportional", "quantile", "equal interval", "natural breaks", "manual" | `"proportional"` |
| `flows.classes.count` | Number of classes (quantile, equal interval, natural breaks) | 2 to 12 | `5` |
| `flows.classes.breaks` | Your own class limits, from the smallest to the largest | a list of 4 to 12 increasing numbers: the smallest value, the limits between the classes, and the largest value |  |
| `flows.opacity` | 0 is invisible, 1 is solid | 0 to 1 | `1` |
| `flows.outline.color` | Color of the outline | a color: "#1e3a8a" or a CSS name such as "navy" | `"#ffffff"` |
| `flows.outline.width` | Width of the outline; 0 for none | 0 to 5 pixels | `0.5` |
| `flows.bundle` | Draw flows that run the same way together | True, False, or the strength from 0 to 1 | `false` |
| `flows.shape.curvature` | How much flows curve; 1 is the normal shape of the style | 0 to 3 | `1` |
| `flows.shape.bend` | Move the curve toward the destination | 0 to 1 | `0` |
| `flows.shape.head_length` | Length of the arrowhead; 1 is normal | 0.25 to 3 | `1` |
| `flows.shape.head_width` | Width of the arrowhead; 1 is normal | 0.25 to 3 | `1` |
| `flows.shape.end_width` | Undirected flows: width at the ends, as a share of the line | 0 to 1 | `0.15` |
| `flows.shape.taper_length` | Undirected flows: length of the tapered part, as a share of the line | 0.05 to 0.5 | `0.25` |
| `flows.legend.show` | Show this part of the legend | True or False | `true` |
| `flows.legend.title` | Title of this part of the legend | text | `"Flow Legend"` |
| `flows.legend.decimals` | Decimals of the numbers in the legend | 0 to 10 | `0` |
| `flows.legend.share` | Write which share of the total flow is shown | True or False | `true` |
| `flows.contrast` | Images only: make faint flows of the tapered fading arrow and of gradients stronger | 0 to 1 | `0` |
| `flows.halo` | Images only: a light edge around each flow | True, a color, [color, width], or False | `false` |

## nodes

Places: circles and the columns of the node table.

Short forms:

| Setting | Short form |
|---|---|
| `nodes.color` | a color, [low, high], or a scheme such as "Reds" |
| `nodes.classes` | a method, a number of classes, or a list of breaks |
| `nodes.outline` | a color, a width, [color, width], or False |
| `nodes.legend` | True, False, or a title |
| `nodes.size` | a radius, a measure or column such as "inflow", or [smallest, largest] |

| Setting | What it does | Values | Default |
|---|---|---|---|
| `nodes.id` | Column with the name or code of the place, as used in the flow table (found automatically) | a column of the node table |  |
| `nodes.longitude` | Column with the longitude (found automatically) | a column of the node table |  |
| `nodes.latitude` | Column with the latitude (found automatically) | a column of the node table |  |
| `nodes.size.by` | What the size and the color show. Measures are calculated from the flows | a column of the node table, or "inflow", "outflow", "gross flow", "net flow", "net flow ratio", or None |  |
| `nodes.size.range` | Radius of the smallest and the largest circle, with size.by | [smallest, largest], 0 to 60 pixels | `[2, 20]` |
| `nodes.size.radius` | Radius of every circle, without size.by | 1 to 50 pixels | `12` |
| `nodes.color.scheme` | Color scheme | a ColorBrewer name such as "Blues", "YlOrRd" or "RdBu", or "Set2" and "OkabeIto" for categories, or "default" (black) | `"default"` |
| `nodes.color.range` | Two colors of your own, for low and high values | [color of low values, color of high values] | `["#000000", "#000000"]` |
| `nodes.color.reverse` | Reverse the color scheme | True or False | `false` |
| `nodes.color.fill` | One color for every circle, without size.by | a color: "#1e3a8a" or a CSS name such as "navy" | `"#c2c2c2"` |
| `nodes.classes.method` | How values become sizes and colors | "proportional", "quantile", "equal interval", "natural breaks", "manual", "categories" | `"proportional"` |
| `nodes.classes.count` | Number of classes (quantile, equal interval, natural breaks) | 2 to 12 | `5` |
| `nodes.classes.breaks` | Your own class limits, from the smallest to the largest | a list of 4 to 12 increasing numbers: the smallest value, the limits between the classes, and the largest value |  |
| `nodes.opacity` | 0 is invisible, 1 is solid | 0 to 1 | `1` |
| `nodes.outline.color` | Color of the outline | a color: "#1e3a8a" or a CSS name such as "navy" | `"#000000"` |
| `nodes.outline.width` | Width of the outline; 0 for none | 0 to 5 pixels | `0.5` |
| `nodes.absolute` | Use values without their sign | True or False | `false` |
| `nodes.show_unconnected` | Also draw places without a flow on the map | True or False | `false` |
| `nodes.legend.show` | Show this part of the legend | True or False | `true` |
| `nodes.legend.title` | Title of this part of the legend | text | `"Node Legend"` |
| `nodes.legend.decimals` | Decimals of the numbers in the legend | 0 to 10 | `0` |

## regions

Polygons under the flows.

Short forms:

| Setting | Short form |
|---|---|
| `regions.color` | a color, [low, high], or a scheme such as "Reds" |
| `regions.classes` | a method, a number of classes, or a list of breaks |
| `regions.outline` | a color, a width, [color, width], or False |
| `regions.legend` | True, False, or a title |
| `regions.join` | the column, or [table column, region property] |

| Setting | What it does | Values | Default |
|---|---|---|---|
| `regions.join.table` | Column of the region table with the code of the region (found automatically) | a column of the region table |  |
| `regions.join.regions` | Property of the regions with the same code (found automatically) | a property of the regions |  |
| `regions.color.by` | Value shown by the color | a column of the region table, or a property of the regions, or None |  |
| `regions.color.scheme` | Color scheme | a ColorBrewer name such as "Blues", "YlOrRd" or "RdBu", or "Set2" and "OkabeIto" for categories | `"Blues"` |
| `regions.color.range` | Two colors of your own, for low and high values | [color of low values, color of high values] | `["#000000", "#000000"]` |
| `regions.color.reverse` | Reverse the color scheme | True or False | `false` |
| `regions.color.fill` | One color for every region, without color.by | a color: "#1e3a8a" or a CSS name such as "navy" | `"#c2c2c2"` |
| `regions.classes.method` | How values become colors | "linear", "quantile", "equal interval", "natural breaks", "manual", "categories" | `"quantile"` |
| `regions.classes.count` | Number of classes (quantile, equal interval, natural breaks) | 2 to 12 | `5` |
| `regions.classes.breaks` | Your own class limits, from the smallest to the largest | a list of 4 to 12 increasing numbers: the smallest value, the limits between the classes, and the largest value |  |
| `regions.opacity` | 0 is invisible, 1 is solid | 0 to 1 | `1` |
| `regions.outline.color` | Color of the outline | a color: "#1e3a8a" or a CSS name such as "navy" | `"#000000"` |
| `regions.outline.width` | Width of the outline; 0 for none | 0 to 10 pixels | `0.5` |
| `regions.hide_missing` | Do not draw regions without a value | True or False | `false` |
| `regions.legend.show` | Show this part of the legend | True or False | `true` |
| `regions.legend.title` | Title of this part of the legend | text | `"Choropleth Map Legend"` |
| `regions.legend.decimals` | Decimals of the numbers in the legend | 0 to 10 | `0` |

## map

Projection, base map, title and size.

Short forms:

| Setting | Short form |
|---|---|
| `map.title` | the text, or False |
| `map.description` | the text, or False |
| `map.north_arrow` | True, False, or a style |
| `map.basemap` | a name, True (draw it in images too), or False |

| Setting | What it does | Values | Default |
|---|---|---|---|
| `map.projection` | Map projection | "Albers USA", "Lambert North America", "Lambert Canada", "Albers Alaska", "Albers Europe", "Lambert Europe", "British National Grid", "Lambert Turkey", "Albers Middle East", "Albers Russia", "Albers China", "Albers India", "Albers Africa", "Albers Australia", "Albers South America", "Lambert Arctic", "Stereographic Antarctica", "Equal Earth", "Robinson", "Mollweide", "Gall-Peters", "Web Mercator" | `"Albers USA"` |
| `map.basemap.name` | Online base map | "light gray", "dark gray", "streets", "satellite", "physical", "terrain", "topographic" | `"light gray"` |
| `map.basemap.opacity` | 0 for no base map | 0 to 1 | `1` |
| `map.basemap.labels` | Place names on the base map | True or False | `false` |
| `map.basemap.in_images` | Images: draw the base map too (needs flowmapper.org[basemap] and a connection) | True or False | `false` |
| `map.title.show` | Show the title | True or False | `false` |
| `map.title.text` | Title | text | `"Map Title"` |
| `map.title.color` | Color of the title | a color: "#1e3a8a" or a CSS name such as "navy" | `"#000000"` |
| `map.title.size` | Size of the title | 6 to 120 pixels | `30` |
| `map.description.show` | Show the description | True or False | `false` |
| `map.description.text` | Text under the map, such as the source of the data | text | `"Map Description"` |
| `map.north_arrow.show` | Show a north arrow | True or False | `false` |
| `map.north_arrow.style` | Shape of the north arrow | "classic", "simple", "triangle", "compass", "minimal" | `"classic"` |
| `map.north_arrow.size` | Size; 1 is normal | 0.1 to 10 | `1` |
| `map.north_arrow.true_north` | Point to true north at its place on the map | True or False | `true` |
| `map.north_arrow.position` | Place on the map, as shares of its width and height | [x, y] |  |
| `map.projection_label` | Write the name of the projection on the map | True or False | `false` |
| `map.top_layer` | Which layer is on top | "flows", "nodes" | `"flows"` |
| `map.size` | Width and height of the map | [width, height] |  |
| `map.dpi` | Images only: resolution; 96 gives one dot for each pixel of the size | 10 to 2400 | `192` |
| `map.extent` | Images only: the area to show, in degrees | [west, south, east, north] |  |
| `map.center` | Images only: center of the map, with map.scale | [longitude, latitude] |  |
| `map.scale` | Images only: 1 : this number | 1 or more |  |
| `map.padding` | Images only: space around the data, in pixels | [top, right, bottom, left] |  |
| `map.scale_bar` | Images only: show the scale bar | True or False | `true` |
| `map.background` | Images only: color of the page | a color: "#1e3a8a" or a CSS name such as "navy" |  |
| `map.dark` | Dark map. Color schemes are reversed and the base map becomes dark, unless you set them. Images of a map with a dark base map have a dark page too; False gives a light page | True or False | `false` |

## legend

The legend box.

| Setting | What it does | Values | Default |
|---|---|---|---|
| `legend.show` | Show the legend box | True or False | `true` |
| `legend.position` | Images only: corner of the legend | "lower right", "lower left", "upper right", "upper left" | `"lower right"` |
| `legend.avoid_data` | Images only: make room so that the legend covers no data | True or False | `true` |

## labels

Your own map labels (a GeoJSON file of points).

| Setting | What it does | Values | Default |
|---|---|---|---|
| `labels.show` | Show your labels | True or False | `false` |
| `labels.field` | Property with the text of the label | a property of the labels |  |
| `labels.size` | Size of the text | 4 to 72 pixels | `10` |
| `labels.color` | Color of the text | a color: "#1e3a8a" or a CSS name such as "navy" | `"#7d7d7d"` |
| `labels.opacity` | 0 is invisible, 1 is solid | 0 to 1 | `0.8` |
| `labels.dot` | Radius of the dot at each label; 0 for none | 0 to 20 pixels | `1` |
| `labels.on_top` | Draw the labels over the flows and nodes | True or False | `false` |
