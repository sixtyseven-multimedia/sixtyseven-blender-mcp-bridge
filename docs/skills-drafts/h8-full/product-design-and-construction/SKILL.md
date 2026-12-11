---
name: product-design-and-construction
description: Build and verify mechanical shapes using Blender solids, sweeps and a hard-surface modifier workflow.
metadata:
  version: "0.2.0-draft"
---

# Build a hard-surface part

Choose `blender_create_solid` for an extrusion, turned part or rounded box and `blender_create_sweep` for a section following a path. Make one variant, use `blender_analyze_geometry` for validity and compare critical lengths in `blender_measure`. At path corners, inspect the inside turn for overlap before adding details.

Finish on a copy. Mark intended sharp transitions in the model, bevel edges with a bounded modifier, then use `blender_add_modifier` with `modifier_type: weighted_normal` for broad-panel shading. Read the resulting stack with `blender_get_object` and compare the panel highlights in a preview. Blender 4.1 removed the old Auto Smooth setting.

For a mesh edit chain, start from `blender_select_elements` and check the intended face count. Use `blender_mesh_construct` to chain extrusion and inset. The inset can target the prior step's `cap` role. Inspect the new variant before adding finish. Use `blender_mesh_bevel` for selected edges when only a local break is needed.
