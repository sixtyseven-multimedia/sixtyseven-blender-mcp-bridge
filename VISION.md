# Product vision

**Sixtyseven Blender MCP Bridge**

Independent by design. Connected by choice.

## Purpose

A standalone, controlled, typed and test-driven MCP interface for Blender, enabling AI agents to create, inspect and modify professional 3D scenes through explicit, verifiable operations.

Blender is the product focus. The bridge should expose Blender's native capabilities as broadly as practical without relying on arbitrary code execution or silently weakening safety contracts.

## Product principles

- Standalone operation, independent of the Sixtyseven Toolbox and individual AI providers.
- Generalize within Blender through discoverable, typed capabilities rather than endlessly expanding fixed parameter lists.
- Retain specialized operations where domain semantics, safety or usability justify them.
- Validate before mutation; verify actual results; reject unsupported operations explicitly.
- Preserve existing data and define rollback, revision and resource boundaries per operation.
- Positive, negative and targeted mutation tests, with real Blender runtime evidence.
- Preserve upstream history, attribution and license obligations; see PROVENANCE.md.

## Architectural boundaries

The bridge is Blender-specific in implementation, modular in structure,
and standardized at its external interfaces.

- Keep functional components loosely coupled and replaceable.
- Maintain stable, typed MCP tool contracts.
- Encapsulate Blender-specific API access.
- Prefer declarative capability definitions where appropriate.
- Avoid speculative abstractions and cross-application frameworks.

Extensibility must support future Blender capabilities and external
integrations without requiring unrelated orchestration infrastructure.

## Distribution and public release

The repository remains private during development. Public release requires explicit owner approval, a security and licensing review, reproducible installation, useful documentation, and convincing end-to-end demonstrations.

Windows installation and portable operation are priorities. An optional verified Blender download, a packaged bridge executable and a headless container are candidates to evaluate, not committed delivery formats. Do not bundle Blender until redistribution obligations have been reviewed.

The intended open-source bridge must remain genuinely useful without paid services or artificial feature restrictions.

## Ecosystem

The bridge can serve as a public reference product for the Sixtyseven ecosystem. A future Toolbox may integrate it alongside other applications and provide cross-application orchestration and agent collaboration as a separate product. A broader application adapter framework is outside this repository's current scope.

The Toolbox SaaS opportunity is a hypothesis to validate through real user needs, not an existing service or a promise of future features. Internal implementation details and commercial plans should not be published automatically.

## Quality mark

WATCHDOG APPROVED is an aspirational quality mark. No certification is claimed. Use requires a defined, versioned standard, reproducible evidence and explicit approval. The bridge's own test results are evidence, not independent certification.

## Governance

Implementation, review, and release approval are separate steps. No public release or productive deployment without explicit owner approval. See ROADMAP.md for the proposed sequence.
