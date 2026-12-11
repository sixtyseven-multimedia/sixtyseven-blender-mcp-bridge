# Architecture

The integration has two local components.

1. The Blender add-on starts an authenticated HTTP JSON bridge bound to `127.0.0.1`. It uses Python standard-library networking only.
2. The TypeScript MCP server speaks MCP over STDIO, validates tool input with Zod, calls the bridge over local HTTP with bearer authentication, and returns MCP `structuredContent`. It opens no network listener.

The Blender add-on targets Blender 5.1 or newer. Older Blender 3.x and 4.x releases are not part of the supported compatibility surface.

Blender Lab also publishes a general MCP server for Blender. This project deliberately takes a narrower approach: fixed tools, typed schemas, bounded file writes, and no arbitrary Python execution.

Codex starts the server as a local child process. For ChatGPT connector setups, the Secure MCP Tunnel client starts it the same way. One server process serves every peer of its connection; there is no isolation between chats or users. In both modes, this project does not call OpenAI Platform APIs and does not use `OPENAI_API_KEY`; model usage and quota belong to the Codex or ChatGPT surface that invokes the MCP tools.

HTTP bridge worker threads never call `bpy`. They authenticate, parse bounded JSON, validate request envelopes, enqueue jobs, and wait. A `bpy.app.timers` callback runs on Blender's main thread and drains the command queue into fixed dispatcher functions.

The H8.0 protocol version is `1.1.0`. TypeScript and Python maintain matching conceptual schemas and stable error codes.

## Shader Capability Discovery

Shader discovery separates Blender registration, declared bridge
support and actual socket write eligibility.

The capability policy is explicitly allowlisted and defaults
to denial. Exact material and top-level node names identify
the inspection target. Socket direction and identifier
identify sockets within that target.

Discovery exposes typed default values, RNA constraints and
blocking reasons through bounded read-only operations.

TypeScript validates structural and semantic response invariants.
Discovery does not authorize or perform shader writes.

See [BMB-02.2 Engineering Evidence](BMB-02.2-EVIDENCE.md)
for verified behavior and known limitations.

`blender_batch_operations` is intentionally omitted in v1. Reliable rollback cannot be claimed across supported Blender versions without deeper undo-stack testing, and the brief allows omitting the batch tool when safe rollback is not demonstrably implemented.

## H8.0 status and preview

The operation-status request reads a bounded session registry from the authenticated HTTP worker without waiting for Blender's GUI timer. Scene rendering and temporary Workbench scenes use the normal main-thread queue. The STDIO catalog exposes preview metadata and its UI without issuing a render during discovery.

## H8-Varianten und Journal

Strikte TypeScript-Schemas und Blender-unabhängige Python-Validatoren prüfen die Aufrufe. Die Geometriearbeit läuft über die Blender-Hauptthread-Queue. Der H8-Variantenpfad ändert eine abgetrennte Mesh-Kopie, validiert sie und verknüpft das neue Objekt erst im Veröffentlichungsschritt. Das Journal erfasst die zur Rücknahme nötigen Blender-Datenblöcke und die Änderungen für die Quittung. Die Rezept- und Attributgrenzen sind in [Modellieren](MODELING.md) dokumentiert.

## H9 shading and render state

Bridge protocol 1.2.0 adds material graph authoring, lifecycle and slot
operations, managed images, UV tools, material analysis and a reference
library. The graph path uses a versioned snapshot and g2 revision.
Publication of patches follows validation against a disposable copy.
Material slots also have a separate digest because a mesh revision does
not include slot material references. Slot and UV writes share the
session and operation-ID replay mechanism.

UV numerical operations use base-mesh data. Unwrap and pack edit a
disposable mesh in a temporary scene and only copy the resulting loop
coordinates back. Material preview similarly builds a temporary scene
with its own camera, world, calibration meshes and lighting.
