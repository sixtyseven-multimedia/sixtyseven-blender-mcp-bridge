---
name: bridge-basics
description: Select and inspect Blender mesh elements before changing them, recover from stale revisions, open, save and switch Blender files and scenes safely, and find and operate a file's scene controls.
metadata:
  version: "0.6.1-draft"
---

# Select before editing

Start with `blender_select_elements`. Choose the geometric frame before choosing criteria. For a top surface, combine `direction` with `extreme`. For vertical edges, choose the edge domain and check bounds and connected parts. To find a rim, use `rim` with a face-region criterion. Use `boundary` for topologically open edges.

When results look wrong, compare per-criterion counts and bounds. Check returned orientation limitations and the units of any tolerance. Narrow the criteria and rerun. Use `expected_count` to guard an edit whose intended scope is already known.

Preserve the mesh revision with any saved indices. Refresh the selection and revisions after a conflict. For a stable named selection, write the tag with `blender_tag_elements` and its current tag revision and session. Read the `changes` receipt after the write. A modeling variant reported as created has its own object name and revision.

Run `blender_organize_objects` with the join action before tagging, because joining rejects meshes with `mcp_tag_*` attributes.

# Files and scenes

Read `blender_get_status` first: `blend_filepath`, `has_unsaved_changes`, `file_changed_externally`, `scenes` and `session_id`. Find files with `blender_list_files`; follow `next_offset` while `truncated` is true.

Every `blender_manage_file` call needs a fresh `operation_id` plus the current `session_id` as `expected_session_id`. If a call times out or the connection drops, repeat it unchanged with the same pair; the bridge returns the first outcome instead of running it twice. Check with `blender_get_operation_status` when unsure.

- Before `open` or `new`, save with `save`, or ask the user before passing `discard_unsaved`. Never discard on your own.
- `open` and `new` start a new `session_id`. Use the new one for every later write and refresh all names and revisions.
- `save` refuses `FILE_CHANGED_EXTERNALLY`. Tell the user someone else changed the file; overwrite only after they agree.
- `save_as` never overwrites and makes the new file the open one. `blender_save_copy` writes a snapshot and keeps the open file.
- Files open with scripts disabled. If `python_drivers` or `registered_scripts` is not zero, tell the user which drivers will not update.
- `FILE_UNREADABLE` means the file is damaged; the previous document stays open and its session is unchanged.

Scenes: `blender_manage_scenes` creates, switches and deletes. Delete first without `confirm`, show the user the returned object counts, then confirm. The active, last or referenced scene cannot be deleted.

Purge only on request: run `blender_purge_orphans` with `preview`, show the counts and names, then `apply` with the returned `purge_token`. Fake-user data is never purged.

# Scene controls

Use `blender_scene_controls` to find and operate a file's central switches without knowing their names. `blender_get_status` shows `controls_summary` with the count and the top five.

- `list` ranks custom properties (scene and world first), constant values that feed a node-group output (one value used by many materials) and other inputs read by two or more drivers (read-only). `reach` counts what depends on a control. Follow `next_offset` while `truncated` is true.
- `get` shows the drivers that read a control and the materials, worlds and objects that use it. Check this before a change with wide reach.
- Address a control by `control_id`, or by `id_type`, `id_name` and `path`. Never by label: labels repeat. Pass the `revision` from `list` or `get` as `expected_revision`.
- `set` writes a number, 0 or 1 for a switch, or a `vector`. `reset` restores only a default the file defines (`default_source` ui or node); otherwise it refuses with `CONTROL_NO_DEFAULT`.
- Send changes that belong together in one call, up to 32. The batch applies completely or not at all. `CONTROL_BATCH_REJECTED` lists each refused entry, and nothing changed.
- Read `value_before`, `value_after` and `effects`, the driven values before and after. The bridge does not evaluate shaders, so check a node-group change with `blender_render_preview`.
- An animated control refuses `set` with `CONTROL_ANIMATED`. Use `keyframe` with a `frame`: CONSTANT for a switch, LINEAR or BEZIER for a fade, `remove` to delete one key. Driven controls, NLA tracks and shared actions are refused, never changed.
- On `CONTROL_REVISION_CONFLICT` someone changed the control. Read it again and tell the user the current value before retrying.

Writes need a fresh `operation_id` plus `expected_session_id`; after a timeout repeat the identical call.

# Previews

In a code tool, take images from `r.content_items`, or from `r.content` when the host returns that field instead, never from `structuredContent`, and pass each item of type `image` to yourself as an image: `const blocks = r.content_items ?? r.content ?? []; for (const c of blocks) if (c.type === "image") image(c);`. Printed as text, or read from `structuredContent`, you see only metadata. This applies to `blender_render_preview`, `blender_show_preview` with `share_with_model: true` and `blender_get_export` with `preview_frame`. Use `blender_show_preview` with `share_with_model: true` when you judge your own change, so you and the user see the same render.
