# Tool contract notes

Keep these short habits in mind. The authoritative contract is the tool schema; this file only lists habits that avoid errors.

- Identify sockets by `identifier`. Display names can repeat or be translated.
- `values` entries are typed: use the field matching the socket (number, vector, colour, boolean, text or image name). A colour needs three or four numbers, a vector three.
- Use `if_exists` to state intent when adding a named node: reuse an existing one or fail loudly.
- A link into an already linked single input needs `replace: true`; otherwise expect an error.
- `validate_only: true` runs the patch on a disposable copy. It returns a simulated result or a validation error.
- `expected_revision` binds the patch to the state you read. After a success, the response carries the new revision; use it in the next patch.
- `operation_id` makes a repeated identical request safe; a different request with the same id is a conflict. Make ids unique per intended change.
- Images are referenced by `image_name` only; import them first with `blender_manage_images`. File paths are never accepted in graph patches.
- Limits (nodes, links, ops per request, nesting) exist; if you hit them, split the work or group.
- Ask `blender_get_shader_capabilities` for node types and `authoring_supported` before using an unusual node.
- Worlds are patched with `target_kind:"world"`; the same rules apply.
- Face assignment needs an existing FACE tag and all three revisions: `expected_slots_revision`, `expected_mesh_revision` and `expected_tag_revision`.
