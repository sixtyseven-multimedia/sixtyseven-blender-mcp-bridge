# Case studies: structural parts

These cases teach principles. They are not recipes: dimensions, counts and order are yours to decide from the actual object. Each case names the idea, the decisions you must make, the quality criteria and the usual failure. The Transfer line shows where the same thinking applies elsewhere.

## Case 1. A multi-stage standing foot

Idea. A foot is the meeting of body and ground. A good one reads as a deliberate lift: a base plinth, a step or recess, and a transition into the body. The foot's profile is a section; it is rarely a sphere or a cylinder with a bevel.

Read the object. Ask how high the body should visually float, how much ground contact area is needed for stability and whether the foot is one ring, four posts or a continuous plinth.

Decisions.
- Section: draw the profile as a polyline with arcs. Typical stages: a broad contact face with a small break, a recessed neck (shadow gap), a shoulder that meets the body. Each stage gets its own radius class.
- Method: a revolve for round feet, a plan-outline extrusion with stepped heights for square plinths, a sweep for continuous rails. Choose by how many axes of symmetry the form really has.
- Boundary to the body: decide whether the body overhangs the foot, sits flush or is separated by a gap. Build the shared outline once.
- Repetition: build one foot, check it, then duplicate or mirror. Four hand-made feet will differ.

Quality criteria. The neck is visibly narrower than both shoulders; every stage has a distinct radius, none equal to the next; the contact face is exactly planar and parallel to the ground; the foot reads in the side silhouette at a glance; the body does not float over a gap that no section explains.

Failure. A sphere or truncated cone under a box, with one global bevel. It has one stage, no shadow gap and no relation to the body.

Transfer. Camera tripod bases, appliance plinths, lamp bases, speaker stands.

## Case 2. A housing with planes, defined edges and differentiated radii

Idea. A housing is a few large planes whose edges carry the whole character. The plan outline (top view) and the edge classes decide the look. The body is not a rounded cube.

Read the object. Which faces are visible, which are planar, which are gently curved? What radius family does the product use? Where do panels divide the body?

Decisions.
- Plan outline: corners may carry different radii. A front corner may be tighter than a rear one; an inner corner is smaller than an outer one by wall thickness. Express this as arcs in the outline, not as a later global bevel.
- Elevation: decide whether side walls are vertical, drafted or crowned; whether the top is flat or a controlled bulge. If the side profile changes, plan the section or loft stations.
- Edge classes: vertical edges, top edges, bottom edges and panel edges each get their own class and size; the bottom edge is usually tighter than the top.
- Parting lines: place any horizontal seam where a physical split would occur and hold its gap constant around the whole perimeter, including corners.
- Shading: planes stay flat; bevels shade smooth; sharp marks and weighted normals separate them.

Quality criteria. At least three distinct edge classes are visible; planes are planar by analysis; corner radii follow a family; a seam runs continuous around corners; clay highlights form clean bands along edges and do not smear across planes.

Failure. A single global bevel on a rounded box: all edges equal, all faces smooth, no parting logic. The toy look.

Transfer. Radios, speakers, consoles, appliances, cases, machine covers.

## Case 3. A multi-part light profile with carrier, trim and light body

Idea. A light strip is an assembly: a carrier (structural channel), a trim or bezel (visible frame) and the emitting body (diffuser or lens). Each part has its own section, material logic and position in depth. They nest; they do not merely overlap.

Read the object. Where does light exit? What is the visible reveal? How is the carrier fixed? What is the path (straight, curved, closed)?

Decisions.
- Common path: sweep all three along the same path so they stay concentric; or extrude straight runs. Use round joins on curved paths and mitered joins at true corners.
- Sections: draw three polylines. The carrier is a channel with wall thickness; the trim wraps the front edge with a small lip; the light body sits recessed by a decided depth. Keep a visible gap or step between them.
- Depth order: the light surface is farther in than the trim edge; this recess gives shadow and prevents glare reading as a flat sticker.
- Ends: decide end caps or terminations; open tube ends look unfinished.
- Corners: check inner turns of sweeps for self-overlap; at tight turns, build the corner as its own piece.

Quality criteria. Three separate named parts, each with its own section; consistent offsets between them; the emitting surface reads as inset; the trim has a visible edge treatment; no part penetrates another except by designed seating; corner pieces continue the same section.

Failure. A glowing tube laid on a flat plate: no carrier, no trim, no depth.

Transfer. Under-cabinet lights, display frames, door seals, handrail inlays.

## Case 4. A recessed window with a multi-stage frame

Idea. A window is depth, not a hole. A bezel with several steps frames glazing that sits behind the front surface, and sometimes a cavity or content sits further back.

Read the object. What does the window show? How deep is the cavity? What is the frame made of? How does the front surface meet the frame?

Decisions.
- Layers from front to back: a front rim with break, one or two steps down, a glazing seat, the glazing with thickness, the cavity. Draw this section first.
- Method: inset and inward extrude on the body face for shallow cases; a boolean pocket then a bevel pass on the rim for deeper ones; a swept or extruded frame part when the frame is a separate component.
- Corner radii of the opening: the inner radius equals the outer radius minus the frame width where it should look concentric. Corner radii of successive steps follow the same logic.
- Glazing: give it real thickness and a small edge break; keep it slightly smaller than its seat.
- Curved fronts: if the front surface is curved, the opening outline follows it; check the rim height all around.

Quality criteria. At least three visible stages in the frame; the glazing sits visibly behind the rim; steps have distinct depths; concentric corners; the rim edge catches light; the pocket has a floor.

Failure. A flat inset rectangle with a thin extrusion, a glass plane stuck at the surface. It has no depth and no frame logic.

Transfer. Dials, displays, camera lenses, viewing windows, instrument faces.
