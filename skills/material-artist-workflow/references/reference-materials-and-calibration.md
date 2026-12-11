# Reference materials and calibration

Principle: you cannot see a material in isolation. You see it against something. Reference materials and ladders give you that something, so judgement becomes comparison.

## 1. What an archetype is

An archetype in `blender_material_library` is a parametrised, generic definition of a substance family (polished metal, glossy plastic, lacquer with coat, clear glass, diffuser, lit panel, wood, stone, fabric and similar). It is data, not a recipe for an object. It exists to calibrate your eye and to give a sound start. It is never the target; the brief is.

Workflow with an archetype (Level 2):
1. `blender_material_library list` and pick the nearest family.
2. `get`: read the learning block. For each parameter it gives the meaning, a typical range, the unit or scale, the effect of too low and too high, the source class, and the common mistakes with their symptoms and tests.
3. `instantiate` with explicit parameters and a clear material name.
4. Preview the instance in the contact sheet with your own variant next to it.
5. Change one parameter per iteration, guided by the learning block.
6. Record which parameters you moved and why. A deviation without a reason is a defect.

## 2. Calibration ladders

A ladder renders one parameter at several steps in one image. Build them from instances of one archetype with one parameter changed per material (up to six per contact sheet).

| Ladder | Parameter | What you learn |
| --- | --- | --- |
| Roughness | roughness from low to high in even steps | where highlights soften, where reflection turns diffuse; the perceptual scale is non-linear [shader] |
| Reflection | IOR or specular level | how little difference 4 versus 8 percent makes on rough materials, and how much on smooth ones |
| Metal tint | base colour from silver to gold to copper | what warm and neutral metals look like in your surround |
| Coat | coat weight and coat roughness | depth versus plain gloss |
| Transmission | thickness and absorption | tint growth with thickness |
| Emission | strength at fixed exposure | where colour turns white |
Use the same geometry, light preset and exposure for all steps. A ladder is a measurement; do not mix changes.

## 3. Comparing your material with the archetype

Render both in one sheet. Look for differences in:
- highlight size and edge softness (roughness),
- rim brightness at grazing angles (IOR, coat),
- body colour value (albedo),
- how the surround appears in the reflection (finish, metalness),
- depth impression (coat, subsurface).
Name the parameter that is most probably responsible. Test it. Do not replace your design with the archetype's values.

## 4. Mistake identifiers

Archetype learning blocks list typical mistakes with identifiers; `blender_analyze_material` reports the same identifiers where it can detect them. When you see an identifier in an analysis result, read the matching entry in the archetype's learning block: it names the symptom, the cause and the test. Use the same words in your critique so a reviewer can follow.

## 5. Limits

- An archetype's typical range is not a measurement of your substance. Its source class (measured, datasheet, textbook, heuristic) tells you how far to trust it. Say so in your report.
- Archetypes are generic and do not know your geometry, scale or light. Always check on the real object.
- If no archetype fits, say so and build at Level 1 or 3; do not force a poor match.

## 6. Saving your own definitions

Save a material to the project library only if it is generic and reusable. Give it a learning block if you can: parameter meaning, range, effect, typical mistakes. Do not save one-off materials made for a single object. Export marks parts the format cannot hold; do not call such an export complete.

## 7. Positive and negative

- Positive: a lacquered shell compared side by side with the coated-paint archetype; the coat roughness is reduced from 0.1 to 0.04 after the sheet shows a softer highlight than the reference; the change is recorded.
- Negative: copying the archetype's values blindly and declaring the zone done.
- Negative: changing roughness, IOR and colour at once, then not knowing which fixed it.
