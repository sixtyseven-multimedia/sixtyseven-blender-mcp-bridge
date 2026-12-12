---
name: studio-and-product-photography
description: Build repeatable product lighting for chrome, glass, lettering and recessed assemblies.
metadata:
  version: "0.1.0-draft"
---

# Studio and product photography

Read the product bounds and identify the visible silhouette, hero material and small detail that must survive at the output size. Check construction with product-design-and-construction. Choose a camera and leave it fixed throughout lighting comparisons.

## Choose a starting rig

- Use three_point for a neutral shape study. Move the key to describe the dominant curve and keep the fill weaker.
- Use product_softbox for a painted body. Set the backdrop far enough behind the object to avoid a hard horizon. For a cyclorama, inspect the transition between floor and wall in a grazing view.
- Use chrome_softboxes for metal. Read the reflected strip along each bevel. Place a black flag where adjacent highlights merge and a white reflector where a dark edge disappears.
- Use backlight_rim for clear glass or backlit lettering. Light the far edge and check the front label separately. Consult the glass and emission guidance before changing the shader.
- Use record_chamber_fill for an interior. Aim a low-power source at the rear wall, then inspect the first row of parts and the deepest cavity.

Give each rig a short unique name and a list of target objects. Inspect the returned members. Update intensity on that group for subsequent passes. Remove only groups owned by the bridge. Record any visibility restore tokens and revert temporary changes after review.

## Capture

Check whether the chosen engine supports the desired shadow catcher and reflection behavior. In Cycles, test a named floor as a shadow catcher against the intended background. For a reflected card, hide it from camera rays while keeping glossy visibility. Render a control with the card disabled and inspect both the reflection and silhouette.

Use one neutral lighting preview and one scene preview with production materials. Compare the same regions at the same sample count. Inspect lettering at delivery size and chrome at full resolution. Use visual-and-geometry-qa for the final inspection. Record camera name, dimensions, engine, file format, alpha requirements, active rig, preview settings and remaining issues.
