# Translation table: from design intent to construction

Translation is its own competence. It is neither vocabulary ("stepped bezel") nor tool use (a valid call), but the decision which geometry realizes an intent. Write one translation line per main part before building. Judge the result against the expected evidence, not against a green analysis.

Evidence tags: [heur] heuristic, not binding; [fact] verified in Blender 5.3 or in the tool schema; [practice] common practice without a single source.

## 1. The translation line

`intent | construction class | method | guide and sections | expected evidence | checked by`

Example: "a molding that follows the arch" | band along a path | sweep of a designed profile along the shared arch curve | arch curve, profile section | side view shows depth and profile steps, front view shows constant band width | clay front and side, one section cut.

A line is complete only when the expected evidence can be seen in a named view or section. "Looks good" is not evidence.

## 2. Writing intent as invariants

Turn a wish into things that must stay true. Examples: "follows the housing" -> the part's inner edge keeps a constant gap to the housing surface along its length. "Has real depth" -> side view shows at least two depth levels. "Hollow" -> a section shows wall thickness all around. "Symmetric" -> mirror analysis passes. Invariants are what a reviewer can test.

## 3. The table (generic; adapt, do not copy)

| Intent | Class | Primary method | Needs | Expected evidence | Typical wrong translation |
| --- | --- | --- | --- | --- | --- |
| Body that reads from front, side and top | Mass from plan outline and section family | extrude_outline for constant section; loft stations when the section changes; hollow with shell or inward cavity | plan outline, 2-3 named sections | three orthographic views each with their own form logic; section shows wall | one front outline extruded, side is a flat box |
| Curved top or arch that is also curved in depth | Body with compound curvature, honestly approximated | loft stations along the curve, enough stations for the radius; or revolve for true turned arches | station list, same point count and direction | side view has a curved line; highlight flows without kinks | arch only in the front plane |
| Molding, band or tube that follows a curve | Profile along a path | sweep of the designed profile along the shared guide curve; custom profile when the section is not a circle or rounded rectangle | guide curve, profile with steps, start up-vector | front: constant width; side: profile depth; inner seam gap constant | stacked flat plates or one thick extrusion |
| Stepped frame around an opening | Nested profile | outline extrusion with hole per step (each step offset by the planned amount) or sweep of a stepped profile along the opening loop | opening outline, step list | section through the frame shows the steps | one slab with a hole and a global bevel |
| Recess, window, pocket, inset field | Negative volume | inset then inward extrude on selected faces (mesh_construct), or boolean difference with an overshooting cutter | depth, rim break, gap | section shows floor and wall; rim edge has its own break | painted or decal-like rectangle |
| Column or pillar with trim rings | Turned profile | revolve of a radius-height profile with the ring steps | radius ladder, ring heights | side view shows the profile; rings concentric | stacked cylinders not on one axis |
| Transparent or luminous body in a housing (tube, lens, window, bulb) | Insert with interior volume | separate body: revolve or sweep, wall by two shells or a hollow form; carrier with seat; clear gap | wall thickness, seat depth, carrier opening | section shows cavity, wall, seat; closeup shows the seat | solid glass cylinder glued on a surface |
| Ornament or relief on a curved carrier | Body seated on the carrier | derive a guide curve from the carrier section; sweep a section with scale stations, or loft stations offset along the surface normal; sink the foot into the carrier on purpose | guide curve, foot depth, edge classes | side view: ornament follows the curvature; no gap, no float; closeup shows relief depth | flat plate or silhouette extruded in front |
| Fan or radial crest on an arch | Repeated blades along a curve | each blade as a loft of 3-5 stations along the arch; mirror; blades vary in length and angle by rule | station rule, symmetry plane | side view curves with the arch; top view shows layering | a flat fan placed against the front |
| Grille or lattice | Bars over a recessed field | bars as swept or extruded profiles on a recessed plane with a backing; array only for equal pitch | pitch, bar section, recess depth | depth ordering: frame, bars, backing; closeup shows bar profile | flat texture-like cuts, noise as detail |
| Medallion, boss, emblem | Turned relief | revolve profile for the boss; rim ring; relief on top; seat in a recess | profile, seat | section shows seat and rim; front shows concentric rings | a sphere half sunk at random depth |
| Large rolled shoulder | Constructed form | construct as a profile (sweep or loft) when the radius exceeds about a quarter of the neighbor face extent [heur]; bevel only for small radii | radius family | highlight line flows, no flat band | one huge bevel on a box |
| Plinth, base moldings | Stepped profile along plan outline | sweep a stepped profile along the plan outline, or stacked outline extrusions with consistent offsets | step ladder, radius family | side view shows the steps; corners in plan are consistent | one slab with an unreflected global bevel |
| Wall that turns into a curved top | Transition with a common guide section | one guide section for wall and curve; loft or sweep through the transition | guide section, tangent intent | side highlight continuous; no seam step | wall box plus separate dome |
| Gap or parting line between parts | Shared boundary | both parts from the same outline, offset by the gap; edge break on both sides | gap value | measure distance is constant; closeup shows a clean groove | overlapping parts, gap by luck |
| Cantilever or console | Tapered body with underside logic | loft two or three stations in plan and height; cut the underside by a defined profile | station list | side section shows the profile; underside is designed | a box rotated slightly |
| Vents, louvers | Repeated recessed slats | recessed field plus array of slats, or an array of cutters (boolean) with overshoot | pitch, depth | closeup shows depth; equal pitch measured | surface lines only |
| Premium edge (stepped, chamfer plus radius) | Edge class | mesh_bevel passes, largest class first, or a profile built into the section | class list, sizes | two separate highlight bands, no doubled stripe | a blanket tiny bevel chosen without a class decision |
| Symmetric object | Half model | build one half, mirror, merge on the plane; apply before booleans that cross the plane | mirror plane | mirror analysis passes | two separate copies edited twice |
| Flowing line (a swoosh) | Station loft with smooth interpolation | loft stations along a curve with smooth interpolation; accept an approximation | station set | silhouette and highlight flow | one extruded outline with kinks |

## 4. Three-step test per translation

1. **Invariants:** can I name two testable statements for this intent?
2. **Method fit:** does the chosen method produce those invariants by construction (not by luck)? If two methods fit, see methods-and-combinations.
3. **Evidence view:** which view or section will show it, and is it in the planned review set?

## 5. Translation of a reference image

For each visible element in a reference: name the object plane it sits on (carrier, frame, insert, relief), name the depth order, state the profile it would have in section, then fill the table. A reference gives the front only; the side and top must be designed by you from function and construction logic, and written down before building.

## 6. Open interior or deferred areas

If an area is not built in this round (for example an interior the owner deferred), record it as an open assembly with its planned translation line. Do not fill it with decoration and do not call it finished.

## 7. Common reasons a translation fails

Method chosen by habit; the front was translated, the side forgotten; no common geometric basis was defined, so parts cannot share it; the intent was never turned into an invariant; the evidence view was not in the review set; the radius belongs to a constructed form but was produced by a bevel.
