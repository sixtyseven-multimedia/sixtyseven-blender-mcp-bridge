# UV strategy

Principle: choose the projection by the form, put seams where they hide, and measure distortion instead of trusting your eye.

## 1. Distortion basics

[phys] Only surfaces with zero Gaussian curvature (flat sheets, cylinders, cones) can be unrolled without distortion. Any other surface has distortion; cuts (seams) reduce it. Distortion has two parts: angle distortion (shear) and area distortion (stretch). Pure area preservation can still produce very skewed shapes, so methods balance both.
[phys] Stretch is measured per triangle from the two singular values of the UV-to-surface mapping: the ratio of the larger to the smaller expresses how unevenly a texture is pulled. Under-sampling (stretch) hurts more than over-sampling.
[phys] Flipped or overlapping faces in UV space are a separate failure; they are not fixed by relaxing.
Use `blender_manage_uv analyze` for island count, overlap share, stretch percentiles (p50, p95, max), UV values outside the unit square, and mirrored faces. Read p95 and max, not only p50. [heur]

## 2. Choosing a projection

| Form | Projection | Reason | Watch for |
| --- | --- | --- | --- |
| Nearly flat panels | Planar along the normal | Zero distortion on a plane | Curved parts away from the plane stretch |
| Boxes, chamfered bodies | Box (per side) | Each side is a plane | Seams at the box edges; match density per side |
| Tubes, handles, bottle bodies | Cylinder | Surface is nearly developable | The caps need planar or separate islands |
| Domes, balls | Sphere or unwrap with seams | Poles collapse in a simple spherical map [phys] | Pinching at poles; hide poles |
| Organic or irregular shapes | Unwrap with seams (angle based or conformal) | Seams plus relaxation | Place seams first, then unwrap |
| Many small hard-surface parts | Smart project | Fast per-face islands | Many seams; fine for tiling textures and trim |

[heur] Always compare the projection result with the UV test grid before building materials on top.

## 3. Seam placement

[heur] Put seams on edges that are already visual breaks: hard edges, material boundaries, undersides, backs, inner edges. Cut where Gaussian curvature must be released. Avoid seams across smooth, highly visible faces and across large gradients.
[emp] With normal maps, a seam on a hard edge also hides the tangent break. A seam on a smooth surface can show a line in the shading.
Use `blender_manage_uv mark_seams` (from a tag, selection, or edge angle) and re-run the analysis.

## 4. Texel density

Formula: texels per metre = texture size in pixels times the UV length of the surface divided by its real length. Doubling the image size doubles the density if the UVs stay the same.
[emp] There is no universal standard value. Forum rules of thumb exist (about five to ten pixels per centimetre for game assets), but they depend on engine, camera distance and texture budget. Choose a value from the reading distance, then keep it consistent. [heur]
Use `normalize_density` to equalise parts. A deviation of more than about a quarter between adjacent parts is usually visible as sharper or blurrier detail. [heur: threshold is an assumption]
Tiling textures do not need texel density; they need the right scale in the mapping.

## 5. Layers and layouts

- Use more than one UV layer when one needs a unique layout (a mask, a decal) and another a tiling layout (a material pattern). Name layers by role.
- Keep the render-active layer deliberate: the node tree should name the layer if it differs from the active one.
- Pack islands with margin enough for the lowest mip level you will use: a gutter of a few pixels is a typical choice. [heur]
- Align islands to the pixel grid and rotate to straighten edges when the texture has directional content (brushed metal, wood grain). [heur]

## 6. Positive and negative

- Positive: a chamfered body with box projection per side, seams on the hard edges, density equalised, grid shows even squares.
- Negative: a cylinder handle mapped with a plane projection; stripes stretch along its sides.
- Negative: a sphere unwrapped by a spherical projection with the pole in the middle of the visible face.
- Negative: a mirrored island under a normal map: lighting flips on one half.

## 7. Context safety

UV operations on the live Blender scene can change mode, selection and active object. The tool restores the context; still, read the result of every UV call: confirm the object is the one you intended and that its mode is Object. If `blender_manage_uv` reports a rollback problem or an unexpected mode, stop and read the scene state before continuing.
