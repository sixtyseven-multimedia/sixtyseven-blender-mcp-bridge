# Material workflows

H9 Rev. 2 has been tested exclusively with Blender 5.3.0, build
02f0899d78e3. Begin with `blender_get_status` and check for bridge
protocol 1.2.0. Use a disposable working scene for material studies.

## Coated paint

Use `blender_create_or_update_material` with `material_name: "Paint"`,
`base_color: [0.35, 0.023, 0.036, 1]`, `metallic: 0.65`,
`roughness: 0.27`, `coat_weight: 0.92` and `coat_roughness: 0.08`.
Compare a sphere and a chamfered box under the same studio lighting in
`blender_render_preview` with `view_mode: "material"`. Use the separate
native preview statistics to check exposure while comparing spot and
edge reflections in the images.

## Textured relief on a mesh

Create or import a managed image with `blender_manage_images`. Use a data
role and verify Non-Color for linear height or normal data. Import embeds
the validated bytes and keeps the project path as relative metadata.
Read the target mesh and tag revisions from `blender_manage_uv`, and write
a layer using the current mesh revision and paired operation/session IDs.
For a face subset, create a FACE tag and also bind its revision. Assign
the material to the object, then read the current material graph with
`blender_get_material_graph` and `include_props: true`. Build the path
UV Map → Image Texture → Bump or Normal Map → Principled BSDF in
`blender_edit_material_graph`. Use exact node names and socket identifiers.
Dry-run with a current g2 revision, then apply with one operation/session
pair. Use `blender_analyze_material` to check UV and role mismatches, and
render the actual mesh using scene view.

## Glass and emission

For thin glass use a thin modeled pane and test `thin_wall` where the
target shader exposes it. For volume glass use a closed solid with known
thickness and link Volume Absorption to the material output's Volume
input. Use a controlled contrast target behind both samples and an area
light whose reflection is visible at an oblique angle. Keep lighting,
camera and exposure the same when comparing a pair. For emission, compare
on/off renders with fixed sampling. Judge both the source and an area on
the adjacent object, and state whether its illumination is expected.

See [material definitions](BRIDGE_MATERIAL_FORMAT.md) for portable reference
assets and [supported scope](LIMITATIONS.md) for current limits.
