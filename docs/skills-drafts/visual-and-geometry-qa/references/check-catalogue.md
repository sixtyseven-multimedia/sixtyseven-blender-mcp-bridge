# Check catalogue (draft)

| Question | Without Measure | With H8.1a Measure |
|---|---|---|
| Overall size | `dimensions` × scale; rotated: compute corners | `bounds` (world, evaluated) |
| Part A inside part B | compare computed bounds; label axis-aligned | `intersects` + `bounds`; relations such as `a_inside_b`, `surfaces_intersect`, `disjoint`. Open meshes can leave containment unresolved |
| Gap between A and B | bounds difference on one axis, only for axis-aligned faces | `distance` (surface to surface, with witness points) |
| Does a part sit on the floor | lowest world z from bounds | `raycast` downward / `bounds` |
| Clearance for a lid or shelf | derive from design values; label Computed | `distance`, `closest_point` |
| Defect hunt (open edges, degenerate faces) | `analyze_geometry` (counts, closedness) | `element_stats` |

Evidence labels in a report must use these kinds: Read, Computed, Queried, Seen, Asserted. A row without kind is not a row.

Known limits (from H8.1a feasibility): bounding boxes overstate fit for rotated parts; closedness and winding cannot be proven from images; coplanar overlap and touching can both be reported as `contact`. Report the tolerance, geometry mode and `unit_scale` with the result.
