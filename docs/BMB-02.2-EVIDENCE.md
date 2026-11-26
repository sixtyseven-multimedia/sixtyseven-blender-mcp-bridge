# BMB-02.2 - Engineering Evidence Report

Date: 2026-11-26
Branch: feature/generic-shader-capabilities
Base commit: 391b2fbeedaa38735bc6a13eea8b23502fe2147f

## 1. Scope and status

Generic shader capability discovery has been implemented,
hardened and technically verified.

This report records engineering evidence. It does not constitute
independent review, owner acceptance, release approval or a
formal WATCHDOG APPROVED certification.

The term Watchdog Green is a proposed designation for a
successfully verified technical quality state, subject to a
separate approved quality standard.

## 2. Implementation

New read-only MCP tools:

- blender_list_shader_capabilities
- blender_get_shader_capabilities

The implementation provides:

- Discovery of registered shader node types.
- Explicit allowlisted support policies.
- Separation of declared support from actual socket eligibility.
- Exact material and top-level node addressing.
- Socket identification by direction and identifier.
- Typed default values and RNA constraints.
- Explicit reasons for blocked write eligibility.
- Bounded pagination.
- Conservative handling of unavailable or unknown properties.
- Structural and semantic TypeScript response validation.
- Rejection of ambiguous material names.

No generic shader write operation has been introduced.
Discovery does not grant permission to mutate Blender data.

## 3. Development environment

- Windows portable development environment.
- Blender 5.3.0, build 02f0899d78e3.
- Python 3.13.
- Node.js portable v25 development installation.
- MCP SDK 1.32.2.
- Vitest 4.1.12.
- Bridge version 0.1.0.
- Protocol version 1.0.0.
- Git 2.56.1.windows.1.

Blender 5.1+ remains the project compatibility target.
This increment was runtime-tested with Blender 5.3.0.

## 4. Regression evidence

PASS:

- Full Python unit regression.
- Full TypeScript unit regression.
- TypeScript type checking.
- ESLint.
- TypeScript production build.
- Integration tests: 5/5.
- MCP SDK contract verification.
- MCP discovery: 38 unique tools.
- Structural and semantic response rejection.
- Existing mesh, curve and form MCP contract checks.
- Both MCP render preview content channels.

The individual checks cover all components of npm run check.
The aggregate npm command itself was not used for this run.

SDK contract tests used simulated bridge responses.
Real Blender evidence is recorded separately below.

## 5. Real Blender runtime evidence

All seven runtime suites passed in isolated background Blender
processes with factory startup and assertions enabled.

1. Smoke test, including preview rendering.
2. Mesh form operations and topology.
3. Curve operations and conversion.
4. Form operations and evaluated geometry.
5. Material inspection.
6. Material writes.
7. Shader capability discovery.

The shader runtime suite verified supported and unsupported
capabilities, renamed nodes, typed values, RNA constraints,
dynamic socket availability, linked sockets, library-linked
materials, ambiguous material names and restored state.

## 6. Mutation evidence

| Suite | Detected | Total |
| --- | ---: | ---: |
| Material inspection - Python | 9 | 9 |
| Material inspection - TypeScript | 4 | 4 |
| Material writes | 7 | 7 |
| Command queue | 3 | 3 |
| Shader capabilities - Python | 18 | 18 |
| Shader capabilities - TypeScript | 15 | 15 |
| Total | 56 | 56 |

All six mutation suites reported success.

These are targeted mutation checks, not an exhaustive
measurement of all possible implementation defects.

Queue failure handling was verified with a simulated unexpected
operation exception. It covered diagnostic sanitization, job
finalization and continued queue execution.

## 7. Test infrastructure findings

The regression process identified and corrected:

- Missing material runtime suites in the central Blender runner.
- Outdated operation counts in legacy runtime and MCP tests.
- Lack of explicit per-suite execution reporting.
- Risk of disabled Python assertions.
- Missing counterprobes for selected semantic response defects.
- Cross-language string length inconsistencies.

The completed runtime runner executes seven named suites,
reports failures and stops on a nonzero Blender exit code.

String value length is bounded consistently in UTF-16 code units
across Python and TypeScript.

## 8. Package evidence

Artifact: dist/blender_chatgpt_bridge.zip

Files: 32 unique entries
Size: 47564 bytes

SHA-256:
b297f74067c943836cce19eff481f2f7b5e6b666b33a1ac0f5796dd55b7175da

Verified:

- ZIP integrity.
- Unique archive entries.
- Seven explicitly required files present.
- Defined package exclusions.
- Archived file contents match source bytes.

The package was installed in the live development environment.

The package check did not establish an independent exhaustive
manifest or byte-for-byte verification of installed files.

## 9. Live MCP evidence

Authenticated ChatGPT-to-Blender connection verified.

- 38 loaded Blender operations.
- 105 registered shader node types across seven pages.
- 11 declared input-supported node types.
- 2 declared output-supported node types.
- 35 Principled BSDF sockets across three pages.
- 32 sockets reported eligible.
- 3 sockets reported blocked.
- No duplicate socket addresses observed.
- No tested eligibility contradictions observed.
- Nonexistent exact node name correctly rejected.

Material: Material
Node: Principled BSDF

Material revision before and after discovery:

b32f91c2b086677aa7ab169f1e85c64f9f3f0d765cceda5cb0a375fbafdd3ea9

The revision was unchanged. No write operation was invoked.

Revision equality establishes equality only within the inspected
revision scope, not a complete snapshot of all Blender state.

## 10. Known limitations and open decisions

- Discovery is limited to exact top-level material nodes.
- Generic shader mutation is outside this increment.
- Output value-type binding for the allowed source sockets
  requires explicit contract clarification before generic writes.
- RNA bounds are not semantic shader limits.
- Socket default values are not evaluated shader results.
- Runtime availability of every supported value category has
  not been established across all Blender versions.
- Request-to-response pagination correlation is not exhaustively
  verified at every protocol boundary.
- Material.use_nodes is deprecated for removal in Blender 6.0.
- Current product documentation does not yet describe every
  implemented tool.
- CI for this increment remains pending.
- Independent review and owner acceptance remain pending.

## 11. Lifecycle follow-up

BMB-07 now includes explicit Bridge Launcher and Lifecycle
Management requirements, including secure token exchange,
portable startup, controlled reconnection and diagnostics.

No launcher implementation is included in BMB-02.2.

## 12. Revision binding and release gates

Evidence was collected against the local implementation on the
feature branch identified above.

The final implementation commit must be recorded and associated
with this report during closure.

No automatic merge, publication or release is authorized by
these technical results.

Independent review: Pending.
Owner acceptance: Pending.
Release approval: Not granted.
