# Failure catalog

Principle: every failure is a symptom, a cause and a test. Each entry gives a negative example (what goes wrong), a positive counterpart, and the check that separates them. Cases are generic object classes, never a specific product.

Format: **Symptom** (what the image shows) / **Cause** / **Test** (one change to confirm) / **Fix** / **Positive counterpart**.

## F1 Plastic-toy look
Symptom: every zone has the same soft sheen, edges are smooth and unmarked, nothing says how it was made.
Cause: one uniform roughness for all zones, no edge definition, colour with no value variation, no scale detail. [emp]
Test: render the sphere and the chamfered body; replace one zone's roughness with a subtle low-contrast variation.
Fix: give each zone a finish class, vary roughness at the real grain scale, make sure bevels catch light.
Positive: a painted housing, a polished trim and a rubber seal that differ clearly in gloss and edge behaviour.

## F2 CG chrome
Symptom: metal looks grey, black or like a flat grey gradient.
Cause: smooth metal reflects a uniform world. [phys] Also: metallic not 1, base colour too dark, or roughness slightly above zero with no highlights in the surround.
Test: switch to a gradient or backlit preset. If the metal comes alive, the material was fine.
Fix: richer surround, correct metal colour, plausible small roughness.
Positive: chrome showing bright panels, a dark horizon and a clear horizon line.

## F3 Overexposed or dead emission
Symptom: emissive zone is a white blob with no colour, or a flat colour with no sense of light.
Cause: strength too high for the exposure or display transform; no colour gradient or falloff; or the zone is only a bright surface in a bright room. [shader]
Test: lower exposure, then judge colour; render the dark-room preset.
Fix: strength in a sensible range for the scene exposure, colour kept saturated, optional real light for spill, falloff across the surface through a mask or Fresnel-style mix.
Positive: a lit panel with a visible colour at its centre, softer edges and a faint glow in the dark preset.

## F4 Glass as a milky alpha
Symptom: glass looks like a frosted plastic sheet or disappears.
Cause: alpha blending used instead of transmission; high roughness without intent; no contrast behind the glass. [shader]
Test: backlight preset; check engine render method and transmission settings.
Fix: use transmission with a proper IOR, thin-walled or volume as the part demands, absorption for tint, a roughness only for frosted glass.
Positive: clear glass showing a bent reflection and refraction of the background, with a faint edge tint.

## F5 Wrong normal map convention
Symptom: bumps look inverted, light seems to come from the wrong side on detail.
Cause: normal map made for the opposite green-channel convention, or colour space set to sRGB. [shader]
Test: flip the green channel handling; compare lit from opposite sides.
Fix: Non-Color data, correct convention, consistent for the whole set.
Positive: raised features lit from the key side, shadowed on the opposite.

## F6 Texture too large, too small, or repeating
Symptom: wood grain thick as fingers, rust patches like continents, or a visible grid of copies.
Cause: wrong scale against real size, UV density mismatched between parts, tiling not broken. [emp]
Test: `uv_test` overlay and a ruler object; compare to a real feature size.
Fix: scale to real size, consistent density, break repetition at several scales.
Positive: detail whose size reads correctly against a hand-sized reference.

## F7 UV stretching or visible seams
Symptom: stretched stripes on curves, hard lines where UV islands meet.
Cause: wrong projection, unrelaxed unwrap, seams placed on visible faces. [emp]
Test: UV analysis for stretch and the test grid on all views.
Fix: choose the projection by form class, move seams to hidden edges, relax and repack.
Positive: even checker squares everywhere that matters.

## F8 Z-fighting and thin-wall confusion
Symptom: flicker where surfaces nearly coincide; glass cube that looks like a block of liquid, or a sheet that looks too thick.
Cause: coplanar faces; volume transmission where a thin sheet was meant, or the reverse. [shader]
Test: offset the faces; toggle the thin-wall option.
Fix: geometry offset, correct thickness mode.
Positive: an edge you can read as one thin pane, or as a solid with depth.

## F9 Uniform dirt and wear
Symptom: wear applied as a flat layer, looks like a dirty filter.
Cause: mean values instead of masks. [emp]
Test: view the mask alone.
Fix: wear from geometry (edges, crevices) and noise with intent; lighter in open areas, heavier where hands touch.
Positive: scratches and edge shine that follow the geometry.

## F10 Everything is in range, nothing is right
Symptom: analysis passes, the render is dull.
Cause: ranges describe limits, not looks. No variation, wrong scale, wrong light, wrong geometry. [emp]
Test: compare with the archetype, change the light.
Fix: use the review protocol; fix the cause class, not the number.

## Generic task cases (no product reference)

| Case | What good looks like | Common trap |
| --- | --- | --- |
| Painted shell with coat | Colour from the base, clear glossy coat on top, edge highlights, subtle orange-peel at close range | Single glossy slab with no layering |
| Polished trim strip | Mirror-like with varied reflections, thin dark and light bands along its length | Flat grey strip |
| Glass cover | Thin pane with clear reflections and a slight edge tint | Milky alpha |
| Diffuser dome | Soft light passing through, no hard reflections, brighter centre when backlit | Opaque white dome |
| Etched rotary disc | Radial or concentric micro-structure that makes a sheen pattern with the light | Uniform black plastic |

## F11 Flawless CG surface
Symptom: every surface is perfectly clean and uniform; it looks rendered, not owned.
Cause: no local roughness variation, no touch marks, no tiny edge events; or the care level was never decided. [emp]
Test: switch on a small imperfection layer and compare side by side.
Fix: a faint, separate layer sized by the care level, placed by function.
Positive: a glossy surface with a barely visible smudge near the grip and slightly uneven highlights in a hard light.

## F12 Artificial ageing
Symptom: uniform dirt, repeated scratches, rust on stainless parts, noise that looks like a filter.
Cause: a texture applied evenly with no placement logic, no geometry-based masks, too high contrast. [emp]
Test: view the mask alone; check each mark's reason; compare amount 0 and 1.
Fix: masks from geometry, use zones and noise, lower amounts, vary parts, remove marks without a reason.
Positive: a few chips at corners that get knocked, scratches along the wiping direction on a flat, smudges only where hands go.
