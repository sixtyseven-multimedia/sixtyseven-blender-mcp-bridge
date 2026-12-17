# Inspect and append · bridge protocol 1.9.0

Two tools bring content from other project files into the open file. Neither one opens, saves or changes the source file.

| Tool | Kind | Purpose |
|---|---|---|
| `blender_inspect_blend` | read-only | List names in a project `.blend`. With `detail`, describe what an append would bring. |
| `blender_append` | write | Append objects, collections or a scene's contents into a new collection. |

## Sources

Paths are relative to the project root and follow the same rules as `blender_manage_file`:

- no links or junctions
- approved names only
- a Blender header is required
- backup files (`.blend1`) are refused

The open file cannot be its own source (`SAME_FILE`). A source whose required data comes from another linked library is refused (`LINKED_LIBRARY`).

## Inspect

- **Without `detail`:** lists `collections`, `objects`, `scenes` or `materials` straight from the file, without loading data. Results are paged with `offset`, `limit` (up to 200) and `next_offset`. No library entry is left behind. For the open file itself (`is_active: true`) the names come from an isolated background Blender and show the saved state, not unsaved changes.
- **With `detail` `{kind, name}`:** an isolated background Blender opens the source with scripts disabled and reports:
  - the selected objects and their dependencies, each with reasons (`parent`, `constraint_*`, `modifier_*`, `driver`, `instance_source`)
  - the collection tree with flags (`hide_render`, `hide_viewport`, `hide_select`, `color_tag`, `instance_offset`) and the objects in each collection
  - instanced collections
  - each material with a fingerprint, or the reason no fingerprint is possible
  - warnings: Python drivers, disk caches, bound Surface Deform modifiers, external images outside the root, text modules
  - the resource profile and the budget verdict

  `kind: material` returns the material's fingerprint, the objects that use it and its images.

## Append

`items` lists 1–50 entries `{kind, name}`:

- `object`: the object goes into the target collection.
- `collection`: the collection tree is rebuilt under the target collection. Nesting, flags and multiple memberships are kept.
- `scene_objects`: the scene's collection tree is rebuilt under the target collection. Objects that sit directly in the scene collection go into the target's root.

The target collection is new and linked to the active scene. It is named `target_collection`, or `Append <file name>` by default. Blender's renames are reported per object (`source` → `name`).

Required objects come along even when they were not selected: parents, constraint, driver and modifier targets (Surface Deform, Shrinkwrap, Hook, Armature and collision collections included). Objects outside the selected tree go into a `Dependencies` child collection. Instanced collections are appended but stay unlinked, as in the source.

**Order of steps:**

1. **Preflight.** It always runs in the isolated worker before anything is loaded. With `dry_run` the call stops here and returns the plan.
2. **Load.** The objects are appended with `libraries.load(link=False)`, without `reuse_local_id`.
3. **Type filter.** `exclude_types` drops selected objects of those types. Objects that another kept object needs stay and are listed in `kept_despite_filter` with their reasons.
4. **Collections.** The tree is built under the target collection.
5. **Materials.** With `reuse_materials`, a material is reused only when its fingerprint matches exactly one existing local material without a fake user. Otherwise it stays a copy, and the report says why: `no_identical_material`, `several_identical_materials`, `fake_user` or `not_provable:<reason>`. A matching name is never enough.
6. **Offset.** `offset` moves objects without a parent in the appended set.
7. **Library entry.** The source's library entry is removed. Appended data stays local.
8. **Check.** The result is checked against the preflight, then one undo step is pushed.

If any step after loading fails, every new data-block is removed and the inventory is compared with the state before the call. The error is `APPEND_FAILED` after a complete rollback, or `ROLLBACK_INCOMPLETE` if the rollback did not finish. A retry with the same `operation_id` and `expected_session_id` returns the first result and never appends twice.

## Material fingerprint

The fingerprint is a SHA-256 over these parts of the material:

- the material settings
- the node tree: node types, properties, socket default values and links
- node groups, recursively
- images: by content when packed, by normalized path, size and modification time when external

Names, session identifiers and node layout (location, size, colour, label) are not part of it. A property that cannot be serialized makes the material not provable, so it stays a copy.

Identity is checked against the existing material's current state, unsaved edits included. The plan also excluded materials changed since the last save. That rule was dropped on purpose, because the fingerprint already covers the current state.

## Resource budget

The preflight measures:

- objects and data-blocks
- base geometry
- evaluated geometry after modifiers, in the worker's own depsgraph
- image memory: width × height × channels × bytes per channel

The estimate is 160 bytes per evaluated vertex plus 96 bytes per evaluated face, plus image memory.

| Limit | Value |
|---|---|
| Objects | 2,000 |
| Data-blocks | 10,000 |
| Base vertices | 5,000,000 |
| Evaluated faces | 20,000,000 |
| Estimated memory | 2 GiB and at most half of the free memory |

If any limit is exceeded, the call fails with `BUDGET_EXCEEDED` before loading. The error lists each exceeded metric with its value and limit, plus the five heaviest objects. The worker itself is capped at 4 GiB and 90 seconds (`APPEND_PREFLIGHT_FAILED`).

## Limits of 1.9.0

These are not supported:

- linking and library overrides
- asset metadata
- appending whole scenes or worlds as data-blocks
- replacing existing objects
- merging into existing collections
- retiming animation
- placement by snapping
- re-baking simulations
- copying external images into the root

Disk caches are not transferred, so re-bake after appending. Python drivers come along but do not run while scripts are disabled.
