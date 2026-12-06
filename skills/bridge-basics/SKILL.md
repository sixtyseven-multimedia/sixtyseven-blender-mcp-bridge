---
name: bridge-basics
description: Operate the Blender MCP bridge safely with its typed tools - inspect before writing, pick the right revision value and check its revision_kind, create variants without leaving overlapping leftovers, delete by exact name, handle errors without double execution, and report limits honestly. Use for any task that reads or changes a Blender scene through blender_* tools.
license: MIT
metadata:
  version: "0.3.0-draft"
  optional-tools: "blender_show_preview"
  bridge-reference: "1b67b09c5406969c024ceb3d9b82e52d92487fe9"
  bridge-protocol: "1.1.0"
---

# Bridge basics

Work only through the `blender_*` tools. There is no Python, shell or generic property access; if a task needs it, say so instead of working around it. Tool schemas are authoritative when they differ from this text. This text describes the tools of the reference commit above; if a tool or field named here is missing from the tool list, trust the tool list.

## Start of a task

1. `blender_get_status`: project root, active scene, render engine, active camera, loaded operations.
2. `blender_get_scene_summary`: existing objects and `unit_settings`. Use `include_hidden: true` when cleaning up or checking leftovers. Check `truncated`.
3. Record which objects existed before you started. Do not change or delete them unless asked.
4. Read [references/tool-facts.md](references/tool-facts.md) before your first call of any tool whose parameters you are not sure about (primitive sizes, camera, modifiers, preview, geometry limits). Do not wait until the end of the task.

## Rules

- Use exact names returned by tools. Never assume a write succeeded without a successful result.
- `blender_create_primitive` and the mesh, curve and Boolean tools need Blender in Object Mode (existing inputs must be in the active scene). The tools never switch modes; ask the user.
- Angles are radians. Mesh and curve coordinates are **object-local**.
- Scale signs: an object is mirrored, and its face orientation flips, only when the determinant of its whole transform is negative, that is when an **odd** number of negative scale factors is involved (object plus parents). Two negative components are a half turn and flip nothing. Negative scale is accepted; check the result instead of assuming.
- New object names: at most 63 UTF-8 bytes. Prefer plain letters, digits, space, `_`, `-`, `.`; other characters are accepted but make later references harder to type correctly.
- `blender_delete_objects` takes 1-50 distinct **exact** names and matches them literally: `[`, `(`, `*` and similar are ordinary characters, never patterns. All names are resolved before anything is deleted, so one missing name deletes nothing. A "not found" error means the exact name is wrong; read it again from `blender_get_scene_summary`.
- Save only when asked (`blender_save_copy`: relative `.blend` path, never overwrites).
- Delete only when asked or for objects you created yourself in this task as working copies. Otherwise hide them and report it.

## Variants never replace the source

`blender_edit_mesh`, `blender_set_shading`, `blender_edit_curve`, `blender_sweep_profile`, `blender_convert_to_mesh` and `blender_boolean` create a **new** object and leave inputs in place, in the same position. When the task is to replace or refine an object, retire the inputs after accepting the result: `blender_set_visibility` with **both** `hide_viewport` and `hide_render` (the scene render follows render visibility, modeling views follow viewport visibility). Otherwise both objects stay visible and produce coincident surfaces. Hide a source only when the task covers it; if it is unclear whether the user wants to keep the original visible, leave it and say that source and variant overlap.

Mesh variants keep world transform and materials; they do not keep modifiers, parent, constraints or animation, and are placed in the scene's root collection.

## Revisions

Several different values are all called `revision`. Take each from the tool in this table, read immediately before the write:

| Write tool | Take the value from | Expected `revision_kind` |
|---|---|---|
| `blender_edit_mesh`, `blender_set_shading` | `blender_get_mesh` → `revision` | `base_mesh_local_v2` |
| `blender_boolean` (`expected_revision`, `operand_revision`) | `blender_analyze_geometry` with `evaluated: false` → `revision` | `base_mesh_world_bound_v1` |
| `blender_edit_curve`, `blender_sweep_profile`, `blender_convert_to_mesh` | `blender_get_curve` → `revision` | none (curve revisions carry no kind) |

Mesh responses that carry a `revision` also carry `revision_kind`, which names where the token comes from. The three kinds are `base_mesh_local_v2` (mesh data only, unchanged by moving, rotating or scaling the object), `base_mesh_world_bound_v1` (base mesh plus world transform) and `evaluated_mesh_world_bound_v1` (evaluated with modifiers, plus world transform; from `blender_evaluate_mesh` and `blender_analyze_geometry` with `evaluated: true`). Rules:

- Compare tokens only when `revision_kind` is equal. The same geometry can produce the same hash under two kinds, so equal text does not prove the same kind.
- Never pass an evaluated token to a write tool.
- Moving or scaling an object changes the world-bound tokens, not the `base_mesh_local_v2` token. Re-read before a Boolean after any transform.
- If a response has no `revision_kind`, the add-on is older: use the table above and nothing else. A token captured before the add-on moved to `base_mesh_local_v2` is refused as stale; read the mesh again with `blender_get_mesh`.
- Do not use `mesh_revision`, `object_revision`, `evaluation_revision` or material revisions for these writes. On a "Stale ... revision" error, read again from the correct tool; if it fails twice, you are reading from the wrong source.

## Errors and retries

- Never blindly repeat a write. After a timeout or lost response, call `blender_get_operation_status` (exactly one of `request_id` or `operation_id`) and inspect the scene.
- `VALIDATION_ERROR`: fix the input. `OBJECT_NAME_CONFLICT`: inspect the existing object; choose a new name only if it is not the result of your earlier call. `BUDGET_EXCEEDED` / geometry limits: reduce detail or split the part.

## Efficiency

- Plan calls before writing. Estimate reads, writes and renders; keep about a third of any client call budget for checking and corrections.
- Read once and reuse; page `blender_get_mesh` only for elements you actually select.
- Prefer one well-built mesh over many primitives plus edits when parts never move separately.
- Some clients limit the number of tool calls inside **one bundled code execution** (for example "Code Mode exceeded the maximum number of tool calls"). That is not a bridge limit: continue in a further execution, first checking which writes already happened.

## Report

State what was changed, which objects were hidden or deleted, what was checked and how, and what could not be checked.
