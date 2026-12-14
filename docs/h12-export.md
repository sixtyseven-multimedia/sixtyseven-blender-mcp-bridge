# H12 export · bridge protocol 1.6.0

Use the server and add-on from the same checkout. Check for `export` in
`blender_get_status.capabilities` and supply the current session ID.

## Start

Example arguments for `blender_start_export` (replace the example UUID).

```json
{
  "name": "portrait",
  "operation_id": "portrait-1",
  "expected_session_id": "a1087f22-0339-4239-8c31-f90e86f34eff",
  "format": "png",
  "frame_start": 1,
  "frame_end": 24,
  "width": 1080,
  "height": 1350,
  "transparent_background": true,
  "exclude_objects": ["Floor"],
  "validate_only": true
}
```

Omit `validate_only` to run. Use a fresh operation ID for each distinct write.
Only one export runs per project. Snapshot saving is synchronous. The external
Blender worker renders independently and retains the snapshot and job data in
`exports/<name>/`. Budget space for the uncompressed snapshot. Relative paths
are remapped, but external assets still need to remain available.

Set equal start and end for a still. Output numbers start at the requested
start frame. Changing fps samples fractional source times through the last
source frame. JPEG uses .jpg. MP4 requires even dimensions and retains its PNG
sequence. Transparent output is available for PNG. Width and height are
independently configurable from 64 to 4096 pixels. A job allows 7200 output
frames, 1–4096 samples and up to 32 exclusions.

An explicit `camera_name` overrides all marker-bound cameras in the worker
copy. Omit it to preserve camera cuts, including when encoding MP4.

For GLB, supply the same identifiers with `"format":"glb"`. Omit image and
video options. The default `web` profile uses Draco and 2048-pixel textures
with JPEG quality 85 where alpha permits. Use `"profile":"full"` for original
texture resolution without Draco. Override with `texture_max_size`,
`compress`, `lights` or `cameras`. Animation is detected automatically.
Use `animation:false` for a static export. A frame range requires animation.
Shape-key animation counts toward automatic detection. Applying non-armature
modifiers to a mesh with shape keys would discard its morph targets, so
validation rejects that combination with the object and modifier names.
Geometry Nodes instances on meshes are realized for export. The worker
compares evaluated source geometry against GLB nodes and imports the GLB
into an empty scene without generating bone display meshes. Review
`report.json` for checks, large files and material or animation losses.
World lighting, area lights, procedural nodes and compositing need separate
review. Check appearance under comparable lighting.

## GLB material baking

Both profiles enable `bake_materials` by default. Set it to `false` for direct
material translation only. Cycles uses the CPU in the worker copy. Meshes
with procedural base or emission colors receive individual materials and
a separate UV atlas. Shared source materials therefore retain object-specific
coordinates. Existing render UVs remain available for source textures.
The web profile caps baking at 2048 pixels, with smaller maps for small
parts. `texture_max_size` can further limit the resolution.

During `stage=baking`, inspect `bake_object`, `bake_channel`, `bake_done` and
`bake_total`. Canceling or losing the worker restarts the GLB bake on resume.
The report lists baked objects, channels, resolutions and elapsed seconds.
The baked result is static. Facing gradients approximate the export camera
view and cannot track a viewer moving around the model. Check the named
simplifications for unsupported shaders, volumes and Grease Pencil elements.

## Monitor and recover

* Call `blender_get_export` with no arguments to list jobs or with
  `{"name":"portrait","preview_frame":1}` to retrieve a small JPEG.
  Omit the frame for status only. GLB has no image preview.
* `state` is `running`, `encoding`, `done`, `failed`, `canceled` or
  `interrupted`. Only `done` means the output is complete; MP4 and GLB then
  report `file` (relative to the project root) and `file_bytes`.
* MP4 is MPEG-4 with H.264 video and no audio. `quality` selects the encoder
  level. The target is always `exports/<name>/` below the project root.
* Dropping the MCP or tunnel connection does not affect a running export.
  After a lost response, call `blender_get_export` without arguments before
  starting again. Repeating the identical call with the same operation ID
  returns the original result.
* Canceling or resuming removes unfinished scratch files.
* `blender_cancel_export` takes the name. The launching session can stop its
  child immediately. Another session signals the worker to stop at the next
  checkpoint. A render or encoder call in progress can delay that stop.
* To continue after `interrupted`, `canceled` or `failed`, submit the same
  name and format with `resume:true`, current session and a new operation ID.
  The original snapshot and settings are reused. Existing frames are skipped.
  GLB export and MP4 encoding restart their respective single-file steps.
* Invalid progress metadata marks that job as failed. Other jobs remain
  accessible. A failed new snapshot or worker launch releases its name.
* Progress comes from atomic JSON updates. An OS lock distinguishes a long
  frame from a terminated worker. After an early crash during launch a new
  session allows 60 seconds for startup. No PID from a file is signaled.
* `keep_awake:active` requests idle sleep inhibition during the job.
  Lid closure, manual sleep, shutdown and update restarts can still interrupt
  work. The monitor may sleep. No power plan or shutdown action is configured.
