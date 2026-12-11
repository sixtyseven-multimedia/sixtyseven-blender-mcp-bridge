# Groups and reuse

Principle: reuse structure, expose few controls, keep versions explicit.

## 1. When to make a group

- The same sub-graph is needed more than once (a wear mask, a coat setup, a scale-and-offset block).
- The sub-graph has a clear job that you can name in four words.
- The number of exposed controls is small (up to about eight). [heur]
Do not group a graph just to look tidy. Do not nest deeper than needed; limits are enforced by the tool.

## 2. Interface hygiene

- Name inputs by meaning (`roughness_scale`, `edge_width`), not by implementation.
- Give each input a default and a minimum and maximum through `interface_items`.
- Keep inputs and outputs in a stable order; changing it breaks every user. Add new inputs at the end.
- Do not hide state inside a group (random seeds, unnamed constants); expose it or document it in the task record.

## 3. Group lifecycle with the tools

- Create and edit through `blender_edit_material_graph` with `target_kind:"node_group"`. Read it with `blender_get_material_graph` (`tree_kind:"node_group"`).
- Groups used by materials: check who uses a group before changing its interface; shared groups change several materials at once. A change here is a revision event: re-read, then verify each user with a preview.
- No self-reference and no cycles; the tool rejects them, but plan your dependency tree anyway.

## 4. Library definitions

`blender_material_library` stores parametrised definitions (`bridge-material/1`): `get`, `validate`, `save`, `instantiate`, `export`. Use it when you want a repeatable starting point.

- Read an archetype with `get` first. The learning block names each parameter, its meaning, range, and the usual mistakes.
- `instantiate` with parameters, then adjust in the graph or the simple tool. Reuse requires `if_exists: "reuse"`, the same definition/parameter digest and the graph revision that was applied.
- `export` records a material you made; parts the definition format cannot hold appear in `unsupported`. Do not treat an export with unsupported parts as complete.
- Save only generic, reusable definitions. Do not save one-off, object-specific materials as library items. [heur]

## 5. Variants and parametrisation

Vary through parameters, not copies: one definition with `color`, `roughness_scale`, `wear_amount`. Keep value ranges that each make sense physically; otherwise the parameter invites bad values. [heur]

## 6. Positive and negative

- Positive: one `edge_wear` group with width, softness and strength inputs used by four metal materials.
- Negative: fifteen near-identical materials with tiny differences and no shared structure; a group with thirty inputs; a group edited in place while six materials depend on it.
