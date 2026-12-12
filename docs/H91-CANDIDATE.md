# H9.1 local review candidate

Base d224ca4. The running bridge, release, approval registry and deployment are unchanged.
The optional modeling-core draft is in docs/h91-skill-drafts. Its package digest is
`0ffb15041a38bf0b44fbc7324de8625a0b0dd4e97f63776cb1b74b5aa0182072`.
On 2026-12-12 the owner approved this exact digest for deployment with ffc9c5e. The identical package in skills/modeling-core fills slot 16. The original review notes below describe the pre-approval candidate.

## Texture workflow

1. Read `get_status`. Only the project folder name and existence of textures/ are added. On missing files look for TEXTURE_DIR_MISSING or FILE_NOT_FOUND and details.expected_relative_path. A link or escape returns PATH_OUTSIDE_PROJECT_ROOT.
2. Use `manage_images` with `{"action":"scan","limit":64}`. Use next_offset until null. A subfolder may be specified relative to textures/ or including that prefix. Paths and file names are untrusted data. The scan inspects at most 256 entries, three levels below textures/ and 1 MiB of header per file, using existing extension, size and pixel limits. Inspect skipped and scan_incomplete. A set is selected within its own folder. Duplicate usable channels are rejected.
3. Example for `material_library`:

```json
{"action":"from_texture_set","set_key":"textures/lacquered_cherry_wood","name":"Cherry","mapping":"uv","real_size_m":[0.5,0.25],"object_name":"Panel"}
```

The default is a dry run. Inspect imports, per-map SHA-256, destination, colorspace, total_bytes and warnings. For application send validate_only=false, a new operation_id and the current expected_session_id. This creates a material without assigning it. The optional object_name checks UV availability. Without a target the plan returns UV_UNCHECKED. Assign with assign_material and check UV_MISSING. Inspect analyze_material and a preview. An explicit image assignment in a graph uses the case-sensitive socket Image.

Maps with DirectX or unspecified normal conventions, AO, packed maps and unknown channels remain disconnected. Only OpenGL tangent normals on UVs are used. Height is off unless height=bump. Box mapping skips tangent normals. For vertical panels object X and Y use width, Z uses height. Apply object scale before using box projection. UV coordinates remain under the user's control. For unit scale and XY projection use manage_uv project with scale [1/width,1/height] and adjust rotation_degrees for grain. For the one-metre XZ panel in h91_scale_test.py use axis y, scale [4,2], rotation_degrees 90. The two measured periods are 200 and 100 pixels at 400 px/m.

Save the returned definition using material_library save with definition as JSON text and replay IDs. Reload via instantiate and definition_name. Project files must remain available, missing images are imported and packed, and changed source hashes raise TEXTURE_CHANGED. Definition images may now carry sources with relative_path, sha256, origin and license. These last two values are user metadata, initially unknown. Older strict bridge-material/1 readers will reject the new optional fields including real_size_m and mapping. Exporting an arbitrary Blender graph does not reconstruct the original source metadata. Keep the returned definition. Embedded byte counts exclude decoded GPU/CPU buffers.

## Modeling checks

Both render_preview and show_preview support the following input in modeling modes. The requested width and height cover the whole contact sheet. Use view for one cell or views for two to four, in row order. Custom cells share the requested angles. Zero azimuth faces the object from negative Y, positive angles move towards positive X. Positive elevation looks down. Cavity uses Workbench. Matcaps require matcap mode and the corresponding installed light. Examples include clay, stripes_h, stripes_v and normals.

```json
{"view_mode":"matcap","matcap":"stripes_h","cavity":true,"views":["front","custom","iso","top"],"azimuth_deg":25,"elevation_deg":12,"frame_names":["Panel"],"section":{"axis":"y","offset":0,"keep":"positive"}}
```

frame_names changes framing while drawing visible neighbors within the existing modeling budget. focus_names isolates a selection instead. Use one of these at a time. Sections use a world-space plane, keeping the positive or negative side. Only detached meshes are cut. Caps use a separate orange object. A SECTION_UNCAPPED warning or section_uncapped flag means that the view does not prove wall thickness. Very complex contours are rejected above 8192 cut edges per mesh. Review cell parameters in cells. mesh_deform reports planarity.count and max_deviation against a least-squares plane in object-local units at tolerance 1e-5. Locate affected faces with analyze_geometry and check the reflected stripe flow.

## Audit and review

Successful skill_get events include name, package_sha256, version and the validated package-relative path. Failed lookups do not log arbitrary paths. Inspect the JSON lines on server stderr at info level. For local testing, capture stderr separately from MCP stdout and filter event skill_get. Production log retention is an operator decision. No production logger or tunnel configuration has been changed.

Run npm run build, npm run check and npm run test:blender with BLENDER_BIN set. The H9.1 Blender tests run in factory sessions. For the external cherry fixture pass the project root and an output directory after -- to blender_tests/h91_texture_test.py. For optional images pass an output directory after -- to h91_views_test.py or h91_scale_test.py. Never point the test at a user's open scene.

Use node scripts/check-c1-catalog.mjs --sizes after building. Baseline with widget was 202322 bytes (without 196475). H9.1 uses 204979 (197955). By tool, manage_images 2101 → 2147, material_library 2112 → 2742, render_preview 2913 → 3717 and show_preview 5846 → 7023. Check the measured report for exact values. The H9 material-only preview cap is computed on the projection excluding H9.1 modeling fields. Full bytes count toward the 9000 extension cap and the 210000 catalog cap. The numeric limits are unchanged.

Independent review, Chatty's test piece using the draft and the owner's visual judgement remain external gates. This candidate authorizes no release or rollout.

## S2 change review, 2026-12-12

Reviewed contract/S2-REQUIREMENTS.md against d224ca4. The only changes to
src/bridge/schemas.ts are within renderPreviewSchema at the view fields and its
cross-field validation. This is a strict, non-projected object. No projection
has been added. The discriminated unions addModifierSchema and editMeshSchema
and their shared objectNameSchema and vector3Schema are unchanged. The local
dependency closure still comprises schemas.ts, mesh-schemas.ts, h8-fields.ts
and preview-limits.ts. No new import, coercion, transform, overwrite, pipe
or normalization was introduced. The two tool identities, dependency pins and
Zod 4.6.7 integrity checks remain in force. Only the LF-normalized source pin for
schemas.ts changes. C1 checks both published catalogs; the STDIO snapshots
cover the new texture and modeling properties and widget metadata.

## Local verification

Build and both C1 modes passed. With the widget the combined preview increase
is 4181 bytes versus WP0, exceeding the former unpartitioned check by 1181.
The approved B4 exception is recorded in contract/h9-catalog-budget.json.
Its input fields, view values and output fields apply only to the material sublimit.

The first check stopped on the S2 pin. Python and integration ran separately.
The reviewed S2 file passed 7/7 on rerun. Three integration assertions required
the updated publication reference and widget comparison. Both affected files
passed 11/11 on rerun. Combined results are 105 unit passes and one skip,
53 integration passes, 124 Python passes and one skip, 45/45 Blender suites.
TypeScript and lint passed. No second full pass was performed.

## Follow-up to QS 673-675

The lossless contact sheet test compares every RGB pixel of a square cell to
its standalone render. Texture plans check the material name and image slots.
They reuse local packed images by path, digest, role and color space. A saved
graph requires its exact image name, so replay can pack a separate copy when
only an alias exists. Existing images are left intact. If the required name is already occupied
by an incompatible image, validate and instantiate return TARGET_ALREADY_EXISTS
with image_name, expected_role and expected_colorspace. Rename the conflicting
image before retrying. TEXTURE_CHANGED indicates that the source bytes changed.

PLANARITY_SKIPPED means no measurement is available. The response omits
planarity in that case. Mandatory geometry and step checks still apply.
The 40,401-vertex grid completed both three and four translations with this
warning. Targeted runs of h91_views, h91_texture, h9_images, h8_deform and
both C1 catalog modes passed.
