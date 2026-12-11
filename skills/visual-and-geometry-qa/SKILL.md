---
name: visual-and-geometry-qa
description: Verify Blender models using numerical measurements and a visual check with separate limitations.
metadata:
  version: "0.3.0-draft"
---

# Verify geometry and appearance

Write the expected value and acceptable deviation for each geometric constraint. Use `blender_measure` for supported fit and placement checks, and `blender_analyze_geometry` with `checks` for targeted mesh checks. Use `blender_render_preview` for silhouette and finish. Record geometry kind, tolerances and revisions with the results.

Keep `not_excluded` unresolved. Self-intersections report transverse crossings. Thickness estimates depend on samples. Reuse an applicable `selection_hint` through `blender_select_elements` to investigate an affected region, and verify the revision before making a change.
