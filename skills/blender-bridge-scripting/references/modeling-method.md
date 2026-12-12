# Modeling method

Heuristics drawn from one product build (a jukebox from a single reference image, 283 objects). Marked [heur] where nothing but that build supports them.

## Before the first object

1. **Analyze the reference.** List silhouette, symmetry, main masses, repeated elements, materials, light direction and what is unreadable. Do not invent detail for unreadable areas without saying so.
2. **Proportions and hierarchy.** Measure in reference pixels. Name primary forms (outline, main body), secondary forms (arches, columns, window) and tertiary forms (ornament, lettering, small hardware).
3. **One frame, one unit.** For a front view reference: x right, z up, y away from the viewer, z zero on the floor. One unit equals a fixed pixel count, so that measured values go into the code directly [heur].
4. **Silhouette first.** Outline and main masses before any ornament.
5. **Parametrize assemblies.** Shared drivers (widths, radii, heights) live in one place; mirrored parts come from one definition.

## The loop

6. Render the whole as soon as the main forms exist, at low resolution.
7. Put your render beside the reference and list differences yourself, largest first. Do not wait for the user to find them.
8. Sort each difference: **construction error** (holes, intersections, floating parts, wrong dimension) or **design error** (weight, proportion, readability, color, light). They need different fixes.
9. If an approach fails as an idea, generate it anew. In the test build, thin separate spikes for a crest were replaced by a solid plate with thicker strokes, and lettering that read as the wrong digit was redrawn.
10. Change material and light together; a material judged under wrong light is judged wrong.
11. Judge ornament in the full frame. Strokes that look right close up vanished at product distance and needed about a third more radius [heur].
12. Finish with geometry checks, a material check and one look at the whole.

## Freehand lettering and ornament

Define each glyph or scroll as a few control points, smooth them, sweep two or three nested radii (shadow, edge, face). Render the word alone once and read it as a stranger would.

## Without a local runtime

The method is unchanged. Compute outlines and rings in small batches, send them with create_mesh or create_sweep, and keep a table of part name, parameters and returned revision.
