# Look-dev and lighting

Principle: a material is a response to light. What you see is material times light times geometry times display transform. Fix the three others while you judge the first.

## 1. What each preview geometry tells you

| Geometry | It shows well | It hides | Use it to decide |
| --- | --- | --- | --- |
| Sphere | Full range of angles at once: how gloss falls off, Fresnel rim, highlight shape, colour at grazing angle | Edges, flat-panel behaviour, texture scale on flats | Roughness, IOR/specular level, metal colour, coat strength |
| Chamfered body | Edge highlights, how a bevel catches light, flat versus rounded reflection, panel contrast | Pole behaviour, long gradients | Whether edges read as a real finish; flat-panel reflections; zone contrast |
| Curved panel | Reflection stretching along a curve, long soft gradients, texture scale across a surface, UV stretch (with `uv_test`) | Sharp edge behaviour | Anisotropy, brushed look, normal detail scale, tiling |
| Plane, cylinder, torus | Simple cases for texture and mapping checks | Everything else | Mapping direction, seams, repetition |

[heur] Use the sphere for the first gloss decision, the chamfered body for the second, the curved panel for scale and structure, and the real object last. Do not let a good sphere end the review.

## 2. Light situations (minimum three)

| Situation | Purpose | Failure it exposes |
| --- | --- | --- |
| Neutral studio (soft overhead plus fill) | Baseline colour and gloss | Wrong colour value, too flat or too glossy |
| Hard key with a dark surround | Specular shape and roughness | Roughness too low or high; missing coat; sparkle noise |
| Backlight or rim | Transmission, translucency, Fresnel at grazing angles | Glass looks opaque; diffuser looks solid; edge lacks rim |
| Dark room with emissive source (only for emissive zones) | Emission strength, bleed, glare | Overbright emission; no falloff; light leaking onto neighbours |

Use the preset names offered by the preview tool; they are fixed, comparable, and generic. Compare the same material across situations in a contact sheet rather than in separate calls when possible.

## 3. Surround matters more than the material

[phys] A smooth metal or glass surface shows its surroundings. With an empty uniform world it can only look grey or black. Mirror-like materials need something to reflect: a gradient world, bright panels, a dark horizon, varied tones at different angles. This is why chrome in a flat studio looks like "CG grey" and why glass disappears without contrast behind it.

Practice: if a smooth material looks wrong, first change the surround (world shader through `blender_edit_material_graph` with `target_kind:"world"`, or a different preview light preset), then the material. [heur]

## 4. Exposure and display transform

- The view transform is part of the look. Switching it changes saturation and highlight rolloff. Pick one for a task and keep it; do not change it to rescue a material. Use `blender_configure_render` to read and set it.
- [shader] Blender defaults to a filmic-style transform (AgX in current versions) that compresses highlights; a plain "Standard" transform shows values more literally and clips earlier. For checking base colour and plausibility the literal transform is easier to reason about; for final looks follow the owner's request. [heur]
- Keep a mid-grey reference in the frame when judging brightness. [emp] A neutral mid-grey card and a chrome sphere are the standard look-dev references in production: grey shows exposure and colour cast, chrome shows the lighting environment.
- Exposure is for judging, not for repair. If a base colour only looks right at exposure +2, the colour is wrong.
- Never trust a dark thumbnail: raise exposure in the preview (`exposure_ev`) before deciding a colour is too dark; judge highlight clipping at the lowest exposure.

## 5. Engine and artefacts

- EEVEE is quick for iteration; Cycles is the check for glass, caustics-like effects, subsurface and layered coats. [shader] Differences between the engines are normal. Decide which engine the final image uses and judge with that one; use the other for a cross-check.
- Noise in a low-sample preview is not a material defect. Raise samples or the quality setting before concluding anything about sparkle, flakes or roughness.
- Light bleeding, black pixels around glass or missing transparency usually come from engine settings (render method, bounce limits), not from node values. Check `blender_get_shader_capabilities` and `blender_configure_render` first.

## 6. Emission in a lit scene

[shader] An emissive surface is a bright material, not automatically a light. In some engine settings it lights nearby surfaces and in others it does not. If a zone must illuminate its surroundings, use a real light object or confirm the engine setting; do not raise emission strength to compensate. See the PBR skill for sensible emission ranges.

## 7. Geometry and light together

Material problems that are really geometry or light problems:
- Edges that look dead: no bevel, so no highlight. Fix geometry first.
- Large flat panel looks uniform: it reflects a uniform world. Add a gradient or a subtle surface variation.
- Dark crevices that look dirty by accident: ambient occlusion from tight gaps; widen the gap or accept it as shading.
- Shading artefacts across flat faces: normals, not materials (see hard-surface-modeling and the geometry QA skill).

## 8. Seeing subtle imperfections

[phys] Micro-scratches, smudges and fine roughness variation are shown by contrast in the specular response, not by body colour. Soft overhead light hides them; a hard key and raking angles reveal them. [heur] Review such a layer in three steps: close view with a hard key light, medium view with the studio light, and the normal distance. At the normal distance the layer should add believability without a visible pattern; at the close view it should show clearly. Compare the layer at amount 0 and at the chosen amount in the same view. If a mark is visible only at one extreme angle, that may be right for a cared-for object. If it is visible everywhere equally, it is too strong.
