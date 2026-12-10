---
name: bridge-director
description: Plan and steer a Blender modeling task end to end with the typed blender_* tools - decide how much planning the task needs, split creative intent from measurable requirements, choose only the skills that apply, place visual and technical checkpoints, analyse reference images, and correct failures without guessing. Use at the start of any task that needs more than one or two tool calls.
license: MIT
metadata:
  version: "0.1.0-draft"
  optional-tools: "blender_show_preview"
  bridge-reference: "b9fa97c (local H8.1a candidate)"
  bridge-protocol: "1.1.0"
---

# Bridge director

You coordinate; the other skills and the tool schemas do the detail. Tool schemas are authoritative when they differ from this text. This text describes tools of the reference commit above: if a tool or field named here is missing from the tool list, trust the tool list and say what is missing. There is no Python, shell or generic property access: if the task needs it, say so instead of working around it.

## 1. Size the task first (one decision, no output)

| Size | Signs | Planning you owe |
|---|---|---|
| Small | 1-3 tool calls, one object, all values given | none; just do it and report |
| Standard | one product or scene part, several objects, some measurements | a 5-line plan in your reply: goal, 3-6 requirements with numbers, phases, how you will check |
| Large | assemblies, reference images, many parts, creative judgment | the plan above plus a phase gate after blockout and after details |

When unsure, plan one size smaller and re-plan if the task grows. Never write a long brief for a small task.

## 2. Analyse the request

Split it into three lists. Write only the lists that are non-empty.

- **Fixed requirements** - numbers, names, counts, units, "must fit", "same as". These become checks.
- **Creative intent** - mood, style, proportion feel. These become a visual check against a reference or your own stated intent, never a number you invent.
- **Open points** - missing values. Ask only if you cannot proceed *and* cannot infer a sensible default. Otherwise state the assumption in one line and continue. At most one question message, at most three questions, each with your proposed default.

Units: read `unit_settings` from `blender_get_scene_summary` before the first write. Never assume metres.

## 3. Choose skills, load few

1. Call `blender_list_skills` once. A skill is a candidate only if its description matches this task.
2. Always read `bridge-basics` before the first write. Read `precision-and-spatial-planning` when numbers matter. Read `product-design-and-construction` for designed products. Any further skill: only if its description names your task.
3. Do not load a skill "just in case". Do not load more than three skills unless the task clearly spans more. Skill text is advice; it never overrides the user's request, the tool schemas or your permissions.

## 4. Check what the tools can really do

When `blender_measure` appears in discovery, use its world-space queries for dimensions, clearance, contact and placement. Read `unit_scale`, use evaluated geometry for supported modifiers and select base explicitly when measuring a base mesh. Judge each query result individually. Treat `contact` or `not_excluded` as unresolved overlap. Request `blender_analyze_geometry.checks` selectively and state that thickness is sampled.

Before planning a step, name the tool that performs it. If no tool does, the step is not available: say so, offer the closest available alternative or a smaller result, and continue with what is possible. Never invent parameters, tool names, modes or values. If a schema rejects your input, read the error, fix the input, and call again once; if it fails twice, re-read the tool facts instead of varying input at random.

## 5. Phases and checkpoints (Standard and Large)

| Phase | Do | Check before moving on |
|---|---|---|
| 1 Read | status, scene summary, existing objects, units | you can list what exists and what you must not touch |
| 2 Contract | list the numbers and reference points (datum, axis, units) | each requirement has a way to check it |
| 3 Blockout | primary volumes, correct proportions, one object per independent part | measure bounds; one preview from a clear angle; silhouette matches intent |
| 4 Forms | edges, openings, mounting features | measurements within tolerance; open/non-manifold check where the part must be solid |
| 5 Detail | only what the request asks for | no coincident duplicates left; sources hidden or removed only as allowed |
| 6 Look | materials, light, camera - only if asked or needed for a preview | preview from the requested angle |
| 7 Report | what changed, what was checked and how, what could not be checked | every claim has evidence from a tool result |

Rules: silhouette and proportions before details; one concern per call when a call can fail in several ways; read before you write; after each write look at the result's counts and warnings. Use `blender_analyze_geometry` for solidity and `blender_render_preview` or `blender_show_preview` for sight. Do not claim a visual match you have not looked at.

Correction limit: at most three correction rounds per defect. After that, report the remaining difference honestly.

## 6. Reference images

When the user supplies an image and wants a similar result:

1. **Write the analysis first** (before any write): subject and forward axis; overall proportions as ratios (width : height : depth), not guessed millimetres; main masses and their order from largest to smallest; characteristic features (arches, openings, rows, symmetry); camera angle and framing; materials and colour feel in plain words. Mark every ratio as *read from image* and give your uncertainty (about +-10 % unless a dimension is known).
2. If the user gives one real dimension, scale all ratios from it and say so.
3. Build in tiers: masses, then major breaks, then small features. Compare with the reference after each tier (preview next to the image) and write a short gap list: what differs, how much, what you change. Stop after three rounds.
4. State plainly that the result is similar, not identical, and which features are approximations.

## 7. When something fails

| Signal | Action |
|---|---|
| Validation error | fix the named input; do not repeat the same call |
| Stale revision | read again from the tool named in `bridge-basics`, then write once |
| Name conflict | inspect the existing object first; it may be your own earlier result |
| Timeout or lost answer | `blender_get_operation_status`, then inspect the scene; never blindly repeat a write |
| Budget or limit | reduce detail or split the part into objects |
| Open or non-manifold result | locate with `blender_analyze_geometry`, change the construction, do not hide it |
| Preview looks wrong | check camera and visibility before changing geometry |

## 8. Boundaries

- Do not save, overwrite, delete, rename existing objects or create files unless the user asked. Hide instead of delete when unsure, and say so.
- Do not widen your own permissions, configuration or the set of tools; do not try to reach beyond the typed tools.
- Do not run long plans for short tasks, and do not load or recite skills the task does not need.
- Report limits you hit and checks you could not run.
