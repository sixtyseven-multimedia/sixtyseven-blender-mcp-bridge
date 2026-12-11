---
name: hard-surface-modeling
description: Professional hard-surface product modeling judgement for any manufactured object: reading references, part decomposition, section-first planning, edge and surface hierarchy, method choice, shading and clay review.
metadata:
  version: "0.1.0-draft"
---

# Model like a hard-surface artist

A valid mesh is not a good product model. Numbers can pass while the object still looks like putty, a stack of primitives or a box with ornaments. This skill teaches how an experienced artist reads an object, plans it, chooses a construction method per part, treats edges and surfaces, and judges the result. It contains no generators and no fixed workflows. You decide how to use the bridge tools; the tool schemas always win over this text.

Read the existing skills for mechanics: bridge-basics (selection, revisions), precision-and-spatial-planning (measurement), product-design-and-construction (first build steps) and visual-and-geometry-qa (verification). This skill supplies the judgement above them.

## Where to read next

| Situation | Read |
| --- | --- |
| Starting any object, or the result looks generic | [design thinking](references/design-thinking.md) |
| Deciding radii, edge types, steps, gaps, normals, topology | [surfaces, edges and shading](references/surfaces-edges-shading.md) |
| Choosing how to build a part, or what the bridge can and cannot do | [method selection](references/method-selection.md) |
| Standing foot, housing, light profile, recessed window | [case studies: structure](references/case-studies-structure.md) |
| Console, grille, wall-to-crown transition, shells, controls | [case studies: details](references/case-studies-details.md) |
| Judging your own work, fixing defects, avoiding known traps | [review and anti-patterns](references/review-and-antipatterns.md) |

Load only what the current decision needs. Read design thinking before the first tool call of any new object, and review before calling anything finished.

## The working loop

1. Read the object. Collect front, side, top and section information from references or the brief. If none exist, write your own dimensioned description first. State the one gesture that defines the product.
2. Decompose. List assemblies and parts with function, material logic, manufacturing logic and neighbors. Decide every joint type (flush, stepped, overlapped, gapped) before geometry.
3. Plan sections and edges. Sketch each part as a profile or section family with its radius classes. Most product forms are a few sections extended, not a volume pushed around.
4. Choose a method per part (extrude, revolve, sweep, loft, edit chain, boolean, bevel, subdivision) by the form logic, not by habit. Mixed methods inside one assembly are normal.
5. Build primary forms only: mass, proportion, silhouette. Review in clay. Fix before moving on.
6. Add secondary forms: parting lines, panels, steps, openings, major radii. Review again.
7. Add tertiary detail last: fasteners, fine grille features, small breaks, labels as relief. Stop when the detail serves the reading distance.
8. Review with the checklist, record evidence and keep each part traceable by name.

Gate rule: do not start a level while the previous level has an open defect. Never add detail to repair a weak primary form.

## Rules that do not bend

- Plan on paper first: a part list, a joint list, a radius family, a build order. Write them down in your notes before calling creation tools.
- Prefer one integrated construction over many touching primitives. A part has a section, a function and a boundary to its neighbors.
- Edges are designed. Classify each edge as sharp break, chamfer, fillet, blend, step or groove, and give each class its own size. Never bevel everything alike.
- Keep flat faces truly flat and curved faces deliberately curved. Planes are the baseline of hard-surface work; curvature must be earned.
- Geometry carries form; shading only interpolates normals. Do not smooth-shade a coarse shape to hide faceting, and do not rely on normals or materials for structure.
- Overlap only when it has a construction reason (a tongue, a hidden seat, a boolean cutter). Otherwise parts meet at defined shared boundaries.
- Polygon count is not quality. Density follows curvature and edge treatment, never area or ambition.
- Read back every created result: dimensions, shading state, revisions and a clay render. Do not trust a request echo or your own summary.
- Dimensionless judgement first: express radii, gaps and steps relative to the part and wall thickness, then convert to scene units after checking the unit scale.
- A defect found in review goes back to its cause (profile, method, radius class), not to a cosmetic patch.

## Capability honesty

State plainly which techniques are fully supported, achievable only by combining tools, limited, or missing (method selection lists them). If a technique is missing, choose the closest honest approximation and say so in the report. Never imply a Class A or CAD-grade surface when the mesh is an approximation. Do not request new tools mid-task; report a real gap once with its evidence.

## Report format

When finishing a part or an object, report: the intent (gesture, hierarchy), the method per part with reasons, the radius family, the evidence (clay views used, measured values with tolerances, analysis results), the known deviations and the remaining risks. Keep numeric facts and design judgement separate.
