---
name: precision-and-spatial-planning
description: Plan dimensions, coordinate systems, datums, joints, clearances and intended overlaps before modeling, then verify them numerically from tool data. Use whenever parts must fit, touch, nest, align or keep distance, when real-world sizes matter, or when parts have been overlapping, protruding or floating.
license: MIT
metadata:
  version: "0.3.0-draft"
  bridge-reference: "1b67b09c5406969c024ceb3d9b82e52d92487fe9"
  requires-skills: "bridge-basics"
---

# Precision and spatial planning

Numbers come from geometry and tool results, never from looking at a picture. Pictures find problems; they do not prove fit.

## 1. Frame and units

- Read `unit_settings` from the scene summary and state the working unit. Do not change an existing scene's scale convention.
- Fix the frame: which axis is up (Z), which direction is front (the preview's front view looks along +Y, so the front faces -Y), where the origin is (usually centre of the footprint on the floor, z = 0).
- Define named datums: floor, centre planes, front face of the body, panel face. Give each a coordinate.

## 2. Envelope and part table

For every part: size `dx, dy, dz`, centre or origin position, orientation, and the datum it is placed from. Compute positions from datums and sizes instead of typing independent numbers, for example `panel_y = body_front_y - panel_thickness/2`.

Reserve keep-out zones: space for hands, moving parts, openings and anything that must not be covered.

## 3. Joint table

Every neighbouring pair gets exactly one type:

| Type | Meaning | Condition along the joint axis |
|---|---|---|
| contact | surfaces touch | gap = 0 within tolerance |
| embed | one part enters another on purpose | 0 < overlap ≤ stated depth |
| clearance | parts must stay apart | gap ≥ stated minimum |
| free | no relation | none |

Name a tolerance (for example 0.1 % of the largest dimension; chosen, not a standard). Rules:

- Two visible faces in the same plane flicker: offset them, merge them or embed one.
- Do not embed where a part must stay a separate watertight solid or where the penetrating end would show on the other side: check `embed depth < wall thickness`.
- Contact on a curved surface is a point or line; if a seat is wanted, build a flat or shaped one.

## 4. Build at real size

Prefer real dimensions in the geometry and scale `[1,1,1]` (an odd number of negative components mirrors an object and flips its face orientation; avoid negative scale for sizing): `blender_create_mesh` for boxes and profiles, primitive `radius`/`depth` for round parts. Scaled cubes distort later bevel and solidify values and cannot be un-scaled with the available tools. Put each origin where it helps placement and record where it is.

## 5. Verify

After blockout and after every geometric change:

1. Read each part: transform from `blender_get_object`, vertices from `blender_get_mesh` (base) or `blender_evaluate_mesh` (with modifiers). Re-read after every transform change; the world-bound revision tokens change with it (see `bridge-basics`, Revisions).
2. Compute world extents per axis from all transformed vertices **only when the preconditions in [references/spatial-checks.md](references/spatial-checks.md) hold**. Otherwise a full world matrix would be needed, which the tools do not return: report the result as *not verified*.
3. Evaluate each row of the joint table and note actual value, target, result.
4. For closed solids run `blender_analyze_geometry`: boundary, non-manifold, inconsistent and degenerate counts zero; for a closed, consistently oriented mesh a negative `signed_volume` hints at inward normals → `blender_edit_mesh` `recalculate_normals`, then retire the old object. `signed_volume` is only an orientation hint for such meshes, not a general proof of correct normals; with open or non-manifold meshes the sign means nothing, so report orientation as *not verified*. An object with an odd number of negative scale factors is mirrored although its local `signed_volume` looks normal: report it and rebuild it unmirrored if normals matter.
5. Look at front, top and iso views to find what the table did not cover.
6. Inventory all objects, including hidden ones, for leftovers.

Formulas and the limits of what they show: [references/spatial-checks.md](references/spatial-checks.md).

## 6. State what is not proven

There is no distance, raycast or intersection tool. World extents are axis-aligned boxes around the parts. Extents that do **not** overlap prove separation. Overlapping extents prove nothing: never report an extent overlap as a collision, nor as proof of an intended contact or embed. For rotated, curved or concave parts report contact and collision as **not verified** unless a plane or radius calculation applies. `self_intersections_checked` is false: never claim a mesh is free of self-intersections.
