"""Internal, bounded single-mesh transactions; no public mutation is registered here."""
from .protocol import BridgeError
from .revision import mesh_revision
from .transaction import CHECKPOINT_BYTES, Journal


def _discard(collection, block):
    collection.remove(block)


def _require_source(source, mode):
    if mode not in {"in_place", "new_object"}:
        raise BridgeError("VALIDATION_ERROR", "Unknown transaction mode.")
    data = source.data
    if (
        source.type != "MESH" or source.mode != "OBJECT" or data.shape_keys
        or source.library or data.library or source.override_library or data.override_library
        or source.animation_data or len(source.constraints) or data.animation_data
        or (mode == "in_place" and (data.users != 1 or data.use_fake_user or data.asset_data))
    ):
        raise BridgeError("GEOMETRY_REJECTED", "Object is outside the supported transaction write set. Place animation on an Empty carrier.", status=409)


def edit_working_mesh(bpy, source, expected_revision, change, validate, *,
                      new_name=None, checkpoints=None, snapshot=None, after_publish=None):
    """Run a trusted internal edit against a detached copy, then publish once."""
    mode = "new_object" if new_name is not None else "in_place"
    _require_source(source, mode)
    base = source.data
    before = mesh_revision(base)
    if before != expected_revision:
        raise BridgeError("REVISION_CONFLICT", "The base mesh revision changed.", status=409)
    if new_name is not None and (not new_name or len(new_name.encode()) > 63 or bpy.data.objects.get(new_name)):
        raise BridgeError("OBJECT_NAME_CONFLICT", "New object name is unavailable.", status=409)
    if mode == "in_place" and (checkpoints is None or snapshot is None):
        raise BridgeError("VALIDATION_ERROR", "In-place transactions require a supported checkpoint encoder.")
    if not source.users_collection:
        raise BridgeError("GEOMETRY_REJECTED", "Source object must belong to a collection.", status=409)
    payload = snapshot(base) if mode == "in_place" else None
    if payload is not None and (not isinstance(payload, bytes) or len(payload) > CHECKPOINT_BYTES):
        raise BridgeError("BUDGET_EXCEEDED", "Checkpoint exceeds storage budget.", status=409)

    with Journal() as journal:
        working = base.copy()
        journal.rollback_with(working.name, lambda: _discard(bpy.data.meshes, working))
        change(working)
        validate(working)
        after = mesh_revision(working)
        checkpoint_id = None
        if mode == "in_place":
            result = source
            journal.rollback_with(source.name, lambda: setattr(source, "data", base))
            source.data = working
            journal.cleanup_after_commit(base.name, lambda: _discard(bpy.data.meshes, base))
        else:
            result = source.copy()
            journal.rollback_with(result.name, lambda: _discard(bpy.data.objects, result))
            result.name = new_name
            result.data = working
            for collection in source.users_collection:
                collection.objects.link(result)
        if after_publish is not None:
            after_publish()
        if payload is not None:
            checkpoint_id = checkpoints.remember(source.session_uid, before, after, payload)
        journal.commit()
        return result, checkpoint_id


def _variant_name(bpy, source, requested):
    if requested is not None:
        if not requested or len(requested.encode("utf-8")) > 63 or bpy.data.objects.get(requested):
            raise BridgeError("OBJECT_NAME_CONFLICT", "New object name is unavailable.", status=409)
        return requested
    stem = source.name.encode("utf-8")[:46].decode("utf-8", errors="ignore")
    for serial in range(1000):
        suffix = "" if serial == 0 else f".{serial:03d}"
        candidate = f"{stem} Variant{suffix}"
        if bpy.data.objects.get(candidate) is None:
            return candidate
    raise BridgeError("OBJECT_NAME_CONFLICT", "Unable to choose a variant name.", status=409)


def _mesh_counts(mesh):
    return tuple(map(len, (mesh.vertices, mesh.edges, mesh.polygons)))


def _mesh_limits(mesh):
    from .operations.mesh import _bounds

    _bounds(mesh)


def _edit_variant_error(phase, error):
    if isinstance(error, BridgeError):
        error.details = {"failed_step": phase, "step_id": phase, "reason": error.code, **(error.details or {})}
        return error
    return BridgeError("OPERATION_ABORTED", "Mesh variant operation failed.", status=409,
                       details={"failed_step": phase, "step_id": phase, "reason": "execution_failed"})


def _retire_variant_source(source, journal):
    viewport, render = source.hide_viewport, source.hide_render
    journal.rollback_with(source.name, lambda: setattr(source, "hide_viewport", viewport))
    journal.rollback_with(source.name, lambda: setattr(source, "hide_render", render))
    source.hide_viewport = source.hide_render = True
    if not viewport or not render:
        journal.note_change("hidden", source.name)


def build_mesh_variant(bpy, source, expected_mesh_revision, change, validate, *, new_name=None,
                       retire_source=False, expected_object_revision=None, after_publish=None, retire_additional=(),
                       configure_result=None, publish_related=None):
    """Create one validated mesh variant. The trusted editor receives only the detached mesh."""
    from .revision import object_revision

    _require_source(source, "new_object")
    if bpy.context.mode != "OBJECT":
        raise BridgeError("BLENDER_CONTEXT_ERROR", "Mesh variants require Object Mode.", status=409)
    if any(collection.library or collection.override_library for collection in source.users_collection):
        raise BridgeError("GEOMETRY_REJECTED", "Source collections must be editable.", status=409)
    if not source.users_collection:
        raise BridgeError("GEOMETRY_REJECTED", "Source object must belong to a collection.", status=409)
    _mesh_limits(source.data)
    if mesh_revision(source.data) != expected_mesh_revision:
        raise BridgeError("REVISION_CONFLICT", "The base mesh revision changed.", status=409)
    if expected_object_revision is not None and object_revision(source) != expected_object_revision:
        raise BridgeError("REVISION_CONFLICT", "The object revision changed.", status=409)
    name = _variant_name(bpy, source, new_name)
    baseline = _mesh_counts(source.data)
    with Journal() as journal:
        phase = "copy"
        try:
            working = source.data.copy()
            journal.rollback_with(working.name, lambda data=working: _discard(bpy.data.meshes, data))
            phase = "edit"
            replacement = change(working)
            if replacement is not None:
                journal.cleanup_after_commit(working.name, lambda data=working: _discard(bpy.data.meshes, data))
                working = replacement
                journal.rollback_with(working.name, lambda data=working: _discard(bpy.data.meshes, data))
            phase = "validate"
            _mesh_limits(working)
            validate(working)
            after = mesh_revision(working)
            counts = _mesh_counts(working)
            phase = "publish"
            result = source.copy()
            journal.rollback_with(result.name, lambda: _discard(bpy.data.objects, result))
            result.name = name
            if result.name != name:
                raise BridgeError("OBJECT_NAME_CONFLICT", "The requested variant name is unavailable.", status=409)
            result.data = working
            for collection in source.users_collection:
                collection.objects.link(result)
            if configure_result is not None:
                configure_result(result)
            journal.note_change("created", result.name)
            if publish_related is not None:
                publish_related(result, journal)
            if retire_source:
                _retire_variant_source(source, journal)
                for additional in retire_additional:
                    _retire_variant_source(additional, journal)
            if after_publish is not None:
                after_publish()
        except Exception as error:
            failure = _edit_variant_error(phase, error)
            if failure is error:
                raise
            raise failure from error
        journal.commit()
        changes = journal.changes()
        delta = {key: new - old for key, old, new in zip(("vertices", "edges", "faces"), baseline, counts)}
        if any(delta.values()):
            changes["counts_delta"] = delta
        return result, after, changes
