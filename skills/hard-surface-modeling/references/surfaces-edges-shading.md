# Surfaces, edges, continuity, shading and topology

Numeric ranges below are heuristics from professional practice, not laws. Sources disagree on exact values, and several public skill packs state fixed metric values that ignore scale. Always scale radii and gaps to the part, then check them visually.

## 1. Surface character

- Plane: truly flat. Check planarity with analyze_geometry. A near-flat surface that is slightly wavy reads as cheap, because reflections wobble.
- Single-curved: curved in one direction only (a cylinder, a cone, a rolled panel). Built from a constant or tapering section. Straight generator lines stay visible and straight.
- Double-curved: crowns, domes, tank shoulders. Rare in products and expensive to get right. Build from section families and check reflections.
- Controlled bulge: a large-radius curvature on a face, which gives a surface tension without becoming a pillow. Its radius is big compared with the face size, and its edges stay crisp. A uniformly puffed face is the toy look; avoid it unless the design is soft on purpose.

A product surface is either flat on purpose or curved on purpose. Mixed, accidental, slightly bowed surfaces are the commonest quality defect.

## 2. Edge taxonomy

Give every visible edge a class and a reason.

- Sharp break: a tiny bevel that only catches light. Used on metal, machined or cut edges and glass edges. Small relative to everything else.
- Chamfer: a single flat facet at roughly 45 degrees. Strong straight highlight, machined and technical look. Needs flat shading or sharp normals on the facet.
- Fillet: a circular arc. Soft highlight band. The default for molded covers.
- Blended or squarer curve: a flatter-then-tighter transition than a circle. Reads premium and avoids the circular-arc look. Approximate it with a bevel profile shape or a two-stage treatment.
- Step or rebate: an offset edge. Reads as assembly and depth.
- Groove or reveal: a narrow channel between parts or panels. Reads as a seam.
- Lip: a small raised rim along an edge. Reads as a seal or a stiffening return.

Choose by material logic: molded plastic tends to fillets and blends, sheet metal to tight radii with visible hems, machined metal to chamfers and small breaks, glass to crisp edges with small arrises.

## 3. Radius hierarchy

- Define three to five radius classes: silhouette radius (the large roundings that decide the outline), cover radius (edges of main surfaces), detail radius (panel edges, inner trims), break radius (visible only as a highlight).
- Neighboring classes differ visibly, a factor of about two or more. Two radii that differ by ten percent read as an error, not as a choice.
- The same role always gets the same class. Do not invent a new radius for every edge.
- Concentric offsets: for a shell, the inner corner radius equals the outer radius minus the wall thickness, so walls stay parallel. If the outer radius is smaller than the wall thickness, the inner corner becomes sharp, and that is a real manufacturing signal.
- A radius must fit: never exceed about half of the narrowest adjacent face, and never exceed what the neighbor fillet leaves.
- Visibility: a radius that is far smaller than the finest feature a viewer can resolve adds polygons without adding a highlight. A radius that is large relative to the part is the toy look. Judge by how many pixels the highlight band covers in the intended close-up.
- Percent-of-size rules from tutorials (a small fraction of the part's size) are starting points. Tier them: large for silhouette, smaller for panels, tiny for breaks. A single global bevel width is the classic amateur mistake.

## 4. Multi-stage sections

Premium products rarely have a single radius edge. A typical edge combines a small break, a larger blend and sometimes a step. Three-stage reading: from far you see the silhouette radius, from medium distance the panel break, from close the micro break. Plan each stage separately. Build them in order from the largest to the smallest, and confirm each in clay before adding the next.

## 5. Continuity

- Positional, G0: surfaces meet with a visible crease.
- Tangent, G1: they meet with equal direction, no crease, but the curvature jumps, which shows as a kink in the highlight.
- Curvature, G2: the curvature matches too, and the highlight flows. Typical target for hero surfaces in automotive and high-end products.
- Higher orders, G3, matter only for the very top class of surfaces.

A polygon mesh only approximates these. A circular fillet between two planes is G1: expect a visible highlight transition. A bevel profile with a flatter shoulder or an extra segment ring softens the transition. Say honestly in your report that the result approximates tangent or curvature continuity; test by looking at a matcap or clay render with strong reflections and moving the view.

Practical stance: most consumer products are satisfied with clean G1 transitions and carefully chosen radii. Use curvature-continuous blends only where a large, glossy surface demands them.

## 6. Steps, rebates, gaps and reveals

- A reveal that is too narrow to catch shadow is invisible; a reveal that is too wide looks like a broken part. Keep one width per product and make depth at least a few times the width so it reads dark.
- A reveal must have a floor or show the neighboring part; never let it open into empty space unless the product is open there.
- A step (one part proud of another) needs a visible height that is consistent, and its edges get a break so they catch light.
- Where two parts overlap, the covering part carries the visible edge; the covered part continues inward and is rarely seen.
- Keep gaps parallel and of constant width, including around corners. A gap that tapers is a modeling error.

## 7. Geometry versus shading

- Silhouette and form come from geometry. A smooth-shaded low-segment cylinder still has a polygonal outline.
- Shading only decides whether normals are interpolated across faces. Blender 4.1 and later has no auto smooth setting: smooth or flat is a face property, sharp edges are an edge property, and custom normals are optional data. A Smooth by Angle style setup is available as a modifier or operator; the bridge exposes the underlying tools (set shading, shade and mark steps in mesh cleanup, weighted normal modifier, bevel harden normals).
- Flat shading: honest for planes and chamfers. Smooth shading: needed for curved surfaces and bevels. Mixed: smooth faces with marked sharp edges so facets split where the design splits.
- Weighted normals: for hard-surface panels with bevels, a face-area weighted normal modifier with keep sharp on makes large faces keep their flat normals while bevels shade softly. It generally needs smooth-shaded faces and clean sharp marks to take effect; verify in a clay render.
- Do not use normal tricks to fake a bevel that the close-up needs. Do not use materials to fake grooves. If it is visible in silhouette or highlight, it is geometry.
- Global smooth shading on a hard-surface object is a symptom. Global flat shading on a curved cover is also a symptom.

Typical artifacts and causes:

- Dark smears across a flat panel: unequal neighboring face areas with plain smooth shading, or a missing sharp mark. Fix with sharp edges and weighted normals.
- Pinching at a point: a high-valence pole on a curved region or a triangle fan. Reroute edge flow or move the pole to a flat area.
- Faceted bevel: too few segments for the radius on screen, with smooth shading off. Add segments or smooth the bevel faces.
- Gradient shading on a long thin triangle: long skinny triangles from a boolean or fill. Add edges or re-triangulate.
- Inverted shading patches: flipped normals. Recalculate and verify.
- Wobbly reflection on a plane: non-planar vertices. Flatten and re-check planarity.
- Shading changes with object scale: unapplied scale. Apply transform before bevel, boolean or solidify.

## 8. Topology

- Density follows curvature and edge treatment. Large flat faces need very few vertices. Tight curves and bevels need segments in proportion to their on-screen size.
- Quads for curved surfaces and anything that will be subdivided. Triangles and n-gons are acceptable on flat, rigid faces that are not subdivided, and they are common after booleans. Avoid n-gons and triangles in curved regions and under subdivision.
- Edge flow follows the direction of curvature and the section. Loops should run around a curved form, not across it arbitrarily.
- Poles (valence other than four) are tolerable on flat areas or where flow must split; keep them off highlighted curved surfaces.
- Matching segment counts where cylinders meet planes or other cylinders keeps loops continuous.
- Support loops for subdivision: loops placed close to an edge hold it tight; placed far, they allow a soft edge. Subdivision shrinks a form. The bridge cannot author edge creases or bevel weights, so hold edges by geometry (selective bevel, loop cuts, offset loops) or avoid subdivision for the part.
- Non-subdivided hard surface: bevel width and segments decide the look; sharp marks and weighted normals decide the shading; the mesh must stay manifold and free of tiny sliver faces.
- Quality is not polygon count. A part that reads well at 2000 faces beats one at 200000 that shows pinches. Spend polygons on silhouette curves and bevels that the camera sees.
