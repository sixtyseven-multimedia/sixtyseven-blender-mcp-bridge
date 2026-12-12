---
name: lighting-and-atmosphere
description: Calibrate light, sky, local fog, depth of field and glow with paired Blender previews.
metadata:
  version: "0.1.0-draft"
---

# Lighting and atmosphere

Start from one camera, a reference image and a short statement of what must stay readable. Record the engine, resolution, view transform, exposure and sample count. Use AgX at zero exposure as a starting point for a new study. Preserve existing settings in an established scene.

## Light the form

Read the lighting revision and inspect the target names. Use an area light for a broad highlight, a point for compact sources, a spot for a bounded beam and a sun for directional shadows. Increase the sun angle for softer shadow edges. Adjust an area light's width and height independently with a rectangular shape. Spread affects Cycles. Check temperature against a neutral surface before grading.

Render a baseline with stats enabled. Place small normalized regions over the brightest lettering, a dark recess and a midtone. Coordinates start at the upper left. Check mean RGB and luma, clipping percentages and the 99th percentile. Retain the same framing for each comparison. Use lighting mode to separate illumination from surface color, then check the original materials in scene mode.

## Isolate changes

Get a fresh revision before writing. Use the current session ID and a unique operation ID. Validate the planned change, then use a new operation ID for publication. For linking, name an emitter and its receiver or blocker list. Compare both the intended receiver and an excluded patch. Retain the restore token when changing visibility. Test camera and glossy visibility separately in Cycles.

## Sky and atmosphere

Use a managed image for the environment. Compare the direction of its brightest reflection against the desired key. When using a sky, test two elevations and inspect the floor shadow. Global haze can extinguish distant illumination from the sun or environment. Prefer a local volume around the beam. Start with low density and raise it until the shaft separates from its surroundings. EEVEE uses single scattering and has camera-ray limitations. Compare the final look in the delivery engine. Consult the material skills for glass and emissive surfaces.

## Finish

Focus on a named subject and vary f-stop with the camera fixed. Compare Laplacian variance in the same textured region. Enable bloom for preview first. Inspect a narrow region around a highlight and a distant dark patch. Keep the effect only if the halo adds separation without lifting the whole background. Report the engine, measurement regions, unresolved clipping and any remaining visual tradeoffs.
