---
name: animation-qa
description: Read before calling any animation finished. Measured checks for stops, collisions, jumps and handovers, and how to report them.
metadata:
  version: "0.2.0-draft"
---

# Animation QA

No claim without a measured value or a named frame.

## 1. Set limits first

For each moving part: end pose, allowed gap and the pairs that could collide. Example: door corners within 0.5 mm of the hinge formula; platter seat gap 0 to 0.2 mm; no overlap arm to magazine.

## 2. Measure every frame

`blender_evaluate_animation` takes up to 64 frames, 32 objects and 32 pairs per call. Cover the whole range in packets and repeat the last frame of a packet as the first of the next.

```json
{"expected_animation_revision":"<animation_revision>","frames":[1,2,3,4],
 "objects":["Rear Door"],"pairs":[{"a":"Rear Door","b":"Cabinet","min_gap_m":0.0005}],"continuity":true}
```

The reply gives per frame local and world transforms, and per pair `overlap`, `min_gap_m`, `volume_overlap` and `clear`; `largest_jump_m` over the sampled frames; `rest_frame_restored`.

## 3. Checks

- **Stops and pivots:** end pose equals the joint card; points on the axis do not move.
- **Collisions:** every frame, not only key frames. `volume_overlap: "unknown"` (open mesh) is not a pass: report it.
- **Contained bodies:** a part completely inside another can have no surface contact; check `relation`.
- **Jumps:** compare `largest_jump_m` with the fastest intended step.
- **Handovers:** before, at and after each switch: position and angle. The item rests on its seat and moves with its new guide.
- **Return:** if the sequence should end where it began, compare the first and last matrices.
- **Order independence:** some frames again, backwards: same values.
- **Looks:** a contact sheet of 4 to 8 frames including every contact moment. Check that the image reached you; a widget shown to the user is not proof that you saw it.

## 4. Report

```
range checked: 1-96, every frame
door: open 100.0 deg at 36; gap to cabinet min 1.1 mm (frame 3); no overlap
handovers: 24 gap 0.000 mm; 96 gap 0.000 mm
not checked: rhythm (stills only), cable clearance (not modelled)
```

State open items plainly. Acceptance of timing and look belongs to the user, who can play the timeline in Blender.

## 5. Keep

Evaluation leaves the file at its rest frame. Ask the user to save; the bridge does not overwrite the open file.
