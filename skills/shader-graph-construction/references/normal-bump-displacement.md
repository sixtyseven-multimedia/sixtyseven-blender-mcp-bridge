# Normal, bump and displacement

Principle: choose the cheapest tool that gives the visible effect at the reading distance. Surface detail comes in three kinds. Only one changes the geometry.

## 1. Choosing

| Need | Use | Why | Limit |
| --- | --- | --- | --- |
| Fine grain, brushing, leather pores, tiny scratches seen face-on | Bump from a height signal | Cheap; needs no tangent data | Does not change silhouettes; weak at strong grazing angles |
| Detail baked or authored as a normal map (rivets, panel lines, weave) | Normal map | Carries directional detail from an image | Needs correct UVs, convention and colour space |
| Large relief seen at the silhouette (carved grooves, coarse stone, deep ribs) | Real geometry (modelling) or displacement | Changes shape and shadows | Needs enough geometry or a displacement method that subdivides; costs render time |
| Both fine and coarse | Real geometry for coarse, bump or normal for fine | Each at its scale | Do not stack the same scale twice |

[heur] If the effect has to be seen in the silhouette, it is not a shader job.

## 2. Bump

- Inputs: a height signal (grey values, not colours), strength, distance. [shader]
- The height signal is data: use Non-Color or a procedural source.
- Strength and distance together set the apparent depth. Raise distance for large, deep features and strength for contrast; verify under a raking light, not face-on. [emp]
- Do not drive bump with a signal you already used as a normal map; combining the same detail twice double-counts it.

## 3. Normal map

- Image data: Non-Color; the tool `blender_manage_images` with a role of "normal" proposes this. [shader]
- Tangent-space maps need UVs. The UV layer name on the Normal Map node must exist on the object, or the result is wrong. `blender_analyze_material` checks this. [shader]
- Convention: maps made for other tools may have the green channel inverted. Blender expects one convention; if bumps look inverted or lighting seems to come from the wrong side on detail, flip the green channel. [shader] Test with a light from two opposite sides.
- Mirrored UV islands change tangent handedness; use the UV analysis and avoid mirrored islands under a normal map unless the mesh and map were made for it. [emp]
- Strength 1 is the nominal value; above 1 exaggerates, below 1 flattens. Do not use strength to repair a wrong convention.

## 4. Combining bump and normal

Chain order: the normal map output feeds the normal input of the bump node, so fine bump detail sits on top of the baked normal. [shader] The chain's final normal feeds the shader's normal input (and coat normal for a coat layer, if separate). A wrong order or a missing link makes the second detail disappear.

## 5. Displacement

- Needs a method on the material (bump only, displacement only, or both) and an engine that supports it; the tool exposes this setting through `blender_manage_materials` set_settings and `blender_get_shader_capabilities`. [shader]
- True displacement needs geometry density that can carry the detail. Dense geometry or adaptive subdivision is required; the bridge does not subdivide for you.
- Use a displacement node with a height signal, midlevel and scale; set the midlevel so that flat regions do not shift the whole surface. [shader]
- Combined bump and displacement keeps small detail cheap and coarse detail real. [emp]
- Preview in Cycles when judging displacement. [shader]

## 6. Positive and negative

- Positive: a brushed metal panel with an anisotropic highlight, a bump along one direction at a scale matching real brush marks, and a faint roughness variation.
- Negative: a coin-sized emboss created by a normal map at strength 5; the silhouette stays flat and looks fake. Model it.
- Negative: a normal map set to sRGB: soft, tinted, wrong lighting. Set Non-Color.

## 7. Checks

1. Raking light preview from two sides.
2. `blender_analyze_material` for colour space, UV and double-bump findings.
3. Look at the silhouette: is the shape change real, or only shading?
