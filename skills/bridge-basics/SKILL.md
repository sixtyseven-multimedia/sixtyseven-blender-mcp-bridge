---
name: bridge-basics
description: Select and inspect Blender mesh elements before changing them, recover from stale revisions, and open, save and switch Blender files and scenes safely.
metadata:
  version: "0.3.0-draft"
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
