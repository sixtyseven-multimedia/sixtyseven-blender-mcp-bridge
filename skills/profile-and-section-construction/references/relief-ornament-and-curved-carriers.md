# Relief, ornament and curved carriers

Tags: [heur] heuristic, [practice] common practice. Where a technique is only available by approximation, the approximation is named.

## 1. What a relief is

A relief is a body: it has a profile (a section), a foot sunk into its carrier, edges with classes, and a length along a guide. It is not a shape drawn on the surface. A relief that reads as plastic has height that changes along its length, a profile that is more than a flat bump, and terminals that end intentionally (rounded off, tapered, scrolled).

## 2. Curved carriers

The carrier gives the guide.

1. Take the carrier section at several positions (or its radius and span for a regular curve).
2. Offset that section along the surface normal by the relief height to get the relief guide; extend one foot depth into the carrier.
3. Build the relief as a sweep along the guide (profile with scale stations for taper and swell), or as lofted sections placed at stations along the carrier, each section lying in the plane perpendicular to the carrier at its position.
4. Verify: top view shows the relief following the arc; side view shows the profile; a section shows the foot and no gap.

For a cylindrical or arched carrier a path with arcs (points with arc spans) reproduces the curvature exactly; for free curves use curve objects and enough stations.

## 3. Changing width and height

- Taper: scale at stations along the sweep; width and height can scale together; to change them separately, loft sections designed per station.
- Swell: stations with a rising scale at the center; keep the profile shape.
- Terminals: end the sweep with a station of small scale, add a cap, round the cap with a small radius, or loft a few extra stations to a rounded end.
- Boss on a band: a separate revolve or loft body seated on the band, with a foot into it.

## 4. Profiles for reliefs

- Moulded: a central ridge with two stepped shoulders (bead and step).
- Rope or bead: round section.
- Flat plate with rounded edges: only when the design is flat; give it edge classes.
- Wire-like ornament reads as a drawing; give it thickness and a section.

## 5. Ornament systems

- Repeated elements along a guide: array along a curve or placed copies at computed stations; vary size or spacing by rule.
- Mirrored ornaments: build one half, mirror, merge on the plane.
- Layers: large to small. The largest layer defines the pattern, smaller layers add richness.
- Place ornament where logic asks (frame, corner, emphasis point), not everywhere.
- Seat every ornament on a part that exists, with a foot.

## 6. Checks

- Foot sunk, no gap, no float: measure distance between relief and carrier at three positions.
- Following curvature: top view and section.
- Profile visible: side view and section at two positions.
- Edge classes: close views of terminal and boss.
- Highlight flow along the relief.

## 7. Approximations to state

True surface projection is not available. A relief built from lofted stations approximates a surface-following body; state the number of stations and the observed deviation.
