# Planning and patterns

Principle: decide what each layer, mask and input does before you place a node. Patterns here are principles with parameter ranges; they are not copy-paste graphs.

## 1. The graph plan

Write a table:

| Item | Content |
| --- | --- |
| Zones | Each zone, its substance and finish |
| Layers per zone | Base, coat, sheen, transmission, emission |
| Masks | What separates areas: geometry, texture, noise, vertex attribute |
| Inputs | Coordinates, images, attributes, geometry data |
| Outputs | Which engine target, which displacement approach |
| Checks | Previews to run |

A good plan fits on half a page. If it does not, split into node groups or into several materials per zone.

## 2. Layering approaches

| Need | Approach | Note |
| --- | --- | --- |
| A glossy clear layer over a base (paint, lacquer, varnish) | Principled coat weight, roughness and IOR, optionally a separate coat normal | [shader] In the Principled layer order the coat sits above the base and thin film, with sheen on top of the coat; use it before mixing two BSDFs |
| Fabric fuzz, velvet rim | Principled sheen weight, roughness, tint | [shader] adds a grazing-angle fuzz layer |
| Two different substances in different places | Mix of two shaders driven by a mask | The mask must be monochrome, Non-Color |
| Thin interference colours (soap, oil, coating) | Principled thin film thickness and IOR | [shader] only a visible effect at certain thicknesses and angles |
| Layers that Principled cannot express (a glossy layer between two others, a custom specular) | Dedicated BSDF nodes mixed by weights, or layer weight / fresnel as mask | Mixing BSDFs by a constant weight is not energy-aware layering; prefer a coat where possible |
| Emission zone | Emission colour and strength on the shader, masked by area | Keep the mask sharp or soft by intent |

Rule: a mix weight of exactly 0 or 1 in a mask is clean; a weight of 0.5 over the whole surface is a design smell. [heur]

## 3. Mask sources

| Source | Gives | Typical use |
| --- | --- | --- |
| Texture or image | Painted or generated structure | Labels, wear patterns |
| Noise, Voronoi, Musgrave-style procedural | Organic breakup at a chosen scale | Dirt, stains, roughness variation |
| Geometry data (pointiness, bevel, ambient occlusion, curvature-like) | Edge wear, crevice dirt | Wear that follows geometry [shader], engine support varies |
| Vertex or face attribute | Zone selection by tag-derived data | Material zones and per-face variations |
| Layer weight, Fresnel | View-dependent blend | Rim effects, coat control |

Rule: look at the mask alone first (route it to emission or inspect it in a preview) before using it.

## 4. Detail and scale

Three scales, built in this order: large (shape and colour zoning), medium (grain, brushing, bumps), fine (micro roughness). [emp] Each scale needs its own coordinate scale; do not generate all three from one noise. Anchor scale to real size: know how big a texel or a noise cell is in millimetres.

## 5. Anti-repetition

Break repetition at more than one scale: mix two scales of the same pattern, rotate one copy, add a low-frequency variation, use a mask that is not periodic. [emp] A plain tile is visible beyond a handful of repeats at reading distance.

## 6. Positive and negative

- Positive: a lacquered shell: base colour with slight value variation, coat for the gloss, a subtle roughness break at medium scale, a darker edge mask in a worn zone.
- Negative: two shaders mixed 50/50 to "make it glossy"; a noise texture wired straight into base colour at full strength; a bump chain wired in series with a normal map by accident.

## 7. Performance

Fewer nodes, fewer textures, less recomputation. Transmission, subsurface and thin film cost render time; add them only when the preview shows a benefit. [heur]
