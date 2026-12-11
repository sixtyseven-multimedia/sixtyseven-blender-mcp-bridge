# Normals, shading and subdivision

Facts tagged [fact] were checked against Blender 5.3.0 and the bridge schemas.

## 1. Flat, smooth and angle-based

- Flat shading gives each face one normal: crisp facets, right for crisp flat parts and technical edges.
- Smooth shading interpolates normals across vertices: right for rounded forms, but smears across sharp corners and long flat faces.
- Smooth by angle shades smooth below an angle threshold and keeps larger angles sharp. In Blender 5.3 the per-mesh auto smooth property no longer exists; smooth by angle is an operation (default 30 degrees, keep sharp edges on) [fact]. The bridge tools set shading as flat or smooth on a variant (set_shading), shading on creation of solids, sweeps and lofts, and the cleanup steps shade and mark (sharp, seam). Always read back the shading state after a creation or edit.

## 2. Choosing shading per object

| Object | Shading |
| --- | --- |
| simple technical block with chamfers | flat, or smooth only on the rounded areas |
| turned or revolved body | smooth around the axis; sharp rings kept by geometry or marking |
| rounded box or bevelled housing | smooth with bevel-driven normals, weighted normal where planes are large |
| lofted or swept organic-like form | smooth |
| faceted ornament | flat |

## 3. Bevel-driven normals

Harden normals and face strength on a bevel keep the big faces flat while the bevel itself shades smooth; weighted normal with a suitable weight and threshold does the same on a whole object (modifier defaults: weight 50, mode face area, threshold 0.01) [fact]. Use them when large planar faces show shading gradients near beveled edges. They do not fix bad topology.

## 4. Shading defects and causes

| Defect | Likely cause | Fix |
| --- | --- | --- |
| dark or bright streaks across a flat face | long thin triangles, uneven vertex normals | clean loops, flat shade the plane, weighted normal |
| visible facets on a round form | too few segments | more segments or subdivision |
| creases where smoothness is intended | split normals, sharp marking | clear sharp marks on that group |
| smeared highlight at corners | no edge break | add K1 break or support loop |
| inside-out faces | flipped normals | recalculate or flip normals (cleanup step), verify with normal orientation check |

## 5. Subdivision surface

Subdivision rounds a coarse quad mesh into a smooth form; the form shrinks, and hard-surface detail is controlled by support loops or creases. In Blender 5.3 the modifier defaults are levels 1 viewport and 2 render with creases on [fact]. Creases are stored as edge attributes; the bridge tools do not author crease weights [limit]. For hard-surface bodies prefer geometry that is already modelled (sweeps, bevels, profiles) over subdivision; for soft product forms use a clean quad cage with support loops placed by hand (offset loops, loop cuts) and check the result in glossy clay views. A subdivision modifier after a bevel changes radii; plan the support rather than stacking blindly.

## 6. Topology that supports shading

- Quads along edge flow; tri and n-gon only on flat planes that stay flat-shaded.
- Poles (valence not four) placed on flat areas, not in the middle of curved highlights.
- Edge loops follow curvature; spacing grows with the radius.
- Analysis: poles and normal orientation checks exist in analyze_geometry; use them as diagnostics, not as proof of quality [fact].

## 7. Report

State for each part: shading mode and why, how normals were handled around bevels, whether a subdivision stack was used and its support, and any shading limit met.
