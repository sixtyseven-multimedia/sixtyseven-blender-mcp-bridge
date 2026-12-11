---
name: bridge-basics
description: Select and inspect Blender mesh elements before changing them, and recover from stale revisions.
metadata:
  version: "0.2.0-draft"
---

# Select before editing

Start with `blender_select_elements`. Choose the geometric frame before choosing criteria. For a top surface, combine `direction` with `extreme`. For vertical edges, choose the edge domain and check bounds and connected parts. To find a rim, use `rim` with a face-region criterion. Use `boundary` for topologically open edges.

When results look wrong, compare per-criterion counts and bounds. Check returned orientation limitations and the units of any tolerance. Narrow the criteria and rerun. Use `expected_count` to guard an edit whose intended scope is already known.

Preserve the mesh revision with any saved indices. Refresh the selection and revisions after a conflict. For a stable named selection, write the tag with `blender_tag_elements` and its current tag revision and session. Read the `changes` receipt after the write. A modeling variant reported as created has its own object name and revision.

Run `blender_organize_objects` with the join action before tagging, because joining rejects meshes with `mcp_tag_*` attributes.
