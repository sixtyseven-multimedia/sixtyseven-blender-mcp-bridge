# Methods and combinations

Choose the method from the form logic of each part and justify it in writing. For every complex part compare at least two candidate methods and keep one decision of four lines: candidates, deciding criteria, choice, fallback. Tool schemas win over names and limits in this file; read them before the first call.

Tags: [fact] verified against Blender 5.3 or the tool schema; [heur] heuristic; [practice] common practice.

## 1. Criteria for comparing methods

| Criterion | Question |
| --- | --- |
| Form logic | Constant section, turned form, changing section, thin shell, negative volume? |
| Section control | Can I state the section at any position along the part? |
| Shared basis | Do neighbors derive from the same frame, outline, guide curve or reference surface? |
| Edge result | Do edges come out as designed classes, or need a later pass? |
| Topology | Clean quads and predictable poles, or triangles and slivers? |
| Revisability | Can I change one dimension without rebuilding everything? |
| Risk | Self overlap at tight turns, boolean artifacts, budget limits, shading default |
| Evidence | Which section or view will prove the result? |

## 2. Candidate methods and when each wins

| Method | Wins when | Loses when | Notes |
| --- | --- | --- | --- |
| Plan-outline extrusion (create_solid, extrude_outline) | constant section from a plan outline: housings, plinths, panels, frames; per-corner arcs and holes | tapering walls, curved tops, anything changing along height | treat vertical and cap edges as separate classes afterwards |
| Revolve (create_solid, revolve) | turned parts: columns, knobs, lenses, caps, rings; radius-height profile | non-circular sections | choose segments by on-screen size; state shading explicitly |
| Rounded box (create_solid) | block-out or a true uniform radius block; optional hollow | any radius hierarchy | replace by a designed profile when form matters |
| Sweep with explicit profile (create_sweep; sweep_custom_profile) | molding, band, rail, handle, frame along a path; profile with steps | tight turns (overlap), changing section without stations | give an up vector not parallel to the path; check inner turns |
| Sweep of a native circular bevel (create_curve, sweep_profile) | tubes and cables with per-point radius | any non-round section | cheap, no profile design |
| Loft of explicit stations (loft_profiles) | changing section, tapered or morphing shells, fanned blades, transitions | careless correspondence: twisted surface | same point count, same start point, same direction; enough stations; smooth interpolation only as an approximation |
| Edit chain (mesh_construct: extrude, inset, loop_cut, offset_loops, bridge, spin, mirror and more) | local forms on an existing body: recess, rib, step, pocket | whole bodies a profile would make cleaner | up to sixteen steps; read selection counts and revisions each time |
| Boolean (blender_boolean or boolean modifier) | openings, grooves, slots, fused features | primary forms; coplanar faces; open meshes | cutters overshoot; the cut edge is hard and needs its own break |
| Solidify / shell | thin walls with offset | visible lips without design | wall stays approximate near sharp corners; verify with section and thickness check |
| Mirror and array modifiers | symmetry and equal repeats | irregular repeats | merge on the plane; apply before booleans crossing it |
| Mesh from explicit points (create_mesh, edit_mesh) | computed stations or special shapes | anything a profile method makes cleanly | within budgets |
| Mesh deform (mesh_deform: translate, rotate, scale, shrink_fatten, slide, smooth, relax, circularize, flatten, space_evenly, snap_to) | tuning: taper, flatten, even spacing, small corrections | block-outs or shapes that need new topology | topology unchanged; snap_to snaps to a grid spacing along an axis, it is not a projection onto a surface [fact] |
| Selective bevel (mesh_bevel; bevel modifier) | edge classes with different sizes | forms that should be constructed | see 4 |
| Subdivision modifier | continuously curved glossy forms with quad topology and support loops | flat-faced hard-surface bodies | the form shrinks; support must come from geometry |

## 3. Comparing for complex parts: three worked comparisons

1. **Arched body with depth.** Candidates: (a) extrude the arch outline, bevel; (b) loft stations along height with the arch at each station; (c) revolve for a true half-round top plus an extruded lower body. Criteria: curvature in depth, shared guide with the frame, edge result. Typical choice: (c) or (b) when the top curves in depth too; (a) only when the depth section really is constant. Fallback: (a) with an explicit documented deviation.
2. **Molding that follows a curve.** Candidates: (a) sweep of a stepped profile along the guide curve; (b) several nested outline extrusions; (c) a boolean carved from a block. Criteria: profile control, constant gap, tight turns. Typical choice: (a); (b) when steps are plain and corners are sharp; (c) never for the primary form.
3. **Ornament on a curved carrier.** Candidates: (a) sweep with scale stations along a guide taken from the carrier section; (b) loft stations offset along the carrier normal; (c) flat extrusion bent by deform. Criteria: following the surface, foot seat, edge result. Typical choice: (a) or (b); (c) only for very small shifts.

## 4. Edges: bevel strategies and normals [fact where marked]

- Bevel modifier in Blender 5.3 offers limit by none, angle (default about 30 degrees), weight or vertex group; offset types offset, width, depth, percent, absolute; profile superellipse (default 0.5) or custom; miter outer sharp, patch, arc and inner sharp, arc; harden normals, face strength, mark sharp. [fact]
- The bridge tool mesh_bevel offers selected-edge bevel with a custom profile through up to sixteen profile points and the same miter, harden normals and face strength controls. Apply largest classes first, then smaller; one pass per class. [fact: schema]
- Bevel weights are stored as attributes in Blender 5.x; the older mesh auto-smooth property no longer exists in 5.3, and smooth-by-angle is an operation. Use the shading tool or cleanup step to set shading, and weighted normal with face influence for wide panels. Read back the shading state after every creation. [fact]
- Segments: one for a break or chamfer, two to four for a small radius, six or more only for large blends [heur]. If a radius exceeds about a quarter of the adjacent face extent, construct the form (sweep, loft, profile) instead of beveling [heur].

## 4a. Interactions that bite

Bevel then boolean keeps cutters sharp unless you bevel afterwards; bevel after boolean needs the cut edges selected as their own class. Subdivision after bevel changes radii; do not stack both unless the support geometry is planned. Weighted normal without clean planes smears shading.

## 5. Underused tools: when they combine sensibly (no obligation)

This is a map of combinations, not a requirement. Use a tool when it solves the part better than the alternatives; never to show variety.

| Tool | Sensible combination | Typical situation |
| --- | --- | --- |
| mesh_construct inset plus extrude | after a body exists: recessed field, step, window seat; then mesh_bevel on the rim edges | recess or panel with its own rim break |
| mesh_construct loop_cut and offset_loops | add support where a bevel or a profile needs it | edge hold without relying on a blanket bevel |
| mesh_construct spin | local revolved features on an existing mesh | bosses, grooves that follow an axis |
| mesh_construct mirror and duplicate | symmetric details on a half body | symmetric ornaments |
| select_elements plus tag_elements | name groups (rim, cap, side, convex edges) once, reuse in bevel and construct | edge classes without index lists |
| mesh_bevel after tagging | per-class bevel passes on tagged edges | edge hierarchy |
| mesh_deform shrink_fatten, flatten, relax, space_evenly | tune thickness, flatten a plane, even out spacing after a loft | small corrections, not block-outs |
| boolean (tool or modifier) with an array of cutters | vents, louvers, perforation | repeated openings |
| solidify | thin shell from a lofted surface, with a visible lip designed deliberately | covers, glass-holders |
| evaluate_mesh and analyze_geometry thickness | prove wall thickness and closed volume | hollow bodies |
| measure raycast and bounds | section-like checks at chosen stations | gap, thickness, depth ordering |
| sweep_custom_profile | non-circular profiles along sampled paths with transported frames | moldings with steps |
| create_curve and edit_curve | the shared guide curve used by sweeps | arch and path guides |

## 6. Missing or limited techniques (state, do not request mid-task)

Variable-radius bevel along one edge; NURBS and true surface patches; custom normal editing; knife projection onto a curved face; surface projection such as shrinkwrap in the stack. The modifier list the bridge exposes is bevel, subdivision, solidify, array, weld, triangulate, boolean, weighted normal and mirror; check the schema for the current set [fact: tool schema]. Approximations: follow a surface with lofted stations offset along its normal; vary a radius with several stepped bevel passes or with a profile built into the section; record each approximation in the method decision; it stays within your own authority only while it preserves the agreed intent and function, otherwise ask for approval.

## 7. Method decision record (template)

`part | candidates | criteria that decided | choice | fallback | evidence planned`
