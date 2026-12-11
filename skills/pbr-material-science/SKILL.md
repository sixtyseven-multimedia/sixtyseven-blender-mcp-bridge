---
name: pbr-material-science
description: Physically grounded material knowledge for Blender: metals versus dielectrics, Fresnel and IOR, roughness, coats and layers, glass and translucency, emission, with sourced value anchors and clear labels for physics, shader parameters, experience and heuristics.
metadata:
  version: "0.1.0-draft"
---

# PBR material science

Physically based does not mean physically exact. It means a few well-chosen parameters that behave sensibly under any light. This skill tells you which values are physics, which are conventions of the Blender shader models, which are production experience and which are design heuristics, so you can decide when to follow them and when to break them with evidence. It contains no per-object recipes. Tool schemas win over this text.

Claim labels: **[phys]** measured or derived physical property; **[shader]** parameter, default or convention of the Principled BSDF and related Blender nodes (modelled after OpenPBR); **[emp]** empirical production value, measured but tool-specific or source-dependent; **[heur]** design heuristic, a starting point you may beat with evidence.

Use with `material-artist-workflow` (process, review), `shader-graph-construction` (building) and `textures-uv-and-mapping` (scale, images).

## Where to read next

| Situation | Read |
| --- | --- |
| Metals: polished, brushed, oxidised, alloys, colour of reflections | [metals](references/metals.md) |
| Plastic, paint, ceramic, rubber, coat, flakes, fabric sheen | [dielectrics and coats](references/dielectrics-and-coats.md) |
| Glass, liquids, frosted or tinted transparency, diffusers, subsurface | [glass and translucency](references/glass-and-translucency.md) |
| Lit panels, lamps, screens, glow, spill, clipping | [emission and light sources](references/emission-and-light-sources.md) |
| Looking up a number, IOR, albedo range, roughness scale | [value anchors](references/value-anchors.md) |
| Weathered, organic, worn or natural materials; subtle imperfections on cared-for objects (micro-scratches, smudges, tiny chips, spot oxidation) | [organic and worn materials](references/organic-and-worn-materials.md) |

## Six rules

1. **Metalness is a switch, not a slider.** [shader] A surface is metal or non-metal. Intermediate values are for transitions on a texture or for mixed coverage (a thin film over metal, dirt on metal), not for a "slightly metallic" look. [emp] Rust and oxides are not metals.
2. **Roughness carries character.** [phys] Gloss depends on microscopic surface structure. [shader] Shading models of this family remap roughness perceptually (microfacet width is the square of the value, verified in the Disney paper and the Filament guide; not stated in the Blender manual), so the visible change is gradual across the scale. Vary it across a surface instead of using one number everywhere. [heur]
3. **Reflection of a non-metal is colourless and about four percent at normal incidence.** [phys] Colour of a non-metal comes from diffuse scattering, not from the reflection. [shader] Tinting the specular of a non-metal is an art direction, not physics.
4. **Metal colour is the reflection colour.** [phys] Metal reflection is tinted by the metal itself; the base colour of a metal is its normal-incidence reflectance, which is high (see value anchors).
5. **Layers, not hacks.** [shader] Use coat for a clear glossy top layer, sheen for fibre fuzz, transmission for glass, thin film for interference colours. Mixing shaders by constant weight to fake these gives wrong grazing-angle behaviour. [heur]
6. **Scale makes materials.** [emp] The same parameters look different at different physical sizes. A brushed metal is brushed at the millimetre scale; a rolled steel sheet is rough at a different scale.

## Choosing the model

| Substance | Model | Level |
| --- | --- | --- |
| Opaque non-metal (plastic, ceramic, rubber, wood, stone) | Principled, metallic 0 | 1 |
| Painted or lacquered non-metal | Principled with coat | 1 |
| Polished or brushed metal | Principled metallic 1, or the Metallic BSDF for edge-tint control or measured conductor data | 1 or 3 |
| Cloth, velvet, dust | Principled with sheen | 1 |
| Glass, clear plastic, liquid | Principled transmission, or the Glass BSDF | 1 or 3 |
| Diffuser, wax, skin, milk | Principled subsurface, or transmission with high roughness | 1 or 3 |
| Lit panel | Principled emission (or an Emission shader) | 1 or 3 |
| Mixed materials in one zone | Mask-driven mix | 3 |

Look at an archetype of the same family in `blender_material_library` before building from zero (Level 2).

## Using the numbers

Value anchors show typical ranges with sources. A value outside a range is a signal to look, not a defect. Each anchor states its label. If two sources disagree, the file says so; take the safer of the two and verify with a preview next to an archetype. Do not quote an anchor as if it were a standard.

## Capability honesty

Previews are limited; engine differences exist (EEVEE versus Cycles). Some effects (dispersion, anisotropy, thin film, random-walk subsurface) are Cycles-only [shader]. State which engine your judgement is based on. Do not claim a measured match; say "matched by eye to a typical range".

## Report format

Per zone: substance and model, key values with labels, the preview evidence, differences between engines if relevant, open uncertainty.
