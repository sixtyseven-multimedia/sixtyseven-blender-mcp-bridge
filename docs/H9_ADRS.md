# H9 architecture decisions

| ADR | Decision | Current implementation |
| --- | --- | --- |
| A1 | Declarative patches | One ordered `edit_material_graph` call, capped by count and bytes. |
| A2 | Explicit reuse | A matching node and type can be reused with `if_exists: "reuse"`. An equivalent link is a no-op. |
| A3 | Journal plus dry run | Disposable copy, reverse rollback, g2 verification and `ROLLBACK_INCOMPLETE` if restoration cannot be verified. |
| A4 | Exact identifiers | Node names and exact socket identifiers are the write addresses. |
| A5 | Default-deny authoring | Pinned Blender introspection generates an explicit node/socket/property allowlist and F01-R semantic bounds. |
| A6 | Managed texture references | Graphs bind a managed image name. Import embeds validated bytes to prevent unchecked reloads. |
| A7 | Isolated UV operations | Numerical projections and edits use base-mesh data. Unwrap and pack use a disposable mesh and temporary scene. |
| A8 | Shared preview pipeline | Material mode uses the existing render tools, with temporary data ownership and bounded native/widget output. |
| A9 | Portable definitions | `bridge-material/1` binds parameters to surface fields and bounded graph operations. |
| A10 | Stable existing tool behavior | Additive shading/material preview fields on protocol 1.2; the legacy assignment operation remains available. |
| A11 | Closed C1 publication | Flat tool schemas with action-specific refinements. Inline definition JSON is transported as text. |
| A12 | Bounded scope | No baking, texture painting, hair/particles, compositor or Geometry Nodes authoring in H9. |
| A13 | Budget gate | Source and dist catalog checks enforce 62/61 tool inventories and the 210,000-byte total cap. |
| A14 | Skill separation | Workflow and review advice live in skill documents. The tool contracts carry validation, fields and bounds. |
| A15 | Local assets | No remote asset fetching. Authenticated Blender calls are loopback-only and files are rooted in the configured project. |

The approved g2 codec quantizes node layout to 0.01 Blender units.
Smaller position changes alone share a revision. Socket values and
other state retain their separately defined canonicalization.
