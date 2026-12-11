# Highlight review and diagnosis

Edge and surface quality is judged by eye on controlled views, backed by measurements for sizes. Validity (a sound mesh) and appearance (looks designed) stay separate; a clean analysis never proves a good edge.

## 1. Review set

1. Neutral clay in three orthographic views for silhouette and edge presence.
2. A glossy clay or matcap render in iso from above and from below left or right for highlight flow.
3. A close view of every edge class at its hardest place (corner, junction, terminal).
4. A section through a typical edge when the profile matters, rendered or measured.
5. Wireframe only for topology questions.

Use the same views before and after each fix.

## 2. What to read

| Observation | Meaning |
| --- | --- |
| thin bright line on every edge | uniform small break; no hierarchy |
| two clearly separate highlight bands on one edge | multi-stage profile working |
| doubled or blurred stripe | stage widths too close, or normals problem |
| highlight stops abruptly or jumps | tangency break or curvature jump at a joint |
| highlight flows through a joint | continuity |
| dark tick marks at corners | pinched topology or shading artifact |
| flat region with a gradient | long faces smoothed; use weighted normals or flat |
| wobbling highlight on a flat plane | non-planar vertices, check planarity |

## 3. Continuity levels (read in clay)

Position only (G0): surfaces meet, but the highlight breaks. Tangent (G1): the highlight continues without a break, curvature may jump. Curvature continuous (G2): the highlight flows smoothly with no visible change of tempo. For product work aim for G1 on blends and G2 on visible premium surfaces; accept G1 where construction limits require it and report it [practice]. No continuity analysis tool exists in the bridge; judge by highlights.

## 4. Failure catalog (edges and surfaces)

| ID | Symptom | Cause | Fix |
| --- | --- | --- | --- |
| E1 | uniform soft look, toy-like | blanket bevel without class decision | assign classes, keep planes crisp |
| E2 | raw sharp edges | no breaks | add K1 on visible edges |
| E3 | no hierarchy | classes within 1.5 times of each other | separate or merge classes |
| E4 | huge bevel imitating a shoulder | blend over a quarter of the face extent | construct as profile |
| E5 | inconsistent radii around a part | no family | rebuild with the family ratio |
| E6 | doubled stripe | stages too close or normals | adjust ratio, set normals |
| E7 | pinched corners | profile ignores plan radius | profile along plan outline |
| E8 | smeared shading | missing break, bad topology | break, loops, weighted normal |
| E9 | faceting on curves | too few segments | raise segments |
| E10 | kink at a joint | mismatched tangents or curvature | rebuild transition from a shared guide |
| E11 | wall changes thickness at corners | inner radius not derived | radius equals outer minus wall |
| E12 | edge classes present in numbers but not visible | too small for the view | judge at the reading distance, adjust |

## 5. Scoring edge quality (0 to 3)

0: no deliberate edges, defects visible. 1: edges treated, no hierarchy or visible defects. 2: classes recognizable, sizes plausible, minor flaws. 3: clear hierarchy, classes by role, flowing highlights, no artifacts, joints continuous. Give a view or measurement as evidence for every score.

## 6. Fix discipline

Name the cause, change one thing, re-render the same views. After three attempts on one defect, re-plan the edge group (class, method) instead of patching. Report the remaining limits (continuity level, approximation used).
