# Sixtyseven Blender Bridge — consolidated PoC 02b candidate

Basis: bridge (2).zip (01) + applied PoC02a update. Original formtools-poc01 payload not reapplied because it would overwrite newer shared files. No Git workflow. No new dependencies. No edits to live Blender, Toolbox or saved scenes. This archive contains source files, not a configured server or node_modules. Overlay only after making a separate local backup. Do not replace/delete existing local configuration or workspace. Historic POC02-README.md describes the earlier package, not current tool count.

## New contracts (33 operations total)
- `blender_sweep_custom_profile`: explicit sampled open 3D path + 2D profile; discrete transported frames; `up` must not be parallel to initial tangent. No interpolation, no arbitrary spline evaluation, no per-point scaling yet. Closed cross-section with optional caps or open strip. No self-intersection guarantee. Test rectangle volume = 4.
- `blender_evaluate_mesh`: paginated evaluated local mesh; static base mesh or one enabled simple Solidify only. No general modifier stacks. Revision includes world transform. Temporary Blender mesh cleared in finally.
- `blender_analyze_geometry`: base/evaluated local area, topology counts, boundary/wire/nonmanifold/normal-continuity/degenerate indicators, signed volume only for closed oriented edge topology. Does not prove absence of self-intersection or vertex-manifoldness. Local-space units. Revision includes transform and is distinct from get_mesh revision.
- `blender_boolean`: small static closed oriented mesh operands without modifiers; both revisions from analyze_geometry (base), exact solver, separate output object, empty results rejected. Input/output limits and cleanup. Self-intersections not checked. No guarantee for arbitrary production meshes. Material mapping beyond base mesh semantics not independently verified.

Reference: https://docs.blender.org/api/5.3/bpy.types.BooleanModifier.html and https://docs.blender.org/api/5.0/bpy.types.Depsgraph.html ; discrete transport concept https://doi.org/10.1111/cgf.14979 . No external code imported.

## Consolidation
All previous source/test files retained. Old MCP registry test now expects all 33 exact operation names. Central Blender runner includes smoke/mesh/curve/form, exits nonzero if Blender missing, uses python-exit-code and OpenGL. Historical baseline checksum from previous patch is not included. No credentials, Git history, node_modules, dist or caches included. Existing package version retained; loaded_operations differentiates this candidate from older deployments.

## Verification performed in preparation environment
TypeScript build and typecheck PASS; Python unittest 21 PASS; actual in-memory MCP SDK tests mesh/curve/form PASS (mock bridge, both preview channels verified with mock data). Vitest startup failed due missing Linux native rolldown binding in Windows-sourced dependencies; rerun locally. Blender runtime not available here, all actual geometry checks pending. No formal release/production approval. Review perspective: check real geometry, not just success flags; explicit rectangular sweep and overlapping-cube volume witnesses, stale transform/geometry counterprobes, source revision and datablock cleanup checks, open plane vs solidified plane. Known limits above; resource bounds are experimental, not hard execution-time guarantees. Phase 03 not included.

## Windows PowerShell 7 (local verification)
From F:\blender-poc\bridge after overlay:
```
$env:Path = "F:\laragon\bin\nodejs\node-v22;$env:Path"; npm run build && npx --no-install vitest run tests/unit tests/integration && & "F:\laragon\bin\python\python-3.13\python.exe" -m unittest discover -s tests/python && node scripts/test_mesh_contract.mjs && node scripts/test_curve_mcp.mjs && node scripts/test_form_mcp.mjs
```
Then run new isolated real Blender test:
```
& "F:\portable_software\Blender\5.3.0\blender.exe" --background --factory-startup --gpu-backend opengl --python-exit-code 1 --python "F:\blender-poc\bridge\scripts\test_form_runtime.py"
```
For full Blender suite set BLENDER_BIN and call scripts/run_blender_tests.py with portable Python; smoke includes render. Only after passing and human approval: save current Flora separately if needed, close Blender, copy updated add-on to actual portable/scripts/addons directory, restart Blender OpenGL, start Bridge, restart Node server, refresh/reconnect ChatGPT plugin, verify 33 loaded and 33 discovered, then actual MCP positive/negative tests and preview. Never overwrite previous saved sculptures.
