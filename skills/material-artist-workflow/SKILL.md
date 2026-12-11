---
name: material-artist-workflow
description: Work like a professional material artist in Blender: brief, zone plan, level choice, build, isolated and in-context review under varied light, written soll-ist critique. Orchestrates the PBR, shader graph and texture skills.
metadata:
  version: "0.1.0-draft"
---

# Material artist workflow

A material that passes validation can still look wrong. Materials are judged by the image under light, not by the parameter list. This skill is a working method: it tells you how to decide, build, look, criticise and stop. It contains no per-object recipes. Tool schemas always win over this text; ask the tools (`blender_get_shader_capabilities`, `blender_material_library get`) for what is supported.

Companion skills: `pbr-material-science` (what values and structures are physically sensible), `shader-graph-construction` (how to build and debug graphs), `textures-uv-and-mapping` (images, UV, scale). Mechanics of selection, tags and revisions are in `bridge-basics`; geometry and visual verification in `visual-and-geometry-qa`.

Claim labels used in all four material skills: **[phys]** measured or physical property; **[shader]** parameter or default of Blender/OpenPBR style models; **[emp]** empirical production experience; **[heur]** design heuristic. Only [phys] is fact. A [heur] is a starting point you may beat with evidence from your own preview, never a requirement.

## Where to read next

| Situation | Read |
| --- | --- |
| Starting any material task, or splitting an object into material zones | [process and gates](references/process-and-gates.md) |
| Preview looks flat, dark, noisy, or you are unsure how to light a check | [look-dev and lighting](references/lookdev-and-lighting.md) |
| Judging an image, writing the critique, deciding whether to iterate | [review protocol](references/review-protocol.md) |
| The result looks like plastic, CG chrome, milky glass, too clean, or artificially aged, or repeats | [failure catalog](references/failure-catalog.md) |
| Using archetypes, ladders and comparison to calibrate your eye | [reference materials and calibration](references/reference-materials-and-calibration.md) |

Load only what the current decision needs. Read process before the first tool call of a task and the review protocol before calling anything finished.

## The loop

1. **Brief.** Write what the surface is made of, its condition, its scale, where it sits, what light it lives in. If a reference image exists, describe it in words; do not guess from the object name alone.
2. **Zones.** List material zones by function and by how a real maker produced them (cast, painted, polished, molded, woven). Plan boundaries and which zones share a material.
3. **Level choice.** Level 1 `blender_create_or_update_material` for a single plain material. Level 2 `blender_material_library` when a reference archetype is close; read its learning block first. Level 3 `blender_edit_material_graph` only when layers, masks, procedural structure or images are required. Go up a level only with a stated reason.
4. **Build small.** One zone, one material, base parameters first, structure second, detail last.
5. **Look.** Isolated preview first (`view_mode:"material"`, sphere, chamfered body, curved panel), then the real object in context. At least three light situations. Read the image before any number.
6. **Criticise.** Write a soll-ist note per zone (form, colour, gloss, scale, transitions, artefacts). Name the cause, not the symptom.
7. **Iterate or stop.** Fix the cause. Stop when the stop criteria in the process file are met or when two iterations bring no visible gain.

## Rules that do not bend

- The picture decides. Numbers (`blender_analyze_material`, image statistics) are plausibility anchors, never proof of good looks.
- Never judge a material under one light, one angle or one geometry. A mirror under a flat grey world is wrong by construction.
- Separate cause from taste. State what is physically implausible [phys], what is a parameter issue [shader], and what is simply a design choice [heur].
- Do not compensate a geometry or lighting problem with material values. Hard edges that look dead need a bevel or highlight, not roughness 0.
- Do not use alpha blending as glass, emission as a light source, or a huge normal strength as modelled detail.
- Keep the data tidy: one clear name per material, no orphan nodes, remove test materials you created.
- Read back every change (`blender_get_material`, `blender_get_material_graph`) and use revisions; on a conflict re-read, do not retry blindly.

## Honesty about limits

Report what you could not verify: images only available as previews, engine limits (for example glass in EEVEE), missing reference. Do not claim a physically measured match when you matched an archetype by eye. Do not request new tools mid-task; report a real gap once with its evidence.

## Report format

Per zone: intent (what it is, what it should look like), level and tools used, key values with their label ([phys]/[shader]/[emp]/[heur]), evidence (which previews, which lights), known deviations, next step. Keep facts and judgement separate.
