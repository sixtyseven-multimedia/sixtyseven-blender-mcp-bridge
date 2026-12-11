# Dielectrics and coats

Principle: a non-metal has a colourless, weak reflection on top of a coloured diffuse body. Gloss comes from roughness and from added layers, not from tinting.

## 1. Anatomy of a non-metal

- [phys] Reflection at normal incidence is about (n-1)^2/(n+1)^2. For n = 1.5 that is 4 percent; water is about 2 percent; diamond about 17 percent. It grows toward grazing angles to almost full reflection.
- [shader] Principled BSDF: IOR sets this reflection (default 1.5). "Specular IOR Level" scales it at normal incidence: 0.5 is neutral, 0 removes the reflection, 1 doubles it. Use it to dampen or boost reflection on a texture, not to change the substance.
- [shader] Specular tint colours the reflection of non-metals at normal incidence only. [phys] Real non-metal reflection is white; use tint for art direction, sparingly.
- [emp] Base colour range for non-metals: see value anchors; avoid pure black and pure white.

## 2. Plastics, ceramics, rubber

| Substance | Roughness band [heur] | Base colour | Notes |
| --- | --- | --- | --- |
| Glossy plastic, glazed ceramic | about 0.05 to 0.25 | any, from the dye | sharp highlights; edge rim from Fresnel |
| Satin plastic | about 0.25 to 0.45 | any | broader highlights |
| Matte plastic, rubber, unglazed ceramic | about 0.5 to 0.9 | rubber dark, around 0.04 to 0.15 linear | little reflection |
| Soft-touch, textured | 0.4 to 0.7 plus fine bump | any | roughness variation at grain scale |
[emp] Rubber and soft-touch surfaces read as matte with very low reflection, so avoid adding specular boosts.
Index of refraction of common plastics lies between about 1.45 and 1.6 [phys]; keep 1.5 unless the substance is known.

## 3. Painted and lacquered surfaces: use a coat

[phys] Paint is layered: a pigmented base with a clear coat. Metallic paint adds metal flakes below the clear coat. A clear coat is a thin, smooth, glossy layer over a rougher or more textured base.
[shader] The Principled BSDF has a coat: weight (0 or 1 for a real coat), roughness, IOR, tint, and its own normal. Layer order in the model: base, thin film, coat, sheen on top; emission shines through below the coat. Do not fake a coat by lowering base roughness. [shader] Related models differ: the Disney model adds a separate clear lobe with a fixed index of 1.5 and a strength scale from 0 to 0.25 that does not reduce the base; Filament treats the coat as a binary layer (0 or 1) that attenuates the base by the coat's Fresnel. Blender's coat attenuates the layers below and is meant to be 0 or 1 for physically based materials. Do not carry strength values from one model to another.
[emp] Typical numbers: a clear coat is tens of micrometres thick; total automotive paint build is on the order of a tenth of a millimetre (patent-level sources, not a standard). The coat is so thin that it matters only through optics: gloss, depth, orange-peel waviness.
Steps [heur]:
1. Base: colour for the paint; roughness moderate (about 0.3 to 0.6 for the base layer under a coat).
2. Coat: weight 1, coat roughness low (about 0.02 to 0.1), coat IOR near 1.5 to 1.6 (OpenPBR's own default is 1.6; read Blender's default with `blender_get_shader_capabilities` and set it deliberately).
3. Orange peel: a very faint waviness, via the coat normal at medium scale, small strength.
4. Flakes (metallic paint): a high-frequency, sparse normal or roughness perturbation on the base layer, not on the coat; keep the effect subtle and visible only in raking or sunny light. [heur]
5. Wear: chips at edges as masks that expose the base.

## 4. Fabric and fuzzy surfaces

[shader] Sheen adds a soft, grazing-angle fuzz layer; use it for velvet, felt, dust and cloth. Sheen roughness controls the width; tint controls colour. [phys] Fuzz comes from fibres standing out of the surface; the effect is stronger at grazing angles.
[heur] Cloth: rough base (0.6 to 1.0), sheen 0.3 to 1, structure from normal and bump at thread scale; avoid specular boosts.

## 5. Wood, stone, leather

[emp] Natural materials are mostly rough dielectrics with variation across the surface. Finish decides gloss: a varnished wood has a coat; oiled wood has low coat roughness and moderate base roughness; raw wood is matte. Stone: polished stone has a glassy reflection with tinted depth (subsurface if translucent such as marble); rough stone is matte. Leather: mid roughness, fine bump, slight sheen.

## 6. Thin film

[shader] Thin film simulates interference (soap, oil, anodising). Only Cycles renders it. Thickness in nanometres, effect strongest roughly from 100 to 1000 nm; setting the film IOR equal to the base IOR removes the effect. [heur] Use for rainbow colours, not for ordinary metallic paint.

## 7. Positive and negative

- Positive: glossy lacquer with a pigmented base, coat weight 1, very low coat roughness, a faint orange-peel normal, edge chips as a mask.
- Negative: raising the base specular to "look wet".
- Negative: a single glossy slab with the same roughness on every zone.
- Negative: tinting a plastic's specular strongly toward the diffuse colour.
- Negative: sheen on hard plastics.

## 8. Checks

Preview on sphere (highlight shape and Fresnel rim), chamfered body (edge glints), curved panel (reflection stretch). Compare with the paint or plastic archetype.
