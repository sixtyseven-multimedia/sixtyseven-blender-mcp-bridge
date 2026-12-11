# Imperfection layers

Principle: subtle wear and surface character are an optional layer that sits on top of a finished base material, controlled by one intensity, built from masks, packaged as a reusable node group. Intensity zero returns the base material unchanged.

Physical background, placement and care levels are in the PBR skill (organic and worn materials, section on subtle surface imperfections). This file is about construction.

## 1. Architecture of the layer

Base material: unchanged. Imperfection layer: a node group with these parts.

| Part | Job |
| --- | --- |
| Inputs | amount (0 to 1), per-effect weights, scale, seed, an optional zone mask, an optional direction |
| Mask builders | one small sub-graph per effect: scratches, roughness variation, smudges, chips, oxidation, dust |
| Outputs | deltas and masks, not a finished shader: a roughness delta, a normal or bump contribution, a coat-weight multiplier, a base-colour blend factor and colour, a metallic multiplier |
Two ways to apply the outputs:
1. **Value path** (preferred for cared-for objects): the group outputs small deltas; math nodes add them to the base inputs of the Principled BSDF. Cheap, no second shader, one Principled in the material, so Level 1 tools keep working. [heur]
2. **Shader path** (for strong damage): a second shader variant (bare metal, primer, rust) is mixed over the base by a damage mask through a Mix Shader. Needed when the damaged state is a different material. Level 1 tools then refuse the material (more than one shader path); use Level 3. [shader]
Prefer the value path for roughness, scratch and smudge effects and the shader path for chips and oxidation.

## 2. Non-destructive rules

- Do not edit the base nodes' values. Add new nodes and link into the existing inputs through intermediate math or mix nodes; record which links you changed and their previous sources. [heur]
- Name every imperfection node with a common prefix so the layer can be found and removed.
- Intensity zero must return the base values exactly: build deltas as `base + amount * delta`, mixes with factor `amount * mask`, coat weight as `base * (1 - amount * mask)`.
- Verify: read back with `blender_get_material_graph`; with amount 0, the preview must look identical to the base (compare side by side). With amount 1, the layer must show.
- Removal: the layer is removed by relinking the base sources and deleting the prefixed nodes, or by setting amount to 0. Keep the removal plan in the task record. The graph revision protects against edits you did not expect.

## 3. Mask sources

| Effect | Mask source | Notes |
| --- | --- | --- |
| Scratches | a stretched or oriented procedural pattern; or a texture; scale tied to real size | directional; do not use isotropic noise; weights low; prefer roughness and anisotropy over bump |
| Roughness variation | low-frequency noise, optionally multiplied by a contact-zone mask | amplitude small around the base value |
| Smudges | soft low-frequency noise shaped by a wave or a Voronoi-based blob pattern, thresholded softly; optional faint ridges at finger scale | strongest on touch-zone masks |
| Edge chips | geometry-based edge information (bevel-based or pointiness-based nodes) multiplied by noise thresholds | see engine limits below |
| Oxidation | edge or crevice mask times noise times a zone mask | only for oxidising substances |
| Dust | upward-facing mask (normal direction from the geometry node) times noise | faint |
Zone masks: face tags set with `blender_tag_elements` are stored as boolean mesh attributes and can be read by an Attribute node if the shader context supports it for that domain. [shader] Verify this in a test scene on the face domain before relying on it (WP check); fall back to vertex groups or texture masks if not available. [heur]

## 4. Engine limits and what to do

[shader] Some geometry-based nodes are Cycles-only or behave differently in EEVEE (for example bevel-based and pointiness-based edge masks). Check `blender_get_shader_capabilities` for the node's availability in your engine. If edge information is not available in the engine you must use, build the edge mask from baked data (a vertex attribute or an image), or accept a simpler version and say so in the report.
[shader] Anisotropy is Cycles-only; in EEVEE use roughness variation along the grooves instead.

## 5. Group interface

Name inputs by meaning: `amount`, `scratch_weight`, `smudge_weight`, `chip_weight`, `oxide_weight`, `scale`, `seed`, `zone_mask`. Give each a default and sensible minimum and maximum. Keep the interface short (about a dozen inputs at most). [heur] Expose a `seed` and `scale` so the same group can serve several parts with variation. Keep the group generic: no object-specific constants.

## 6. Visibility by distance and light

Plan the effect for three views: close with hard light, medium, and the normal distance in the studio light. Use the material preview first, then the real object with camera views. Effects at the scale of millimetres must contribute through roughness variation at the normal distance, not as hard texture. If a preview does not show an effect that matters, change the light before the amount. [heur]

## 7. Intensity discipline

Start with amount 0.3 on cared-for objects and raise it only while the side-by-side comparison with amount 0 shows no overreach at the normal distance. [heur: starting value is an assumption.] Judge variation across the object: no two similar faces carry the same pattern.

## 8. Checks with tools

1. `blender_edit_material_graph` with `target_kind:"node_group"` to create and revise the group, `validate_only:true` first.
2. `blender_analyze_material` for orphan nodes, invalid links and data/colour space errors.
3. Material preview with the three geometries and the hard-key and backlight presets; scene preview at close, medium, far.
4. Compare amount 0 versus 1.

## 9. Positive and negative

- Positive: a `surface_character` group with amount, scratch, smudge and chip weights, used on three metal parts with different seeds, off by default.
- Negative: a grunge image plugged into base colour and roughness of the base material.
- Negative: a chip mask applied to every edge equally.
- Negative: damage built by editing the base material's values in place so the original cannot be recovered.
