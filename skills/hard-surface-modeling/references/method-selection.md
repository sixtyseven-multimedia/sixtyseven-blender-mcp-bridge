# Choosing a construction method, and what the bridge supports

Pick the method from the form logic of the part, not from the tool you remember first. This file lists each method with when it fits, when it does not, how it combines and which bridge tool carries it. Check each tool schema before use; names of parameters here are descriptive.

## 1. Decision questions per part

1. Is the form a plan outline with a constant height or depth? Extrude the outline.
2. Is it round about an axis? Revolve a radius-height profile.
3. Does a constant section follow a path? Sweep.
4. Does the section change along its length? Loft explicit stations.
5. Is it a thin shell? Offset or solidify, and design the inside as well.
6. Does it need openings, grooves or pockets? Boolean, or inset-extrude on selected faces.
7. Which edges need which treatment? Selective bevel by role.
8. Does it need continuous curvature over a large area? Consider subdivision with deliberate support geometry, otherwise accept a controlled approximation.
9. What is the shading plan? Decide before finishing, not after.

If two methods both work, take the one that gives cleaner topology and fewer later repairs.

## 2. Methods

Plan-outline extrusion (create_solid, extrude outline). Best for housings, plinths, panels, frames and most boxes with character. Each outline vertex can carry an arc; for a tangent corner, the arc angle equals the corner's turning angle and the arc starts and ends at a tangent distance from the corner equal to the radius times the tangent of half that angle. Different corners may carry different radii, which gives the differentiated plan that a uniform rounded box cannot. Holes, including a hole pattern, are supported. Not suited to tapering walls or crowns. After extrusion, treat vertical and cap edges separately with selective bevel.

Revolve (create_solid, revolve). Best for feet, knobs, lenses, caps, turned trim, bottles. The profile is a list of radius-height pairs; segments, closing the profile and caps are options; a radial modulation exists for fluted or lobed forms. Choose segments by on-screen size and smooth the curved bands only. Do not use it for non-circular sections.

Rounded box (create_solid, rounded box). Fast primary mass or true uniform-radius blocks, and optional hollow with wall thickness. Radius is one value for all corners, so it cannot express a radius hierarchy; use it for block-outs and rough volumes, then replace with a designed profile when form matters.

Sweep (create_sweep). Best for frames, rails, handles, light profiles and trims: a circle, rounded rectangle or polygon outline with holes along points, a helix or a curve. Options: miter or round joins, scale and twist stations, end caps. Tight corners can self-overlap; check inner turns with analysis. For a profile that must stay custom or planar along a sampled path, sweep custom profile exists with fewer options and no spline interpolation. A native circular sweep along a curve is available for tubes and cables.

Loft (loft_profiles). Best for crowns, tapered or morphing shells, transitions between two different outlines. You give ordered sections with equal point counts (or a resample count), open or closed, optional caps and interpolation. Linear connection is default, so use enough stations for curved bodies. Correspondence is yours to manage: same start point, same direction, sensible point order, or the surface twists. Designing the stations is the craft: each station is a section you could defend.

Edit chain (mesh_construct and select tools). Extrude, inset, loop cut, subdivide, offset loops, bisect, spin, bridge, fill, duplicate and mirror on selected elements, up to sixteen steps, with role tags for later steps. Best for local features: a recessed panel by inset then pull-in, a rib, a pocket, a step. Not for whole bodies when a profile would be cleaner. Verify selection counts and revisions each time.

Selective bevel (mesh_bevel and the bevel modifier). Selective bevel on chosen edges gives true edge classes; the modifier can limit by angle or by weight, with segments, profile shape or custom profile points, miter style, clamp overlap, harden normals and sharp marking. Apply different radii by bevel passes on different selections, largest first. Do not bevel globally. Bevel after booleans and before final shading.

Boolean (blender_boolean, or boolean modifier). Union, difference and intersect for openings, slots, grooves and fused features. The dedicated tool takes two small closed static base meshes plus their revisions and returns a new mesh. Cutters must overshoot the target and avoid coplanar faces. Clean the result: planarity, sliver faces, non-manifold edges. Edges created by a cut are hard and need their own break. Do not use booleans to build primary forms or as a substitute for a designed profile.

Subdivision surface (subdivision modifier). For continuously curved, glossy forms where tangency matters. It needs quad topology and support loops and it shrinks the form. The bridge cannot write creases or bevel weights, so edges must be held by geometry. For most flat-faced products a bevel and weighted-normal path is cleaner.

Non-subdivision hard surface. Flat panels with bevel passes, sharp marks and weighted normals. The common modern default for products with planar faces and crisp edge classes.

Mirror and reuse. Build symmetric halves with the mirror modifier or mirror step, merge on the plane, apply before booleans that cross the plane. Duplicate for repeated features and keep one source of truth. Instance collections for large repeats.

Deformation (mesh_deform). Moves vertices with optional falloff: taper, shrink or fatten, flatten, circularize, even spacing, snap. Use for tuning a crown, adding draft or correcting planarity, not for block-outs.

Solidify (modifier). Gives a shell thickness with offset and even thickness. Wall thickness stays approximate near sharp corners; verify with the thickness check and a section view. For a visible lip or rim, model it deliberately.

General mesh from points (create_mesh, edit_mesh). Explicit vertices and faces when nothing else fits, within budgets. Use for stations that are computed from your section plan.

## 3. Combining methods

- Mass by plan extrusion, side forms by section loft, edges by selective bevel, openings by boolean, shading by sharp marks and weighted normals. Each method does what it is best at.
- Resolve shared boundaries before building: both neighbors take the same outline, one offset by the gap.
- Order of operations: build base geometry, mirror, boolean cuts, selective bevel by class, cleanup, shading. Bevel before a boolean only if the cut should stay sharp. Apply modifiers in a deliberate order and read the stack back.
- Build each part as its own named object, then check fit across parts. Join only when a single mesh is required.
- Keep a clean, early version of each part before heavy edits, so a defect can be traced.

## 4. Capability map for the current bridge

Fully supported:
- Plan-outline extrusion with per-corner arcs and holes; revolve; rounded box; sweeps with stations; ruled or smooth-interpolated loft with resampling; explicit meshes.
- Selection by direction, extreme, box, loop, ring, dihedral angle, rim, valence, tag and more; edit chain; deform; cleanup.
- Selective bevel with several controls; bevel, solidify, subdivision, array, weld, triangulate, boolean, weighted normal and mirror modifiers; modifier ordering and applying.
- Shading variants, sharp and seam marks; analysis (planarity, poles, normals, duplicates, self-intersections, mirror symmetry, thickness); measurements; clay, matcap, wireframe and orthographic previews with focus objects.

Achievable by combining tools:
- Differentiated radii on one body: plan arcs plus several bevel passes.
- Premium blended edges: a bevel with a profile shape or custom profile points, or two stacked bevel passes.
- Recessed panels, windows and pockets: inset then extrude inward, or boolean, then bevel the rim.
- Frames and multi-part trims: sweeps of polygon profiles or edit-chain rims.
- Draft angle and taper: loft stations or deform with falloff.
- Section checks: bisect on a variant, or measurement raycasts at chosen stations.

Limited:
- Loft correspondence and interpolation are simple; tricky transitions need carefully designed stations.
- Boolean tool is for small closed static base meshes; complex scenes need the modifier route.
- Sweeps can self-overlap at tight turns; custom sweep has no spline interpolation.
- Thickness and self-intersection checks are sampled or heuristic.
- Approximated tangent and curvature continuity only.

Missing (record, do not request mid-task):
- Authoring edge creases and bevel weights; custom normal editing; a direct smooth-by-angle operator; variable-radius bevel along a single edge; NURBS or true surface patches; knife projection on curved faces; shrinkwrap-style projection.

## 5. Contract cautions

- Creation tools default differently: create_solid defaults to flat shading, create_sweep and loft_profiles default to smooth. Always state shading explicitly and read it back.
- Known issue under review: create_solid with flat shading has been observed to report all faces as smooth. Verify the shading state after every creation, and correct with the set-shading tool or the shade step in mesh cleanup until the issue is resolved.
- Most modeling tools work on detached variants. Keep the revision handling from bridge-basics, retire sources deliberately and name each variant.
- Respect budgets (points, steps, segments). A budget error means reduce, not retry.
- Boolean and bevel results depend on applied scale; check scale before them.
