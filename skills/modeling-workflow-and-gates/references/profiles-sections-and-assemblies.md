# Common geometric basis, matched sections, edge hierarchy and assemblies

Parts of a product do not each get their own invented shape. They hang on a shared geometric basis: a coordinate frame, reference surfaces, guide curves, a few named sections, symmetry axes, defined gaps and wall thicknesses, and written dependencies. This file shows how to build that skeleton, how to assign edge classes, and how to architect assemblies so that function comes before decoration.

Tags: [heur] heuristic; [practice] common practice; [fact] verified in Blender 5.3 or tool schema.

## 1. The common geometric basis

Not every assembly derives from one offset guide profile. Build the basis from the following elements as the product needs, and record each in the plan.

0. **Frame.** One coordinate frame and the reference planes (center, base, front) all parts use; one scene unit rule. Symmetry axes and mirror planes are part of the frame. Never position parts by eye.

1. **Plan outline.** The footprint of the main mass in the top view. Corners may carry different radii; the footprint is the first place to express a radius hierarchy.
2. **Guide curves.** The lines that define the product's gesture: the arch line, the rising edge, the sweep of a trim. Define each as a curve or as a station list, once, and let every dependent part read it.
3. **Named sections.** Cut the product at two to five stations (for example at the front plane, the middle, the back; or at wall, shoulder, crown) and draw each as a profile with its steps and radii. Name them, write their dimensions relative to a reference length.
4. **Matched sections.** A part that sits in another part's opening uses the same outline offset by the gap. A band that follows a curve uses the section the carrier has at that position. Mismatched sections are the origin of wandering gaps and steps.
5. **Dependencies.** Write which dimension drives which: wall thickness, gap, seat depth, offset, wrap clearance. Prefer one driving value used in several places to repeated copies. If a driver changes, rebuild the dependent parts from the plan, not by nudging them. A derived value belongs to exactly one driver.
6. **Reference surfaces.** A surface other parts must follow (a carrier, a housing wall) is itself a reference: derive guide curves from it, keep a copy of its section.
7. **Reference length.** Pick the smallest meaningful dimension (plate thickness, wall thickness) as L_min. Express radii, gaps and steps relative to it, then convert to scene units after reading the unit scale. [heur]

## 2. Positive and negative volume

Every visible form is either solid material or the space left for something. Plan both: recesses, openings, cavities and the parts that fill them (glass, inserts, lenses). A recess without a planned filler is an unfinished decision; a filler without a seat floats.

## 3. Form hierarchy as build order

Primary (mass, proportion, silhouette in three views) -> secondary (divisions, steps, openings, major radii, assemblies) -> tertiary (small breaks, fine pattern, relief detail). A level is reviewed in neutral clay before the next begins. Detail never repairs a weak primary form; if the primary form is weak, return to the section and guide curve.

## 4. Edge hierarchy

Assign every visible edge group to a class before beveling. Sizes are heuristics relative to L_min; check them against clay renders, not against the numbers. [heur]

| Class | Use | Form | Rough width | Segments |
| --- | --- | --- | --- | --- |
| K0 sharp | deliberate hard line, cut edge, sheet edge | none or micro | up to 0.2 percent of L_min | 1 |
| K1 break | take sharpness, catch light | tiny radius | 0.3 to 1 percent of L_min | 1-2 |
| K2 chamfer | technical, crisp edge | flat bevel | 1 to 3 percent | 1 |
| K3 small radius | standard outer edge, hand contact | radius | 2 to 5 percent | 3-4 |
| K4 large blend | form transition | constructed or large radius | 8 to 25 percent | 6 or more, or built into section |
| K5 stepped | two-stage profile (chamfer plus radius, step, groove) | compound bevel or constructed profile | stage ratio about 1:2 to 1:3 | per stage |
| K6 parting | gap between parts | small radius both sides plus the gap | gap 0.2 to 1 percent | 1-2 |

Rules: a class is used consistently for the same role; one uniform class for all edges of an object is fine when it was chosen deliberately and fits the design, an unreflected blanket bevel is not; the dominant silhouette edge gets the largest class, each lower class about two to three times smaller; inner and outer radii of nested walls differ by the wall thickness so the wall stays constant; a radius above about a quarter of the adjacent face extent means the form must be constructed; uniform tiny bevels look like CG, uniform huge bevels look like putty. Convex edges catch light, concave ones show shade lines; give concave corners their own small radius. Bevel after booleans and before final shading; largest class first.

## 5. Assembly architecture (function before decoration)

Layers, from inside out, for most products:

1. **Carrier**: the structural body that defines the outline and holds everything.
2. **Frame**: trim that surrounds openings; stepped sections, constant gap.
3. **Insert**: what sits in an opening (glass, grille, display, lens), with its own thickness and seat.
4. **Cap and trim**: terminal parts, rings, bases, top caps.
5. **Ornament**: relief or applied form seated on a carrier, with a foot, never floating.
6. **Light or function elements**: lit bodies need an interior volume and a seat; they are parts, not painted areas.

For each part write: function, material and manufacturing logic (molded, cast, sheet, turned, glass, wood), neighbors, joint type (flush, stepped, overlapped, gapped), visibility (always, sometimes, never). Parts that are never visible get a simple stand-in or none. Parts that wrap or interlock need their outlines coordinated: one takes the outline, the other the offset outline.

## 6. Hollow bodies and transparent bodies

- A hollow body has an outer shell, an inner shell, a visible wall thickness and a defined rim. Prove it in a section and with the thickness check; thickness is a sampled estimate. [practice]
- A transparent body (tube, lens, window glass) is three things: outer surface, inner surface, and its content (light source, mechanism, filler). Build the interior only to the level the camera and glass will show; plan that level, do not pretend.
- The carrier has an opening and a seat; the insert has a collar or lip that rests on the seat; the gap is planned.

## 7. Ornament and relief as bodies

Ornament has a profile (a section), a foot that is sunk into the carrier on purpose, and edges with classes. It follows the carrier: derive its guide curve from the carrier section and let the ornament read the carrier's curvature. Use sweeps with scale stations or lofts of stations along a guide; vary section and width along the length; layer large to small. Wire-like ornaments read as drawing, not as casting; give them thickness and section. Place ornament where its logic requires it (frame, corner, emphasis point), not everywhere.

## 8. Reading distance and detail

Match detail to what the camera sees. Features smaller than the smallest sensible view are noise. Equal detail density everywhere flattens the hierarchy: let one area lead, others support.

## 9. Checks for this file

- Are frame, plan outline, guide curves, symmetry and drivers written down?
- Do neighboring parts derive from the same frame, guides, sections and drivers?
- Is every edge group in a class, and are classes distinguishable in a close clay view?
- For each opening: carrier, frame, insert, seat, gap named?
- For each hollow or transparent body: wall thickness, interior and seat shown in a section?
- For each ornament: foot, guide, profile, and edge classes named?
