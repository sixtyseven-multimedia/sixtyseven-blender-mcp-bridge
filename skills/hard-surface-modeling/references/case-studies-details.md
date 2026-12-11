# Case studies: detail parts, transitions and fittings

As in the structural cases, these teach principles and decisions, not fixed sequences. Dimensions, counts and order come from the object in front of you.

## Case 5. A projecting control console with structural cut-outs

Idea. A console that projects from a body has to look supported. Its form comes from a side section; the cut-outs come from function (finger access, ventilation, mass relief) and follow the structure.

Read the object. Where does the console spring from? What carries its weight? Where do hands reach? How do controls sit in it?

Decisions.
- Side section first: draw the profile of the console from the body, including underside, nose and any rake. A cantilever needs a visible transition at its root, either a thickening, a rib or a continuous skin with a fillet.
- Plan outline: the front may be an arc or a polygon with tangent corners, with a corner radius family matching the body.
- Controls: each control sits in a seat (bezel, recess or boss) with a visible clearance gap and a clear top surface. Group controls by function and on a common grid or arc.
- Cut-outs: place them where stress or function would put them. A cut-out aligned to nothing reads as decoration. Give cut-out edges breaks and consistent radii, and show the thickness of the cut wall.
- Underside: model it. A hidden underside is still seen from low views.

Quality criteria. The root transition is explained by form; the nose has an edge hierarchy; controls share a grid and their seats are consistent; cut-outs have walls with thickness and rims with breaks; the side silhouette reads as a supported cantilever.

Failure. A box stuck to the front with a few cylinders pasted on its top and windows as flat decals.

Transfer. Dashboards, machine control panels, instrument shelves, drawer fronts.

## Case 6. A geometrically modeled speaker grille

Idea. A grille is a pattern with a frame, a backing and bars of real thickness. Open area and rhythm matter, not the number of holes. Do not substitute textures or alpha maps for geometry in a product model.

Read the object. What is the grille's outline? What does it cover? What is the pattern: perforation, slats, mesh, concentric rings, radial slots?

Decisions.
- Frame: the grille sits in a seat with a bezel; the pattern region is smaller than the frame opening. The pattern edge must not cut through a hole; end the pattern on a complete element.
- Pattern logic: choose perforation (holes in a plate), slats (parallel bars) or rings. Define spacing, element size and the margin. Let the pattern be driven by a few parameters in your plan and apply them consistently.
- Depth: perforated plate has thickness; the holes have visible walls; slats are slightly proud or recessed relative to the frame; something dark or fabric-like sits behind.
- Method: a plan-outline extrusion with a hole pattern for perforated plates; repeated duplicates or an array for slats; revolve for concentric rings; boolean or inset for slots. Choose by the polygon cost and the edge treatment you need.
- Budget: use the lowest segment count that still reads round at the intended close-up; repeated elements multiply cost.
- Edge treatment: break the frame edge and the plate edge; hole edges can stay crisp unless the camera will see them close.

Quality criteria. Pattern rhythm is regular and complete at the margins; elements have real thickness; the frame and pattern boundary are clean; a clay close-up shows walls and a backing, not black holes in a flat plane; the polygon cost is justified.

Failure. A dense field of shallow dimples, an irregular margin, a texture standing in for holes.

Transfer. Vents, air intakes, microphone heads, heat sinks, radiator fronts.

## Case 7. Transition from a vertical side to a curved crown

Idea. This is where amateur models fall apart: a vertical flat side meets a curved top. The question is how tangency, curvature and edge character change along the transition, and where the form turns.

Read the object. Is the crown a single-curved arch, a dome, a blend? Does it meet the side tangentially or with a defined shoulder? What is the highlight supposed to do?

Decisions.
- Treat the crown as a section family: choose two to four cross sections along the length (including the ends), each with side height, shoulder radius and crown height. Loft them, or build a swept arch with scale stations.
- Tangency: at the shoulder, the side's direction should flow into the crown's direction (tangent), or deliberately break. Decide which, and design the shoulder radius for it. Keep the shoulder radius larger than the panel break radius.
- End treatment: where the arch meets the front and back faces, the shoulder has to remain consistent; a front corner radius feeds the same family.
- Resolution: enough stations and segments that the crown highlight reads smooth; a linear loft with few stations facets visibly. Flatten the sides back to true planes where they should be planar.
- Shading: crown smooth, sides flat, a sharp or small bevel at the break line, weighted normals on large panels.
- Verify: look at a matcap or clay render from low and high angles; the highlight line should flow along the crown and not kink at the shoulder.

Quality criteria. Planar sides, controlled crown curvature, tangent or intentionally crisp shoulder, consistent highlight, matching end treatments, no ripples between stations.

Failure. A cylinder cap glued on a box, a pillow top, or a bevel with too few segments, showing a visible kink and a faceted highlight.

Transfer. Arched radio tops, appliance hoods, helmet shells, vehicle roofs, tool housings.

## Supporting principles for detail parts

Shells and wall thickness. Decide a wall thickness per material (thin sheet versus molded versus cast) and keep it uniform. Check thickness with analysis, and measure at corners, where offsets get thinner or thicker. Model visible wall edges where openings expose them.

Frames and trims. Multi-part rim profiles are separate sections along a path. Keep each part as its own object, with a consistent offset between parts. At corners, build matching miters or a deliberate corner piece.

Seals, gaskets and inlays. These sit in seats; they have a visible edge and a slight set-back or protrusion. A seal that shares a plane with its neighbor vanishes in clay.

Recesses and pockets. Always give floors, walls and a rim break. Decide the draft or leave walls vertical on purpose.

Mechanical controls. Knobs are turned parts with a seat and a skirt; buttons have a travel gap; switches have a lever and a base; sliders have a slot with a visible floor. Each is a small assembly with parts that fit.

Mounts and fasteners. Decide whether fasteners are visible. If visible, give them a seat, a head with a break and consistent spacing; if hidden, do not model them. Hardware should help the reading of the assembly, not decorate it.

Transitions between assemblies. Where two assemblies meet (body and base, body and console), pick one: flush with a seam, stepped, or bridged by a transition piece. Share the outline, offset by the gap, and check the seam is continuous around the corner.

Realistic fit. Parts that are supposed to seat share a boundary with a tolerance gap. Check fit by measurement of distance and intersection between parts, not by eye.
