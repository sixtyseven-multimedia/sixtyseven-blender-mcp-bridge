"""Journaled scene organization with explicit object revision guards."""
from time import monotonic

from ..mesh_transaction import _discard, build_mesh_variant
from ..protocol import BridgeError
from ..revision import mesh_revision, object_revision
from ..transaction import Journal
from . import mesh


def _error(code, message):
    raise BridgeError(code, message, status=409)


def _editable(item):
    return item.library is None and item.override_library is None


def _object(bpy, ref):
    obj = bpy.context.scene.objects.get(ref["name"])
    if obj is None:
        _error("OBJECT_NOT_FOUND", "Object does not exist in the active scene.")
    if obj.type != "MESH" or not _editable(obj) or not _editable(obj.data):
        _error("GEOMETRY_REJECTED", "Operation requires a local mesh object.")
    if obj.mode != "OBJECT" or obj.animation_data or len(obj.constraints):
        _error("GEOMETRY_REJECTED", "Object mode and an unconstrained, unanimated object are required.")
    if object_revision(obj) != ref["expected_object_revision"]:
        _error("REVISION_CONFLICT", "The object revision changed.")
    return obj


def _collection(bpy, name, local=True):
    root = bpy.context.scene.collection
    collection = root if name is None else next((child for child in root.children_recursive
                                                 if child.name == name), None)
    if collection is None:
        _error("OBJECT_NOT_FOUND", "Collection does not exist in the active scene.")
    if not _editable(collection):
        _error("GEOMETRY_REJECTED", "Collection must be local and editable.")
    if local and collection != root:
        from ..scene_scope import ensure_collection_local
        ensure_collection_local(collection, action="reorganize")
    return collection


def _parents(bpy, collection):
    return [parent for parent in [bpy.context.scene.collection, *bpy.context.scene.collection.children_recursive]
            if parent.children.get(collection.name) == collection]


def _set_parent(bpy, child, parent, journal):
    ancestor = parent
    while ancestor is not None:
        if ancestor == child:
            _error("GEOMETRY_REJECTED", "Parenting would create a cycle.")
        ancestor = ancestor.parent
    if child.parent is not None and child.parent_type != "OBJECT":
        _error("GEOMETRY_REJECTED", "Existing parenting is outside the supported write set.")
    layer = bpy.context.view_layer
    layer.update()
    before = child.matrix_world.copy()
    old_parent, old_inverse, old_basis = child.parent, child.matrix_parent_inverse.copy(), child.matrix_basis.copy()
    if old_parent == parent:
        return
    inverse = None
    if parent is not None:
        try:
            inverse = parent.matrix_world.inverted() @ before @ old_basis.inverted()
        except ValueError as error:
            raise BridgeError("GEOMETRY_REJECTED", "Parenting requires invertible transforms.", status=409) from error

    def restore():
        child.parent = old_parent
        child.matrix_parent_inverse = old_inverse
        child.matrix_basis = old_basis
        layer.update()

    journal.rollback_with(child.name, restore)
    child.parent = parent
    if parent is not None:
        child.matrix_parent_inverse = inverse
    else:
        child.matrix_world = before
    layer.update()
    if any(abs(a - b) > 1e-5 for first, second in zip(before, child.matrix_world) for a, b in zip(first, second)):
        _error("GEOMETRY_REJECTED", "Parenting cannot preserve the world transform.")
    journal.note_change("modified", child.name)


def _link(bpy, obj, target, move, journal):
    sources = tuple(obj.users_collection)
    if move:
        allowed = {bpy.context.scene.collection, *bpy.context.scene.collection.children_recursive}
        if any(source not in allowed or not _editable(source) for source in sources):
            _error("GEOMETRY_REJECTED", "Move would modify another scene or a linked collection.")
        from ..scene_scope import ensure_collection_local
        for source in sources:
            if source != bpy.context.scene.collection:
                ensure_collection_local(source, action="move objects out of")
    if target not in sources:
        target.objects.link(obj)
        journal.rollback_with(target.name, lambda: target.objects.unlink(obj))
        journal.note_change("modified", obj.name)
    if move:
        for source in sources:
            if source != target:
                journal.rollback_with(source.name, lambda c=source: c.objects.link(obj)
                                      if c.objects.get(obj.name) is None else None)
                source.objects.unlink(obj)
                journal.note_change("modified", obj.name)


def _join(bpy, action):
    import bmesh

    objects = [_object(bpy, ref) for ref in action["sources"]]
    if len(set(objects)) != len(objects):
        _error("VALIDATION_ERROR", "Join sources must be distinct.")
    bpy.context.view_layer.update()
    active = objects[0]
    vertices = sum(len(obj.data.vertices) for obj in objects)
    faces = sum(len(obj.data.polygons) for obj in objects)
    edges = sum(len(obj.data.edges) for obj in objects)
    corners = sum(len(obj.data.loops) for obj in objects)
    deadline = monotonic() + 9
    if max(vertices, faces) > 100_000 or edges > 300_000 or corners > 400_000:
        _error("BUDGET_EXCEEDED", "Join exceeds the per-operation geometry budget.")
    for obj in objects:
        if (obj.data.shape_keys or obj.data.has_custom_normals or len(obj.vertex_groups)
                or obj.animation_data or len(obj.constraints) or len(obj.modifiers)
                or any(slot.link != "DATA" or slot.material is None for slot in obj.material_slots)
                or (not obj.material_slots and any(face.material_index != 0 for face in obj.data.polygons))):
            _error("GEOMETRY_REJECTED", "Join does not support a source layer or object state.")
        expected_uv = tuple(layer.name for layer in active.data.uv_layers)
        if tuple(layer.name for layer in obj.data.uv_layers) != expected_uv:
            _error("GEOMETRY_REJECTED", "Join requires matching UV layer layouts.")
        standard = {"position", "material_index", "sharp_edge", "sharp_face", *expected_uv}
        if any(not attribute.is_internal and attribute.name not in standard for attribute in obj.data.attributes):
            _error("GEOMETRY_REJECTED", "Join cannot preserve one of the source attributes.")
    if any(not obj.material_slots for obj in objects) and any(obj.material_slots for obj in objects):
        _error("GEOMETRY_REJECTED", "Join cannot mix unassigned faces and explicit material slots.")
    try:
        inverse = active.matrix_world.inverted()
    except ValueError as error:
        raise BridgeError("GEOMETRY_REJECTED", "Join requires invertible transforms.", status=409) from error
    materials = list(dict.fromkeys(slot.material for obj in objects for slot in obj.material_slots))
    if len(materials) > 32:
        _error("BUDGET_EXCEEDED", "Join would exceed the material-slot budget.")

    def combine(working):
        bm = bmesh.new()
        try:
            for obj in objects:
                if monotonic() >= deadline:
                    _error("BUDGET_EXCEEDED", "Join exceeds its time budget.")
                previous_vertices, previous_faces = set(bm.verts), set(bm.faces)
                bm.from_mesh(obj.data)
                verts = [vert for vert in bm.verts if vert not in previous_vertices]
                faces_out = [face for face in bm.faces if face not in previous_faces]
                transform = inverse @ obj.matrix_world
                if abs(transform.determinant()) < 1e-12:
                    _error("GEOMETRY_REJECTED", "Join requires invertible transforms.")
                bmesh.ops.transform(bm, matrix=transform, verts=verts)
                if transform.determinant() < 0:
                    bmesh.ops.reverse_faces(bm, faces=faces_out)
                for face in faces_out:
                    if obj.material_slots:
                        face.material_index = materials.index(obj.material_slots[face.material_index].material)
            working.materials.clear()
            for material in materials:
                working.materials.append(material)
            bm.normal_update()
            bm.to_mesh(working)
            if monotonic() >= deadline:
                _error("BUDGET_EXCEEDED", "Join exceeds its time budget.")
        finally:
            bm.free()

    retire = action.get("retire_source", False)
    result, revision, changes = build_mesh_variant(bpy, active, mesh_revision(active.data), combine,
                                                   mesh._check_geometry, new_name=action.get("new_name"),
                                                   retire_source=retire, retire_additional=objects[1:] if retire else ())
    return {"name": result.name, "mesh_revision": revision, "changes": changes}


def organize_objects(args, _context):
    bpy = mesh._bpy()
    if bpy.context.mode != "OBJECT":
        _error("BLENDER_CONTEXT_ERROR", "Scene organization requires Object Mode.")
    bpy.context.view_layer.update()
    action = args["action"]
    op = action["type"]
    if op == "join":
        return _join(bpy, action)
    with Journal() as journal:
        if op in {"set_parent", "clear_parent"}:
            child = _object(bpy, action["object"])
            parent = _object(bpy, action["parent"]) if op == "set_parent" else None
            _set_parent(bpy, child, parent, journal)
        elif op in {"link_collection", "move_collection"}:
            child = _object(bpy, action["object"])
            _link(bpy, child, _collection(bpy, action["collection"]), op == "move_collection", journal)
        elif op == "create_collection":
            parent = _collection(bpy, action.get("parent_collection"))
            name = action["name"]
            if bpy.data.collections.get(name):
                _error("OBJECT_NAME_CONFLICT", "Collection name is unavailable.")
            created = bpy.data.collections.new(name)
            journal.rollback_with(created.name, lambda: _discard(bpy.data.collections, created))
            parent.children.link(created)
            journal.note_change("created", created.name)
        elif op == "instance":
            template = _collection(bpy, action["collection"], local=False)
            mesh._name_available(action["name"])
            created = bpy.data.objects.new(action["name"], None)
            journal.rollback_with(created.name, lambda: _discard(bpy.data.objects, created))
            created.instance_type, created.instance_collection = "COLLECTION", template
            created.location = action["location"]
            bpy.context.scene.collection.objects.link(created)
            journal.note_change("created", created.name)
        elif op == "delete_empty_collection":
            target = _collection(bpy, action["collection"])
            if target == bpy.context.scene.collection or target.children or target.objects:
                _error("GEOMETRY_REJECTED", "Only an empty, non-root collection can be deleted.")
            parents = _parents(bpy, target)
            if target.users != len(parents) or not parents or any(not _editable(parent) for parent in parents):
                _error("GEOMETRY_REJECTED", "Collection is externally referenced or not editable.")
            for parent in parents:
                journal.rollback_with(parent.name, lambda p=parent: p.children.link(target)
                                      if p.children.get(target.name) is None else None)
                parent.children.unlink(target)
            journal.cleanup_after_commit(target.name, lambda: _discard(bpy.data.collections, target))
            journal.note_change("deleted", target.name)
        else:
            _error("VALIDATION_ERROR", "Unknown scene organization action.")
        changes = journal.changes()
        journal.commit()
        return {"action": op, "changes": changes}
