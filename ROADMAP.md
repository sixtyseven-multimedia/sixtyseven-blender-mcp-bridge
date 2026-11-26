# Development roadmap

Status: planning baseline, 2026-11-25. Dates and delivery formats are not commitments.

## Current baseline

Commit d8336d1 establishes the Sixtyseven development baseline on top of upstream d21a6a4. Phase 03.2 material inspection and Phase 03.3a material-write hardening have local and live Blender evidence from the development session. Reported baseline: 36 MCP tools, 35 Python and 22 TypeScript unit tests, 20 targeted mutations across the recorded suites. GitHub CI was verified on Node 20 and 22 after the BMB-00 repairs. See PROVENANCE.md.

## Sequence

| ID | Workstream | Status |
| --- | --- | --- |
| BMB-00 | Repository, version control and CI foundation | Implemented and verified |
| BMB-01 | Geometry and material inspection/write baseline | Implemented; local, live Blender and CI evidence available |
| BMB-02 | Generic shader capability architecture | BMB-02.2 implemented and technically verified; independent review pending |
| BMB-03 | Generic shader editing and material assignment | Planned |
| BMB-04 | Textures, reusable materials and material test scene | Planned |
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

## Next: BMB-02 / Phase 03.3b redesign

The previous proposal to add nine fixed Principled BSDF fields is deferred, not implemented. First define a bounded capability catalog for node types, sockets and editable properties; distinguish read-only discovery from write permissions; specify typed values, stable identifiers, graph revision scope and conflict handling. Decide which capabilities are dynamically discoverable and which require explicit allowlisting. No unrestricted RNA traversal or arbitrary Python execution.

Validate the design against renamed shaders, linked sockets, multiple nodes, groups, version differences, incompatible links, missing properties and failure paths. Define a bounded transactional edit contract, independent readback and failure semantics before implementation. Do not claim revision coverage for uninspected state.

### BMB-02.2 - Generic Shader Capability Discovery

Implemented and technically verified on 2026-11-26.

- 38 MCP tools.
- Seven Blender runtime suites passed.
- 56 targeted mutation checks passed.
- Live shader registry and socket discovery verified.
- Generic shader writes remain outside this increment.

See [BMB-02.2 Engineering Evidence](docs/BMB-02.2-EVIDENCE.md)
for implementation evidence, limitations and pending review gates.

## BMB-03 to BMB-05

Implement approved graph operations in small reviewable increments. Preserve existing tool contracts or document intentional breaking changes. Address shared mesh data and material slots (former M07 / Phase 03.3c). Add procedural texture and reusable material capabilities. Demonstrate the results with a material test scene and then a jukebox showcase. Record any manual steps honestly.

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

The roadmap order is provisional beyond the next shader architecture review. Packaging and broader capability work can be reprioritized based on evidence without pulling unrelated implementation into the current phase.
