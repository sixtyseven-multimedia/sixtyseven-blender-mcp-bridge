---
name: shader-graph-construction
description: Plan, build, validate and debug Blender shader graphs through the bridge: zone and layer planning, patch method, layering and masks, bump versus normal versus displacement chains, node groups, tool contract habits.
metadata:
  version: "0.1.0-draft"
---

# Shader graph construction

A graph is a plan written in nodes. Good graphs are small, named, layered, and checked after every patch. This skill covers method, not recipes. Tool schemas win over this text. Claim labels: **[phys]** physical, **[shader]** Blender shader behaviour or default, **[emp]** production experience, **[heur]** design heuristic.

Use with `material-artist-workflow` (process, review) and `pbr-material-science` (values). Image and UV questions are in `textures-uv-and-mapping`.

## Where to read next

| Situation | Read |
| --- | --- |
| Planning a layered or masked material, choosing a layering approach | [planning and patterns](references/planning-and-patterns.md) |
| Adding surface detail: bump, normal map, real displacement | [normal, bump, displacement](references/normal-bump-displacement.md) |
| Reusing structure, node groups, library definitions | [groups and reuse](references/groups-and-reuse.md) |
| Subtle wear, scratches, smudges, chips or ageing as an optional layer | [imperfection layers](references/imperfection-layers.md) |
| An error, a rollback, a bad look you cannot explain, engine differences | [debugging and validation](references/debugging-and-validation.md) |
| Field names, limits, idempotency habits for the tools | [tool contract notes](references/tool-contract-notes.md) |

## Method: plan, patch, validate, read back, analyse

1. **Plan** on paper: zones, layers per zone, masks, inputs from textures or coordinates, outputs. Write a node list with names and types before any tool call.
2. **Read** the current state with `blender_get_material_graph` (`tree_kind` material, node_group or world) and note `graph_revision`. Check `blender_get_shader_capabilities` for supported node types.
3. **Dry run** with `blender_edit_material_graph` and `validate_only:true` for any patch with more than a few ops, or when links replace existing ones.
4. **Patch** in small, ordered batches: add nodes, set values, link, then structure. One purpose per patch so a rollback loses little. Bind `expected_revision`.
5. **Read back** and compare with the plan. Do not trust the request echo.
6. **Analyse** with `blender_analyze_material`; fix every error, read every warning.
7. **Look**: preview as in the workflow skill. A valid graph is not a good material.

## Core rules

- Address sockets by `identifier`, never by display name. Some nodes (mix nodes) have several sockets with the same name. [shader]
- Give every node an explicit unique name from your plan. Do not rely on automatic names or suffixes.
- Prefer the simplest graph that meets the brief. Every node needs a visible job. [heur]
- Use the Principled BSDF layers (coat, sheen, subsurface, transmission, thin film) before building a custom layer stack. Build a custom stack only if the Principled model cannot express the substance. [heur]
- Masks are the way to put different things in different places; mean values are not. Make masks from geometry, texture, noise or vertex data; look at the mask alone.
- Keep colour data and non-colour data apart: colour textures in sRGB, data textures (roughness, normal, height, masks) as Non-Color.
- One output node for the target, one path from each zone to it.
- Do not edit foreign nodes the tool cannot represent; the tool will refuse (`UNSUPPORTED_NODES_PRESENT`). Report them.
- Do not build Script nodes or rely on features outside the supported list.

## Choosing the level

Level 1 (`blender_create_or_update_material`) covers one Principled material with its layers. Level 2 (`blender_material_library`) instantiates a parametrised archetype and keeps parameters visible. Level 3 (`blender_edit_material_graph`) is for masks, structure, images, groups, worlds. Moving up is a decision, not a habit; see the workflow skill.

## Report format

Graph intent per zone, node list with roles, tools and revisions, validation and analysis outcome, preview evidence, known issues.
