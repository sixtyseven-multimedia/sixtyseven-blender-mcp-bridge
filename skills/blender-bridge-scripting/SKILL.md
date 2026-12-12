---
name: blender-bridge-scripting
description: Model many-part objects through the Blender Bridge by computing geometry on the client, choosing between native bridge tools and computed meshes, and building in verifiable assemblies with safe rebuilds.
metadata:
  version: "0.2.0-draft"
---

# Computed modeling through the Blender Bridge

A supplementary strategy for objects with many parts, ornaments, profiles or lettering. It does not replace the specialized bridge tools. Method and gates come from modeling-workflow-and-gates and tool mechanics from bridge-basics. Tool schemas win over this text.

## Fixed rules

1. Use only authorized bridge tools for every access to Blender. No Python inside Blender, no other way in, no workaround for a safety limit.
2. Computing coordinates on the client is allowed and wanted. The bridge receives plain vertices and faces.
3. Read the scene before writing, and again after any pause: open file, session id, object count, active camera. A permission to change a scene is bound to that scene, not to the Blender window.
4. Delete only what you can prove you created. A name prefix is not proof.
5. After an unclear result, read the scene before repeating a write.
6. After ROLLBACK_INCOMPLETE, send no further writes and report it.

## Choose the route per part

- A native tool that already does the job comes first: create_solid for one parametric solid with holes or flutes, create_sweep for one profile along one path, loft_profiles for matching sections, create_text for installed project fonts, import_svg for vector art, boolean and modifiers for edits on existing objects.
- A computed create_mesh is useful when one part needs a shape the native tools cannot express, when many shells belong to one object, when the same generator must produce many variants, or when geometry must be checked before it is sent.
- Say which route you took when it affects later editing: a computed mesh carries no parametric history.

## Method

1. Analyze the reference.
2. Define proportions and a hierarchy of forms.
3. Fix one coordinate system and one unit.
4. Develop the overall form and silhouette.
5. Parametrize the assemblies.
6. Render the whole early.
7. Compare reference and result yourself.
8. Separate construction errors from design errors.
9. Rebuild a failed approach instead of patching it.
10. Develop materials and light together.
11. Judge details only in the context of the whole.
12. Verify geometry, material response and overall design at the end.

Details and examples are in [modeling method](references/modeling-method.md).

## Three ways to work

- With a local script runtime: keep a parameter file, generators and a build manifest, and rebuild only changed assemblies.
- With an own code sandbox that can call the bridge tools but cannot load local files, for example a chat assistant: define the generators as dependency-free functions in the sandbox, compute there and send the results. Expect the sandbox to forget everything between runs, so keep parameters and the list of built parts in the conversation or in a file you can hand back in.
- With MCP calls only: compute coordinates in your own reasoning or sandbox, send create_mesh per part, and keep the same manifest as a written list of names, revisions and parameters.

All three follow [computed geometry](references/computed-geometry.md) and [safe building](references/build-safety.md). Material and light values from a tested product render are in [materials and light](references/materials-and-light.md).

## Finish

Report built assemblies, open assemblies, checks actually run, checks not run, and what remains a heuristic. An incomplete build is reported as incomplete.
