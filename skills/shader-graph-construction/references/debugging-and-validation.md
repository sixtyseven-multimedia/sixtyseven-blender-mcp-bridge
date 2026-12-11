# Debugging and validation

Principle: find the cause with one controlled change at a time. Use what the tools tell you before you guess.

## 1. Order of investigation

1. Read the error code and details from the last tool result. Do not retry blindly.
2. Read the live state: `blender_get_material_graph`, then `blender_get_material`.
3. Run `blender_analyze_material` on the material (and on groups it uses).
4. Isolate: preview the zone alone under a neutral preset.
5. Bisect: mute or bypass half the graph (patch with `mute`) and compare.
6. Change one thing, preview again, record the result.

## 2. Error codes and what to do

| Code | Meaning | Action |
| --- | --- | --- |
| `REVISION_CONFLICT` | Someone changed the graph, mesh or tag state | Re-read, rebuild your patch from the new state, then retry with the new revision. Do not force |
| `ROLLBACK_INCOMPLETE` | A patch failed and the tool could not fully restore state | Stop. Read back everything. Report with the details; do not continue editing |
| `OPERATION_CONFLICT` | Same `operation_id` with different arguments | Use a new id for a new request, the same id only for an identical retry |
| `LINK_INVALID`, `SOCKET_NOT_FOUND`, `NODE_TYPE_NOT_ALLOWED`, `NODE_PROPERTY_NOT_ALLOWED` | The patch is wrong | Check socket identifiers and allowed types with `blender_get_shader_capabilities` |
| `GRAPH_CYCLE`, `GRAPH_LIMIT_EXCEEDED` | Cycle or too large | Split, simplify, or group |
| `UNSUPPORTED_NODES_PRESENT` | Foreign nodes the tool cannot represent | Do not edit around them; report and ask whether to rebuild the material |
| `MATERIAL_NOT_FOUND`, `OBJECT_NOT_FOUND` | Names changed | Re-list and use exact names |
| `SELECTION_EMPTY` | The tag or selection matches nothing | Read the tag with the selection tools; the target may have changed |

## 3. Frequent look problems and where to look

| Symptom | Check first |
| --- | --- |
| Colours wrong | Colour space of the image, colour input vs data input, display transform |
| No effect from a texture | The node is linked to the right socket? the UV layer exists? the mapping scale is not zero? |
| Looks different in the other engine | `blender_get_shader_capabilities` for engine-specific nodes; render method and settings |
| Black render | Missing output node target, a closed loop, bounce limits too low in `blender_configure_render` |
| Slow preview | Too many samples, transmission or subsurface, huge textures, displacement |
| Artefacts on edges | Normal map and mirrored UVs, tangent mismatch, shading normals |

## 4. Engine differences

[shader] EEVEE and Cycles do not support every node or effect identically. Screen-space tricks, shader-to-RGB and some raycast-based nodes are EEVEE-only. Subsurface, volume absorption and fully correct glass are best judged in Cycles. A material must be reviewed in the engine the final image will use; use the other as a cross-check.

## 5. Validation habits

- Dry run complex patches.
- Read back after each patch batch.
- Record the revision; compare after a long session.
- Run analysis before declaring a zone done.
- Remove test nodes and test materials.
