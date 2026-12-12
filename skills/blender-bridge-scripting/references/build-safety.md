# Safe building

## Ownership

Keep a manifest per project: project name, session id, and for every part its full name, object type, mesh revision and a fingerprint of everything that can be read back (transform, parent, material slots, collections, visibility, modifier settings, light and camera values), the revision of every material, plus one parameter and geometry hash per assembly. An object is yours only if the manifest lists it and fingerprint and revision still match. A material is changed only while its revision still matches. Anything else with your prefix belongs to someone else: stop and ask.

get_object reports type, energy, color and size of a light and the optics of a camera. Other properties, such as the second size of an area light, are not visible in this comparison. State that limit.

Take only mesh geometry, transform and light or camera settings from your plan into a call. Object names, material names and concurrency fields come from your own naming, never from a settings block.

## Order of a build

1. Read status and scene. Stop if the open file or session is not the one you were allowed to change.
2. Plan without writing: per assembly skip, create, rebuild, resume or remove.
3. Refuse the whole build if any object is foreign or changed.
4. Save a copy before the first deletion.
5. Write a part as pending in the manifest, create it, record its revision, mark it done.
6. Before every single write, check that session, open file and number of objects are what you expect. A change between check and write stays possible, because writes are not conditional.
7. Stop at the first error. Never skip a failed step that others depend on.

Show material changes in the plan. A partial rebuild touches only materials of the chosen parts and refuses to change one that other parts use. Report a partial rebuild as partial while anything else is unbuilt.

Full rebuild is a deliberate choice, never the default. Every object name belongs to exactly one assembly; refuse to move a part between assemblies in one run. Report success only after every planned part is found.

## Errors

- COMMAND_TIMEOUT or a lost connection: the write may or may not have happened. Never take over an object an interrupted build left behind, even if it looks right. Stop, name it and let the user delete or rename it, then build the missing parts.
- Render timeout: Blender may still be rendering. Poll get_status until it answers, then lower size or samples.
- ROLLBACK_INCOMPLETE: stop all writes; a bridge restart by the user is needed.
- BUDGET_EXCEEDED with reason operation_register_full: the session register of 500 writes with operation ids is full. Writes without operation id, such as create_mesh, are not counted. A bridge restart clears it.
- create_mesh and similar tools need Object Mode.

## Leftovers

delete_objects removes objects but leaves unused mesh data in memory. Materials used by that data stay marked as in use until the file is saved and reloaded. Name test materials with your prefix and report what remains.
