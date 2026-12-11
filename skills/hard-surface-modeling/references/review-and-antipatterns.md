# Reviewing your own model, and the anti-pattern catalog

Geometry that passes numeric checks can still be a bad product model. Review has two separate lanes: validity (is the mesh sound) and design quality (is it a convincing product). A pass in one never stands in for the other.

## 1. When to review

- After the primary form (mass, proportions, silhouette).
- After the secondary form (parting lines, openings, radius family).
- Before declaring a part or the whole object finished.
- After any repair, for the cause you fixed and for regressions.

## 2. Review protocol

Use neutral clay or matcap views, never material color. Render with the preview tool in solid or matcap mode, from front, side, top and an isometric view, and from a low and a high angle. Use focus objects to isolate a part or a joint. Add a wireframe or solid-with-wire view only for topology questions, not for judging form.

Tests, each with a question and a typical finding:

1. Silhouette. In each orthographic view, is the outline recognizable, with rhythm, and not a plain rectangle or blob? Does a squint test (blurred, only the main shapes) still name the object?
2. Proportion. Measure key ratios against the reference or your own plan: width to height, window to body, foot to body, gap to part. Report expected value, tolerance and actual.
3. Depth. Is there visible layered depth: recesses, steps, shadows, overhangs? Check from a grazing view. Measure wall thickness at several places.
4. Surface hierarchy. Are flat planes flat and curved surfaces deliberately curved? Planarity checks for planes, highlight flow for curves.
5. Edge hierarchy. Classify every visible edge. Count the classes. Are same roles equal and different roles distinct? Is there any edge left raw or any edge softened without reason?
6. Detail hierarchy. Is the eye led from primary form to secondary to tertiary, or does tertiary detail compete with the mass?
7. Joints and connections. Zoom at each joint: constant gap, constant step, concentric corners, no floating overlap, no unexplained intersection. Check distance and intersection by measurement.
8. Highlights. In a matcap or glossy clay view, do highlights flow along edges and over curved surfaces without kinks, smears or wobble?
9. Function. Would the part work: seat, clearance, support, access?
10. Reference comparison. Compare along the same axes as the reference: proportion, rhythm, edge character, joints. State what a professional would still change.

## 3. Rubric

Score eight dimensions from 0 to 3: silhouette, proportion, depth, surface quality, edge hierarchy, detail hierarchy, joints, consistency of form language. 0 means clearly defective, 1 weak, 2 acceptable, 3 convincing. Rules:

- Any 0 blocks completion; return to its cause.
- Any dimension at 1 on a primary dimension (silhouette, proportion, depth) blocks moving to the next level.
- Report scores only with the evidence they rest on. A score without a named view or measurement is not valid.
- Items you did not check are NOT_CHECKED, never a pass.

Validity lane (separate): planarity, duplicate vertices, normal orientation, poles in unexpected places, self-intersections, mirror symmetry where promised, minimum thickness. Interpret each against its tolerance and its limitation. Record geometry kind and revisions with each result.

## 4. Fix discipline

- Name the cause first: wrong profile, wrong method, wrong radius class, wrong stations, wrong shading plan.
- Change one cause at a time; re-render the same views.
- Limit iterations: after three attempts on the same defect, re-plan the part instead of patching.
- Do not hide a weakness with detail, materials or shading.
- Keep a short change log per part for the report.

## 5. Anti-pattern catalog

For each, the symptom, the usual cause and the correction.

1. Toy look, everything soft. Symptom: pillowy forms, no crisp planes. Cause: global bevel and global smooth. Fix: reinstate planes, assign edge classes, mark sharp, use weighted normals.
2. Blanket rounding. Symptom: all edges the same radius. Cause: one bevel for everything. Fix: radius family by role, selective passes.
3. Unjustified global smooth shading. Symptom: dark smears, rubbery panels. Cause: smooth on all faces. Fix: flat planes, smooth bevels and curves, sharp marks.
4. Extruded blob. Symptom: a plain extrusion with no edge treatment, no steps. Cause: stopping at the first build. Fix: plan sections, differentiate edges, add secondary form.
5. Primitive stacking. Symptom: visible spheres, cylinders and cubes touching. Cause: no section plan. Fix: one profile per part, shared outlines, integrated transitions.
6. Decoration instead of form. Symptom: ribbons, studs, stripes stuck on a bland body. Cause: detail used to hide a weak primary. Fix: strengthen the primary and secondary, delete the decoration.
7. Purposeless overlap. Symptom: interpenetrating parts, z-fighting, hidden mass. Cause: placing by eye. Fix: shared boundaries, designed seats, measured clearance.
8. Flat depth. Symptom: no shadow, no recess, windows as stickers. Cause: no layering. Fix: draw the front-to-back section, add steps and reveals.
9. Uncontrolled joints. Symptom: gaps that taper, steps that vanish at corners. Cause: separate outlines per part. Fix: derive one outline and offset it.
10. Polygon count as proof. Symptom: dense mesh, same weak form. Cause: confusing density with quality. Fix: spend polygons where silhouettes and bevels need them.
11. Low polygon count as a goal. Symptom: faceted curves, visible polygons. Cause: segment counts too low. Fix: raise segments for visible curves only.
12. Materials as geometry. Symptom: painted grooves, bump-mapped vents. Cause: skipping modeling. Fix: model any feature visible in silhouette or highlight.
13. Detail before form. Symptom: bolts and labels on a body with wrong proportions. Cause: skipping gates. Fix: stop, review primary, rebuild.
14. Unscaled values. Symptom: radii or gaps wrong by orders of magnitude on small or large objects. Cause: fixed metric values copied from tutorials. Fix: express values relative to the part and the scene unit scale.
15. Modifier-order blindness. Symptom: boolean edges raw, bevel on flat faces, shading wrong. Cause: stack built without thought. Fix: read the stack back; apply deliberately.
16. Trusting an echo. Symptom: claiming flat shading, thickness or fit that no one measured. Cause: reading the request, not the result. Fix: read back state, measure, render.
17. Fake curvature. Symptom: claiming Class A or CAD-grade tangency from a coarse bevel. Cause: overselling. Fix: say the mesh is an approximation and show a highlight test.
18. Attention spent on the wrong place. Symptom: elaborate back side, bare front. Cause: no view hierarchy. Fix: spend effort in proportion to what the viewer sees first.

## 6. Provenance and licence

This skill is original text written for this bridge. It draws on principles from the official Blender manual, public automotive and industrial-surface continuity theory, injection molding and sheet design guidance, subdivision modeling notes from a major graphics studio, hard-surface artist practice discussed in public forums and articles, and a review of public open-source agent skill packs for Blender. No third-party text, code or images are copied; ideas are paraphrased or independently restated. Conflicting recommendations were reconciled in favor of scale-relative, role-based rules. The owner's evidence dossier lists the individual sources and licence findings.
