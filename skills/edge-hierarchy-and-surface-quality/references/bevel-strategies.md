# Bevel strategies

Facts tagged [fact] were checked against Blender 5.3.0 and the bridge tool schemas; other statements are practice or heuristic.

## 1. Choose the method per edge group

| Situation | Method |
| --- | --- |
| small break or radius on selected edges of a built form | selective bevel pass (mesh_bevel) on a tagged edge group |
| same class on all sharp edges of a simple object | bevel modifier with limit by angle (add_modifier or manage_modifiers), or mesh_bevel with limit by angle |
| precise profile shape, stepped or complex edge | profile built into the section (sweep or loft) |
| big rolled shoulder | construct the form; do not bevel |
| edges only after a boolean | tag the cut edges first, then bevel that group |
| uniform treatment through a modifier stack | bevel modifier, limit by angle, followed by weighted normal when shading needs it |

## 2. Bridge bevel tool (mesh_bevel) [fact]

- Detached variant of a mesh; source stays. Selection by the common selection criteria (indices, tag, dihedral, rim, loop, ring, and so on).
- Offset type: offset, width, depth, percent, absolute. Use width or offset for plain edge breaks, percent only when relative size is the point, absolute when a physical size matters. Read the unit scale first.
- Segments: more segments give a rounder profile. One for chamfer or break, two to four for a small radius, six or more for large blends [heur].
- profile_shape between 0 and 1: 0.5 is a circular arc; lower values give flatter or concave profiles, higher values fuller ones. Up to sixteen custom profile points can describe a custom curve [fact: schema].
- Miter outer sharp, patch, arc and inner sharp, arc control corners where beveled edges meet; patch or arc give cleaner corners on wide bevels [practice]. intersection_method adjacent or cutoff changes the vertex mesh at corners.
- harden_normals and face_strength control how normals behave around the bevel (see normals-shading-and-subdivision). mark_sharp marks beveled edges sharp.
- tag_result (new_faces, boundary_edges) names the produced geometry so later passes can select it. Use it.
- Limit method none (the selection), angle, or weight (authored weights if present).
- clamp_overlap and loop_slide default true in the Blender modifier; keep them unless a case demands otherwise [fact].

## 3. Bevel modifier in the bridge stack [fact]

Blender 5.3 modifier defaults: width 0.1, segments 1, limit by angle at 30 degrees, offset type offset, superellipse profile 0.5, miter outer sharp, clamp overlap on. The bridge exposes the modifier through add_modifier and manage_modifiers (bevel, subdivision_surface, solidify, array, weld, triangulate, boolean, weighted_normal, mirror). Modifiers stay live until applied; an applied step writes a new object.

## 4. Multi-pass strategy

1. Largest class first, on the edge group that carries it.
2. Smaller classes next, on their own groups, so the first pass does not alter the later selection. Re-select by tag or by property after each pass, because indices change.
3. Check the corner resolution after each pass; fix pinches, then continue.
4. Apply the smallest breaks last, after all booleans and constructions.

## 5. Combining with construction

- inset plus extrude, then bevel the rim edges: recess with its own rim break.
- Profile sweep for the main moulding, then small bevel on its terminals.
- Boolean cutters: bevel cutters before cutting if the cut edge must be round; otherwise bevel the cut edges afterwards using a tag.
- Offset loops or loop cuts (mesh_construct) give bevels room and hold shape.

## 6. When a bevel fails

| Symptom | Cause | Fix |
| --- | --- | --- |
| overlap or collapse at corners | width larger than neighbor edges | smaller width, construct the form, or clamp |
| uneven width along edges | percent offset or uneven neighbors | use width or offset, check geometry |
| stretched shading around the bevel | normals not set, long thin faces | face_strength, weighted normal, more segments, cleaner loops |
| doubled highlight | stages too close or equal | stage ratio about 1:2 to 1:3 |
| bevel cuts through thin walls | width larger than half wall | reduce width, change class |
| pinched plan corners | profile does not follow plan radius | construct profile along plan outline |

## 7. Order with other operations

Merge by distance and clean degenerate geometry before bevel. Mirror before beveling when symmetry must hold. Subdivision after bevel changes radii; avoid unless the support geometry is planned.
