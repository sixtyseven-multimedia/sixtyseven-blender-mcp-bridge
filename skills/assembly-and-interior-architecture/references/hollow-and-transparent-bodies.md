# Hollow and transparent bodies

Tags: [heur] heuristic; [practice] common practice; [fact] checked against the bridge tool descriptions.

## 1. Hollow bodies

A hollow body has: outer shell, inner shell, a wall between, and a rim where they meet (open end) or a closed inside (cavity). Ways to build:

- **Revolve** of a profile that goes up the outside and down the inside (turned tubes, vases, caps). Check the wall at the rim and at changes.
- **Sweep or extruded outline with holes** for a constant wall around a path or outline.
- **Rounded box with hollow option**: a separate inward-oriented cavity shell [fact].
- **Shell by thickness**: a solidify modifier or an inset-extrude; approximate near sharp corners; verify by measurement [fact: wall stays approximate].
- **Two surfaces**: outer and inner bodies built separately and joined at the rim.

Rules: wall thickness is a driver written in the plan; the rim is designed (radius, bevel or chamfer); the inner shell has outward-facing normals when seen from the inside, consistent with the closed volume; the analysis checks normals and thickness (thickness is a sampled estimate) [fact].

## 2. Wall thickness guidance [heur]

Visible tube and glass walls: 1 to 4 percent of the outer diameter at product scale for glass tubes, 2 to 5 percent for molded shells. Thin walls read as fragile or glass-like; thick walls read as solid or cast. Choose by the material logic (see manufacturing-logic-and-verification).

## 3. Transparent bodies

A transparent body is three things: outer surface, inner surface, and what is inside. Without the inside, it reads as an empty shell; without a wall, as a solid piece of plastic.

Build:

1. Outer shell with a wall and a rim; seats at both ends if mounted.
2. The content: a light bar, filler, mechanism, label card or similar visible interior.
3. Material: a see-through setting (alpha or transmission) only for the review render; the geometry stays real. State that transparency is a material setting.

## 4. Interior levels

State the interior level in the plan and the report:

| Level | Content |
| --- | --- |
| I0 | no interior (opaque body); not allowed behind transparent parts |
| I1 | back wall and a simple fill at the correct depth |
| I2 | named interior parts with seats (bar, rod, plate), no mechanism |
| I3 | full interior parts with fits, mounts and visible logic |

Build the level the camera and glass reveal; do not claim a higher level than built.

## 5. Light and lit bodies

A luminous body is a part: a tube, a bar, a diffuser. It has a seat, a socket or a holder and a wall. An emission material is a rendering choice; geometry still exists. Give light bars sockets at both ends and clearance in their tubes.

## 6. Verification

- A section through the axis (a measurement set or a cut variant) showing wall, clearance, seat floor and socket.
- A horizontal section (or measurements) at mid-height showing wall thickness all around.
- A render with the transparent material showing the interior.
- A close view of one seat.
- Analysis: closed volume, no self-intersections, thickness above the planned minimum [fact: heuristic estimate].

## 7. Common errors

| Error | Cause | Fix |
| --- | --- | --- |
| solid cylinder instead of tube | no inner shell | build the inner shell |
| tube floating above a seat | seat depth ignored | rebuild seat, measure |
| wall changing at corners | inner radius not derived | inner radius equals outer minus wall |
| empty interior behind glass | interior level I0 | build I1 or higher |
| overlapping content | no clearance | add clearance, measure |
| inverted normals inside | shells built backwards | recalculate or flip, run normal check |
