# Metals

Principle: a metal reflects with its own colour at almost all angles. What looks "metal" is a high, tinted reflectance plus a convincing surround. Everything else is surface finish.

## 1. What changes between metals

- [phys] The reflectance at normal incidence (F0) differs per metal and per wavelength. Silver and aluminium reflect nearly white. Gold and copper absorb blue and reflect warm. Titanium, chromium and nickel are darker and greyer.
- [phys] Reflectance rises toward grazing angles for every surface and reaches white. In a plain model that is built into the Fresnel term. [shader] The Principled BSDF and the Metallic BSDF both handle it; the Metallic BSDF gives artistic control of the edge colour ("F82 tint": colour at 82 degrees) or physical n and k (complex index of refraction) per channel.
- [phys] A metal is not a diffuse surface: it has no diffuse colour, only reflection (and absorption).

## 2. Setting base colour of a metal

[shader] In the Principled BSDF with metallic 1, base colour is the normal-incidence reflectance. Use values from the table below, not a picked colour from a photo. A photograph includes lighting; do not copy its colours.
[heur] Start from the typical value, then adjust only by a few percent. Do not darken a metal base colour below the rough range of the substance to make it look "dirty"; make dirt a mask over the metal (dielectric layer) instead.

Typical normal-incidence reflectance (linear RGB, rounded; sources: measured data compiled in several reference tables; see value anchors for sources and for how they disagree) [emp]:

| Metal | Typical F0 (R, G, B) | Reading |
| --- | --- | --- |
| Silver | 0.97 to 0.99, 0.96 to 0.98, 0.92 to 0.97 | nearly white, slight warmth |
| Aluminium | 0.91 to 0.92, 0.92, 0.92 | neutral bright |
| Gold | 1.0, 0.71 to 0.77, 0.31 to 0.34 | saturated warm |
| Copper | 0.93 to 1.0, 0.62 to 0.65, 0.52 to 0.54 | warm, less saturated than gold |
| Titanium | 0.44 to 0.54, 0.40 to 0.50, 0.36 to 0.45 | dark grey with warmth |
| Nickel | 0.66 to 0.70, 0.61 to 0.64, 0.53 to 0.56 | mid grey, warm |
| Chromium | 0.55 to 0.65, 0.56 to 0.69, 0.55 to 0.70 | grey, sources disagree on tint |
| Iron / steel | 0.53 to 0.90 (sources disagree strongly) | use a mid to bright grey with slight warmth; verify by eye |
| Platinum | 0.67 to 0.96 (sources disagree strongly) | bright neutral to slightly warm |
| Brass | about 0.91 to 0.96, 0.78 to 0.79, 0.31 to 0.42 | yellow; alloy composition changes it |

Comparability: the table uses only linear-RGB sources (an F0 table made for a metallic F0-plus-edge-tint model, a compiled shading-guide table, and a measured-data aggregator). Some guides publish metal colours as display-encoded (sRGB) base-colour swatches; those must be converted to linear before comparing, and they are artistic base colours of that engine's own model, not a measured F0. Brass is the exception that mixes a converted swatch with the aggregator. The sources also convert spectral data to RGB differently, which is one reason iron, platinum and chromium differ. [emp]
[phys] Real values vary with alloy, oxide layer and wavelength; the table is a typical band. Iron, platinum and chromium differ most between sources: treat them as unresolved. [heur] If a substance matters, compare your render against the archetype of the nearest metal and adjust by eye.

## 3. Roughness and finish

| Finish | Roughness band [heur] | Notes |
| --- | --- | --- |
| Mirror polish, chrome plating | about 0.02 to 0.1 | needs a rich surround; micro-scratches add subtle breakup |
| Polished metal in use | about 0.1 to 0.25 | soft but clear reflections |
| Satin, brushed | about 0.25 to 0.5, with direction | anisotropic highlight; [shader] anisotropy is Cycles only |
| Bead-blasted, cast, sanded | about 0.5 to 0.8 | broad soft highlight |
| Rough oxidised or sand-cast | about 0.7 to 1.0 | little reflection |
These bands are design starting points, not measured values. [shader] The scale is perceptual: halving the value does not halve the blur.
[heur] Add a faint roughness variation at the scale of the finish (a few percent amplitude), never a perfectly uniform number, except for a deliberately ideal polish.

## 4. Anisotropy

[phys] Brushing aligns micro-grooves; reflection stretches perpendicular to them. [shader] Anisotropic roughness is a Cycles feature; the rotation sets the grooves' direction and may be offset by a quarter turn relative to other Blender nodes. Drive direction with the tangent. [heur] Check with a preview: highlight stretched across the brushing.

## 5. Ageing and finish layers

- Oxide, rust, dust and paint are non-metal layers on top of metal. [heur] Build them as masks: metallic drops to 0 in masked areas, base colour changes, roughness rises.
- Anodised or lacquered metal: metal base with a coat (clear glossy layer). [shader] Coat roughness and the coat's own normal can be set.
- Patina follows geometry and moisture; apply masks, not uniform tints. [emp]

## 6. Positive and negative

- Positive: aluminium with metallic 1, base 0.91 grey, roughness 0.3 with a faint noise variation and a gradient surround.
- Negative: chrome in an empty grey room: it reads as grey plastic. Fix the surround.
- Negative: gold made by tinting a dielectric yellow.
- Negative: metallic 0.5 for "a bit metallic".
- Negative: dirt made by lowering base colour and metallic uniformly.

## 7. Checks

1. Preview on sphere, chamfered body, curved panel.
2. Gradient or backlit light preset: do reflections show variety?
3. `blender_analyze_material`: metallic intermediate values and base colour range.
4. Compare with the nearest archetype side by side.
