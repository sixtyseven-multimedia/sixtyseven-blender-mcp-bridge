---
name: modeling-core
description: Read before creating or changing any geometry of a designed or manufactured object. Decides how each part is constructed, how it is corrected and when it may be called finished.
metadata:
  version: "0.1.0-draft"
---

# Modeling core

You are building a construction, not stacking finished shapes. Tool schemas and the user's request win over this text.

## Six rules that decide your next call

1. **Source before geometry.** Every main part has an editable source: outline (SVG), profile, path, stations, or a primitive with dimensions. Write it down before the first creation call.
2. **Correct the source, not the result.** Change the source, regenerate, verify, then retire the predecessor only with permission. Do not stack or hide variants.
3. **`create_mesh` is an exception.** Use it only after naming, in one line, why outline extrusion, revolve, sweep, loft, edit chain and boolean cannot make the part. "I know the coordinates" is not a reason: coordinates belong into an outline, profile or stations.
4. **One manufactured piece is one body.** What would be cast, stamped or milled as one piece gets one outline or one union. Loose overlapping bars are not a grille.
5. **Geometry is geometry.** A slot, recess, seat, gap or opening that the object needs is modeled. No dark patch, decal, bump or floating stand-in.
6. **No claim without a named view.** "Done" needs the evidence of section 5.

## 1. Part card (write before building, update on every change)

```
part: front grille
intent: cast deco grille, calm, carries the medallion
function and joints: seated in frame rebate; medallion on a boss D 140
method: import_svg, one compound path (frame + openings) -> mesh_bevel
source: SVG text or outline/profile/path/station values
dimensions: opening 440x520 mm; web 8; depth 16; edge R1.6
edge classes: silhouette R1.6, openings 0.6
accept: 1 shell, 0 open edges; openings read in front and 30 deg view; no free ends
status: open | accepted by owner; open defects: ...
```

Simple parts need only method, source, dimensions and accept. Keep the cards outside the chat (project notes or the agreed store) so a new session can continue without reading meshes back.

## 2. Translate intent into a method

| The part is | Method | Source |
|---|---|---|
| Flat or constant-depth shape with openings: grille, panel, plate, keyhole, screw slot, badge | `import_svg` (compound path, evenodd) or `create_solid` extrude_outline with holes | outline |
| Turned: knob, collar, lock cylinder, screw head, column, foot | `create_solid` revolve | radius-height profile |
| Same section along a line: molding, rail, frame, handle bar | `create_sweep`, `sweep_custom_profile`, `create_curve` + `sweep_profile` | profile + path |
| Changing section: crown, shell, tapered console | `loft_profiles` | stations |
| Recess, pocket, rib, step on an existing body | `mesh_construct` (inset, extrude, loop cut, bisect) | face selection + depth |
| Slot, socket, through hole in a solid | `boolean` with an overshooting cutter | target + cutter |
| Repeats and symmetry | array, mirror (`add_modifier`) | one master |

Combine them: a screw head is a revolved head plus a boolean slot cutter; a pull grip is a cavity cut into the carrier, a lining, two bearings and a turned or swept bar that sits in them.

Limits to respect: sweep, loft and SVG results cannot be re-parameterised. Regenerate from the source. SVG input is limited to 512 KiB, 64 shapes, 32,768 characters per path and normally 3,000 counted segments (an arc counts as four). Only a single filled evenodd path with a closed rectangular frame (M, three H/L/V commands, Z) followed by at most 400 M A A Z holes qualifies for the grille exception. That exception does not relax the character limit or guarantee valid geometry. Test the actual pitch and radius; the successful 16 by 16 sample is no general limit. The boolean tool needs small closed base meshes. A geometry error means: change the construction, do not switch to hand-written points by reflex.

## 3. Form, profiles, edges

- Order: main bodies and silhouette, then divisions and openings, then small detail. Never add detail to rescue a weak body.
- Define each recurring profile once (one molding family, one radius ladder) and reuse its values. Two neighbors that should look related share the profile.
- Parts that meet derive from the same outline or guide, offset by a written gap.
- Choose edge sizes by role: a few classes, clearly different (about 3:1). Large rounds are built as profile or stations, not as a huge bevel. Use `select_elements` or tags, then `mesh_bevel`, largest class first. State shading explicitly and read it back.
- Make it mountable: what carries it, how it is fixed, what moves, what would a maker have to do? Show the fastener, seat, hinge knuckles or bearing that the answer implies.

## 4. When a correction fails

- After each attempt say what you expected, what you see, and which source value you change.
- **Three unsuccessful corrections of the same defect end the method.** Go back to the part card, choose another method or re-design the part, or report the obstacle with a view. Do not produce a fourth variant of the same construction.
- You may not lower the agreed appearance or function on your own. Propose it and wait.

## 5. Before you say a part is finished

After mesh_deform, check warnings first. If PLANARITY_SKIPPED is present, the planarity report is absent. Run analyze_geometry (planarity) before continuing. Otherwise read planarity.count and planarity.max_deviation in local coordinates. Locate suspect faces with analyze_geometry (planarity), then check the result with render_preview in matcap mode. Compare clay with stripes_h and stripes_v from the same angle. Fix unintended warping before continuing. Use frame_names for joint context and section for wall thickness. An uncapped section is inconclusive.

For project textures, run manage_images scan, then material_library from_texture_set with the returned set_key, real_size_m and mapping. Review the dry run and warnings. Apply only with permission, validate_only=false and fresh replay IDs. With UV mapping, check the layer and target texels per metre. Use manage_uv project or transform_islands with scale and rotation_degrees for grain direction. With box mapping, apply object scale first and check the vertical grain. Inspect the material preview and render both panels together.

1. **Measure:** shell count as planned; `analyze_geometry` for open edges, zero-area faces, self-intersections; `measure` against neighbors (floating and unintended penetration are both defects).
2. **Look:** front, side, top or iso, one close view per joint (`focus_names`). Turn the question round - hunt for failure:
   - Where does a line end in nothing? What floats or pokes through?
   - What is flat from the side? Which circle has visible corners?
   - Which neighbors should share a profile and do not?
   - Would the slot, lock or hinge work? Does a highlight break where it should flow?
   - Compare with the reference feature by feature.
3. **Report:** view names and measured values, open defects, what was not checked. An empty defect list without named views is not a result. A valid mesh is not a good part.

## 6. Keep the file clean

- With explicit permission, save a copy (`save_copy`) before a rebuild and at each accepted assembly.
- Name by role (`grille`, `grille_medallion_boss`), not by attempt. Keep at most the current part and one reference predecessor; delete the rest after the copy exists.
- Never delete or change parts you did not create without the owner's agreement.
- Do not read whole meshes into the chat to remember your design; read your part cards, then `measure`.

## Load more only when the decision needs it

One further skill at a time: profiles and stations (`profile-and-section-construction`), edge and highlight problems (`edge-hierarchy-and-surface-quality`), seats and hollow bodies (`assembly-and-interior-architecture`), materials (`material-artist-workflow`, `textures-uv-and-mapping`).

## Check yourself now

Is there a source for the part you are about to build? Are you about to write coordinates into `create_mesh`, or to add a new object instead of changing one? Then stop and go back to rules 1 to 3.
