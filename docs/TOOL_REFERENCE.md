# Tool Reference

Tools with the common response envelope publish `{"type":"object"}` as their output schema.
Read `structuredContent.ok` first. Success returns `result` and may include `warnings`.
A tool failure sets `isError` and returns `ok: false` with `error.code`, `error.message`
and optional `error.details`. Use `request_id` when present to correlate bridge calls.
MCP `content` carries the human-readable response and any native preview image.
Every tool has `openWorldHint: false`.

| Tool | Access | Parameters |
| --- | --- | --- |
| `blender_get_status` | read-only | none; reports `controls_summary` since 1.8.0 |
| `blender_get_scene_summary` | read-only | `include_hidden`, `object_types`, `max_objects` up to 500 |
| `blender_get_object` | read-only | exact `name` |
| `blender_create_primitive` | write | `primitive_type`, `name`, transform, optional collection, fixed primitive settings |
| `blender_duplicate_object` | write | `source_name`, `new_name`, `linked_data`, optional transform |
| `blender_rename_object` | write | `current_name`, `new_name` |
| `blender_set_transform` | write | exact `name`, at least one of location/rotation/scale |
| `blender_set_visibility` | write | exact `name`, `hide_viewport` and/or `hide_render` |
| `blender_create_or_update_material` | write | Principled BSDF material fields only |
| `blender_assign_material` | write | `object_name`, existing `material_name`, optional slot |
| `blender_edit_material_graph` | write | Graph target, g2 revision, replay IDs, bounded patch ops, optional dry run |
| `blender_manage_materials` | read/write | Create, duplicate, rename, delete, settings, fake user, explicitly bound purge |
| `blender_manage_material_slots` | read/write | Slot list, add, remove, move, link mode, assign, tagged faces, remap, copy |
| `blender_manage_images` | read/write | Managed images, imports under `textures/`, generated grids, color, alpha, pack, remove |
| `blender_manage_uv` | read/write | Base-mesh UV layers, projections, seams, unwrap, pack, density and analysis |
| `blender_analyze_material` | read-only | Exact material, group, world or a page of graph diagnostics |
| `blender_material_library` | read/write | Reference definitions, validation, bounded project save, instantiate, export |
| `blender_configure_render` | read/write | Current-scene render settings, revision-bound updates, RNA readback |
| `blender_create_light` | write | point/sun/spot/area with bounded settings |
| `blender_update_light` | write | exact light object and typed settings |
| `blender_create_or_update_camera` | write | camera name, type, transform, optics, clipping |
| `blender_set_world` | write | background color and/or strength |
| `blender_add_modifier` | write | exact `object_name`, `modifier_type`, optional `modifier_name`, and [variant settings](#modifier-settings) |
| `blender_remove_modifier` | destructive | exact object and modifier name |
| `blender_get_mesh` | read-only | exact `name`, `domain`, `offset`, `limit` |
| `blender_evaluate_mesh` | read-only | exact `name`, `domain`, `offset`, `limit` |
| `blender_analyze_geometry` | read-only | exact `name`, optional `evaluated` and up to seven optional `checks` |
| `blender_measure` | read-only | up to 16 world-space queries in evaluated or base geometry. Each query reports a result or error. See [Measure](MEASURE.md). |
| `blender_edit_mesh` | write | source `name`, unused `new_name`, `expected_revision`, `operation`, and [operation settings](#mesh-edit-settings) |
| `blender_delete_objects` | destructive | 1-50 exact names; literal matching |
| `blender_render_preview` | read-only | 64-2048 width/height, max 4,194,304 pixels, max 64 samples |
| `blender_show_preview` | read-only | Same view inputs and limits, with interactive image sharing in compatible clients |
| `blender_get_operation_status` | read-only | Exactly one operation ID or request UUID in the current bridge session |
| `blender_save_copy` | write | relative `.blend` path under project root, no overwrite; the open file stays the same |
| `blender_list_files` | read-only | `.blend` files under the project root, sorted by name or date, paginated. See [file and scene management](file-scene-management.md). |
| `blender_manage_file` | destructive | `new`, `open` (scripts disabled), `save`, `save_as` (never overwrites, switches the open file); guarded against unsaved and external changes |
| `blender_manage_scenes` | destructive | Create, switch or delete scenes; delete needs `confirm`, protects the last, active and referenced scene |
| `blender_purge_orphans` | destructive | Preview unused data, then remove exactly that set with the returned token |
| `blender_scene_controls` | write | Find a file's central switches (custom properties, node-group constants, driver inputs) without knowing their names; `list`, `get`, `set`, `reset`, `keyframe` as atomic batches with revisions and readback. See [scene controls](scene-controls.md). |
| `blender_inspect_blend` | read-only | List names in a project `.blend` or, with `detail`, describe dependencies, collection tree, materials and resources from an isolated worker. See [append](append.md). |
| `blender_append` | write | Append objects, collections or scene contents into a new collection with dependencies, type filter, fingerprint-based material reuse, budgets and full rollback. See [append](append.md). |
| `blender_start_export` | write | Background PNG, JPEG, MP4 or GLB export under `exports/<name>/`. See [H12 export](h12-export.md). |
| `blender_get_export` | read-only | Job list, or one `name` with progress, finished file and optional frame preview |
| `blender_cancel_export` | write | Stop the running export by `name`, keep finished frames |
| `blender_create_mesh` | write | Create a new exact-name mesh from explicit local-space vertices, edges, and faces. |
| `blender_set_shading` | write | Create a NEW mesh-only object with flat or smooth polygon shading; keep original unchanged. |
| `blender_create_curve` | write | Create a new single 3D Bezier (automatic handles), poly or NURBS spline. |
| `blender_get_curve` | read-only | Read single 3D spline control points, handles, sweep settings, world transform and SHA-256 revision. |
| `blender_edit_curve` | write | Replace the full spline definition on a new object, preserving source world transform and basic sweep settings. |
| `blender_sweep_profile` | write | Create a new native circular bevel sweep along a curve with per-point radius and minimum twist. |
| `blender_loft_profiles` | write | Create mesh from ordered equal-length explicit 3D cross sections. |
| `blender_convert_to_mesh` | write | Create a new mesh from a bounded swept curve or Bridge lettering and SVG curve. |
| `blender_create_text` | write | Create editable text or welded mesh lettering. |
| `blender_import_svg` | write | Import validated vector outlines from the project svg directory as curves or meshes. |
| `blender_sweep_custom_profile` | write | Sweep an explicit 2D profile along sampled open 3D path with transported frames. |
| `blender_boolean` | write | New mesh from two small closed static base meshes using Exact by default; Float and Manifold are selectable. |
| `blender_list_materials` | read-only | Page exact material datablocks sorted by name. |
| `blender_get_material` | read-only | Read viewport settings and paged Principled nodes by type. |
| `blender_get_material_graph` | read-only | Page material, shader group, or active world nodes, links, or frames. |
| `blender_manage_lighting` | write | Get revision before writing. |
| `blender_manage_atmosphere` | write | Get revision before writing. |
| `blender_configure_compositor` | write | Get revision before writing. |
| `blender_select_elements` | read-only | Read a revision-bound page of mesh element indices using geometric and topological criteria. |
| `blender_tag_elements` | write | Set, extend or subtract a named mesh tag using a bounded selection. |
| `blender_create_solid` | write | Create a mesh from an extruded outline with holes, a revolved radius-height profile, or a rounded box. |
| `blender_organize_objects` | destructive | Join local meshes into a new object, adjust parenting while preserving world transforms, manage scene collections, or create a collection instance. |
| `blender_create_sweep` | write | Transport a circle, rounded rectangle, outline with holes or planar curve along points, a helix or a poly/Bezier curve. |
| `blender_mesh_deform` | write | Apply one to sixteen bounded position edits to a detached mesh variant. |
| `blender_mesh_construct` | write | Apply up to sixteen bounded construction steps to a mesh variant. |
| `blender_mesh_cleanup` | write | Apply up to sixteen cleanup steps in one transaction on a detached mesh. |
| `blender_manage_modifiers` | destructive | Move, enable, remove or replace named modifiers in one transaction. |
| `blender_mesh_bevel` | write | Bevel selected edges or vertices on a detached mesh variant. |
| `blender_apply_transform` | write | Apply selected location, rotation and scale components or move the origin to bounds center or a world point. |
| `blender_get_animation` | read-only | Read timeline, revision, carriers, dependencies and keyed channels in pages. |
| `blender_edit_animation` | write | Use return_to_rest alone before editing animated scenes. |
| `blender_evaluate_animation` | read-only | Sample evaluated local and world transforms and mesh gaps at frames, then restore the original time. |
| `blender_list_skills` | read-only | List local Blender skill packages, their availability and package hashes. |
| `blender_get_skill` | read-only | Read one manifest-listed file from a local Blender skill. |

Destructive tools use `destructiveHint: true`. Bounded writes use `readOnlyHint: false`, `destructiveHint: false`. Preview returns an MCP image content block plus metadata.

## Preview views

Both preview tools accept `view_mode`: `scene` (default), `solid`, `matcap`, `wireframe` or `solid_wire`. For `scene`, use the current camera or `camera_name` and omit `view` or set it to `camera`. For a modeling view, `view` defaults to `iso` and also accepts `front`, `back`, `left`, `right` or `top`. Supply `focus_names` for one to 32 distinct visible meshes. Omit `camera_name` for modeling views.

## Object scale

`create_primitive`, `duplicate_object` and `set_transform` accept signed scale components. Negative components mirror the object along the corresponding local axes. Zero components are allowed in creation and duplication. For `set_transform`, explicitly pass `allow_zero_scale: true` to set a zero component.

## Mesh revision and evaluation

`blender_get_mesh` returns the existing `revision` and the additive `mesh_revision` for durable mesh data. A mesh outside the revision budget or with an unreadable attribute can fail revision capture. Evaluated reads add `object_revision` for the object and supported stack state, and `evaluation_revision` for the evaluated state, including identity and world transform of active mirror targets. Revisions include authored custom Bevel profile points and settings for viewport-enabled modifiers. Evaluated reads accept viewport-disabled Bevel modifiers and reject viewport-enabled custom Bevel profiles with `FREE` or `ALIGN` handles with `GEOMETRY_REJECTED` because Blender does not expose their coordinates for revision capture. Base mesh reads remain available. The existing `revision` tokens remain stable. The accompanying `revision_kind` identifies the source:

| Responses | `revision_kind` |
| --- | --- |
| `get_mesh` and mesh result summaries | `base_mesh_local_v2` |
| `analyze_geometry` with `evaluated: false` | `base_mesh_world_bound_v1` |
| `analyze_geometry` with `evaluated: true` and `evaluate_mesh` | `evaluated_mesh_world_bound_v1` |

Compare revision tokens only within the same `revision_kind` in clients, skills, and pilots. The same geometry and world transform can yield identical base and evaluated hashes. Curve and material inspection revisions use their existing contracts and do not carry the mesh `revision_kind` field.

Base mesh tokens changed from `base_mesh_local_v1` to `base_mesh_local_v2`, and `mesh_revision` from `mesh/v2` to `mesh/v3`. The new tokens are SHA-256 digests over the raw mesh arrays (coordinates, topology, attributes) instead of per-element Python values, which is what makes meshes of millions of elements readable. A token issued before the change, or any foreign token, is refused by `edit_mesh`, `set_shading` and the other write tools as a stale revision (`VALIDATION_ERROR`, HTTP 409, "Stale mesh revision; read source again.") and nothing is created. Old tokens are not migrated: read the mesh again with `get_mesh` and use the fresh token. A response without `revision_kind` still means an older add-on. `blender_tests/scale_limits_test.py` covers the v2 kind, token stability, token change on edit and refusal of old tokens.

Use the `get_mesh` token for `edit_mesh` and `set_shading`. Use the base-mesh `analyze_geometry` tokens for both inputs to `boolean`.

The viewport evaluation allowlist covers Bevel, Subdivision Surface, simple Solidify and Mirror, subject to conservative geometry-growth limits. Viewport-disabled unsupported modifiers are accepted and have no evaluated geometry effect. Active unsupported modifiers keep the existing validation refusal. Modeling preview views have a separate, narrower base-mesh scope described in [Visual preview](PREVIEW_UI.md).

H8.0 adds `REVISION_CONFLICT`, `SELECTION_EMPTY`, `BUDGET_EXCEEDED`, `GEOMETRY_REJECTED`, `OPERATION_ABORTED`, `ROLLBACK_INCOMPLETE` and `OPERATION_CONFLICT`. Register errors can distinguish `details.reason=session_mismatch` and `details.reason=operation_register_full`.

## Geometry limits

Local Blender work and MCP transfer have separate limits. Local limits follow measured cost; transport limits keep each message bounded.

| Limit | Value |
| --- | --- |
| Local mesh read, analysis, edit, revision | 2,097,152 vertices, 2,097,152 faces, 6,291,456 edges, 8,388,608 corners |
| `get_mesh` / `evaluate_mesh` page | 4096 elements, offset up to 6,291,456 |
| `create_mesh` and selection payload | 262,144 vertices, 262,144 faces, 524,288 edges, 1,048,576 corners (transport bound) |
| Request / response / stdio input | 32 MiB / 16 MiB / 32 MiB |
| Bevel, inset, extrude input | 1,500,000 vertices or faces; Solidify evaluation input 1,200,000 |
| Bisect / subdivide input | 2,097,152 / 500,000 (result at most 2,097,152 faces) |
| Exact Boolean operand | 40,000 faces, 80,000 vertices (measured solver time) |
| Evaluation growth | 4,194,304 estimated elements; Subdivision up to level 6, limit surface up to 32,768 loops |
| Modeling preview | 128 meshes; solid 8,388,608 corners, wire modes 1,048,576 corners |
| Preview image | up to 2048 px per side, 4,194,304 pixels, 4 MB |

Blender runs synchronously. The command timeout only limits how long the client waits; a running Blender operation cannot be interrupted.

## Modifier settings

| `modifier_type` | Optional settings and defaults |
| --- | --- |
| `bevel` | `width` (0.1), `segments` (1), `limit_method` (`none`) |
| `subdivision_surface` | `levels_viewport` (1), `levels_render` (1), `subdivision_type` (`catmull_clark`) |
| `solidify` | `thickness` (0.1), `offset` (0) |
| `mirror` | `use_axis` (`[true, false, false]`), `merge` (true), `merge_threshold` (0.001), `mirror_object_name` (optional exact object name) |

## Mesh edit settings

Mesh edits create a new mesh object in Object Mode. Obtain the source geometry revision and any required indices with `blender_get_mesh`.

| `operation` | Required operation settings | Optional settings and defaults |
| --- | --- | --- |
| `translate` | vertex `selection`, nonzero `delta` | |
| `bevel` | edge `selection`, `offset` | `segments` (1) |
| `subdivide` | edge `selection` | `cuts` (1) |
| `extrude` | face `selection`, nonzero `delta` | |
| `inset` | face `selection`, `thickness` | |
| `smooth` | vertex `selection` | `factor` (0.5), `iterations` (1) |
| `recalculate_normals` | applies to the whole mesh | |
| `bisect` | `plane_point`, nonzero `plane_normal`; applies to the whole mesh | |

Use `{"mode":"all"}` or `{"mode":"indices","indices":[0,1]}` for `selection`. Indices must be unique. Omit `selection` for `recalculate_normals` and `bisect`.

## Modeling input schema compatibility

The MCP catalog publishes all supported input fields for `blender_add_modifier` and `blender_edit_mesh` (H7). Field descriptions specify variant membership, required values, and defaults. The flat input schemas describe fields common to the variants as required. The server enforces the variant-specific requirements, rejects fields from other variants, and applies defaults for the selected variant at runtime.

The published catalog and runtime behavior were verified over STDIO with a mock bridge. Practical H7 verification with a live MCP host or Blender remains outstanding. The [S2 contract](../contract/S2-REQUIREMENTS.md) documents the test-time change guard, and the [gap register](../contract/gap-register.json) records runtime rules the published schemas cannot express.

## Shader Capability Discovery

| Tool | Access | Parameters |
| --- | --- | --- |
| `blender_list_shader_capabilities` | read-only | `offset`, `limit` |
| `blender_get_shader_capabilities` | read-only | exact `material_name`, exact `node_name`, `offset`, `limit` |

Pagination defaults to offset 0 and limit 8.
Maximum page size is 16; maximum request offset is 100000.

Registered node types are not necessarily supported or eligible.
Socket defaults are not evaluated shader results.
RNA constraints are not semantic shader limits.

Generic shader writes are not provided by these tools.

## Defaults And Limits

- Names: maximum 128 characters, exact match required.
- Scene summary: `include_hidden=false`, `max_objects=100`, maximum 500.
- Material slots returned: maximum 32.
- Preview: `width=512`, `height=512`, `samples=16`, `format=jpeg`, `quality=85`; dimensions 64-2048, maximum 4,194,304 pixels, maximum 64 samples, encoded payload under 4 MB.
- Delete: 1-50 distinct, explicit names of 1–128 Unicode code points. Metacharacters are literal. The bridge validates the full list and resolves all targets before deleting any object.
- Save copy: relative `.blend` path only, no overwrite, `compress=true`, `create_directories=false`.

## Scene boundary

Object tools work in the **active scene**. An object that exists only in another scene is reported as
`OBJECT_NOT_FOUND` ("not in the active scene"), whatever the tool; switch the active scene first with
`blender_manage_scenes`. Object names stay unique across the whole file, so names are never reused between scenes.

An object that is linked into more than one scene is shared. Changing, renaming, hiding or deleting it would reach the other scenes
too, so the bridge refuses with `OBJECT_SHARED_ACROSS_SCENES` and names the other scenes before anything is touched. The same applies
to object data (mesh, light, camera) that objects of another scene also use, for example when assigning a material. Unlink the object
in the other scene or work on a copy. A batch such as `blender_delete_objects` is checked as a whole: one outside or shared object
rejects the entire call and nothing is removed. Indirect targets are covered as well: inherited visibility of children, handover refreshes of parts, controls of objects, light data and
ray-visibility restores, collections that another scene also contains, and objects that modifiers, constraints or parents in another
scene point to (such an object cannot be deleted). Reading the active scene is never affected. Data-block tools such as materials, images and
`blender_purge_orphans` keep their documented file-wide semantics.

## Side Effects

- Read-only tools do not persist scene changes. `blender_render_preview` restores temporary render settings and removes modeling scenes after rendering.
- Write tools mutate the open Blender file but write no files, except: `blender_save_copy`, `blender_manage_file` (`save`, `save_as`), `blender_start_export` (under `exports/<name>/`) and `blender_material_library` (`save`, a new file under `materials/`). `blender_manage_images` and `blender_append` only read project files.
- `blender_remove_modifier` and `blender_delete_objects` push undo checkpoints where Blender supports it.
- No tool publishes outside the local Blender process or configured project root.

## Examples

Get a scene summary:

```json
{"include_hidden": false, "max_objects": 50}
```

Create a cube:

```json
{"primitive_type":"cube","name":"Demo Cube","location":[0,0,1],"scale":[1,1,1]}
```

Assign a material:

```json
{"object_name":"Demo Cube","material_name":"Blue Paint","replace_existing":true}
```

Render a preview:

```json
{"width":512,"height":512,"samples":16,"format":"jpeg","quality":85}
```

Save a copy:

```json
{"relative_path":"exports/scene-copy.blend","create_directories":true}
```

### H8.1a input diagnostics

For Measure and Analyze Geometry, invalid input returns `VALIDATION_ERROR` with `details.issues`. Issues retain `path` and `message`. String enums can add the `allowed` values and at most one `closest` suggestion within the edit-distance threshold. Range issues can add the violated `bounds.min` or `bounds.max`. The structured result excludes the supplied invalid values.

## Lokaler H8-Katalog

Die Felder für die im lokalen H8-Stand angebotenen Auswahlen, Varianten und Körper stehen in [Auswahl](SELECTION.md) und [Modellieren](MODELING.md). `blender_get_status` nennt die angebotenen Fähigkeiten und geladenen Operationen. Die bestehenden Aufrufe für Modifier, Boolean und Loft behalten ihre bisherigen Vorgaben, wenn die neuen Felder fehlen.

## H9 material workflows

Use `blender_create_or_update_material` for exactly one Principled BSDF. It
retains previous fields and adds typed socket and material settings. Use
`blender_material_library` for parameterized reference definitions. Send an
inline `definition` or `params` as JSON text and pass the name for a stored
definition. Use `blender_edit_material_graph` for graph topology and
allowlisted node properties.

A slot list returns `slots_revision`; a mesh also returns `mesh_revision` and
`tag_revision`. Bind the slot revision on writes and the mesh revision when
a slot operation reindexes polygon assignments. Bind all three for
`assign_faces`. Writes to mesh data that several objects of the active scene share require `allow_shared: true`; the flag never extends to objects of other scenes, which are always refused. UV writes
bind the mesh revision and require the tag revision when `face_tag` is used.
The legacy assign tool retains its existing call shape.

Both preview tools accept `view_mode: "material"` with one to six exact
`material_names`. The available geometries are `sphere`, `chamfered_box`,
`curved_panel`, `plane`, `cylinder` and `torus`. Choose a lighting preset
such as `studio_neutral`, `backlit_glass` or `dark_room_emissive`.
For lacquered wood, try `studio_neutral` to keep the grain visible.
The flat front of `chamfered_box` spans about one fifth of the UV width.
Use `plane` to see the full texture tile when comparing scale.
The native tool returns statistics from decoded preview cells, including
the background. Render a real object using `view_mode: "scene"`.
