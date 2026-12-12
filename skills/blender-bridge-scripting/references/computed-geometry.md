# Computed geometry

## Limits of create_mesh (bridge 0.1.0)

- At most 262144 vertices, 262144 faces and 1048576 face corners; 3 to 64 corners per face.
- No repeated index in a face, no duplicate face, no zero length edge, no face with area at or below 1e-12. Coordinates finite and within one million.
- A request is limited to 32 MiB. An existing name is never replaced.

Check these before sending. A rejected mesh is discarded as a whole.

## Rules for generators

- Reject non-finite input, repeated points and outlines that cross themselves or their holes. Use tolerances that scale with the size of the shape.
- Extrusion with holes: outline counter-clockwise, holes clockwise, bridge each hole, then ear clipping. Verify that triangle area equals outline area minus hole area.
- Sweeps: transport the profile frame with minimal twist, or give a fixed up vector for flat ornament. On a closed spatial path spread the remaining twist over all rings.
- A sweep folds over itself where the profile is wider than the bend radius. Test that every profile point advances along the path. This local test does not find two distant branches that cross; run a triangle crossing check for that.
- Scaling stations start at 0, end at 1, increase strictly and stay positive.
- Fluted rotation bodies need at least 8 segments per flute.
- Mirroring a mesh reverses the face order, otherwise normals point inward.

## Verify

Offline: closed edges, consistent orientation, positive volume, expected bounding box, known volume for simple bodies, no crossing faces.

In Blender: analyze_geometry for boundary, non-manifold, inconsistent, degenerate and zero length elements, signed volume and the self_intersections check.

Two observed effects:

- Blender chooses the diagonal of a warped quad itself. Volumes differ slightly from your own triangulation; both diagonals bracket the value.
- self_intersections reported two faces that share only a vertex. Confirm a finding between adjacent faces with your own check before changing the model, and report it as unresolved rather than passed.
