# Tool facts and traps (bridge reference 1b67b09)

## Primitives (`blender_create_primitive`)

| Type | Size parameters | Resulting size at scale 1 |
|---|---|---|
| cube | none | edge 2, so `scale` = half extents |
| plane | `radius` | **edge length** = `radius` (default 1), not a radius |
| uv_sphere | `radius`, `segments`, `ring_count` | radius 1 by default |
| ico_sphere | `radius`, `segments` | `segments` = **subdivision level**, default 2; schema minimum 3 when given. Use 3 or 4; higher values grow exponentially |
| cylinder / cone | `radius`, `depth`, `vertices` | radius 1, height 2 |
| torus | `major_radius`, `minor_radius`, `segments` | 1 / 0.25 |

Parameters that do not belong to the type are rejected. `name_conflict: "unique"` returns a different name; use the returned one. `collection_name` creates the collection if missing. Scale components may be negative. One negative component mirrors the object and flips its face orientation; two negative components do not (half turn); three flip again. A zero component is accepted when creating; avoid it.

## Reading size and position

- `blender_set_transform`: a zero scale component is refused unless `allow_zero_scale` is true. `blender_duplicate_object` accepts signed scale and does not touch the source.
- `blender_get_object`: `location`, `rotation_euler`, `scale`, `dimensions` (extent of the object's local bounding box times scale; it ignores rotation and is not a position). No world bounding box is returned.
- World position of a local point: `location + R(rotation_euler, XYZ order) * (scale * point)`, valid only without a parent.
- Object origin is not necessarily the geometric centre (`blender_create_mesh`: origin is at `location`, vertices are relative to it).
- `blender_analyze_geometry` area and `signed_volume` are in **local** units; multiply volume by `|sx*sy*sz|` for a scaled object. For a closed, consistently oriented mesh a negative `signed_volume` hints at inward normals in the mesh data; it is no general proof of correct normals and does not report mirroring caused by an odd number of negative object scale factors.

## Geometry limits

- `blender_create_mesh`: ≤ 262,144 vertices, ≤ 524,288 edges, ≤ 262,144 faces, ≤ 1,048,576 corners in total, 3–64 corners per face; degenerate or duplicate geometry is rejected. Whole request ≤ 32 MiB. These are transfer limits; meshes already in Blender can be much larger (up to 2,097,152 vertices and faces).
- `blender_edit_mesh`: bevel, extrude, inset need input ≤ 1,500,000 vertices and faces; bisect ≤ 2,097,152; subdivide ≤ 500,000 and the result must stay ≤ 2,097,152 faces. Large inputs take seconds per call. Selection domain is fixed: vertices (translate, smooth), edges (bevel, subdivide), faces (extrude, inset). Bevel needs manifold edges. Bisect adds a cut and keeps both sides. Indices are valid only for the revision they were read from.
- `blender_boolean`: both inputs static, no modifiers, shape keys, constraints, animation or vertex groups; ≤ 40,000 faces and ≤ 80,000 vertices each; closed and consistently oriented; result must be too.
- `blender_loft_profiles`: equal point counts, linear connections, no end caps, default shading `smooth`.
- `blender_sweep_custom_profile`: no spline interpolation, no self-intersection check, `up` must not be parallel to the first segment, `caps` need a closed profile, output is shaded smooth.
- `blender_convert_to_mesh`: only curves with a sweep (bevel depth > 0).

## Modifiers

- `blender_add_modifier`: bevel, subdivision_surface, solidify, mirror. Bevel `width` and solidify `thickness` act in local units: on a non-uniformly scaled object they are distorted, and no tool applies transforms. Build at real size (`blender_create_mesh`, or primitive `radius`/`depth`) when a modifier or edit must be uniform.
- Modeling preview views refuse meshes with active modifiers. Use the `scene` view for them.
- Evaluated reads (`blender_evaluate_mesh`, `evaluated: true`) have growth budgets and can answer `BUDGET_EXCEEDED` even for moderate bevel stacks.

## Materials, lights, camera, world

- Material fields: base_color (RGBA 0–1), metallic, roughness, specular_ior_level, transmission_weight, alpha, emission_color/strength, blend_method. No IOR, coat, volume, textures or node editing. On current Blender only `blend` and `hashed` are accepted as blend methods.
- Materials sit on object data: linked duplicates share assignments.
- `blender_create_or_update_camera`: a new camera is perspective unless `camera_type` says otherwise. Omitting `camera_type` on an existing camera keeps its projection. When the projection matters, pass `camera_type` explicitly anyway: that is correct for every version of the bridge. `set_active` defaults to true; pass false to keep the current camera.
- No exposure, view transform, HDRI, depth of field or render engine settings.

## Preview (`blender_render_preview`)

- 64–2048 px per side, ≤ 4,194,304 pixels, 1–64 samples, jpeg or png.
- `view_mode: scene` (default) uses a scene camera (optionally `camera_name`); `focus_names` not allowed.
- `solid`, `matcap`, `wireframe`, `solid_wire` with `view` front/back/left/right/top/iso: automatic orthographic framing, one uniform colour, **no materials or lights**, base meshes only (no curves), 1–128 visible meshes; solid and matcap up to 2,097,152 vertices, 6,291,456 edges and 8,388,608 face corners in total, wireframe and solid_wire up to 524,288 vertices, 1,572,864 edges and 1,048,576 face corners. Without `focus_names` all visible meshes are used.
- Framing follows the focused objects, so scale differs between images with different focus sets.
- If your client cannot receive the image, do not claim visual checks. `blender_show_preview` (when present) shows the image to the user; it reaches the model only after the user shares it.

## Not available

No measurement, distance, raycast or intersection query; no apply-transform, parenting, join, UV, text, animation or undo/restore tool.
