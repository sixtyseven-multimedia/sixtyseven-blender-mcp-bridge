---
name: animation-timing-staging
description: Read when planning a sequence, animating lights or glow, or moving a camera. Phases, starting values, light and camera operations.
metadata:
  version: "0.3.0-draft"
---

# Timing and staging

Read `animation-mechanics` for the call order. Numbers here are starting points; the user's taste wins.

## 1. Cue sheet (write before keying)

```
shot: reveal the mechanism        fps 24, frames 1-240
1-24    rest, look target: window
25-60   door opens (ease_in_out)
61-72   hold
73-150  record moves to the platter; camera closes in until 130
151-240 platter turns, tubes glow one after another
```

One main action and one look target per shot. Start a follow-up only after the contact it depends on.

## 2. Starting values at 24 fps

- Rest before the first move: 12 frames. Hold on the end pose: 24 frames.
- A move of 36 frames: ease over about 8 frames at each end; `ease_in_out` for mechanics that start and stop.
- A grip, latch or stop stays readable for 4 to 8 frames.
- Constant rotation: `linear` with `"repeat":"continue"`.
- Light groups start 6 to 12 frames apart.
- At another fps keep the seconds, not the frame numbers.

## 3. Light and glow

Two different things: **emission** makes a tube or bulb itself glow; a **light** brightens the surroundings. A convincing lamp usually needs both.

| Channel | Target | Range |
|---|---|---|
| `light.energy`, `light.color.r/g/b` | a light object | energy 0 to 1e6, colour 0 to 1 |
| `emission.strength`, `emission.color.r/g/b` | a mesh with material | strength 0 to 1e6, colour 0 to 1 |

Emission needs `material_scope`:
- `own`: only this object changes; the bridge copies a shared material first.
- `shared`: every user of the material changes together.

Use `material_slot` (default 0) for further slots. The material needs exactly one Principled or Emission node with an unlinked input.

```json
[{"type":"set_channel","target":"Tube L","channel":"emission.strength","material_scope":"own","keys":[{"frame":1,"value":0,"ease":"ease_out"},{"frame":20,"value":4}]},
 {"type":"set_channel","target":"Tube L Light","channel":"light.energy","keys":[{"frame":1,"value":0,"ease":"ease_out"},{"frame":20,"value":30}]}]
```

## 4. Camera

- `look_at` makes a free camera track an object; `up` is `X` or `Y` (default `Y`). A carrier is a good target: move it to move the gaze.
- While tracking, key only `location.x/y/z`. `remove_look_at` frees the camera.
- `camera.lens` (1 to 5000 mm) zooms; `camera.focus_distance` shifts focus (no focus object set).
- Finish a camera move before the next main action.

```json
[{"type":"create_carrier","name":"Gaze","location":[0,0,1]},
 {"type":"look_at","camera":"Camera","target":"Gaze"},
 {"type":"set_channel","target":"Camera","channel":"location.y","keys":[{"frame":1,"value":-6,"ease":"ease_in_out"},{"frame":96,"value":-3.5}]}]
```

A tracking camera cannot be moved, deleted or duplicated by other tools until the tracking is removed.

## 5. Appearing and growing

`scale.x/y/z` on a carrier grows parts from 0.001; attach **before** keying the small size. `visible` on a carrier switches it together with all attached parts, without fading. There is no transparency fade.

## 6. Show it

`blender_render_preview` or `blender_show_preview` with `frames` (up to 8) gives a numbered contact sheet through the scene camera. A still sheet shows poses, not rhythm: say so, and do not claim that the motion feels right.

## 7. Write the video

`blender_start_export` renders in a separate Blender process and returns at once. Never wait inside one call.

1. `blender_get_status`: take `session_id` and check that `export` is in `capabilities`. Without it this bridge cannot write video files; say so.
2. `blender_start_export` with `validate_only:true`, `format:"mp4"`, `name`, `frame_start`, `frame_end`, `width`, `height`, `fps` and a fresh `operation_id`.
3. Tell the user the settings and the frame count, then start without `validate_only` (another `operation_id`).
4. Call `blender_get_export` with the name now and then. Report `done`/`total` and `estimated_remaining_seconds`. Long renders take hours.
5. Only `state:"done"` is finished; `file` is the MP4 below the project root.
6. After a lost connection call `blender_get_export` without arguments before starting anything again.
7. After `interrupted`, `canceled` or `failed`: same `name` and `format` with `resume` set to true. `blender_cancel_export` stops a running job.

The video is H.264 without sound. Stills for presentation: `format:"png"` or `"jpeg"` with `frame_start` equal to `frame_end`.
