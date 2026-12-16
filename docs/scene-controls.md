# Scene controls · bridge protocol 1.8.0

`blender_scene_controls` lets an agent find a file's central switches without knowing their names, read what depends on them, and change them safely: as a value, back to a defined default, or as keyframes.

| Action | Kind | Purpose |
|---|---|---|
| `list` | read-only | Ranked controls, paginated |
| `get` | read-only | Full detail for 1–32 controls, including readers and users |
| `set` | write | New values for 1–32 controls |
| `reset` | write | Defined default values for 1–32 controls |
| `keyframe` | write | Insert or remove one key per control at a frame |

`blender_get_status` reports `controls_summary`: `count`, `scan_truncated` and the five highest-ranked controls (`label`, `kind`, `id_type`, `id_name`, `reach`). The summary never fails the status call; on an unexpected error it reports `count: null` and the error type.

## What counts as a control

- **`custom_property`**: a bool, int, float or 2–4 number array custom property on a scene, world, collection, object, light, camera, material or node group. Keys starting with `_`, `mcp_`, `bridge_`, `h10_` or `cycles` are internal and skipped.
- **`node_group_value`**: a Value, RGB, Integer or Boolean node without linked inputs that feeds the output of a shader or geometry node group directly. Its users are the materials, worlds and objects (Geometry Nodes modifiers) that use the group, directly or through nested groups. A group with the custom property `bridge_control` set to false or 0 is skipped.
- **`driver_source`**: any other property read by at least two drivers, including object transforms read by transform drivers. Read-only in 1.8.0.

`reach` counts the drivers that read a control plus, for node groups, the data-blocks that use it. `list` ranks scene and world controls with reach first, then other controls with reach, then driver sources, then controls nothing depends on; within a rank by reach, then by name.

The scan looks at no more than 20,000 data-blocks and 50,000 drivers; `scan_truncated` reports when a limit was hit.

## Addressing

A control is named by `control_id` (from `list` or `get`) or by the triple `id_type`, `id_name` and `path`, never both and never by label. Labels repeat; two objects can each have a `Level` property.

Only two path forms exist, and they are parsed, never evaluated:

- `["key"]` (or `['key']`) for a custom property;
- `nodes["Node"].outputs[0].default_value`, `nodes["Node"].integer` or `nodes["Node"].boolean` for a node-group constant.

Any other path, such as `frame_current` or `location`, returns `CONTROL_NOT_FOUND`. The tool is not a general property writer.

## Rows

Each control has `control_id`, `kind`, `id_type`, `id_name`, `path`, `label`, `type` (`bool`, `int`, `float`, `vector`, `color`), `value`, `default`, `default_source` (`ui`, `node` or `null`), `animation` (`none`, `keyframed`, `driven`, `nla`), `read_only`, `reach`, `dependents` (counts, types and up to five examples) and `revision`. Custom properties add `min`, `max`, `soft_min`, `soft_max`, `description` and `subtype` when the file defines them. `get` adds `animation_detail`, up to 50 `readers` and up to 50 `users`.

## Defaults

`reset` uses only a default the file defines clearly:

- a custom property with author UI data (a description or a real min/max) and a default inside its range (`default_source: "ui"`);
- a node-group constant whose node carries a custom property `default` of the right type (`default_source: "node"`).

Otherwise `reset` refuses with `CONTROL_NO_DEFAULT`. Listing never leaves new UI data behind.

## Writes

`set`, `reset` and `keyframe` take `changes` (1–32). Each change names one control and passes `expected_revision`. `set` takes `value` (a number; 0 or 1 for a bool) or `vector`. `keyframe` takes `frame` and optionally `value` or `vector` and `interpolation` (`CONSTANT` default, `LINEAR`, `BEZIER`), or `remove: true` to delete exactly one key at that frame. All writes need `operation_id` and `expected_session_id`; after a timeout repeat the identical call to get the first outcome.

A batch is validated completely before anything changes. One refused change in a single-change call returns its own code; in a larger batch `CONTROL_BATCH_REJECTED` lists every refused entry with its code. If writing fails part-way, every change is rolled back (`CONTROL_BATCH_FAILED`, `rolled_back: true`); if the rollback cannot be confirmed by revision, the bridge reports `ROLLBACK_INCOMPLETE` and blocks further writes.

| Code | Meaning |
|---|---|
| `CONTROL_NOT_FOUND` | No control at this address, or no key at this frame for `remove` |
| `CONTROL_REVISION_CONFLICT` | The control changed since it was read; `current_revision` and `current_value` are returned |
| `CONTROL_OUT_OF_RANGE` | Wrong type, wrong vector length, or outside the min/max |
| `CONTROL_ANIMATED` | `set`/`reset` on a keyframed or NLA-animated control; use `keyframe` |
| `CONTROL_DRIVEN` | A driver sets this control |
| `CONTROL_NLA` | `keyframe` where NLA tracks or tweak mode exist |
| `CONTROL_ACTION_SHARED` | `keyframe` into an action used by other data-blocks |
| `CONTROL_READ_ONLY` | Linked or library-override data |
| `CONTROL_TYPE_UNSUPPORTED` | Driver sources are read-only |
| `CONTROL_NO_DEFAULT` | `reset` without a clearly defined default |

### Revisions

A revision covers the address, the rounded value, the UI range, the animation state and every key of the control's F-curves with interpolation, handles and easing. Any change to a relevant keyframe makes an older revision stale.

### Animation

`keyframe` writes into the data-block's current action and slot and touches only the control's own F-curves; other curves stay byte-identical. Without an action it creates one named `<data-block> Controls`, marked with `mcp_controls`. After the write the stored value matches the animation at the current frame, and the current frame does not move. Rollback removes created keys, F-curves and actions.

## Readback

Every write returns per change `value_before`, `value_after`, the new `revision`, the animation state, and for keyframes `created_action` or `removed_keys`. `effects` lists up to 20 driven values before and after (evaluated after the depsgraph update); `effects_total` counts all probed drivers, how many changed, and by type. Node-group constants report their users with a note: the bridge does not evaluate shader results, so check those with `blender_render_preview`.

In the GUI each write is one undo step.

## Limits in 1.8.0

- Driver sources and transform inputs are read-only.
- Shader effects of node-group constants are reported as users, not evaluated.
- Strings, enums and nested ID properties are not controls.
- Controls on linked data cannot be written.
