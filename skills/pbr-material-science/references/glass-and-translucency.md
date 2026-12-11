# Glass and translucency

Principle: glass is refraction, reflection and absorption of a volume. Transparency is not an alpha value.

## 1. What glass does

- [phys] Reflects about four percent at normal incidence and nearly everything at grazing angles. The rest passes through and bends (refraction) according to IOR.
- [phys] Tint comes from absorption inside the volume, following Beer-Lambert: absorption increases with distance travelled, so thick glass is more tinted than thin glass. A flat colour multiply is not the same thing.
- [phys] Typical IOR: air 1.00, water 1.33, ice 1.31, window glass 1.52, borosilicate 1.47 to 1.52, acrylic 1.49, polycarbonate 1.58 to 1.60, PET 1.58, diamond 2.42.

## 2. Setting it in Blender

[shader] Principled: transmission weight 1, base colour white to slightly tinted, roughness low, IOR set from the substance. Alternatively the Glass BSDF. Base colour is the transmission colour in the simple model.
[shader] Thin walled: a flat pane or shell behaves as a surface (no volume, no path inside); use thin-wall (Principled option; in EEVEE thickness 0 and slab mode). Volume: a solid body with an inside; the light travels through it and bends. Choosing wrongly gives a pane that looks like a block of liquid or a block that looks like a sheet.
[heur] Window panes, thin covers, bottles' labels: thin walled. Lenses, solid blocks, filled glasses: volume.
[shader] Frosted glass: raise roughness; refraction blurs. [emp] Smooth glass plus a roughness texture reads as etched glass.
[shader] Tinted glass: volume absorption (a Volume Absorption shader or the Principled volume option via a graph) with a density matched to the object's size; the tint should deepen with thickness. [heur] For thin panes, a very light flat tint is acceptable.

## 3. Engine behaviour

- [shader] EEVEE: the transmission model approximates one refraction layer; alpha-style render methods behave differently. "Dithered" is the deferred, raytracing-compatible method. "Blended" is forward, sorts per object only, and cannot raytrace. Use Dithered for physically plausible glass.
- [shader] EEVEE volume effects are camera-ray only; coloured shadows from tinted glass need Cycles or special settings.
- [shader] Cycles: full path tracing; caustics noisy; for clean shadows through thin glass a transparent shadow setting or a lighter shadow shader may be used. [heur] Judge final glass in Cycles; iterate in EEVEE.

## 4. Why glass fails

| Symptom | Cause |
| --- | --- |
| Glass vanishes | uniform surround, nothing to reflect or refract |
| Milky look | roughness high, or alpha blend used instead of transmission |
| Black glass | bounce limits too low, or opaque backing |
| Block looks hollow or fluid | thin-wall versus volume mismatch |
| Edges look flat | no Fresnel rim, geometry too sharp: bevel the pane edge |
Edges: real glass has a visible edge tint and glints at bevels; model a small bevel. [emp]

## 5. Translucent diffusers and subsurface

- [phys] Milk glass, wax, skin and leaves scatter light inside; light enters and exits at different points.
- [shader] Principled subsurface: weight (0 or 1), radius per colour channel, scale, method. Methods that trace paths inside the volume are Cycles-only and need closed meshes. EEVEE approximates.
- [shader] For a thin diffuser, a translucent BSDF or transmission with high roughness is cheaper and often enough.
- [heur] A diffuser dome in front of a light: back-light preset; it should glow softly, not show the lamp itself, and show no sharp reflections.

## 6. Liquids and coatings

Water: IOR 1.33; volume; thin films of water on a surface act as a coat with a low IOR. [heur] Wetness: darken base colour slightly, lower roughness, add a coat; do it as a mask.

## 7. Positive and negative

- Positive: window pane as thin-walled transmission, IOR 1.52, roughness near 0, a faint green tint in a thin slab by absorption, a small bevel, a gradient world behind it.
- Negative: alpha 0.3 on a white surface.
- Negative: tint by multiplying base colour to dark blue for a thick lens.
- Negative: glass in a grey void.

## 8. Checks

Backlight preset on sphere and chamfered body (refraction and Fresnel), curved panel (reflection distortion), Cycles cross-check for the final engine.
