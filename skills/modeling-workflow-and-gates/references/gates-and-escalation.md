# Gates, plans, change requests and escalation

Method scales with the task. A small creative study gets a short plan and one review; a complex product gets a full plan and several gates. The anti-simplification rule and the escalation path apply at every level.

## 1. Choose the gate level and say it

State the level in the first line of the plan: G0, G1 or G2. The owner or reviewer may raise or lower it. Thresholds are rules of thumb. [heur]

| Level | When | Plan artifact | Gates |
| --- | --- | --- | --- |
| G0 simple | one part or a study, about three parts or fewer, no fits | mini plan, about five lines | one final review |
| G1 assembly | about four to twelve parts, fits and gaps, hollow bodies or insets | plan with plan outline, two or more sections, part and joint list, translation lines for main parts | primary gate, secondary gate, final review |
| G2 complex | more than about twelve parts, several assemblies, a reference image as target, transparent or interior bodies | full plan: guide curves, section family, feature list with minimum scope, method decisions, edge classes with sizes | primary, secondary, tertiary gates plus an independent review against the target |

Raise the level when risk is higher than the part count suggests (tight fits, glass, a reference to match). Never lower it to save effort after a gate failed.

## 2. Mini plan (G0)

```
level: G0
object, gesture: one phrase
views: front/side/top in one line each
edge classes: which groups get which class
method: why this method (one line), translation line for the main part
review: views and one measurement
```

## 3. Full plan (G1 and G2)

```
level: G1 or G2
intent: object, use, gesture, material and manufacturing logic
target: reference, ratios (width : height : depth), reading distance
geometric basis: coordinate frame and reference planes, reference surfaces and guide curves, named sections with dimensions (relative to L_min), symmetry axes, gaps and wall thicknesses, dependencies between parts
parts: name | function | layer (carrier/frame/insert/cap/ornament/light) | neighbors | joint | visibility
translation lines: intent | class | method | guide and sections | expected evidence | checked by
method decisions: candidates, criteria, choice, fallback (for each complex part)
edge classes: role -> class -> size
feature list with minimum scope: what must exist at the end
open assemblies: what is deliberately deferred, by whom, and its planned translation
review set: views, sections, measurements, order
```

Keep each field short. Only write fields that a gate will actually check.

## 4. Gates and evidence

Gates are checkpoints inside an iterative process, not a waterfall. Defects are either **blocking** or **non-blocking**. Blocking: the primary form fails in any required view (silhouette, proportion, depth, section family), a main part is a placeholder or a front-only extrusion, an opening has no seat or insert logic, a required feature is missing, or the geometry is invalid for its use. Non-blocking: secondary refinements, edge polish, detail density, minor gap deviations within tolerance. A blocking defect of a lower level must be fixed at its cause before the work is called done; it must never be covered by higher-level detail. Non-blocking defects may be carried forward on a written list and fixed later.

Allowed and encouraged: building a provisional secondary form early to judge the primary forms together, test cutters, temporary helper geometry, jumping back and rebuilding a part, comparing variants. Mark helper objects as temporary and remove or promote them before the final gate. Re-open a passed gate when later work shows it was wrong.

At each gate fill, per check: the evidence (view name, section, measured value with tolerance), the plan item it belongs to, and the result (pass, fail, not checked). Items not checked are not passes.

| Gate | Passes when |
| --- | --- |
| Primary | no blocking defect; silhouette reads in front, side and top; proportions match the plan within tolerance; the mass has the planned sections; no part exists only as an extruded front outline |
| Secondary | divisions, openings, steps and major radii exist as planned; neighbors derive from the same basis (frame, guide, outline, drivers); gaps and steps are constant (measured); every opening has carrier, frame, insert and seat; edge classes are visible in clay |
| Tertiary | detail follows reading distance, sits on real parts, does not compete with the mass; ornament has foot and guide; no feature dropped without a request |
| Final | all gates passed at the declared level; report written; open assemblies listed as open |
| Independent review (G2) | a reviewer in a fresh context scores the rubric from the evidence set without your reasoning |

Order inside a gate: structure first (sections, measurements), then clay views, then close-ups.

## 5. Anti-simplification rule

The approved design ambition is fixed by the owner or the brief. Difficulty in construction never entitles you to lower it. Forbidden by yourself: dropping a feature, merging parts to avoid a fit, replacing a profile by a box, replacing a curved form by a flat one, replacing an ornament by a texture, or declaring a placeholder finished.

Allowed by yourself: change method, split the part, build a test variant, retry with another strategy, and choose an alternative construction or geometric approximation that preserves the agreed intent and function sufficiently (for example lofted stations instead of a true compound surface, with the same visible form and gap logic). Record such a choice in the method decision.

Needs the owner's explicit approval: any material deviation in appearance, function or approved detail level. A documented deviation is not an approved deviation. When unsure whether a change is material, treat it as material.

### Change request (when the scope must change)

```
feature: what would change
reason: the measured or observed obstacle (evidence)
effect: what the viewer will lose
alternatives tried: methods and results
options: keep/replace/defer with consequences
decision needed from: owner or reviewer
```

Wait for a decision; continue with unaffected parts meanwhile.

## 6. Escalation path when a construction fails

1. **Diagnose**: name the failure class (see failure-diagnosis-and-criteria) and its cause (section, method, correspondence, scale, shading, budget).
2. **Try two repairs** from different angles (for example another method and a corrected guide), each on a variant; compare evidence.
3. **Reduce risk without reducing scope**: split the part, build a smaller test, change order of construction, or use an approximation that keeps intent and function.
4. **Roll back** to the last accepted version.
5. **Report** with evidence and options, using the change request format, and wait for the owner when the remaining option is a material deviation. Do not ship a simplified result as if it were the goal.

After three failed attempts on the same defect, re-plan the part (go to the translation line and method decision) instead of patching.

## 7. Deferral

Work the owner deferred is an open assembly. Record: what, who deferred it, the planned translation line, and what the current stand-in is. A deferred area is not a defect and not a finished part. Never use deferral as an escape from a hard part.

## 8. Final report

Intent and gesture; per main part: translation line, method decision, evidence; edge classes used; gates with results; measured values and tolerances (numbers separate from judgement); deviations and approximations; open assemblies; features not implemented with reasons and decisions; remaining risks. Tool success and analysis cleanliness are listed as diagnostics, not as quality.

## 9. Keeping the rules in force during long sessions

At every gate, re-read the plan header, the feature list and this file's rules. Do not rely on memory of the first message.
