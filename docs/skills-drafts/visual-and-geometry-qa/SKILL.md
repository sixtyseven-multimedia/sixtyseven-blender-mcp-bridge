---
name: visual-and-geometry-qa
description: Verify a finished or in-progress Blender model against its brief with evidence - dimensions, placement, fit, orientation, visual checks - and report honestly what was checked, what was not and what cannot be checked. Use when asked to check, verify, QA, accept, review or compare a model, or before telling the user that a build is done.
license: MIT
metadata:
  version: "0.2.0-draft"
  status: "DRAFT - not packaged, not published"
  bridge-reference: "b9fa97c (local H8.1a candidate)"
  requires-skills: "bridge-basics, precision-and-spatial-planning"
---

# Visual and geometry QA

Goal: every claim in your final report is backed by evidence of a stated kind. Unchecked is not passed.

## 1. Write the check plan before checking
List each requirement from the brief as one line: requirement, expected value, tolerance, evidence kind. Tolerances come from the task; if none is given, state the one you assume.

## 2. Evidence kinds (name one per claim)
| Kind | Source today | Strength |
|---|---|---|
| **Read** | `blender_get_object`, `blender_analyze_geometry`, `blender_evaluate_mesh` | exact for what it returns; mind local vs world units |
| **Computed** | your arithmetic from read values (location, rotation, scale, dimensions) | exact if inputs are exact; valid only without parents |
| **Queried** |  `blender_measure` (bounds, distance, raycast, closest_point, intersects, element_stats) | verify discovery first; report the query, units and any uncertainty |
| **Seen** | `blender_render_preview` | good for silhouette and obvious faults; weak for millimetre fit |
| **Asserted** | your belief | not evidence; do not report as passed |

## 3. Standard checks
1. **Scale and units:** read dimensions and compare with the brief; check object scale, not only mesh size. A scene in cm or inches is a trap: confirm the unit assumption before measuring.
2. **Placement:** world position of the relevant points (see `precision-and-spatial-planning`). Rotated or scaled objects: `dimensions` ignores rotation and is no position.
3. **Contact and gap:** "touches", "rests on", "fits inside" need a distance or an intersection answer. For supported geometry, `volume_overlap: no` establishes no overlap. `contact` and `not_excluded` leave possible overlap unresolved, including when faces are coplanar. Without `blender_measure`, derive from bounds you computed and label the result *Computed, axis-aligned only*; rotated or curved parts stay **unclear**.
4. **Geometry checks:** call `blender_analyze_geometry` with only the relevant optional checks. Report the tolerance, count and mesh revision. Self-intersections cover transverse crossings. Thickness is heuristic and sampled.
5. **Orientation:** negative signed volume hints at inward normals; an odd number of negative scale factors flips faces and is not reported by it (see `bridge-basics`).
6. **Modifiers:** read the evaluated mesh, not the base mesh, when a modifier shapes the result.
7. **Visual pass:** at least front, top and iso with the same focus set; compare silhouette with the brief. Only claim what you saw; if your client cannot receive images, say the visual check was not done.
8. **Regression:** after a fix re-run every earlier check that could be affected.

## 4. What cannot be verified here
State these explicitly instead of passing them: surface quality and taste (belongs to the user), real-world manufacturability, material appearance under real light, interpenetration of curved parts without a measurement tool, anything behind a view you did not render.

## 5. Report format
One table: requirement · expected · measured/observed · evidence kind · result (**pass / fail / unclear**) . Then: open problems ordered by size, checks not done and why. Never write "everything fits" when any row is unclear.

## 6. Failure handling
A failing check gets one targeted fix, then a full re-check. After two failed fixes change the approach; after three, report to the user. Do not loosen a tolerance to make a row pass; if the tolerance seems wrong, say so and ask.

See [references/check-catalogue.md](references/check-catalogue.md).
