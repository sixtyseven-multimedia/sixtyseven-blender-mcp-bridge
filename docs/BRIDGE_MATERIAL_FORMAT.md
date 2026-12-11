# bridge-material/1

The structural schema is [bridge-material.schema.json](../contract/bridge-material.schema.json).
The library additionally validates bound parameters, settings, graph operations and
managed image references. An inline `definition` or `params` argument is UTF-8
JSON text in the MCP schema. Definitions are bounded to 256 KiB and parameter
bindings to 16 KiB on the tool surface. Duplicate keys are rejected.

```json
{
  "format": "bridge-material/1",
  "name": "coated_reference",
  "color_space": "scene_linear_rec709",
  "surface": {
    "base_color": [0.24, 0.045, 0.03],
    "base_metalness": 0.3,
    "specular_roughness": "$param:roughness",
    "coat_weight": 0.85,
    "coat_roughness": 0.08
  },
  "parameters": {
    "roughness": { "type": "float", "default": 0.3, "min": 0.1, "max": 0.6 }
  },
  "settings": { "surface_render_method": "DITHERED" }
}
```

`base_color`, `base_metalness` and `specular_roughness` map to Principled
Base Color, Metallic and Roughness. The extended mapping is pinned in
[principled-mapping.json](../contract/principled-mapping.json). The alias
`coat_color` maps to coat tint. RGB inputs gain an alpha of one when
required by the socket. Settings map to the material or shader owner,
and unsupported properties are rejected. Up to 24 float/color parameters
may bind graph values using `$param:<key>`. The graph can include up to
128 operations, including those introduced from surface fields. Image
references are exact existing managed names. Required references must
exist and match the declared color space.

List built-in and project definitions with `blender_material_library`.
Call `validate` before `instantiate`, and use `if_exists: "reuse"` to
require the same definition/parameter digest and applied graph revision.
Updates require the current g2 revision. `export` reports unsupported
state. `save` creates a new file within project `materials/`.
