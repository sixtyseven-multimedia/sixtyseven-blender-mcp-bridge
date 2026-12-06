---
name: product-design-and-construction
description: Design a convincing physical product or object before and while modeling it - brief, form hierarchy, proportions, construction logic, part plan, edge treatment, colour and material intent, and staged review. Use when asked to create, redesign or improve an object, device, furniture, appliance or prop, especially when "looks good" or "realistic" matters.
license: MIT
metadata:
  version: "0.3.0-draft"
  bridge-reference: "1b67b09c5406969c024ceb3d9b82e52d92487fe9"
  requires-skills: "bridge-basics, precision-and-spatial-planning"
---

# Product design and construction

Decide what the object is and how it is built before creating geometry. Details never rescue weak proportions.

## 1. Brief (write it down before the first write)

- Purpose, user, setting, viewing distance, the views that will be judged.
- Overall size and the one or two dimensions that fix the scale.
- Character in concrete terms ("calm, soft-edged, two-tone" rather than "modern").
- Must have, must not have, explicit colour wishes.
- Label every value **measured** (from the user or a source), **estimated** (from a reference) or **chosen** (your design decision).

Ask only for what would change the construction; otherwise state the assumption and continue.

## 2. Concept (short; skip it when the design is fixed by the user or a reference)

- Name the one thing people should recognise: a silhouette, a proportion or a signature detail. One sentence.
- When the task leaves room for design, sketch one to three different directions in a line each (for example different silhouettes or construction approaches), choose one and say why. For a faithful reproduction or a narrow brief, skip the alternatives.
- Pick a coherent family before detailing: one form language, one family of edge radii, one family of materials and colours. Deviate on purpose, not by accident.
- Keep this to a few lines. The concept never overrides the brief or measured dimensions.

## 3. Form hierarchy

1. **Primary form:** 1-3 volumes that carry the silhouette.
2. **Secondary forms:** openings, panels, handles, feet, major controls.
3. **Tertiary detail:** fillets, seams, screws, markings.

Finish and check one level before starting the next. Squint test: the primary form must be recognisable in a front, a top and an iso view without any detail.

## 4. Proportion and composition

- Choose one module (for example a control diameter or panel margin) and derive spacings from it.
- Prefer a few clearly different sizes (large : medium : small) over many near-equal ones.
- Align edges and centres to shared datums; if two things are almost aligned, align them or separate them clearly.
- Keep equal margins equal. Give controls room for a hand.
- Check visual weight: bases, feet and rims should look as heavy as their job requires, not as thick as the default primitive.

## 5. Construction logic

For each part answer: What is it? How would it be made (shell, sheet, turned, extruded, cast, upholstered)? What holds it to its neighbour? What does it rest on?

- Nothing floats. Every part connects through a named joint.
- Curved parts attached to flat ones need a transition, a flat seat or a visible gap on purpose.
- Material changes happen at part boundaries or shadow gaps.
- Thickness is visible at openings and edges; avoid zero-thickness surfaces.
- Repeated parts are identical and evenly distributed. Mirrored counterparts: an odd number of negative scale factors mirrors an object and flips its face orientation; prefer building the mirrored half as its own mesh, or check normals afterwards.

Put this into a part table (name, role, form, size, joint, material, colour) and derive positions with `precision-and-spatial-planning`.

## 6. Edges and surfaces

Real objects have no perfectly sharp edges. Set edge radii as a deliberate family (for example large on the body, small on panels, minimal on trim) relative to the part size, not as one fixed number. Flat faces stay flat shaded; curved surfaces smooth. Check silhouettes for visible faceting at the judged size and raise segment counts only there.

## 7. Colour and material intent

- Start with a dominant, a secondary and at most one accent colour.
- Keep contrast where function needs it (controls against body).
- Say what each material should read as (painted metal, matte plastic, rubber, wood, glass). Say which of these the available material fields can only approximate.
- Metals look dull without something to reflect; glass and fine textures are limited. Report this rather than compensating with unnatural colours.
- Rendered colour depends on lighting and the view transform; compare the image with the intent and do not assume the input value is what is seen.

## 8. Stages and gates

| Stage | Done when |
|---|---|
| Contract | brief and part table written |
| Blockout | primary volumes at real size, dimensions confirmed, silhouette views pass |
| Construction | all parts present, joints as planned, no leftovers |
| Detail | edge family and details applied, nothing regressed |
| Presentation | materials, camera and light show the form |

Judge each requirement as **pass / fail / unclear**; unclear is not pass. Fix the largest problem first. Keep a change only if nothing that passed before now fails. After two failed attempts change the construction approach; after three, tell the user what is not working.

Aesthetic acceptance belongs to the user. See [references/design-review.md](references/design-review.md).
