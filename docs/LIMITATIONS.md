# H9 runtime limitations

- The Material Analysis rule catalog reports deterministic findings.
  Its texture memory and UV-overlap values are bounded estimates.
- The library reports unsupported export parts, including foreign
  nodes, unmanaged images and curve state. Save from an existing
  material requires a lossless definition.
- File imports cover ordinary PNG, JPEG, single-part OpenEXR and
  Radiance HDR. Validated dimensions and a captured file digest govern
  import. Existing unmanaged Blender images can still be inspected
  through existing Blender workflows.
- The material preview is a calibration scene. Preview-cell statistics
  include the background and cannot establish how the original scene
  will look. Cycle-based material preview runs on the CPU.
- UV commands target authored base meshes, ignore modifiers, and refuse
  shape-key writes. Named face tags use the FACE domain and must have a
  current tag revision.

## H9 Rev. 2 verification

The H9 Rev. 2 candidate has been tested exclusively with Blender 5.3.0
(build 02f0899d78e3). See [material workflows](MATERIAL_WORKFLOWS.md),
[the material definition format](BRIDGE_MATERIAL_FORMAT.md) and
[H9 architecture decisions](H9_ADRS.md). A connector-specific production
discovery check and Linux CI require separate executed runs.
