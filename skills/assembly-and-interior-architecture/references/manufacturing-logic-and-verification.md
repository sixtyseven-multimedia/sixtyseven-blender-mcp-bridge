# Manufacturing logic and verification

Tags: [heur] heuristic; [practice] common practice.

## 1. Material cues

| Material and process | Cues |
| --- | --- |
| molded plastic | uniform wall, draft on walls, generous outer radii, small inner radii, ribs, parting line |
| cast metal | thicker walls, large radii, visible parting line, fillets at junctions |
| machined metal | crisp edges with a small chamfer, inner corners rounded by cutter radius, stepped features |
| sheet metal | constant thickness, bend radii related to thickness, folded edges, hems |
| glass | thin or medium walls, polished small radius, smooth transitions, seats and gaskets |
| wood and furniture | generous radii on contact edges, small breaks elsewhere, joints visible as lines or steps |
| turned parts | concentric profiles, beads, steps, grooves |

Let the material logic decide wall thickness, radii and joint types. A part that mixes materials needs visible junctions (collars, gaskets, seats).

## 2. Plausibility checks

- Could each part be removed and installed in an order? Where does it enter?
- Is every part supported at at least one seat or foot?
- Are fits tolerant but visible (a clearance, not an overlap)?
- Do walls stay constant around corners?
- Do exposed ends have designed rims?

## 3. Verification plan (write it before building)

For each assembly:

1. List the measurements: gap widths, clearances, wall thicknesses, seat depths, overall dimensions, with tolerances.
2. List the views: front, side, top, iso, close-up of the hardest joint, and the sections needed (axial, horizontal, along the joint).
3. List the analysis checks: closed volume, self-intersection, normal orientation, thickness minimum, mirror symmetry where relevant.
4. Define the review order: structure by measurement first, then clay views, then close-ups.

After building, record the measured values next to the planned values in the report.

## 4. Sections without a section mode

The preview has no dedicated section view. Use one or more of:

- measurement queries (raycast and distance at chosen stations) to read walls and gaps;
- a cut variant: bisect a duplicate mesh at a plane (edit tools) and render it, never on the original;
- a transparent material on the shell for an inside view;
- orthographic views with hidden outer parts.

State which method produced each section evidence.

## 5. Reporting

Per assembly: layers and parts, joint types, drivers with measured values, interior level, section evidence and how it was produced, deviations, open assemblies. Keep numbers separate from judgement. Do not call an assembly finished while a seat, clearance or interior is only suggested.
