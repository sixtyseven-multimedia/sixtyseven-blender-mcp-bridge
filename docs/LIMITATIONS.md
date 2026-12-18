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

## Known limits at 1.0.0

These are known, accepted and documented for the first release. None of them changes the scene boundary or the file safety guarantees.

- **Failed write calls mark the document as changed.** A mutating call that fails after it started may already have changed data, so the add-on treats the file as modified after any failure that was not rejected up front. Only the dispatcher's shared-object check (`OBJECT_SHARED_ACROSS_SCENES` on an object named in the arguments) runs before the flag is set. A tool that itself rejects a target, for example with `OBJECT_NOT_FOUND` for an object of another scene, may still leave the flag set although nothing changed. Saving a file that was only flagged is harmless.
- **Cancelling a call with JSON-RPC id 0.** A cancellation that names request id `0` does not interrupt the running call; ids other than 0 do (integration test T19/OF-1 records this on purpose). Number requests from 1. After any cancellation of a write call, do not assume a rollback: read `blender_get_operation_status` first.
- **Development dependency advisory (minimatch, low).** The audit reported one low advisory for a transitive development dependency (GHSA-3924-r96c-gp9w). CI runs `npm audit --audit-level=moderate`, which it does not trip.
- **`get_export` image path.** The publication of image tools without an output schema is covered by the contract suite. The check of the frame preview in the real ChatGPT host has not been done yet and must be done before a public release.
- **Tunnel client.** The official tunnel client is a supported way to reach the server from ChatGPT. A locally patched tunnel build that was used during development is not part of this release and must not be a prerequisite; the official client has not been re-verified yet, and any limit found there is an upstream limit that will be recorded here.
- **Texture-set description text.** The schema text of `material_library.object_name` still reads "Exact Blender material name." although the field takes an object name. The published catalog bytes are frozen by reference fingerprints, so the text is corrected together with the next catalog change.
- **Python-side checks that the TypeScript layer does not repeat.** For example, `render_preview` accepts `frames` together with `views` at the schema level; the add-on rejects the combination with a clear message.
- **Active scene only.** Object tools act on the active scene (see the scene boundary section of the tool reference). Switching scenes needs `blender_manage_scenes`; a shared object is never changed, renamed or deleted from one scene.
