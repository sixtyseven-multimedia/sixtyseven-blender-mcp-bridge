# File and scene management · bridge protocol 1.7.0

Four tools let an agent find, open, create and save `.blend` files, manage scenes and remove unused data. They stay inside the configured project root, never run Python from a file, and never lose unsaved work or overwrite a file silently.

| Tool | Kind | Actions |
|---|---|---|
| `blender_list_files` | read-only | List `.blend` files under the project root |
| `blender_manage_file` | destructive | `new`, `open`, `save`, `save_as` |
| `blender_manage_scenes` | destructive | `create`, `switch`, `delete` |
| `blender_purge_orphans` | destructive | `preview`, `apply` |

`blender_get_status` also reports `scenes` (up to 64 names), `scene_count`, `scenes_truncated`, `has_unsaved_changes` and `file_changed_externally` (`null`, `"modified"` or `"missing"`).

## Paths

- Relative paths only, at most 512 characters, `/` or `\` as separator.
- Every component uses ASCII letters, digits, `_`, `-`, `.` and spaces, does not end in `.` or a space, and is not a Windows device name (`CON`, `NUL`, `COM1` …).
- No component may be a symlink, junction or other reparse point. `open` also confirms through the opened file handle that the file is the one that was checked, and that it starts with a Blender header.
- Only one project root is supported in 1.0.

## `blender_list_files`

`subfolder` (optional), `sort` (`name` ascending or `modified` newest first), `offset`, `limit` (1–200, default 50), `include_backups` (adds `.blend1`).

The walk goes at most 6 levels deep and looks at no more than 5000 entries. Hidden entries (leading `.`) are skipped. Links are skipped and counted in `skipped_links`; files with unsupported names are counted in `skipped_unsupported_names`.

Each row has `relative_path`, `file_bytes`, `modified` and `is_active`. `truncated` is true when more rows exist (`next_offset` is then set) or when the scan limit was reached (`scan_truncated`).

## `blender_manage_file`

Every action requires `operation_id` and `expected_session_id` (the `session_id` from `blender_get_status`).

| Action | Fields | Behaviour |
|---|---|---|
| `new` | `discard_unsaved` | Empty untitled document. |
| `open` | `relative_path`, `discard_unsaved` | Loads the file with scripts disabled. Reopening the open, unchanged file is a no-op (`changed: false`). |
| `save` | `overwrite_external_changes` | Writes the open file in place. Untitled documents need `save_as`. |
| `save_as` | `relative_path`, `create_directories`, `compress` (default true) | Writes a new file and makes it the open document. Never overwrites. |

`blender_save_copy` is unchanged: it writes a snapshot and the open document stays the same.

The result always carries `relative_path`, `untitled`, `outside_project_root`, `active_scene`, `scene_count`, `has_unsaved_changes`, `external_change`, `session_id`, `file_bytes` and `file_modified`. `open` adds `scripts_disabled`, `python_drivers`, `python_driver_examples` (up to 5), `registered_scripts` and `warnings`.

### Unsaved changes

`has_unsaved_changes` is true when Blender marks the file dirty or when any bridge write changed the document since it was loaded or saved. Bridge writes through the data API do not always set Blender's own dirty flag, so the bridge keeps its own. `new` and `open` refuse with `UNSAVED_CHANGES` unless `discard_unsaved` is true.

### External changes

When the bridge starts, and after every load and save, it records the size and modification time of the open file. `save` refuses with `FILE_CHANGED_EXTERNALLY` (`details.change`: `modified` or `missing`) when the file on disk differs, unless `overwrite_external_changes` is true. Copies (`save_copy`, export snapshots) do not move this baseline.

### Sessions

`new`, `open` and any load from the Blender UI start a new bridge session:

- `session_id` changes; the result also has `previous_session_id` and `session_changed: true`.
- Checkpoints and the operation register of the old document are dropped.
- A write that was queued before the switch is refused with `OPERATION_CONFLICT` instead of running on the new file.
- `save` and `save_as` keep the session.

### Retries

A request whose answer was lost can be sent again with the same `operation_id` and the same `expected_session_id`, even after the session changed: the bridge returns the original result and does not load or write again. The same `operation_id` with different arguments is refused with `OPERATION_CONFLICT`. `blender_get_operation_status` reports the outcome under the new session. `manage_file` and `purge_orphans` use the render timeout, so a large file has time to load.

### Failed loads

A damaged or unreadable file fails with `FILE_UNREADABLE` and `details.blender_message`. Blender keeps the previous document, so the file, its objects and the `session_id` (also in `details.session_id`) stay unchanged. Success is only reported after Blender's load handler confirmed the new document.

### Scripts

Files are always opened with `use_scripts=False`. Drivers that need Python (scripted, not a simple expression) and text blocks registered as modules do not run. The result counts them so the agent can warn the user.

## `blender_manage_scenes`

Requires `operation_id` and `expected_session_id`.

- `create`: `name`, `mode` (`empty`, `link_copy` or `full_copy` of the active scene), `activate` (default false). Existing names fail with `TARGET_ALREADY_EXISTS`.
- `switch`: `name`. Sets the scene in every window.
- `delete`: `name`, `confirm`. Without `confirm` the call fails with `CONFIRMATION_REQUIRED` and reports `objects` and `objects_only_in_scene`. The last scene and the active scene are `SCENE_PROTECTED`; a scene used as background set, by a sequencer strip or by a node is `SCENE_IN_USE` (`details.users`).

## `blender_purge_orphans`

- `preview`: `recursive` (default true). Returns `total`, `counts` per type, up to 100 `names` and `purge_token`. Data-blocks with a fake user, scenes, workspaces, screens, window managers and libraries are never included. Recursive mode adds data that is used only by other orphans.
- `apply`: `purge_token` plus `operation_id` and `expected_session_id`. Removes exactly the previewed set. If the set changed, the call fails with `PURGE_SET_CHANGED` and returns the new summary.

## Running exports

H12 exports render from a snapshot in `exports/<name>/` in a separate Blender process. A document switch does not touch the snapshot or the worker, so a running export continues; `blender_get_export` keeps reporting it. The Blender test `file_scene_test.py` covers this.

## Error codes

`UNSAVED_CHANGES`, `FILE_CHANGED_EXTERNALLY`, `FILE_UNREADABLE`, `FILE_NOT_FOUND`, `NO_ACTIVE_FILE`, `SCENE_NOT_FOUND`, `SCENE_PROTECTED`, `SCENE_IN_USE`, `PURGE_SET_CHANGED`, `CONFIRMATION_REQUIRED`, together with the existing `TARGET_ALREADY_EXISTS`, `PATH_OUTSIDE_PROJECT_ROOT`, `PROJECT_ROOT_NOT_CONFIGURED` and `OPERATION_CONFLICT`.

## Tests

- `tests/python/test_file_scene.py`: paths (traversal, drive letters, UNC, device names, junctions), validation, session rotation, retry replay and stale writes.
- `blender_tests/file_scene_test.py`: 71 checks through the real command queue, run headless and in an isolated window instance, including damaged files, retries, `save_copy` versus `save_as`, Python driver reports, purge and scenes, and an export that keeps running across a document switch.
- Contract vectors in `contract/vectors/{list_files,manage_file,manage_scenes,purge_orphans}.json`.
