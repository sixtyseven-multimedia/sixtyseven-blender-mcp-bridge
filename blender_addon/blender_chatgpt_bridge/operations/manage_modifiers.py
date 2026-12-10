"""Bounded modifier-stack management with staging and journaled publication."""
from ..geometry_common import preflight_evaluation
from ..mesh_transaction import _require_source, _retire_variant_source, _variant_name
from ..modifier_details import describe_modifiers
from ..protocol import BridgeError
from ..revision import MODIFIER_TYPES, mesh_revision, object_revision
from ..transaction import Journal
from . import mesh, objects

_PRIMITIVE = {"BOOLEAN", "INT", "FLOAT", "ENUM", "STRING"}
_IGNORED = {"name", "type", "is_active", "execution_time", "persistent_uid"}


def _error(message, code="GEOMETRY_REJECTED", **details):
    raise BridgeError(code, message, status=409, details=details or None)


def _values(modifier):
    out = {}
    for prop in modifier.bl_rna.properties:
        name = prop.identifier
        if prop.is_readonly or name in _IGNORED:
            continue
        if prop.type in _PRIMITIVE:
            value = getattr(modifier, name)
            if prop.type == "ENUM" and getattr(prop, "is_enum_flag", False):
                value = set(value)
            elif getattr(prop, "is_array", False):
                value = tuple(value)
            out[name] = value
        elif prop.type == "POINTER":
            value = getattr(modifier, name)
            if value is not None:
                if modifier.type == "MIRROR" and name == "mirror_object":
                    out[name] = value
                else:
                    _error("Modifier contains an unsupported external dependency.")
    return out


def _stack(obj, scene):
    if len(obj.modifiers) > 16:
        _error("The modifier stack exceeds the action budget.", "BUDGET_EXCEEDED")
    snapshot = []
    for modifier in obj.modifiers:
        if modifier.type not in MODIFIER_TYPES:
            _error("An unsupported modifier prevents stack editing.")
        if modifier.type == "BEVEL" and modifier.profile_type == "CUSTOM":
            _error("Stack editing does not support custom Bevel profiles.")
        values = _values(modifier)
        target = values.get("mirror_object")
        if target is not None and (target == obj or scene.objects.get(target.name) != target
                                   or target.type not in {"MESH", "EMPTY"} or target.library
                                   or target.override_library or target.animation_data or target.constraints
                                   or abs(target.matrix_world.determinant()) < 1e-12):
            _error("Mirror target is unavailable or unsupported.")
        snapshot.append((modifier.name, modifier.type, values))
    return snapshot


def _restore(obj, snapshot):
    obj.modifiers.clear()
    for name, kind, values in snapshot:
        modifier = obj.modifiers.new(name, kind)
        if modifier.name != name:
            _error("Could not restore a modifier name.", "ROLLBACK_INCOMPLETE")
        for field, value in values.items():
            setattr(modifier, field, value)


def _freeze_prefix(bpy, obj, end, journal):
    prefix = list(obj.modifiers)[:end + 1]
    if not any(modifier.show_viewport for modifier in prefix):
        _error("The prefix contains no enabled modifier.")
    suffix = [(m, m.show_viewport) for m in list(obj.modifiers)[end + 1:]]
    for modifier, _ in suffix:
        modifier.show_viewport = False
    try:
        preflight_evaluation(obj)
        bpy.context.view_layer.update()
        graph = bpy.context.evaluated_depsgraph_get()
        data = bpy.data.meshes.new_from_object(obj.evaluated_get(graph), preserve_all_data_layers=True, depsgraph=graph)
        if data is None:
            _error("Evaluation did not produce a mesh.")
        journal.rollback_with(data.name, lambda: bpy.data.meshes.remove(data))
        mesh._check_geometry(data)
        original = obj.data
        journal.rollback_with(obj.name, lambda: setattr(obj, "data", original))
        obj.data = data
    finally:
        for modifier, visible in suffix:
            modifier.show_viewport = visible
    for modifier in prefix:
        obj.modifiers.remove(modifier)


def _perform(bpy, temp, action, journal, context):
    kind = action["type"]
    name = action["through_modifier"] if kind == "apply" else action["modifier_name"]
    index = temp.modifiers.find(name)
    if index < 0:
        _error("The named modifier is unavailable.", "VALIDATION_ERROR")
    modifier = temp.modifiers[index]
    if kind == "move":
        if action["index"] >= len(temp.modifiers):
            _error("Modifier destination index is out of range.", "VALIDATION_ERROR")
        temp.modifiers.move(index, action["index"])
    elif kind == "enable":
        modifier.show_viewport = action["enabled"]
        modifier.show_render = action["enabled"]
    elif kind == "remove":
        temp.modifiers.remove(modifier)
    elif kind == "replace":
        temp.modifiers.remove(modifier)
        objects.add_modifier({**action["definition"], "object_name": temp.name, "modifier_name": name}, context)
        actual = temp.modifiers.find(name)
        if actual < 0:
            _error("Replacement could not retain the modifier name.")
        temp.modifiers.move(actual, index)
    else:
        _freeze_prefix(bpy, temp, index, journal)


def manage_modifiers(args, context):
    bpy = mesh._bpy()
    source = mesh._source(args["name"])
    _require_source(source, "new_object")
    if len(source.vertex_groups) or source.rigid_body or source.particle_systems:
        _error("Modifier management requires a mesh without vertex groups, rigid bodies or particles.")
    bpy.context.view_layer.update()
    scene = bpy.context.scene
    original = _stack(source, scene)
    if object_revision(source) != args["expected_object_revision"]:
        _error("The object revision changed.", "REVISION_CONFLICT")
    applying = "expected_mesh_revision" in args
    if applying and mesh_revision(source.data) != args["expected_mesh_revision"]:
        _error("The mesh revision changed.", "REVISION_CONFLICT")
    if not source.users_collection or any(c.library or c.override_library for c in source.users_collection):
        _error("Source collections must be editable.")
    name = _variant_name(bpy, source, args.get("new_name")) if applying else source.name
    with Journal() as journal:
        temp = source.copy()
        journal.rollback_with(temp.name, lambda: bpy.data.objects.remove(temp, do_unlink=True))
        for collection in source.users_collection:
            collection.objects.link(temp)
        for i, action in enumerate(args["actions"]):
            try:
                _perform(bpy, temp, action, journal, context)
                _stack(temp, scene)
            except Exception as error:
                if not isinstance(error, BridgeError):
                    error = BridgeError("OPERATION_ABORTED", "Modifier action failed.", status=409)
                error.details = {**(error.details or {}), "failed_step": i, "reason": error.code}
                raise error
        final = _stack(temp, scene)
        if applying:
            temp.name = name
            if temp.name != name:
                _error("The variant name is unavailable.", "OBJECT_NAME_CONFLICT")
            result = temp
            journal.note_change("created", result.name)
            if args["retire_source"]:
                _retire_variant_source(source, journal)
        else:
            result = source
            if final != original:
                journal.rollback_with(source.name, lambda: _restore(source, original))
                _restore(source, final)
                if _stack(source, scene) != final:
                    _error("Blender did not reproduce the staged stack.", "OPERATION_ABORTED")
                journal.note_change("modified", source.name)
            journal.cleanup_after_commit(temp.name, lambda: bpy.data.objects.remove(temp, do_unlink=True))
        bpy.context.view_layer.update()
        result_info = {"name": result.name, "object_revision": object_revision(result),
                       "mesh_revision": mesh_revision(result.data),
                       "modifiers": describe_modifiers(result, True), "changes": journal.changes()}
        journal.commit()
        return result_info
