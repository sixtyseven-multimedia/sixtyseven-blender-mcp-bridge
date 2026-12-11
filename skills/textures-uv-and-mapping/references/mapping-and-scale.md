# Mapping and scale

Principle: texture scale is a real-world statement. Decide the size of the smallest feature in millimetres, then derive coordinates.

## 1. Texture coordinates

| Source | Gives | Use when |
| --- | --- | --- |
| UV | The mesh's unwrapped layout | Images, baked or authored for this mesh |
| Generated | 0..1 across the bounding box of the undeformed mesh | Quick procedural on simple shapes; deforms with scale of the object |
| Object | Local coordinates, optionally relative to another object | Procedural patterns with consistent scale; no UVs needed |
| Window, Camera, Reflection | View-dependent | Special effects; avoid for material surfaces |
[shader] Without a vector input, an Image Texture uses the active UV map. A named UV map needs a UV Map node or the node's UV field.
[heur] Object coordinates are the best default for procedural materials on hard-surface parts: no UV plan, uniform scale in object space. Mind non-uniform object scale: apply scale first so features keep their proportions.

## 2. The Mapping node

[shader] Point: scale, rotate, then translate; moves the vector like a UV transform (a texture seems to move the opposite way). Texture: inverse order, so the texture moves and scales the way you expect. Vector: no translation, for directions. Normal: for normals, handles non-uniform scale.
Use Texture mode for textures; use Point when mapping positions of procedural nodes with real scale. Keep scale inputs tied to real units: a noise scale of 50 means about fifty features per scene unit, not 50 mm. Convert with your unit scale. [heur]

## 3. Real-world size

Write for each pattern: feature size (m), scene unit scale, resulting scale input. Test with a size reference (a hand-sized or ruler-like object) in the preview. Typical misreads: grain as thick as a finger, rivet pattern as big as plates, carpet fibres as ropes. [emp]

## 4. Anisotropy and direction

Brushing, wood grain and grooves have a direction. Direct them through rotation in the mapping or the UV orientation, and through the shader's anisotropic rotation and tangent input. [shader] Anisotropic and tangent controls are Cycles features; EEVEE ignores some of them. Check with the engine you will use. [heur]

## 5. Repetition control

[phys] Linear blending of tiles reduces contrast in the blend zone (the mean is kept, the variance drops). That is why simple cross-fade tiling looks blurry in the seams.
[shader] Three practical approaches, from cheap to strong:
1. Mix two scales of the same texture (one large, one small, different rotation); [emp] this alone removes most visible grids.
2. Break periodicity with a low-frequency mask that modulates colour or roughness; the mask scale should be several times the tile size. [heur: factor is an assumption]
3. Per-tile random offset, rotation and mirror with a smooth blend; best for stochastic textures (grass, soil, concrete), poor for ordered patterns (bricks, planks, tiles) where randomising breaks the structure. [emp]
There is no single recipe; judge in a wide view at the reading distance. A plain tile is visible beyond a handful of repeats. [emp]

## 6. Scale across parts

Parts that touch must share scale unless the substance differs. A mismatch of grain size at an edge is visible even to casual viewers. Compare adjacent parts in one render.

## 7. Positive and negative

- Positive: planks with grain 1 to 2 mm across, ring spacing a few millimetres, and a low-frequency colour variation per plank.
- Negative: stone with a noise scale of 1000 that looks like static; wood with noise scale 2 that looks like marble.
- Negative: repeating a 1k texture across a 2 m wall at scale 1.

## 8. Micro detail, distance and visibility

[phys] Features thinner than a pixel at the viewing distance cannot be seen as shapes; they only change how light is scattered. [heur] Represent scratches, fine abrasion and smudges as small roughness variations (and faint anisotropy where the finish has direction), not as relief, unless the camera is close. Their size in the scale input must still follow the real size: a scratch field made at the wrong scale looks like cracks or hair.
[emp] Visibility depends on light and distance: they appear in hard or raking light and at close range. Judge them with the close, medium and normal views described in the workflow skill. Aliasing at distance (shimmer) means the pattern is finer than the sampling; lower its contrast or blend it into plain roughness variation with distance. [heur]
Keep the scale of imperfection masks independent of the base texture scale and of UV density where possible: object-space coordinates keep mark size consistent across parts. [heur]
