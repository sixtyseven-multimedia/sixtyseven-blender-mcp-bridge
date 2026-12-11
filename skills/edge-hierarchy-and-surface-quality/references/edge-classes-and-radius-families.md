# Edge classes and radius families

Sizes are relative to L_min, the smallest meaningful dimension of the part (a wall thickness, plate thickness or smallest feature that matters). Convert to scene units after reading the unit scale. All ratios are [heur]; confirm them in neutral clay renders.

## 1. Classes

| Class | Role | Typical treatment | Width as part of L_min | Segments |
| --- | --- | --- | --- | --- |
| K0 sharp | cut edge, sheet edge, deliberate crispness | none, or micro break | up to 0.2 percent | 1 |
| K1 break | take the sharpness off, catch a thin highlight | tiny radius or chamfer | 0.3 to 1 percent | 1 to 2 |
| K2 chamfer | technical, crisp, defined facet | flat bevel | 1 to 3 percent | 1 |
| K3 small radius | standard outer edge, hand contact | radius | 2 to 5 percent | 3 to 4 |
| K4 large blend | form transition, rolled shoulder | constructed profile or large radius | 8 to 25 percent | 6 or more, or built into the section |
| K5 stepped | two-stage edge | chamfer plus radius, step, groove | stage ratio about 1:2 to 1:3 | per stage |
| K6 parting | gap between parts | small radius on both sides plus the gap | gap 0.2 to 1 percent | 1 to 2 |

Class labels are working names. Use them in the plan so passes and reviews refer to the same thing.

## 2. Assigning by role

- Silhouette and outer shape edges: the dominant class of the object (K3 to K4 on soft goods, K2 to K3 on technical goods).
- Edges a hand or the eye meets first (outer rims, lips): one step below the dominant class if the dominant class is large.
- Inset rims, recess rims and cut edges: K1 or K2, always visibly smaller than the outer edge they frame.
- Inner corners at the floor of a recess: K3 or a small radius, so the recess reads cast or machined; a sharp inner corner reads as a boolean.
- Parting lines and fits: K6, symmetrical on both parts so the groove reads as intended.
- Hidden or never seen edges: leave sharp or skip; do not spend detail there.

## 3. Hierarchy rules

1. The dominant class appears on the most prominent edges. Each lower class is about two to three times smaller. If two classes are less than about 1.5 times apart, merge them.
2. Use at most three or four classes per object; more reads noisy.
3. A class is used for one role everywhere; the same role never gets two sizes without reason.
4. A uniform class for all edges is a valid decision for simple objects when documented in the plan.

## 4. Radius families

- Nested walls: inner radius = outer radius minus wall thickness (outside corner larger, inside corner smaller), so the wall stays constant around the corner. If the inner radius would be zero or negative, the inner corner is sharp or gets a small independent break.
- Concentric curved edges (steps in a stepped profile): concentric radii keep equal offsets.
- Neighbor corners on one part share a ratio; a single odd corner reads as an error.
- Plan corners and edge profiles must continue through each other: the edge profile follows the plan corner radius without flat spots.
- Vary radii with distance from the viewer only deliberately; never accidentally.

## 5. Convex and concave

Convex edges catch light and need the class. Concave edges collect shadow; a small fillet in a concave corner gives it a readable shadow line and a manufacturing logic (molding, casting). Small concave fillets are usually one class smaller than the convex edge they sit next to. Fillets that are too large fill the corner and read as putty.

## 6. Manufacturing logic (fast reality check) [practice]

Molded or cast plastic and metal: outer radius about 1.5 times wall thickness, inner radius at least half the wall thickness. Sheet metal: bend radius related to sheet thickness. Machined parts: crisp edges with a small chamfer, inner corners rounded by cutter radius. Wood and furniture: generous radii on contact edges, small breaks elsewhere. Glass: polished small radius or arris. Use the logic of the material when classes are in doubt.

## 7. Multi-stage profiles

A premium edge often combines two stages: a flat facet (chamfer) and a rounded transition, or a step and a radius. Build with passes (largest stage first), or build the profile into the section (profile sweep). Rules: stage widths in ratio about 1:2 to 1:3; the stages must read as two highlight bands; keep the total profile width in the class budget; the stage group continues around plan corners without pinching.

## 8. Variable transitions

Variable blends (a radius that grows along an edge) are not directly available as an edge tool. Approximate by: a profile sweep with scale stations along the edge path; lofted stations with changing section; several bevel passes of different widths on separate edge groups with blending loops. State the approximation in the report.
