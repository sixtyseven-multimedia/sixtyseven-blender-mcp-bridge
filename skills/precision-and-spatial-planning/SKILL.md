---
name: precision-and-spatial-planning
description: Plan fit, contact and placement using Blender geometry measurements and evidence bounds.
metadata:
  version: "0.2.0-draft"
---

# Measure a spatial requirement

Before placing parts, record the scene unit scale and identify which surfaces matter. Batch bounds and distance questions with `blender_measure`. Bounds establish axis-aligned envelopes. Distance and intersects describe supported surface pairs. Verify the geometry and frame used by the query.

Report the expected value, tolerance, actual value and units. Treat `not_excluded` as unresolved and consult the pair limit before repeating an oversized query. For thickness, record where samples were taken and keep the result explicitly heuristic.
