# Development roadmap

Status: planning baseline, updated 2026-11-26. Dates and delivery formats are not commitments.

## Current baseline

Commit d8336d1 establishes the Sixtyseven development baseline on top of upstream d21a6a4. Phase 03.2 material inspection and Phase 03.3a material-write hardening have local and live Blender evidence from the development session. Reported baseline: 36 MCP tools, 35 Python and 22 TypeScript unit tests, 20 targeted mutations across the recorded suites. GitHub CI was verified on Node 20 and 22 after the BMB-00 repairs. See PROVENANCE.md.

## Sequence

| ID | Workstream | Status |
| --- | --- | --- |
| BMB-00 | Repository, version control and CI foundation | Implemented and verified |
| BMB-01 | Geometry and material inspection/write baseline | Implemented; local, live Blender and CI evidence available |
| BMB-02 | Generic shader capability architecture | BMB-02.2 implemented; Watchdog Green after iterative review and remediation; owner accepted and merged on 2026-11-26 |
| BMB-03 | Generic shader editing and material assignment | Planned |
| BMB-04 | Textures, reusable materials and material test scene | Planned |
| BMB-SK | Blender skill evaluation and integration | Planned; parallel evaluation, pre-showcase gate |
| BMB-05 | Jukebox showcase: geometry, materials, lighting, rendering | Planned |
| BMB-06 | Broader Blender capabilities: modifiers, animation and further native features | Planned; prioritize after gap review |
| BMB-07 | Product installation, diagnostics and lifecycle | Planned |
| BMB-08 | Security, compatibility, licensing and release readiness | Planned |
| BMB-09 | Public release and maintenance | Owner approval required |

## BMB-00 - Repository and CI foundation

Completed on 2026-11-25.

- Independent private GitHub repository with preserved upstream history and licensing.
- Branch-based development and reviewed pull requests.
- Lockfile repair and strict TypeScript checks restored without weakening validation.
- CI verified on Node 20 and 22: 62 tests per environment.
- Successful build, Blender add-on packaging and artifact upload.
- Git replaces routine source-code ZIP snapshots.

Evidence: PR #7, merge commit ccd719b, CI run 45668572321.
Remaining development-environment improvements belong to BMB-07.

## BMB-02 / Phase 03.3b redesign

The previous proposal to add nine fixed Principled BSDF fields is deferred, not implemented. First define a bounded capability catalog for node types, sockets and editable properties; distinguish read-only discovery from write permissions; specify typed values, stable identifiers, graph revision scope and conflict handling. Decide which capabilities are dynamically discoverable and which require explicit allowlisting. No unrestricted RNA traversal or arbitrary Python execution.

Validate the design against renamed shaders, linked sockets, multiple nodes, groups, version differences, incompatible links, missing properties and failure paths. Define a bounded transactional edit contract, independent readback and failure semantics before implementation. Do not claim revision coverage for uninspected state.

### BMB-02.2 - Generic Shader Capability Discovery

Implemented and technically verified on 2026-11-26. The owner confirmed that multiple pre-commit Watchdog review and remediation cycles were completed and that the final technical result was Green. No redundant code-review cycle is planned solely because the draft PR has no submitted GitHub review. Independent reviewer identity and revision linkage beyond the existing engineering evidence have not been separately established; this is not a claim of formal WATCHDOG APPROVED certification.

- 38 MCP tools.
- Seven Blender runtime suites passed.
- 56 targeted mutation checks passed.
- Live shader registry and socket discovery verified.
- GitHub CI run 45759947060 succeeded for implementation commit `effb2c327de4938e9375d7c6c51fffbfdc2c6469`.
- Creative end-to-end feasibility demonstrated through MCP-driven jukebox modeling, materials, lighting, camera setup and iterative rendering. On 2026-11-26, the saved `jukebox_radio.blend` scene was read back (22 objects), and a 512 × 512 preview rendered successfully. This supplements but does not replace shader-specific tests or showcase acceptance.
- Generic shader writes remain outside this increment.
- Owner acceptance and explicit merge authorization were granted on 2026-11-26. PR #8 was merged into main at `a5bf580d43110dfac07b72133d78a6ff93c8995d`. BMB-03 contract planning is next; this approval does not authorize public release.

See [BMB-02.2 Engineering Evidence](docs/BMB-02.2-EVIDENCE.md)
for implementation evidence, limitations and the originally recorded review gates. The roadmap records the subsequent owner clarification of the completed technical review cycles.

## Next: BMB-03 to BMB-05

Implement approved graph operations in small reviewable increments. Preserve existing tool contracts or document intentional breaking changes. Address shared mesh data and material slots (former M07 / Phase 03.3c). Add procedural texture and reusable material capabilities. Demonstrate the results with a material test scene and then a jukebox showcase. Record any manual steps honestly.

## BMB-SK — Blender Skill Evaluation & Integration

Status: Planned. Evaluation may proceed in parallel with capability development; integration must not bypass existing review or approval gates. Before BMB-05 showcase production, complete the relevant skill evaluation and resolve or explicitly accept blocking capability gaps.

- Evaluate revision-pinned sources, initially https://github.com/EL4CTEO/blender-skills and https://github.com/RobLe3/cc-blender-skill. Verify licenses, provenance, dependencies and third-party assets; preserve required notices and credit original authors.
- Separate reusable Blender domain knowledge from agent-specific tooling, executable scripts and project-specific knowledge. Adapt only reviewed content to the typed, bounded MCP contracts; no arbitrary Python execution, unrestricted RNA traversal or security bypass.
- Cover modeling, topology, material physics, glass, wood, textures, lighting, scene composition, reflections, shadows, rendering, camera work and animation. Teach principles and tradeoffs rather than fixed creative recipes.
- Map each relevant technique to existing capabilities, limitations and proposed extensions. Prioritize gaps by workflow evidence; use the normal implementation and review gates for every extension.
- Compare identical tasks with and without skills using recorded prompts, model/version, bridge revision, scene baseline and comparable resource budgets; assess visual quality, technical correctness, tool failures, reproducibility and manual intervention. Include positive and negative counterprobes.
- Keep private Rock City and Sixtyseven Toolbox knowledge out of the public skill package. Document source revisions, adaptations, evaluation results and remaining limitations before acceptance.

## BMB-05 — Showcase production requirements

The existing jukebox prototype is a feasibility demonstration, not a finished showcase. Target a premium product-film presentation of Rock’n’Rolla Model ’67.

- Validate physically plausible materials, glass, wood, metal, textures, reflections and shadows in a representative material test scene.
- Evaluate controlled studio lighting, exposure, color management, render-engine settings, image quality and bounded preview delivery.
- Verify camera framing, focal length, depth of field, macro shots, smooth contour-following camera motion, full turntable coverage and deterministic animation/render workflows.
- Derive missing capabilities from these requirements before showcase production; prioritize and approve them separately rather than embedding unrelated changes in BMB-03.
- Record actual human–AI creative iterations, initial prompt, skill revisions, tool usage and manual steps. Obtain owner approval before public documentation or asset release.
- Require technical evidence and separate human visual acceptance; a green technical gate alone does not establish showcase quality.

## BMB-06 to BMB-07

Assess gaps against real workflows before expanding scope. Investigate a standalone installer or portable manager, optional verified Blender downloads, token setup, process lifecycle, reconnect handling, health diagnostics, clean uninstall and updates. Evaluate executable packaging and headless containers separately. Avoid assuming that interactive GPU workflows work in containers. No cross-application framework work in this repository.

### BMB-07 - Bridge Launcher and Lifecycle Management

Status: Planned. Implementation deferred until the current capability milestones are complete.

- Provide a standalone launcher or portable manager for coordinated startup, shutdown and restart.
- Support portable Windows installations without requiring administrator privileges.
- Detect existing Blender, bridge server and tunnel processes.
- Establish secure token exchange without manual clipboard operations.
- Handle token rotation, authentication failures and controlled reconnection.
- Verify add-on, Node server and protocol compatibility.
- Validate MCP capability discovery against the expected tool catalog.
- Provide consolidated readiness indicators and actionable diagnostics.
- Prevent duplicate processes and uncontrolled restart loops.
- Support clean updates, shutdown and recovery.
- Preserve authentication boundaries and avoid persistent plaintext secrets.
- Evaluate executable packaging independently of the launcher design.

Acceptance criteria:

- Repeatable startup, restart and shutdown without manual token copying.
- Existing processes and authentication failures are handled safely.
- Component readiness and compatibility are independently verified.
- Portable operation is demonstrated in the supported Windows environments.
- Positive tests, negative counterprobes and recovery tests provide evidence for independent review.
- WATCHDOG APPROVED and release approval remain separate decisions.

## BMB-08 to BMB-09

Review security boundaries, authentication, local/remote exposure, filesystem confinement, resource limits, supply chain and dependency licenses, upstream attribution, supported Blender versions and clean-machine installation. Verify CI and add reproducible runtime and mutation coverage where feasible. Prepare English documentation, examples, release artifacts, issue reporting and maintenance policy.

A public release is gated by owner approval; WATCHDOG APPROVED is separately gated by an approved quality standard and evidence. Keep private ecosystem strategy out of the public release unless reviewed and approved.

## BMB-09 — voluntary project funding

Evaluate voluntary sponsorship for ongoing open-source maintenance (for example GitHub Sponsors or another suitable platform). Once an owner-approved funding destination exists, add the npm `funding` metadata and optionally `.github/FUNDING.yml` and a transparent README section. Contributions must remain optional; no paywalls, artificial feature restrictions or automatic charges. Verify provider eligibility and applicable financial and legal obligations before activation. Funding setup is a release/maintenance task, not a dependency of current shader development.

## Definition of done for each implementation increment

- Explicit contract and scope; known limitations recorded.
- Positive and negative tests, with targeted counterprobes against false positives and false negatives.
- Mutation checks must detect the intended defect, not merely an import failure or unrelated crash.
- Real Blender runtime evidence where applicable; live MCP verification for changed integration paths.
- Reviewable commit and reproducible instructions; independent review and explicit release approval as applicable.
- No silent production changes, no automatic public release.

The roadmap order is provisional beyond the next shader editing contract increment. Packaging and broader capability work can be reprioritized based on evidence without pulling unrelated implementation into the current phase.

## H8.0 — Foundation and visual return

Status on 2026-12-05: H8.0 candidate under targeted A6 follow-up. V1 passed owner acceptance for ChatGPT and Claude Code. The Claude Desktop compatibility check is deferred to commissioning. V6 passed owner acceptance for scene, solid, matcap, wireframe and solid-wire. See [V6 experiment evidence](experiments/h8-v6/README.md).

The H8.0 candidate treats visual return as a regular product feature with `BLENDER_PREVIEW_UI=on` by default, explicit `off`, deliberate user sharing and five view modes. The separate A5 live proof passed on the first candidate. Owner acceptance and authorization to change the operating configuration remain separate.

| Pending work | Dependency or acceptance gate |
| --- | --- |
| Field vocabulary, projection review and schema pins | Cross-language parity and approved catalog diff |
| Revision v2 and bounded evaluation | Attribute coverage, mirrored operand revision, positive and negative geometry tests, V3/V4 |
| Transaction journal, checkpoints, operation status and native context | V2, V5, V7 and V8, capability and protocol compatibility tests |
| Product preview integration | Separate owner authorization, runtime render and cleanup, default/on/off and package compatibility, updated docs |
| A5 Bevel+Mirror candidate sight check | Bounded Bevel+Mirror evaluation, isolated candidate environment and separate owner authorization |
| H8.0 handover | Named commit with A1–A6 evidence, independent Claude review and owner acceptance |

V6's five sight checks are closed. A5, product integration, merge, commissioning and release require separate owner authorization.

## H8.1a — Geometry measurement and QA

The local candidate adds Measure, opt-in Analyze Geometry checks and structured input diagnostics for these two tools. See [Measure](docs/MEASURE.md) and [the acceptance record](docs/evidence/h8-1a/acceptance.md).

## H8-Gesamtauftrag

Der lokale [H8-Anforderungsabgleich](docs/evidence/h8-full/REQUIREMENTS.md) führt umgesetzte und offene Werkzeuge. Die [Abnahmeakte](docs/evidence/h8-full/REPORT.md) enthält den Prüfstand. Erweiterte Schnitt- und Mehrkörperkontaktabfragen hängen vom Gate für P1–P6 ab.

## H9 Rev. 2 local candidate

Material, shader, texture, UV and render tooling adds eight published
tools and a material mode on both preview paths. Release status depends
on the independent Q2 acceptance and the later connector Discovery
check. See [the Discovery procedure](docs/evidence/h9/Q-B-discovery.md).

## After H10 — complex SVG geometry

Open follow-up for round grilles above 16 × 16 and rounded arc exports. Compare tessellation approaches on the H10 regression matrix, including aligned extrema, different pitches and radii, and chords rounded separately from the diameter. Record CPU time, memory, refusal rates and area error. Verify hole count, triangle area, vertex fans, manifold edges and volume after mesh conversion. Keep existing safety limits until measurements justify a separate change. See [H10 validation](docs/H10.md#round-grille-validation-b4b).
