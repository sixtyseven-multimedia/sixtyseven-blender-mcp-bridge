# Procedural structure principles

Principle: procedural materials are structure hierarchies, not noise lookups. Describe the structure of the real material, build it in layers, and verify it at the reading distance. These are principles with parameter spans, not recipes for specific objects.

## 1. Noise vocabulary

[phys] Gradient noise (Perlin type) gives smooth, band-limited variation. Summing octaves with halved scale and amplitude gives fractal detail. Cellular noise (Worley type) assigns each point its distance to the nearest feature point (F1) or the second nearest (F2). F2 minus F1 highlights cell boundaries and is the basis of cracks, plates and crusts; F1 gives rounded cell bumps.
[heur] Choose by structure: smooth stains and clouds from gradient noise; plates, cracks, pebbles from cellular noise; directional fibre from a stretched noise; rings from distance functions or wave patterns.

## 2. Structure hierarchy

Build in order: macro (colour zoning, large shape), meso (grain, planks, large pores), micro (fine roughness). [emp] Each scale has its own coordinates and amplitude; keep amplitude falling with scale. Use a different seed or offset per scale.

## 3. Wood (principle)

[phys] Growth rings are concentric around the trunk axis; early and late wood differ in density. The visible pattern depends on the cutting plane: end grain shows circles, longitudinal cuts show stripes and cathedral shapes.
[heur] Build: distance from an axis, distorted by low-frequency noise, repeated with a saw or fract function for rings; add fibre as strongly stretched noise along the axis; add pores as short elongated cellular marks; vary colour between rings; place the axis off-centre per plank so planks differ. Roughness follows the rings subtly.
Check: planks at several cut positions, a close-up and a wide view; rings must have believable spacing against a real plank width.

## 4. Stone and concrete (principle)

[heur] Macro colour from low-frequency noise, grain from multi-scale noise, cracks or veins from cellular edge or ridged noise, pores as small dark dots with slightly higher roughness. Avoid uniform noise; real stone varies in value across areas.
Check: raking light for relief; wide view for repetition.

## 5. Fabric (principle)

[phys] Woven cloth is a crossing of warp and weft threads; the pattern is periodic with a thread-scale period; threads are anisotropic fibres.
[heur] Build: two stripe patterns crossing (warp, weft) with alternation per thread, fibre noise along the thread direction, sheen layer for fuzz, roughness slightly high. Use a normal or bump for the weave at thread scale, keep scale tied to real thread width (a fraction of a millimetre to about a millimetre for fine cloth).
Check: close-up with raking light; sheen in the backlight preset.

## 6. Grooves and radial structure (principle)

[heur] Concentric or radial patterns (vinyl-like discs, lathe-turned surfaces, brushed rings) use polar coordinates or distance from a centre as the pattern input; the groove depth is small and the optical effect is anisotropic reflection (a sheen band that follows the rotation), not a visible relief. Drive roughness and anisotropy more than bump. Match the tangent direction to the grooves. Cycles shows the effect better than EEVEE. [shader]

## 7. Wear and dirt

Masks from geometry (edges), noise (breakup) and texture (stains). [emp] Wear is concentrated where hands and friction act and where paint is thin: edges, corners, areas near handles. Dirt is concentrated in crevices and low areas. A uniform overlay reads as a filter.

## 8. Checks

- View the mask alone.
- Compare to a real size reference.
- Wide view for repetition, close view for structure, raking light for relief.
- Compare with an archetype of the same family for gloss and value.

## 9. Positive and negative

- Positive: planks with per-plank axis offset, ring spacing a few millimetres, subtle colour shift, fibre streaks, a pore pattern that follows the grain.
- Negative: a single noise texture colour-mapped brown; "wood" without direction or rings.
- Negative: a wear mask applied to all edges equally, including hidden ones.

## 10. Small imperfections as procedural structure

[heur] Scratches: thin, oriented lines of slightly higher roughness, clustered in short strokes along the direction of use; build with a strongly stretched noise or cell-edge pattern, rotated to the use direction, with low contrast and a scale in the millimetre range. Fingerprints and smudges: soft, blob-like variations at the scale of a finger (about a centimetre), irregular edges, very low strength; ridge detail only for close views and only as a faint pattern. Chips: small irregular shapes at edges and corners, from thresholded noise multiplied by an edge mask. Oxidation spots: sparse, from thresholded noise on edge and crevice masks, only on oxidising substances. Always multiply by a placement mask (geometry, zone tag or attribute) and a single amount control. See the shader graph skill for the layer construction.
