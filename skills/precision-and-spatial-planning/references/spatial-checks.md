# Spatial checks without a measurement tool

Each check below states what it needs. If a precondition is not met or cannot be read from the tools, the result is *not verified*, never pass.

## World coordinates

Preconditions for the simplified formula: the object has no parent (`parent` is null), uses Euler rotation in XYZ order, and nothing else moves it that the tools do not report. Constraints, delta transforms and parent inverse matrices are not reported: say so as an assumption, or report *not verified* when the scene may use them.

`p_world = location + Rz * Ry * Rx * (scale * p_local)` for `rotation_euler = [x, y, z]` in radians. Negative scale components are part of the formula (the part is mirrored); extents stay correct, face orientation does not. If a precondition fails, a full world matrix would be needed; the tools do not return it, so report *not verified*.

World extents: `min` and `max` of `p_world` over all vertices, per axis. Exact for polygon meshes; not applicable to curves before conversion.

## Boxes with axis-aligned faces

Applies when the part's faces are parallel to the world axes (no rotation, or quarter turns). Then:

- Gap along axis a between A (lower) and B: `gap = B.min_a - A.max_a`. Positive = clearance, about zero = touching planes, negative = overlap depth.
- Contact additionally needs positive overlap of the extents on **both other axes**. A zero gap with no lateral overlap is not contact.
- Containment (inset panel inside an opening): check every axis and the remaining margin on each side.

For rotated or curved parts the extents are only an enclosing box: a positive gap between extents is a **lower bound** of the true distance, and a zero or negative gap says nothing. Report such gaps as bounds, not as contact or overlap.

## Round parts about a common axis

Applies only when both parts are bodies of revolution about the same axis, that axis is aligned with a world axis (or its direction is computed from the verified transform), and the segment count is known from tool data.

- Radial clearance = hole radius - pin radius - centre offset (offset measured perpendicular to that axis).
- A polygonal circle with n segments has inner radius `r * cos(pi/n)`. Use the inner radius for the hole and the outer radius for the part inside it.

Otherwise report the clearance as *not verified*.

## Planar contact on a tilted face

Take the face normal n and one point q on the face. Use the **normalised** normal `n_hat = n / |n|`; signed distance of a vertex p of the other part: `d = dot(p - q, n_hat)`. All `d >= -tol` and minimum within tol = touching the plane. This does not show that the contact lies within the face outline; check the projected extents too, otherwise say it is not verified.

## Repeated parts

Positions `start + i * pitch`. Check `pitch - part_size ≥ minimum gap` and that the last part stays inside the carrier with the same margin as the first.

## Report format

| Joint | Type | Target | Measured/computed | Method | Result |
|---|---|---|---|---|---|

Result is pass, fail or not verified. Name the method (vertex extents, radius calculation, plane distance, visual only). Visual only is never "pass" for a numeric requirement.

## Call economy

Read each mesh once per revision. For primitives with known parameters and unchanged topology, extents follow from the parameters; confirm one part against tool data before relying on it for the rest.
