---
name: modeling-workflow-and-gates
description: Mandatory modeling method for any manufactured or designed object: translate design intent into construction on a shared geometric basis (reference frame, guide curves, matched sections, edge classes, functional assemblies), choose and justify methods, iterate under proportional gates, never lower the approved design ambition on your own.
metadata:
  version: "0.1.0-draft"
---

# Turn design intent into construction

Knowing the vocabulary of good modeling is not enough. The common failure is the step between "what the designer wants" and "which geometry makes it": a band that must follow an arch becomes a flat plate, a side wall that must have a shape stays a box, a hollow body stays a surface. This skill makes that step explicit, checkable and mandatory. It supplies the method; the skill hard-surface-modeling supplies judgement and vocabulary, and bridge-basics supplies tool mechanics. Tool schemas always win over this text.

## Core rules

1. **Translate before you build.** For every main part write one translation line: intent -> construction class -> method -> expected section or view -> check. No creation call for a main part without its line. Read the translation table first.
2. **Build bodies, not silhouettes.** Every part needs a front, side and top answer. A shape that exists only as an extruded front outline is not finished, whatever the details look like.
3. **Share the geometric basis.** Parts that meet derive from one consistent foundation, not from independent guesses: a common coordinate frame and reference planes, reference surfaces and guide curves, matched sections, symmetry axes, defined gaps and wall thicknesses, and written dependencies between parts. A single offset guide profile is one way to get this, not the only one; many assemblies need several guides. Decide the basis before the parts that depend on it, and revise it deliberately when a part shows it is wrong.
4. **Edges are decisions.** Assign an edge class to every visible edge group before beveling. One global bevel is legitimate when all affected edges were deliberately given the same class and the uniform treatment is justified by the design. Forbidden is the unreflected blanket bevel, and any edge left raw by accident.
5. **Function before decoration.** Carrier, frame, body, insert, cap, light or glass come first; ornament sits on a part that exists. Every transparent or luminous body has a real interior volume and a seat.
6. **Gates support the work.** Use the lightest gate level that covers the risk (G0 simple, G1 assembly, G2 complex) and do not skip the declared level. Gates judge evidence; they do not forbid iteration (see the loop).
7. **No self-granted simplification.** Construction difficulty never justifies lowering the approved appearance, function or detail level on your own. You may choose a different construction or a geometric approximation yourself when it preserves the agreed intent and function sufficiently. A material deviation in appearance, function or approved detail level needs the owner's explicit approval; a documented deviation is not an approved one. Deferring work is allowed only when the owner deferred it; record it as an open assembly, not as a finished part.
8. **Valid is not good.** Tool success, clean analysis and polygon counts are diagnostic hints, never quality evidence. Judge neutral clay views and sections against the plan.

## Working loop

1. Classify the task (simple, assembly, complex) and declare the gate level. Read gates-and-escalation.
2. Read the object: gesture, ratios, three views, materials and manufacturing logic. Use hard-surface-modeling design thinking when unsure.
3. Write the plan: guide curves and plan outline, at least the sections the level requires, part list with joints, edge classes, translation lines. See translation-table and profiles-sections-and-assemblies.
4. Compare methods for each complex part (at least two candidates, one written decision). See methods-and-combinations.
5. Build the primary form, then secondary, then tertiary, judging each against its gate. Iterate freely: a provisional secondary form, a test cutter or temporary helper geometry may be built early to judge how primary forms work together, and you may jump back to an earlier level. Mark every temporary object as such and remove or promote it before the final gate. What may not happen is hiding a blocking defect of a lower level under higher-level detail.
6. Review with neutral clay views, sections and measurements. Use failure-diagnosis-and-criteria to name causes; fix the cause, never hide it with detail.
7. Report: intent, translation per part, method decisions, evidence, deviations, open assemblies, risks. Numeric facts and design judgement stay separate.

## Where to read next

| Situation | Read |
| --- | --- |
| Turning an intent or a reference detail into geometry | [translation table](references/translation-table.md) |
| Choosing between extrude, sweep, loft, revolve, edit chain, boolean, modifiers; combining tools | [methods and combinations](references/methods-and-combinations.md) |
| Guide profiles, matched sections, edge hierarchy, assembly layers, interiors, ornament seats | [profiles, sections and assemblies](references/profiles-sections-and-assemblies.md) |
| Plan templates, gate levels, change requests, escalation, final report | [gates and escalation](references/gates-and-escalation.md) |
| Something looks wrong; scoring a result | [failure diagnosis and criteria](references/failure-diagnosis-and-criteria.md) |
| Practicing a skill or calibrating your eye | [reference drills](references/reference-drills.md) |

Load only what the current decision needs: at most this file plus two references at once, and always the translation table before the first creation call.

## Capability honesty

Name each technique as supported, achievable by combination, limited or missing. For a limited or missing one you may choose an alternative construction or approximation yourself if it preserves the agreed intent and function sufficiently; say so in the plan and the report. If the result would differ materially in appearance, function or approved detail level, stop and ask for the owner's explicit approval (change request in gates-and-escalation). A documented deviation is not an approved deviation. Never claim CAD-grade surfaces for a mesh approximation. Report a real tool gap once, with evidence, and do not stop the task for it.

## Before you declare anything finished

Check the rules again: translation lines exist for all main parts, sides and tops were judged, every visible edge group has a deliberate class, gates were passed at the declared level, no blocking defect remains, no material deviation lacks the owner's approval, and open assemblies are listed as open.
