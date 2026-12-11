# Sweep, loft and revolve practice

All details are checked against the bridge tool schemas ([fact]); heuristics are marked.

## 1. Choosing a generator

| Form logic | Generator |
| --- | --- |
| round tube with per-point radius, no profile design | curve with bevel sweep (create_curve, sweep_profile) |
| constant profile along a path (moulding, rail, frame) | create_sweep with circle, rounded rectangle, polygon outline (with arcs and holes) or a profile curve object |
| non-round profile along a sampled path with up vector | sweep_custom_profile (explicit 2D profile, path points, up vector) |
| profile with scale or twist along the path | create_sweep with stations (at, scale, twist) |
| changing or morphing section | loft_profiles with equal-length 3D sections, resample as needed, alignment as given or nearest, interpolation linear or smooth |
| turned form (column, lens, knob, ring) | create_solid revolve with a radius-height profile, caps or closed profile |
| constant section from a plan outline (housing, plinth, panel) | create_solid extrude_outline, with arcs, holes and hole patterns |
| rounded block as a block-out or true uniform radius | create_solid rounded_box (hollow option) |

## 2. Sweep notes

- Path kinds: points, helix, curve object. Join miter for sharp corners, round for rounded; check tight turns for overlap.
- Profile kinds: circle, rounded rectangle, polygon outline with arcs, curve object. A polygon outline can describe a stepped profile.
- Stations: `at` is the position along the path; scale and twist modify the section; use few stations and verify intermediate positions.
- Caps close open ends; leave them off when the end joins another part.
- Max chord error controls tessellation: smaller value gives smoother arcs and more triangles; choose by on-screen size.
- Shading: set shading explicitly at creation; read it back.

## 3. Loft notes

- Sections are ordered lists of 3D points; all the same length. The surface is built by linear quad connections between neighbors; smooth interpolation adds intermediate sections [fact: description]. No automatic correspondence is made.
- For a closed section, use the closed option; check that the first and last points are not duplicated.
- Resample equalizes point counts on different outlines; verify the result.
- Cap ends only when the end is exposed.

## 4. Revolve notes

- Profile points are (radius, height) pairs; the axis is vertical. Close the profile or use caps for a closed body.
- Segment count: choose by on-screen size; 32 to 64 for large visible rounds, 16 to 24 for small [heur].
- A hollow turned body: a profile that goes up the outside and down the inside with the wall between; check the wall by measurement.

## 5. Extruded outlines

- Outline points with arc spans give true round corners; holes cut openings; hole patterns repeat holes in a grid.
- Height is the extrusion; use stacked outlines with consistent offsets for steps.
- Edge breaks follow after construction (selective bevel).

## 6. Combining generators

- Revolve for turned parts plus sweep for rings and beads along them.
- Extruded outline for the body plus sweep for a frame around an opening, derived from the same outline.
- Loft for a transition plus extruded outline for its end plates.
- Loft stations from a derived guide for an arch body with depth plus sweep for its trim band.
- Edit chain (inset, extrude) on a generated body for recesses and steps.
- Boolean cutters for openings; give the cut edge its own class afterwards.

## 7. Method decisions

For each part with more than one plausible generator, write four lines: candidates, deciding criteria (section control, guide sharing, edge result, risk), choice, fallback. See modeling-workflow-and-gates for the format.

## 8. Checks

Measure at three positions, check ends, view in front, side, top, and a section; analyze geometry for closure and self-intersection; look at highlights along the path. A single end check is not a verification.
