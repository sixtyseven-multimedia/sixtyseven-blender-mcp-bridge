# H8.0 technical handover

Development branch: `codex/h8-0`, base `eeb2897`. Target Blender 5.3.0 and MCP SDK 1.32.2. V1 and V6 owner acceptances are preserved in the respective experiment records. The H8.0 UI default is on in this worktree only. The operating profile and main branch were not switched.

## Evidence

| Gate | Local evidence and scope |
|---|---|
| A1/A2 | Build, lint, type checks, 73 TS unit tests passed (one opt-in skipped), 80 Python tests, 48 integration tests, 136 contract tests, eight Blender runtime suites, add-on archive. Exact maintained STDIO reference for off mode, 39 tools. Default client with no Apps capabilities initializes, lists 40 tools and sends no bridge work until an explicit ordinary call. |
| A3 / V2 | Isolated GUI timer, injected faults before and after new-object publication and after single-data-block publication; original mesh and inventory restored; parent and collections preserved. Registry tests cover errors, rollback and committed cleanup failure. |
| V3 | Cube witness with UV, custom corner normals, weights, material slot and point tag. All five preserved in detached BMesh roundtrip and evaluated new_from_object with all layers. Evidence applies to the tested operations and domains. |
| A4 / V4 | Cold/warm revision: 12.98/8.87 ms and 19,795/4,552 Python allocation bytes. Overlapping Exact Boolean: 122.55 ms. Open Boolean rejected in 19.98 ms. Oversized modifier stack refused before native evaluation in 0.56 ms. These are isolated samples; Python allocation peaks exclude Blender's native allocations. |
| V5 | Memory-only checkpoint, stale rejection, GUI Undo/Redo, FIFO eviction and fresh empty session. Normal save and Save Copy both reopened in distinct Blender processes with exactly the expected persistent meshes. |
| V7 | Authenticated local HTTP status read while dispatch is held, with queued/running/succeeded observations. Registry replay, timeout before/after start, restart and capacity tests. This does not measure a hosted client's maximum waiting time. |
| V8 | GUI timer restored active object, selection and Edit Mode after an injected error. No product native operator added to the allowlist. |
| Preview integration | GUI timer ran all five product render modes on its own cube fixture. Five distinct 96 × 96 PNGs, 27–235 ms, with source scene, camera, render settings and inventory restored. No client switch or repeat of the V6 sight checks. Fake AppBridge widget host completed all twelve cases in isolated Chrome. The Edge command closed without DOM output on this host. |
| A5 | Technical fixture prepared, not executed live. Mirror then Bevel produced a closed oriented mesh with 256 vertices, 512 edges and 258 faces. Evaluation was 38.16/36.79 ms cold/warm. Zero preview calls. |
| A6 | Independent Claude review is separate from these Codex results. |

Untracked run artifacts are under `.tmp/h8-technical/`. Key runs: `run-20261205-142354-34048` (GUI and five renders), `run-20261205-143126-15680` (Undo/Redo and save pair), `v3-v4-20261205-143344`, `a5-prep-20261205-143023` and `final-regression`. The add-on ZIP is `dist/blender_chatgpt_bridge.zip`. SHA-256 at packaging: `0a1ea7d763622fb3a1a6d089c2de19a162f9d0a76f9b687e001638640a8655c4`.

## A5 staging and V6 return path

V6 remains its own accepted test. Before an authorized A5 live run:

1. Verify the V6 console is the one running the V6 test profile. Stop its test tunnel with Ctrl+C, take the private V6 entry out of use and close only the V6 fixture window without saving. This removes its test-side preview opt-in. The production plugin and port 8765 are not part of this sequence.
2. Start the named candidate in a fresh isolated Blender GUI at planned port 18767 with its own profile, its own project root and a copy of `a5-technical-fixture.blend`. Check the candidate commit, installed add-on and STDIO build, active A5 scene, Mirror/Bevel stack, capabilities and tool catalog before discovery. Leave production clients and credentials as configured.
3. Only after explicit A5 authorization, select the candidate's private test route in a new chat. Use the existing A5 scene and camera. Proposed call: `blender_show_preview` with `view_mode: "scene"`, `view: "camera"`, `camera_name: "A5 Camera"`, `width: 512`, `height: 512`, `samples: 16`, `format: "png"`. The owner shares the widget image and sends a subsequent message. Chatty checks the mirrored silhouette, visible seam and beaded bevel edges. Apply the A5 call limit and stop conditions from revision 4.
4. Save the sight finding and readback with the named commit, then close the candidate test route and GUI. A6, H8.0 acceptance and all operating changes are separate.

## A6 targeted follow-up to fd51b93

The owner authorized targeted fixes to B1 and B2. Custom Bevel revisions now cover the authored ordered points, both handle types, preset, clipping and sampling settings. Point selection does not change the digest. The targeted follow-up to Hippocampus #349 rejects custom profiles with `FREE` or `ALIGN` handles using `GEOMETRY_REJECTED` because their authored coordinates are unavailable through Blender RNA. The runtime regression checks both handle positions through both evaluated read tools and confirms that the base mesh remains readable. Previously supported evaluation of objects with viewport-disabled foreign modifiers is restored. Active unsupported modifiers still fail before evaluation. The Blender regression checks both public reads, profile geometry and revision changes, stale revision refusal and the inactive/active modifier distinction.

Hippocampus #351 confirmed B1 and B2 on `fdbcc80` and reported N8. The N8 patch skips custom profile capture for viewport-disabled Bevel modifiers. The modifier's scalar state, including `show_viewport`, still participates in the revision. The isolated Blender regression checks both handle types and positions through both evaluated reads, stable revisions and unchanged legacy geometry while disabled, refusal upon re-enabling, and revision changes when toggling visibility of a supported custom profile.

| A6 finding | Disposition |
|---|---|
| N1 Mirror target identity in object revision | Deferred behavior change. Evaluation revision covers target identity and world transform. Revisit object-revision identity before H8.2 modifier management. |
| N2 get_mesh can fail additive revision capture on unsuitable data | Deferred compatibility change. Documented; consider retaining the legacy response with explicit mesh-revision availability on unsupported or over-budget data. |
| N3 Existing evaluation error codes and text | Corrected for legacy animated/constrained/shape-key, foreign active modifier and non-simple Solidify refusals. Regression asserts the historical validation envelope for active Array and shape keys. New stack limits retain their H8-specific refusal. |
| N4 Register rejection reasons | Corrected by adding `session_mismatch` and `operation_register_full` in error details. Existing codes and texts are preserved. |
| N5 Reject new writes while an operation runs | Deferred queue-policy change pending separate approval. Current queue behavior and write-lock behavior remain distinct. |
| N6 Documentation drift | Corrected protocol version, tool count, preview status, view parameters, revision fields, supported modifier scope and error-code reference. |
| N7 UV selection affects mesh revision | Deferred revision-semantics change. Record the three UV selection attributes for a future explicitly reviewed exclusion. |

Product backlog: P1 support active modifiers in modeling views within the evaluation allowlist and budget; P2 preserve or explicitly account for smooth/sharp shading in detached preview copies; P3 measure and refine conservative topology budgets without weakening preflight checks. These are future changes. The Edge DOM gap, hosted client maximum wait, explicit old/new compatibility matrix gap and public checkpoint-restore phase remain recorded A6 observations. No V1/V6 repetition or new full independent audit is scheduled.
