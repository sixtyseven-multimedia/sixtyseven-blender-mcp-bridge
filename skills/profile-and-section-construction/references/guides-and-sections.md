# Guides and sections

Tags: [heur] heuristic; [practice] common practice; [fact] checked against bridge schemas.

## 1. Section design

Write each section as an ordered list of points or segments with dimensions relative to L_min (smallest meaningful dimension).

- Silhouette of the section: which steps, which radii, which flats.
- Wall or thickness at each point; seat, foot or lip features.
- Orientation: which side faces the viewer, which side is the foot.
- Edge classes of the section corners (see edge-hierarchy-and-surface-quality). A section corner is already an edge; give it its class here, then no later bevel is needed.

Typical product sections: a moulding with a bead and a step; a frame with two steps and a groove; a rim with a lip; a seat with a collar. Build each as a small ordered point list with arcs where needed.

## 2. Matched sections

Sections that meet must agree. A part sitting in another part's opening uses the same outline offset by the planned gap; a band following a surface uses the surface's section at that position; a cap on a tube matches the tube outer radius plus a fit. Compute offsets from drivers (gap, wall, seat depth) written in the plan, not from visual estimates.

## 3. Guide curves

- **Path guides** for sweeps: straight segments plus arcs (point lists with arc spans) or Bezier curve objects. Arcs in points give true round corners; chord error controls tessellation.
- **Plan outlines** for extruded outlines: closed outlines with arc segments, holes, and hole patterns.
- **Axes** for revolves.
- **Derived guides**: take a guide from the carrier. For a curved carrier, sample its section at several stations and build the guide from those points; offset along the surface normal for a standing relief.
- Keep guides in the same coordinate frame as the carrier; apply transforms before using them.

Use an explicit up vector for sweeps and make sure it is not parallel to any path segment [fact: tool note].

## 4. Station planning

A station is a section at a position along the guide. Place stations:

- at each change of section (start of a taper, centre of a swell, end);
- more densely where the guide curves tightly or the section changes quickly;
- with a consistent point count, start point and direction across all stations (loft correspondence); mismatch twists the surface.

Typical counts: three to five stations for a straight taper or a swell, eight to sixteen for a curving form [heur]. Check at least one intermediate position by measurement.

## 5. Changing sections

- Scale along path (swell, taper): scale at stations in a sweep, or lofted sections scaled by hand.
- Twist: a twist at stations rotates the section about the path.
- Morph between different outlines: loft with stations that have equal point counts; use resample to equalize counts when needed.
- Variable wall: build outer and inner sections separately, check the wall at several stations.

## 6. Verification

For every swept or lofted part: measure width or thickness at three positions, view the ends, view the section at the middle, check the highlight along the path. Record the numbers. A part that matches only at its ends is not verified.

## 7. Common errors

| Error | Cause | Fix |
| --- | --- | --- |
| twisted loft | correspondence differs between stations | same count, start, direction |
| flat spots on curves | too few stations | add stations, smooth interpolation as approximation |
| self-intersecting sweep at tight turns | profile larger than path radius | smaller profile, larger radius, round join |
| width changes along a band | section not scaled with the carrier | derive from the carrier section |
| seam at joints | mismatched section | share the section and the end stations |
