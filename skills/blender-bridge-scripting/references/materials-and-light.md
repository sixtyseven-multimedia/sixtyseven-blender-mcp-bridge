# Materials and light from a tested product render

Scene: glossy jukebox about 1.35 units tall, dark surroundings, Cycles, view transform Khronos PBR Neutral, 1024 by 1536, denoised, world color 0.006 0.0048 0.0042 at strength 1, bloom threshold 0.9 strength 0.28 size 0.45. Values are Principled inputs in linear color.

Labels: **observed** means seen in renders of this scene, **explanation** is standard shading behaviour, **assumption** is untested.

## Materials

- Polished chrome: base 0.92 0.89 0.84, metallic 1, roughness 0.13. Observed: a first version with base 0.82 0.78 0.72 and roughness 0.07 looked dark and hard. Explanation: a metal shows its surroundings, and a dark room gives it little to show.
- Dark chrome: base 0.35 0.33 0.3, metallic 1, roughness 0.18.
- Gold: base 0.85 0.52 0.14, metallic 1, roughness 0.18.
- Ruby gloss: base 0.55 0.004 0.002, metallic 0.35, roughness 0.14, coat 1 with coat roughness 0.03, emission 0.5 0.004 0 at 0.12. Observed: the faint emission kept red parts readable in shadow. Assumption: the metallic fraction is not needed with other lighting.
- Deep maroon lacquer: base 0.075 0.0012 0.002, metallic 0.25, roughness 0.22, coat 1 with 0.04.
- Black gloss: base 0.006 0.005 0.005, roughness 0.22, coat 0.5.
- Amber lamps: nearly black base, emission 1 0.43 0.07 at 0.95; hot spots 1 0.66 0.24 at 1.35; small stars 1 0.7 0.2 at 3.2. Observed: higher values washed out to white.
- Reflective floor: base 0.045 0.03 0.022, metallic 0.35, roughness 0.16, with matte dark grout lines, roughness 0.7.
- Thin window glass: base 0.9 0.85 0.7, roughness 0.02, alpha 0.035, specular level 1. Observed: alpha 0.07 looked hazy.

## View dependent diffuser

A glowing curved panel: black base, roughness 0.15, specular level 0.6, coat 1 with 0.03, emission strength 1.02. Emission color comes from a color ramp driven by Layer Weight Facing: 0 is 1 0.82 0.46, 0.22 is 1 0.66 0.24, 0.55 is 0.9 0.34 0.045, 1 is 0.42 0.08 0.004.

Observed: bright centre and deep orange rim, reading as a lit diffuser with depth. Explanation: Facing rises toward grazing angles. Set the ramp with edit_material_graph; a plain material update refuses to set a linked input.

## Fluted rotation bodies

Radius factor 1 plus amplitude times cosine: amplitude 0.055, 22 flutes, 176 segments for red column sections; amplitude 0.02, 32 flutes, 144 segments for chrome rings. Observed: flutes are what produced the vertical highlight stripes; a smooth cylinder looked plain.

## Light

All area lights aim at the object centre. Energies and sizes, rounded:

- Key, front left above: 15 W, 0.7 by 1.2, warm white.
- Fill, front right: 6 W, 0.35 by 1.8.
- Tall side strip left: 9 W, 0.18 by 1.8. Top bar: 9 W, 1.6 by 0.4.
- Two warm rims behind: 20 W and 13 W, 0.3 by 1.4.
- Large softboxes: front 10 W at 3.2 by 1.6, left 7 W at 2 by 0.9, right 6 W at 1.6 by 1.6.
- Low fills near the floor: 2 to 4 W, wide and very flat.

Observed: large panels gave chrome its broad bright areas, narrow tall strips gave vertical highlight lines. Observed: a point light inside the window showed as a blob; emissive inner lining replaced it. Explanation: a reflective surface shows the shape of each source.

## Camera

Distance 4.3 units, 18 degrees to the left of the front axis, height 0.98, target at half object height, level aim, focal length 36 times distance divided by 1.59 millimetres on a 36 millimetre sensor. Assumption: a slight angle and a long lens suit product views in general.

## Working order

Set world and floor, one large softbox, then check metal. Add strips for lines, rims for separation, emission last. Geometry gives highlights their shape, so judge form, material and light in the same render.
