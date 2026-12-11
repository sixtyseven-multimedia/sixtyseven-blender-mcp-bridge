---
name: assembly-and-interior-architecture
description: Functional assemblies and interiors: carriers, frames, inserts, seats and mountings, fits and gaps, hollow bodies and wall thickness, transparent bodies with real interior volume, visible interior, and manufacturing-plausible construction.
metadata:
  version: "0.1.0-draft"
---

# Assembly and interior architecture

A product is a set of parts that fit, hold and reveal each other. This skill supplies the construction knowledge for assemblies, hollow and transparent bodies and visible interiors. Method and gates come from modeling-workflow-and-gates, profiles and sections from profile-and-section-construction, edges from edge-hierarchy-and-surface-quality, tool mechanics from bridge-basics. Tool schemas win over this text. Numbers marked [heur] are heuristics.

## Principles

1. **Function first.** Decide what carries, what frames, what is inserted, what closes, what shows. Decoration goes on parts that exist.
2. **Every part has a seat.** An insert rests on a seat with a defined fit; a mounted part has a foot, collar, socket or clip. Nothing floats; nothing overlaps by accident.
3. **Fits are written down.** Gap, clearance, wall thickness and seat depth are numbers in the plan, with their drivers (see profile-and-section-construction). Measure them after building.
4. **Interior is a volume.** A transparent or luminous body is shell plus content; build the content to the level the camera and the material will reveal, and state the level.
5. **Hollow means wall.** A hollow body has an outer shell, an inner shell, a defined wall and a defined rim, proven in a section.
6. **Make it plausible to make.** Name how each part could be made (molded, cast, turned, sheet, glass, wood) and let the material logic drive radii, walls and joints.

## Procedure

1. List parts with function, layer (carrier, frame, insert, cap, fill, ornament, light), neighbors, joint type and visibility.
2. Define drivers (wall, gap, seat depth, clearance) and the common basis (frame, axes, outlines).
3. Build carriers and seats first, then inserts, then caps and trims, then fills and ornament.
4. After each assembly step, verify fits by measurement and section.
5. Review the interior through a section view, a cutaway or a transparent test render, and report which level was built.
6. Clean up helper geometry; list open assemblies.

## Where to read next

| Need | Read |
| --- | --- |
| Layers, joints, seats, fits, gaps, mountings, visibility planning | [assemblies and fits](references/assemblies-and-fits.md) |
| Hollow bodies, wall thickness, transparent bodies, interior levels, light bodies | [hollow and transparent bodies](references/hollow-and-transparent-bodies.md) |
| Manufacturing logic, material cues, verification plan, reporting | [manufacturing logic and verification](references/manufacturing-logic-and-verification.md) |

Load at most two references at a time.

## Limits to state honestly

There is no dedicated section view mode in the preview; sections are made from measurement queries, cut variants (bisect on a variant) and transparent test renders. Solidify and shell operations only approximate walls near sharp corners; verify walls with measurements. Real glass optics are out of scope; transparency is a material setting. State these limits when they affect the evidence.
