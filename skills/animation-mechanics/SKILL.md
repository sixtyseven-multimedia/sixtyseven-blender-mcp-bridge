---
name: animation-mechanics
description: Read before moving, turning, scaling or handing over any part. Gives the call order, joint planning, exact operations and the refusals to expect.
metadata:
  version: "0.2.0-draft"
---

# Animation mechanics

Finish the model in its rest pose first. Tool schemas and the user's request win over this text.

## Principle

Motion sits on **carriers** (Empties), not on the parts. A hinge, slide, arm or platter is one carrier; the parts hang below it with `attach`. The parts then stay editable and measurable. Lights and cameras are keyed directly.

## 1. Joint card (write before the first call)

```
joint: rear door hinge
parts: Rear Door            carrier: Hinge Rear Door
pivot: [-0.40, 0.31, 0.48] m   axis: local Z
motion: rotation.z 0 -> 1.745 rad (100 deg), positive opens outward
stops: closed 0, open 1.745      moves with: cabinet (static)
proof: corners at open match the angle; no overlap with cabinet
```

## 2. Call order

1. `blender_get_status`: keep `session_id`. `blender_get_animation`: keep `animation_revision`, check the timeline.
2. For each part to attach: `blender_get_object` with `modifiers: "summary"`; keep `object_revision`. Works for mesh, text and curve.
3. `blender_edit_animation` with `validate_only: true`. Then the same `ops` with `validate_only: false`. Use a new `operation_id` for each real write.
4. `blender_evaluate_animation` at start, end and in between. Compare with the joint card.
5. Every write returns a new `animation_revision`. On `REVISION_CONFLICT` read again; do not guess.

Units: metres, **radians**, whole frames 1 to 3000. fps is 24, 25, 30, 50 or 60.

## 3. A hinge, complete

```json
{"operation_id":"door-01","expected_session_id":"SESSION_ID","expected_animation_revision":"ANIMATION_REVISION","validate_only":true,
 "ops":[
  {"type":"set_timeline","fps":24,"frame_start":1,"frame_end":96},
  {"type":"create_carrier","name":"Hinge Rear Door","location":[-0.4,0.31,0.48]},
  {"type":"attach","object":{"name":"Rear Door","expected_object_revision":"OBJECT_REVISION"},"carrier":"Hinge Rear Door"},
  {"type":"set_channel","target":"Hinge Rear Door","channel":"rotation.z","keys":[
    {"frame":1,"value":0,"ease":"ease_in_out"},
    {"frame":36,"value":1.745,"ease":"constant"},
    {"frame":60,"value":1.745,"ease":"ease_in_out"},
    {"frame":96,"value":0}]}
 ]}
```

`ease` on a key shapes the stretch **from that key to the next**: `constant` (hold), `linear` (default), `ease_in`, `ease_out`, `ease_in_out`. A later `set_channel` replaces all keys of that channel.

## 4. Channels and operations

- Carrier: `location.x/y/z`, `rotation.x/y/z`, `scale.x/y/z` (0.001 to 1000, never 0), `visible` (0 or 1).
- `visible` hides or shows the carrier's attached parts. While it is keyed, those parts are locked for direct transforms, mesh edits and booleans (`ANIMATED_CHANNEL` or an animation refusal): finish modelling first, or `detach` / `remove_channel`.
- Endless rotation: two or more keys plus `"repeat":"continue"` (location and rotation only). Count angles up (0, 6.283, 12.566); they are not wrapped.
- Rigid coupling (gear, linked slide): `couple` gives target = `offset` + `factor` x source. The target channel must not have keys. Calibrate `factor` and `offset` at both stops. `uncouple` removes it.
- Nesting: `create_carrier` with `parent`. Plan the chain from the base to the tip (lift, then arm, then jaw).

```json
[{"type":"couple","target":"Cam Disc","channel":"rotation.x","source":"Gripper Lift","source_channel":"location.z","factor":12.5,"offset":0}]
```

## 5. Passing a part on (handover)

A carried item (record, can, card) gets its **own carrier without parent**. `handover` switches which carrier guides it, from a given frame, keeping its pose.

```json
[{"type":"handover","carrier":"Single","to":"Gripper Jaw","frame":24},
 {"type":"handover","carrier":"Single","to":"Turntable","frame":96}]
```

- Frames ascend; each handover is appended. `remove_handover` with `carrier` removes the last one only.
- At the handover frame both parts must really be at the right place; the pose is kept, not corrected. `local_pose` (location, rotation_euler in the new guide) sets an exact seat instead.
- After a handover let the new guide do the moving; keep the item's own channels still.
- No scaled carriers in a handover chain.
- The reply lists `handovers` with `handover_gap_m` and deviations before, at and after. Read them.
- Do not rename handover items or guides, in the bridge or in Blender.

## 6. Refusals and what to do

| Code | Meaning | Action |
|---|---|---|
| `NOT_AT_REST_FRAME` | Playhead was moved in an animated file | send `[{"type":"return_to_rest"}]` alone |
| `ANIMATED_CHANNEL` | Another tool tried to move an animated or coupled object | change the channel here |
| `REFERENCED_BY_ANIMATION` | Something still hangs on it | detach or remove the handover first |
| `TIMELINE_CONFLICT` | Key or handover outside the range or out of order | fix frames or `set_timeline` |
| `COUPLING_CYCLE` | Parts would drive each other | redraw the chain |
| `ANIMATION_FOREIGN` | Animation made by hand or damaged | do not overwrite; tell the user which object |
| `UNSUPPORTED_CHANNEL` | Wrong object for the channel | attach to a carrier and key that |

Errors name `operation_index`. A failed call changes nothing.

## Not available

Deformation, rigs, physics, cables, motion along a path.
