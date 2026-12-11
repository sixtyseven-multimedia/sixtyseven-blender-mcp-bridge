---
name: typography-and-lettering
description: Design readable three-dimensional lettering and import bounded SVG outlines into Blender.
metadata:
  version: "0.1.0-draft"
---

# Typography and lettering

1. Measure the mounting surface. Reserve clearance for counters, apostrophes, bevels, panel edges and hardware.
2. Choose editable lettering for wording that will change. Use a project-owned SVG when the silhouette already has approval or the design needs bespoke lettering.
3. Start with `blender_create_text` and `result: curve`. Set `fit_width` to the measured width. Keep this object as the editable master.
4. Verify the glyphs in a front preview. Distinguish the apostrophe, digit 6 and digit 7 before polishing materials. For an external font, use a project path under `fonts/` and verify the owner has the appropriate rights for the intended Blender file and output.
5. For a dimensional emblem, aim for 3 to 8 mm of total straight extrusion. Set the extrude input to half that depth, 1.5 to 4 mm per side of the glyph plane. Choose bevel depth within the tool limit and keep the requested bevel when checking the solid. Measure the final Z bounds including bevel against the mount and inspect the counters in a grazing view.
6. Use `blender_convert_to_mesh` with the returned revision when downstream mesh tools require it. Keep the editable original. Inspect the result with `blender_analyze_geometry` before using solid operations.
7. For vector artwork, put geometry in `svg/`, convert text and strokes to outlines before exporting, and check the approved hole and fill semantics in a front preview. Use separate objects for overlapping filled shapes.
8. Assign an existing material and evaluate the lettering at the intended viewing distance. Use a second lighting angle to distinguish material highlights from geometry problems.

Return the measured width and depth, the editable and mesh object names when both exist, and any glyph, font metadata or outline limitations. Keep tool limits in force and ask for a revised source asset when the design exceeds the supported geometry.
