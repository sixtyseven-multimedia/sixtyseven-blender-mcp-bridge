---
name: textures-uv-and-mapping
description: Plan UV layouts, texture images, mapping and scale for Blender materials: projection choice, seams, texel density, colour spaces, normal map conventions, tiling control, procedural structure principles.
metadata:
  version: "0.1.0-draft"
---

# Textures, UV and mapping

A texture is only as good as its coordinates and its scale. Plan UVs before building the material, keep colour data and non-colour data apart, and judge scale against a real-world reference. This skill gives method and decision rules, not recipes. Tool schemas win over this text.

Claim labels: **[phys]** mathematical or physical fact, **[shader]** Blender behaviour or default, **[emp]** production experience, **[heur]** design heuristic. Treat [emp] and [heur] as starting points to test in a preview.

Use with `material-artist-workflow` (process and review), `shader-graph-construction` (how images and mapping enter a graph) and `pbr-material-science` (what the values mean).

## Where to read next

| Situation | Read |
| --- | --- |
| Choosing a projection, placing seams, fixing stretch or overlap | [UV strategy](references/uv-strategy.md) |
| Real-world size, mapping node, texture coordinates, repetition | [mapping and scale](references/mapping-and-scale.md) |
| Importing or generating images, colour spaces, normal maps, packing | [image textures](references/image-textures.md) |
| Wood, stone, fabric, rings, weave, grooves built from procedural noise | [procedural structure principles](references/procedural-principles.md) |

## Method

1. **Scale first.** State the real size of the surface and the real size of the smallest feature that must read (grain, weave, rivet). Everything else follows from those two numbers.
2. **Pick the source.** Procedural when the structure is stochastic and scale-free; image when the content is specific (a label, a baked normal map); hybrid for most real materials.
3. **UV plan.** Choose a projection per form class, mark seams in hidden or hard-edge places, set a consistent texel density. Read the UV analysis (`blender_manage_uv analyze`).
4. **Colour spaces.** Colour in sRGB, data in Non-Color; set through `blender_manage_images` with a role.
5. **Look.** Check with the UV test grid (`uv_test` in the material preview) and a size reference, then under a raking light for normal detail.
6. **Fix causes.** Stretch, repetition and seams come from coordinates, not from the shader.

## Core rules

- UV layouts are part of the model. A material that needs UVs cannot be reviewed on a mesh without them.
- One consistent texel density across neighbouring parts unless there is a reason (a hero part, a part never seen close). [heur]
- Never judge detail scale on a sphere only; use a flat or curved panel with a size reference.
- Do not scale a texture to hide repetition; vary the pattern at several scales. [emp]
- Normal maps need matching UVs and a matching convention. Check both before blaming the shader.
- Do not import files from outside the project; images are read only from the project texture folder through the tool. Do not assume network access.
- Masks and height are data: Non-Color.
- Mirrored UV islands and normal maps do not mix unless the map was made for it. [emp]

## Capability honesty

State what you cannot see: previews are small; UV stretch is measured only by the analysis, not by eye. Report which checks you ran and which you could not. Do not request new tools mid-task.

## Report format

Per zone: real-size assumptions, projection and seam plan, texel density, image roles and colour spaces, repetition handling, evidence (UV analysis numbers, grid and raking-light previews), open defects.
