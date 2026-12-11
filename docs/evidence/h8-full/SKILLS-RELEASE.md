# H8 Skill-Freigabeliste

Die Dateien sind lokale Entwürfe. Der Paketstand und seine Digests bleiben erhalten. Die Tabellenwerte sind die SHA-256-Digests der Entwurfsdateien.

| Entwurf | Version | SHA-256 | Offen |
| --- | --- | --- | --- |
| [bridge-basics](../../skills-drafts/h8-full/bridge-basics/SKILL.md) | 0.2.0-draft | `2d573f4cff68144671127aba0ea7e3cc28b59be46f9535bbd47afbdff839dc35` | Owner-Freigabe |
| [director](../../skills-drafts/h8-full/director/SKILL.md) | 0.2.0-draft | `cf7109b22de29426e3bdb96ecad0ace1b626569e11d08af35ca3e4a76b82ddf1` | 8 Praxisläufe nach Installation |
| [precision-and-spatial-planning](../../skills-drafts/h8-full/precision-and-spatial-planning/SKILL.md) | 0.2.0-draft | `cb2f248f81d91f1ca6ad89f0e1a12863741cd97ba5a6ded11c735d364be12932` | Owner-Freigabe |
| [product-design-and-construction](../../skills-drafts/h8-full/product-design-and-construction/SKILL.md) | 0.2.0-draft | `6cd08578fd986850246be7a5fbf63da07acd57a99b63f6e895c2033f56a321e7` | Owner-Freigabe |
| [visual-and-geometry-qa](../../skills-drafts/h8-full/visual-and-geometry-qa/SKILL.md) | 0.3.0-draft | `2158fe3a44945bc333f74c0eaa56cf5a3032098d1091d0b15d88b2bf2479c660` | Owner-Freigabe |

## Werkzeugabgleich

- **bridge-basics** prüft `blender_select_elements (criteria, direction, extreme, rim, boundary, expected_count, mesh_revision)`, `blender_tag_elements (expected_tag_revision, expected_session_id)`, `blender_organize_objects (join)`.
- **director** prüft `blender_measure`, `blender_select_elements`.
- **precision-and-spatial-planning** prüft `blender_measure (bounds, distance, intersects)`.
- **product-design-and-construction** prüft `blender_create_solid`, `blender_create_sweep`, `blender_analyze_geometry`, `blender_measure`, `blender_add_modifier (modifier_type, weighted_normal)`, `blender_get_object (modifiers)`, `blender_select_elements`, `blender_mesh_construct (steps, cap, role)`, `blender_mesh_bevel (selection)`.
- **visual-and-geometry-qa** prüft `blender_measure`, `blender_analyze_geometry (checks)`, `blender_select_elements`, `blender_render_preview`.

Ausgabebegriffe wie `selection_hint`, `changes` und `not_excluded` wurden mit den vorhandenen Blender- bzw. Messproben abgeglichen. Die Entwürfe für Bridge Basics und Produktdesign verwenden nur lokal verfügbare Modellierwerkzeuge. Für einen eigenen Hartflächen-Skill fehlt ein belegter Zusatznutzen.
