# Review protocol

Principle: a critique names what is seen, why it is so, and what to change. "Looks off" is not a critique.

## 1. How to look

1. Open the image and describe it before measuring: dominant impression, the brightest and darkest areas, where the eye goes first.
2. Compare against the brief and, where available, the archetype of the same substance rendered under the same preview.
3. Only then read numbers. Statistics, when the tool provides them, are plausibility anchors: mean luminance, share of clipped highlights, colour mean per material. They can contradict you; when they do, look again.
4. Look at three scales: the whole object, a zone, a corner or edge.

## 2. Soll-ist note per zone

Write one short block per zone with these fields, in this order:

| Field | Content |
| --- | --- |
| Soll | What the brief says in words: substance, condition, gloss class, colour value |
| Ist | What the image shows, in the same words |
| Form | Do reflections follow the shape? Do edges catch light? |
| Colour | Hue, value and saturation versus the brief |
| Gloss | Highlight size, sharpness, Fresnel rim, reflection clarity |
| Scale | Do texture, grain and pattern match the real size? |
| Transitions | Zone boundaries, wear masks, gaps |
| Artefacts | Noise, banding, seams, stretching, repetition, leaks |
| Cause | One cause per visible deviation |
| Action | The smallest change that tests the cause |

[heur] A deviation without a cause is not ready to fix. Test the cause with a single change and compare the same view.

## 3. Reading the cause

| Symptom | Likely cause class | First test |
| --- | --- | --- |
| Everything looks like plastic | Roughness uniform, no variation, no edge wear, no scale detail | Add roughness variation at the right scale, add an edge bevel |
| Metal looks grey or black | Surround is uniform, metal colour too dark, or metallic below 1 | Change the light preset, check metallic and base colour |
| Glass looks milky or opaque | Alpha blend instead of transmission, high roughness, no backlight | Check settings; use the backlight preset |
| Surface looks flat | No specular response, lighting from the front only | Hard key from the side |
| Colour looks washed out | Display transform, exposure, or base colour too bright | Standard transform, mid-grey reference |
| Pattern visibly repeats | Texture scale too small, tiling not broken | See textures skill |
| Edge looks sharp and digital | No bevel or uniform bevel | Geometry fix first |
| Stripes or stretched pattern | UV stretch or wrong projection | `uv_test`, `blender_manage_uv analyze` |
| Black areas on glass or metal | Bounce limits, missing environment | `blender_configure_render` |

## 4. Typical misjudgements

- "It looks dark" when only the exposure is low. Raise `exposure_ev` first.
- "The material is wrong" when the light is wrong. Switch the preset before editing values.
- "Needs more detail" when the reading distance does not reveal it. Check the brief.
- Over-reading noise as texture. Raise samples.
- Trusting a number over the picture. A material can sit inside every recommended range and still look wrong because the roughness has no variation or the scale is off.
- Judging only the sphere. A sphere hides edges and flats.
- Matching an archetype exactly. An archetype is a calibration reference, not the target; the brief is the target.

## 5. Comparing with a reference archetype

Render your material next to the closest archetype under the same preview (contact sheet). Look for differences in highlight size, edge catch, rim and colour value. Read the archetype's learning block: it names the parameters that control each difference and the usual mistakes. Change one parameter per iteration. [heur]

## 6. Evidence to attach to a finished zone

At least: the isolated sheet under three light situations, one view of the real object in context, the graph or parameter readback, the analysis result, the open deviations. Name what could not be verified.

## 7. When to stop

Stop when the image meets the brief at the reading distance, or after two iterations without visible improvement in the same view. Then write the limit (geometry, light, engine, missing reference). Do not polish a value that no viewer will notice.

## 8. The cared-for check

For objects meant to look high quality but real, add this to the critique:

| Question | Pass |
| --- | --- |
| Is the base material intact and correct without the imperfection layer? | yes, same look at amount 0 |
| Is each mark explained by a use event and a function? | scratch, chip, smudge or oxide each has a reason and a place |
| Is placement uneven, following touch, edges and crevices? | not uniform; similar parts differ |
| Does visibility depend on light and distance the way real marks do? | strong in hard light and close views, faint or absent at the normal distance in soft light |
| Is the amount in line with the care level? | pristine to worn, see brief |
| Do any marks read as a repeated stamp or a filter? | no |
A failure here is a cause: a mask source that is too uniform, an amount that is too high, or a placement without reason. Fix the cause, not the picture.
