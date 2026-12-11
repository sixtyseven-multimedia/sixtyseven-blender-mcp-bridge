# Emission and light sources

Principle: emission makes a surface appear bright; whether it also lights the scene depends on the engine and its settings. Brightness is judged through exposure and the display transform.

## 1. What emission is

- [shader] Emission colour times strength is added to the surface. On a mesh, strength is in watts per square metre of emitted radiance in the render model; strength 1.0 with a colour reproduces that colour exactly on screen (a "shadeless" look) before the view transform.
- [shader] In the layered Principled model, emission shines through below the coat and sheen layers.
- [phys] Real sources are measured in luminance (candela per square metre, "nits"). Blender's strength is a render-scale value, not a calibrated luminance. [heur] Calibrate by comparing to a mid-grey reference in the same frame rather than by converting units.
- [emp] A typical scene-linear value for a display white is about 1; lit panels in a room look like a few; bright lamps and the sun are far higher. These are working conventions, not standards.

## 2. Emission versus a light

[shader] Cycles can sample emissive meshes as lights (an option controls this); EEVEE treats emission as a bright surface unless an emission-as-light setting is on. If the zone must light its neighbours reliably in both engines, add a light object or confirm the setting. Report which one you used. [heur]
Spill from emission is also what leaks colour into adjacent zones. Check neighbouring zones for unintended glow; keep the emissive zone's boundary clean.

## 3. Strength by reading distance [heur]

| Situation | Starting strength | What to look for |
| --- | --- | --- |
| Indicator or panel seen in a lit room | about 1 to 5 | colour clearly visible, not white |
| Lit panel in a dark room | about 3 to 20 | glow visible, lightly lights surroundings (needs a real light for strong spill) |
| Bright lamp surface | about 20 and more | white centre is acceptable at the core only |
Adjust with exposure first. If the colour burns to white across the whole zone, lower strength or exposure; if it looks like dull paint, raise it.

## 4. Colour

[shader] Display transforms desaturate strongly exposed colours. A saturated red at high strength drifts toward white. Keep emission colour saturated and lower strength before changing hue. [emp] Blackbody or temperature-based colours look natural for lamps; use a blackbody node for a temperature rather than guessing RGB. [heur]

## 5. Falloff and shape

Real lit panels are brighter in the middle and softer at edges; diffuser surfaces show a gradient. [heur] Drive strength by a mask: a radial or edge falloff, a Fresnel-style rim for glass, a texture for LEDs. Emissive text and symbols have crisp edges; a soft glow around them comes from bloom in a compositor or a separate soft mask, not from the emission itself (bloom is not part of the material).

## 6. Positive and negative

- Positive: a lit panel with a saturated amber colour at strength about 4, a soft radial falloff, visible glow in the dark-room preset, a real area light placed behind it for spill, edges clean.
- Negative: strength 100 on a pure colour: white blob.
- Negative: emissive white for a "light"; the object has no effect on shadows.
- Negative: emissive zone touching another zone with the same mask: bleed.

## 7. Checks

Dark-room preset with emissive source, then the studio preset to confirm the zone also works as a surface. Compare luminance with a mid-grey card in frame. Use `blender_configure_render` to read the view transform and exposure; judge with one transform. In the dark-room preset check bloom is not assumed.
