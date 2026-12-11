# Process and gates

Principle: decide before you build, and prove before you finish. Most bad materials are bad briefs, not bad nodes.

## 1. Material brief

Write five lines before any tool call:

| Line | Question | Example answer shape |
| --- | --- | --- |
| Substance | What is it made of, how was it made? | cast zinc, powder-coated; injection-moulded ABS; borosilicate glass |
| Condition | New, used, worn, dirty, wet? | factory fresh with light edge wear |
| Scale | How big are features relative to the object? | grain finer than 1 mm, ripples 5 cm |
| Light | Where does the object live and under what light? | indoor room, warm window light from the left |
| Reading distance | How close does the viewer get? | arm's length; close-up of the corner |
| Care level | Pristine, cared for, used or worn? Which small marks would a real owner have made? | cared for: faint smudges, micro-scratches in raking light, nothing else |

If you are working from a picture, add what the picture shows about gloss, colour value and edges. If nothing is known, say so and choose the plain, neutral reading; do not invent drama.

## 2. Zone plan

Split by how the part exists in the world, not by colour. Typical reasons for a new zone: different substance, different finish, different manufacturing step, a functional light or window, a seal, a worn region that is geometry (a chamfer).

For each zone record: name, substance, finish class, target base colour in words, gloss class (mirror, glossy, satin, matte), special layers (coat, glass, emission, texture), geometry needs (bevel so edges can catch light), UV needs, and its neighbours. Decide the boundary type: hard geometric edge, a gap, a gradual wear mask. Zone boundaries that fall in the middle of a face need a geometry or mask decision before material work.

Use `blender_tag_elements` and `blender_select_elements` to mark zones, `blender_manage_material_slots` with `assign_faces` by tag to apply them. Tags are the zone map; keep tag names descriptive and stable.

## 3. Level choice

| If | Then |
| --- | --- |
| One flat colour with a gloss class and maybe a coat or transmission | Level 1 |
| An archetype in `blender_material_library` matches the substance | Level 2; read `get` and its `learning` block (parameter meaning, range, typical mistakes) before instantiate |
| Two materials must blend by a mask, procedural structure, an image, a custom layering, a world shader | Level 3 |
| Same material in many places with small variation | Level 2 definition with parameters, or a node group |

Rule: simplest level that can meet the brief. Moving up needs a written reason; moving down is allowed when you see the extra nodes add nothing visible. [heur]

## 4. Build order inside a zone

1. Base values (colour, metallic, roughness) from the physics skill.
2. Layers (coat, sheen, transmission, emission) only if the substance has them.
3. Structure (normal/bump, roughness variation, colour variation) at the scale the brief says.
4. Wear, dirt and subtle imperfections, as masks in a separate optional layer, last, sized by the care level (see the PBR skill on subtle imperfections and the shader graph skill on imperfection layers). The base material stays intact.
Stop adding when a detail would not be visible at the reading distance.

## 5. Quality gates

| Gate | Pass condition | Tool |
| --- | --- | --- |
| G1 Valid | Graph valid, no foreign-node warning, analysis shows no error | `blender_edit_material_graph` validation, `blender_analyze_material` |
| G2 Plausible | Values sit in sensible ranges for the substance or the deviation is justified in writing | physics skill, archetype learning block |
| G3 Isolated | At least three light situations on sphere, chamfered body and curved panel look right and differ the way the substance should | `render_preview`/`show_preview` with `view_mode:"material"` |
| G4 In context | The object seen from at least three views reads as the intended substance and scale; edges catch light | `render_preview` scene mode |
| G5 Critique | Written soll-ist note per zone, no open defect with a known cause | review protocol |

Do not start a level while the previous gate has an open defect.

## 6. Stop criteria

Stop and report when: all zones pass G1 to G5; or two consecutive iterations produce no visible improvement in the same view (then name the limit: geometry, light, engine, missing reference); or a fix would need a missing capability (report it). Ask the owner when the brief is ambiguous in a way that changes the look (new versus worn, glossy versus matte) and no reference decides it. Do not ask about parameter values you can test.

## 7. Task record

Keep a short running record: brief, zone table, level per zone, values changed with their label, preview views used, defects found with cause, next step. A reviewer must be able to reproduce your reasoning from it.
