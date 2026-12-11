# Failure diagnosis and quality criteria

Two lanes stay separate: validity (is the mesh sound) and design quality (is it a convincing product). A pass in one lane never stands in for the other. Tool success, a clean analysis, a low failure count and a polygon count are diagnostic hints only. A high polygon count with a simple main form can mean detail was used instead of form; a low count can be perfectly right. Look at the evidence.

Tags: [heur] heuristic; [practice] common practice.

## 1. Review set (neutral clay, no materials)

Front, side, top, an iso view from above and one oblique from below, plus a close view of the hardest joint. Add a matcap or glossy clay render for highlight flow. Add a section (bisect on a variant or raycast measurements at stations) for every hollow body, recess, molding and insert. Add wireframe only for topology questions.

## 2. Rubric: eight dimensions, scores 0 to 3

Silhouette, proportion, depth, surface quality, edge hierarchy, detail hierarchy, joints and gaps, consistency of form language. 0 clearly defective, 1 weak, 2 acceptable, 3 convincing. Any 0 blocks completion; a 1 in silhouette, proportion or depth blocks the next level. A score needs a named view or measurement; unchecked items are NOT_CHECKED, never a pass.

## 3. Failure catalog

For each: symptom, usual cause, test, fix. IDs are stable for reports.

| ID | Symptom | Cause | Test | Fix |
| --- | --- | --- | --- | --- |
| M1 | Front looks good, side is a flat box | translated the front only | side and top view, section | plan outline plus sections; rebuild the body as a section family |
| M2 | Ornament looks like a plate stuck on | no guide from the carrier, no foot | side view of the ornament | derive guide from carrier section; sweep or loft with a foot |
| M3 | Everything soft, toy-like | unreflected global bevel or global smooth, no class decision | edge classes in close clay | assign classes, restore planes, mark sharp, weighted normal |
| M4 | Raw sharp edges everywhere, CG look | no edge break | close view, highlight | K1 break at least on visible edges |
| M5 | Huge bevel on a box faking a rolled form | radius above about a quarter of face extent | silhouette and highlight | construct the form with sweep or loft |
| M6 | Hollow body is a surface | no inner shell | section, thickness check | build inner shell; check wall |
| M7 | Insert floats or intersects | no seat, no gap plan | closeup, measure distance | seat with lip; planned gap |
| M8 | Gaps and steps wander | neighbors lack a common geometric basis (frame, outline, guide, thickness rule) | measure at three stations | shared outline plus offset |
| M9 | Method chosen by habit | no translation line or comparison | plan and method record | write the line; compare two methods |
| M10 | Detail pile on a weak form | detail used to repair a primary defect | squint test; primary gate | back to sections; remove detail until the mass works |
| M11 | Self-granted scope reduction | difficulty answered by dropping a feature or lowering detail without approval; documented is not approved | feature list vs scene | change request; restore; escalate |
| M12 | Green checks declared as quality | validity lane mistaken for design lane | rubric missing | score the rubric from views |
| M13 | Block-out left as final | placeholder never replaced | name and shape of each part | replace by designed profile or list as open |
| M14 | Twisted loft | wrong correspondence, order or start point | closeup shading, wire | same count, start, direction; reorder |
| M15 | Overlap at tight turn of a sweep | profile larger than path radius | analysis self-intersection, closeup | smaller profile or larger radius; miter vs round |
| M16 | Uniform density everywhere | no hierarchy | squint test | let one area lead; reduce elsewhere |
| M17 | Shading faceted or smeared | flat or smooth set wrongly, coarse form | clay highlights; read back shading | set shading explicitly, add real geometry, weighted normal on planes |
| M18 | Materials or lights hide a weak form | judged in color | clay view | judge only in neutral clay |
| M19 | Radius classes not coordinated | nested walls or concentric edges mismatched | section | inner radius equals outer minus wall |
| M20 | Wire-like ornament | no section thickness | closeup | give profile and thickness |

## 4. Quality criteria (measurable where possible)

- Three orthographic views each show an intended silhouette, not a rectangle by default.
- At least three distinguishable edge classes in a close clay view when the object has more than one role of edge. [heur]
- Gaps and steps between neighbors constant within a stated tolerance by measurement.
- Hollow and transparent bodies show wall thickness, interior and seat in a section.
- Every ornament has foot, guide curve and section; no float, no unexplained overlap.
- No part is an unlabeled primitive; names show function.
- Highlights flow along edges and curved surfaces without kinks in a glossy clay view.
- Report lists deviations, marks which are approved, and lists open assemblies.
- Defects are sorted into blocking and non-blocking; no blocking defect remains at the final gate.

## 5. Fix discipline

Name the cause first. Change one cause at a time on a variant; render the same views again. After three attempts on one defect, re-plan. Keep a short change log per part. Do not hide a weak form with detail or color.

## 6. Reading tool statistics carefully

Few failed tool calls show technical success, not modeling competence. Unused tools are not a defect: a tool is right when it solves the part best. Dominant analysis calls with few measurements or sections can indicate validity lane dominance; check whether sections and neutral views were really reviewed.
