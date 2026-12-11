# Assemblies and fits

Tags: [heur] heuristic; [practice] common practice.

## 1. Layers

From the structure outward:

1. **Carrier**: the body that defines the outline and holds the rest.
2. **Frame**: trim around openings; stepped sections; constant gap to its neighbors.
3. **Insert**: what sits in an opening (glass, grille, display, lens, tube), with thickness and seat.
4. **Cap and trim**: terminals, rings, bases, top caps.
5. **Fill and mechanism**: visible interior content.
6. **Ornament and light elements**: seated on a carrier, with a foot.

Build in this order; each layer references the one below.

## 2. Joint types

| Joint | Description | Where used |
| --- | --- | --- |
| flush | surfaces in one plane, a parting groove between | panels, covers |
| stepped | one part proud or recessed by a defined step | frames, bezels |
| overlapped | one part covers the edge of another by a lip | lids, caps |
| gapped | a visible clearance, constant width | fits, moving parts |
| seated | one part sits in a recess or socket | inserts, tubes, rods |
| collared | a lip or collar bridges two diameters | tube ends, pipes |
| clipped or screwed | hidden fixation, visible only as a small boss or hole | covers |

Name each joint in the plan.

## 3. Seats

A seat is a recess with a floor and a wall.

- Depth: enough to hold the part visibly (about 10 to 25 percent of the part's dimension, or at least a few wall thicknesses) [heur].
- Clearance: a small radial gap around the inserted part (0.2 to 1 percent of its diameter, depending on the scale and the reading distance) [heur]. A zero clearance reads as overlapping geometry.
- A small break on the seat mouth so the entry looks designed.
- The inserted part rests on the floor, not above it; no float, no penetration.

## 4. Gaps and parting lines

- Constant width along the whole length, measured at three positions.
- Both edges of the gap share the same edge class; the groove between them reads as a parting line.
- Derive both parts from the same outline, offset by the gap; never "nudge" a part to make room.
- A gap that closes at a corner must continue around the corner with the same width.

## 5. Mountings and feet

- Ornament and relief: a foot sunk into the carrier by a defined depth (see profile-and-section-construction).
- Inserts: seat, collar or lip.
- Rods and bars: sockets in the parts they connect, with clearance.
- Covers and caps: a lip over an edge or a sunken seat.

## 6. Visibility planning

For every part decide: always visible, visible from some views, or hidden. Hidden parts get a simple stand-in or none; do not spend detail on what cannot be seen. If a part is visible only through glass or an opening, build to the level the opening reveals, plus a margin for camera movement.

## 7. Wrapping and interlocking bodies

When one body wraps another (a collar over a tube, a bezel over a panel), coordinate outlines: the inner part takes the outline, the outer part takes the offset outline plus the fit. When bodies interlock, define the interface surface once and derive both sides from it.

## 8. Checks

- Overlap check: measure intersections between neighboring parts and confirm zero or intentional contact.
- Gap values measured at three places within tolerance.
- Section through the joint: floor, wall, clearance visible.
- Close views of the hardest junction.
- Floating parts: distance from each part to its seat is zero or the stated clearance.
