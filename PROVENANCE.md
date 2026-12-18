# Project provenance

This repository starts from a modified snapshot of [bakaroart/blender-chatgpt-mcp](https://github.com/bakaroart/blender-chatgpt-mcp), as identified by the original package metadata. The original MIT license and copyright notice are retained unchanged in `LICENSE`. The upstream baseline is commit d21a6a4 (see "Upstream baseline" below); this import does not claim to preserve upstream Git history.

## Initial Sixtyseven development snapshot

- Source: `bridge-poc03-3a-20261125-174744.zip` (2026-11-25).
- Archive SHA-256: 62bbd8e4d0950abee1fd8c86a3a19ef751f9533dbe3ecb2aef0e46e6c07190b3
- Development milestone: Phase 03.3a (material write hardening).
- Reported local evidence: 35 Python unit tests, seven permanent material-write mutations, Blender 5.3 material runtime test, and live MCP checks of 36 tools. These are prior development results, not a fresh CI certification.
- Dependencies, build outputs and Python bytecode excluded from import.
- Original package metadata and documentation remain pending a deliberate branding and compatibility review. Historical `BASELINE.sha256` is retained as historical evidence, not a checksum of this import.

The repository is private during development. Public release and any Watchdog quality designation require separate review.

## Upstream baseline

Original upstream commit: d21a6a4 (Clarify scratch setup troubleshooting). The original Git history is retained.

## H8.1a geometry measurement

The H8.1a design considered [Sculta 0.4.6](https://github.com/wrong-nebula/sculta/tree/00e82449f6bc806a746f0d839e329c84250fed1c), licensed GPL-3.0-or-later, as a conceptual reference for geometry queries and QA. Implementation and tests follow the project-owned H8.1a contract and reference prototype. No Sculta code, text or dependency is included.

## H8

Der Gesamtauftrag und die Werkzeugverträge der internen H8-Planung dienen als Konzeptquellen. Die Umsetzung nutzt die projekteeigene Bridge, die Blender-Data-API und BMesh sowie die im Repository vorhandene Vertrags- und Blender-Testinfrastruktur. Aus den Entwurfsquellen wurde kein externer Code übernommen.
