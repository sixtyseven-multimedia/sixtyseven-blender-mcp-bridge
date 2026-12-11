# Typography and SVG

The bridge publishes `blender_create_text` and `blender_import_svg`. The two sides use protocol 1.3.0. The installed skill inventory continues to require a separate Owner approval for a new skill.

## Lettering

Create editable text with `result: curve`, or evaluate it directly with `result: mesh`. Use the returned revision when converting an editable bridge text or SVG curve to a mesh. The conversion creates a new object. Existing swept-curve conversion remains available.

Text is NFC-normalized and limited to 64 printable characters. Width, size, offset location, extrusion and bevel use Blender units with the release's metre convention. The native extrusion value extends to both sides of the glyph plane. A positive extrusion requires a welded manifold result. A zero extrusion can produce flat filled geometry.

The built-in font uses Blender's Bfont dataset. The bridge restricts the built-in repertoire conservatively. Confirm unfamiliar glyph geometry in preview. An external static font uses a project-local path such as `fonts/lettering.ttf`. The bridge reports font hash, embedding flags and any readable license records. The owner determines the allowed uses of that font. File-size, table, glyph and outline budgets apply. Variable, color, collection, and CID-keyed fonts are outside the supported subset. External fonts are packed into editable lettering and deduplicated by packed bytes. Mesh-only outputs do not retain a newly loaded font.

## SVG outlines

Put a UTF-8 document under `svg/`. Import paths and basic outlines from a validated, bounded SVG. Export strokes and text as paths first. CSS, referenced content and effects are unsupported. SVG colors do not become Blender materials. Import preserves fill geometry, permits explicit even-odd contours and supports simple closed linear compound contours under nonzero winding. Compound nonzero Bézier and intersecting nonzero contours require a revised export. Keep overlapping filled shapes in separate objects. The native importer can be unavailable in installations that lack Blender's SVG importer.

The byte budget is 512 KiB, with up to 256 XML elements, 64 shapes and 3,000 weighted segments, subject to per-path and nesting limits. Arc segments consume four budget units. Specify `target_width` to fit the result to the mount. Without a fitted width, unit and DPI conversion determines the scale.

## Follow-on candidates

- Text-on-path should preserve an editable text source and use an explicit baseline curve revision. Evaluate twist, spacing and self-overlap before publishing. Prototype under the existing tool budget.
- Revision-guarded text inspection and variants should return layout metadata without host paths. Keep the original text immutable.
- Stroke expansion and path offset need an explicit join/cap rule, tolerance and self-intersection policy. Do geometry comparisons before adding fields.
- Per-path material mapping should use exact material names and retain the current SVG import restrictions. Gradients and external assets require a separate design.
