---
name: edge-hierarchy-and-surface-quality
description: Professional edge work and surface quality for hard-surface and product models: edge classes and radius families, selective and multi-stage bevels, convex and concave blends, normals and subdivision, highlight flow, diagnosis of edge and shading defects.
metadata:
  version: "0.1.0-draft"
---

# Edge hierarchy and surface quality

Edges decide how a model catches light and how it reads as a made object. This skill holds the craft knowledge for edges and surface continuity. The method (planning, gates, translation of intent) lives in modeling-workflow-and-gates; tool mechanics live in bridge-basics. Tool schemas always win over this text. Numbers marked [heur] are heuristics to be judged in clay renders, never rules.

## Principles

1. **An edge is a decision.** Every visible edge group gets a class by its role (silhouette, parting line, inner corner, inset rim, hand contact). One uniform class on all edges is fine when chosen deliberately; blanket softening without a decision is the failure.
2. **Hierarchy beats size.** Viewers read the ratio between edge sizes. A dominant class, a secondary class about two to three times smaller, and a break about another factor smaller give depth [heur]. Equal sizes read flat.
3. **Radii belong to families.** Radii that meet or nest follow one family: concentric edges differ by the wall thickness, neighboring corners share a ratio. Break the family only on purpose.
4. **Construct big forms, bevel small ones.** When a blend grows past roughly a quarter of the adjacent face extent [heur], it is a surface and must be built as a profile (sweep, loft, revolve), not as a huge bevel.
5. **Continuity is a property you can see.** Highlights flowing without kinks across a joint show continuity; a doubled stripe or a sudden break shows a tangency or curvature problem. Judge it in glossy clay views.
6. **Shading follows geometry.** Smooth shading hides faceting only when the geometry has enough resolution and clean planes; fix shading errors at their cause, not with global smoothing.

## Procedure for edges

1. List edge groups by role from the plan; assign classes (see edge-classes-and-radius-families).
2. Decide per group: break, chamfer, radius, multi-stage profile, or constructed blend. Decide order: largest class first.
3. Select edge groups by property (dihedral angle, rim, loop, tag) instead of index lists; name groups with tags so later passes reuse them (bevel-strategies).
4. Apply passes on variants; read back counts and shading each time.
5. Set shading deliberately (normals-shading-and-subdivision) and review in matcap or glossy clay from three angles plus a close view (highlight-review-and-diagnosis).
6. Fix the cause of any defect and re-render the same views.

## Where to read next

| Need | Read |
| --- | --- |
| Class table, radius families, concave and convex logic, relative sizes | [edge classes and radius families](references/edge-classes-and-radius-families.md) |
| Selective and multi-pass bevels, profiles, miters, tags, bridge tool mapping, bevel vs construction | [bevel strategies](references/bevel-strategies.md) |
| Normals, smooth vs flat, weighted normals, subdivision, support geometry | [normals, shading and subdivision](references/normals-shading-and-subdivision.md) |
| Reading highlights, diagnosing defects, scoring edge quality | [highlight review and diagnosis](references/highlight-review-and-diagnosis.md) |

Load at most two references at a time.

## Limits to state honestly

Bevel weights and creases cannot be authored as separate attributes through the bridge tools (the bevel tool can use authored weights when present), custom normals cannot be edited, there is no variable-radius bevel along one edge, and there is no surface-continuity analysis tool. Use construction (profile sweeps, lofts, stepped passes) and clay-render judgement instead, and state the approximation.
