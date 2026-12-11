---
name: profile-and-section-construction
description: Constructing forms from cross sections and guides: designing profiles, matched sections along shared guide curves, sweep, loft and revolve practice, changing sections, plastic relief and ornament, and bodies that follow curved carrier surfaces.
metadata:
  version: "0.1.0-draft"
---

# Profile and section construction

Most convincing product forms are sections moved along guides. This skill teaches how to design the section, choose the guide, and turn them into geometry with the bridge's construction tools. Method and gates come from modeling-workflow-and-gates, edge treatment from edge-hierarchy-and-surface-quality, tool mechanics from bridge-basics. Tool schemas win over this text. Numbers marked [heur] are heuristics.

## Principles

1. **Section first.** State the section at named positions before building. If you cannot draw it in words (steps, radii, wall), you are not ready to build.
2. **One guide, many parts.** Parts that follow the same path derive their guide from one curve or one reference surface section, not from separate estimates.
3. **Pick the generator by form logic.** Constant section along a path: sweep. Turned form: revolve. Changing section: loft of stations or sweep with stations. Constant section from a plan outline: extruded outline. Negative volumes: inset and extrude or cutter.
4. **Stations carry the design.** For a loft or varying sweep, decide how many stations, where, and why; denser where curvature or section changes fast.
5. **Seat what you attach.** Anything applied to a carrier has a profile, a guide taken from the carrier, and a foot sunk into it.
6. **Approximate honestly.** Compound curvature is built from stations; state the approximation and check highlights.

## Procedure

1. Name the guide curves (path, plan outline, axis) and write the section family: sections at start, middle, end or at each change.
2. Choose the generator per part (see sweep-loft-revolve-practice); write a method decision when more than one fits.
3. Build one clean test segment if the shape is new; check section and orientation.
4. Build the part; verify at the named positions by measurement or section.
5. Attach dependent parts using the same guide; check seat and gaps.
6. Review in front, side, top and section; fix the cause (guide, section, correspondence) rather than patching.

## Where to read next

| Need | Read |
| --- | --- |
| Designing profiles, steps, matched sections, guide curves, correspondence | [guides and sections](references/guides-and-sections.md) |
| Using sweep, loft, revolve, extruded outlines, stations, scale and twist, tight turns | [sweep, loft and revolve practice](references/sweep-loft-revolve-practice.md) |
| Relief, ornament, bodies on curved carriers, tapering and swelling | [relief, ornament and curved carriers](references/relief-ornament-and-curved-carriers.md) |

Load at most two references at a time.

## Limits to state honestly

There is no NURBS or true surface patch, no knife projection onto curved faces, no shrinkwrap or projection in the bridge stack, and no variable-radius bevel along one edge. Compound surfaces are approximated by lofted stations or swept sections. Say so in the plan and the report; keep the visible form and function intact, and ask the owner for approval when the approximation would change appearance or function materially.
