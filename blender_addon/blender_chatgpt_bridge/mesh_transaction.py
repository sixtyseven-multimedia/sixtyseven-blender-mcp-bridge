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
        raise BridgeError("GEOMETRY_REJECTED", "Object is outside the supported transaction write set.", status=409)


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
