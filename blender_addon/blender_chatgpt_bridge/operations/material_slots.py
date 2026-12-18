"""Material slot edits against exact scene objects, with revision-checked rollback."""
from collections import Counter
import hashlib
import json

from ..revision import mesh_revision, tag_revision
from ..transaction import Journal
from .graph_edit_ops import fail

TYPES = {"MESH", "CURVE", "SURFACE", "FONT", "META"}


def lookup(bpy, name):
    obj = bpy.context.scene.objects.get(name)
    if obj is None:
        fail("OBJECT_NOT_FOUND", "Exact object not found in the scene.", object_name=name)
    if obj.type not in TYPES or obj.mode != "OBJECT":
        fail("VALIDATION_ERROR", "Select an object with material slots in Object Mode.", object_name=name)
    return obj


def material(bpy, name):
    item = bpy.data.materials.get(name)
    if item is None:
        fail("MATERIAL_NOT_FOUND", "Exact material not found.", material_name=name)
    return item


def identity(item):
    return [item.session_uid, item.name] if item is not None else None


def slots_revision(obj):
    contents = [identity(obj), identity(obj.data), list(map(identity, obj.data.materials)),
                [(slot.link, identity(slot.material)) for slot in obj.material_slots]]
    return hashlib.sha256(json.dumps(contents, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()


def describe(obj, others):
    counts = Counter(poly.material_index for poly in obj.data.polygons) if obj.type == "MESH" else {}
    result = {
        "object_name": obj.name, "slots_revision": slots_revision(obj),
        "shared_data_users": sorted(other.name for other in others if other != obj),
        "slots": [{"index": i, "material_name": slot.material.name if slot.material else None,
                   "link": slot.link, "face_count": counts.get(i, 0)}
                  for i, slot in enumerate(obj.material_slots)],
    }
    if obj.type == "MESH":
        result.update(mesh_revision=mesh_revision(obj.data), tag_revision=tag_revision(obj.data))
    return result


def verify(obj, args, *, mesh_required=False):
    revision = slots_revision(obj)
    if args["expected_slots_revision"] != revision:
        fail("REVISION_CONFLICT", "The material slots changed.", object_name=obj.name, slots_revision=revision)
    if obj.type != "MESH" or not (mesh_required or "expected_mesh_revision" in args):
        return
    if "expected_mesh_revision" not in args:
        fail("VALIDATION_ERROR", "Mesh slot reindexing requires expected_mesh_revision.")
    current = mesh_revision(obj.data)
    if current != args["expected_mesh_revision"]:
        fail("REVISION_CONFLICT", "The mesh revision changed.", object_name=obj.name, mesh_revision=current)


def get_slot(obj, index):
    if index >= len(obj.material_slots):
        fail("VALIDATION_ERROR", "Material slot index is out of range.", object_name=obj.name, slot_index=index)
    return obj.material_slots[index]


def face_selection(obj, args):
    if obj.type != "MESH":
        fail("VALIDATION_ERROR", "Face tags require a mesh.")
    current = tag_revision(obj.data)
    if current != args["expected_tag_revision"]:
        fail("REVISION_CONFLICT", "The face tag revision changed.", tag_revision=current)
    attribute = obj.data.attributes.get("mcp_tag_" + args["face_tag"])
    if attribute is None or attribute.domain != "FACE" or attribute.data_type != "BOOLEAN":
        fail("VALIDATION_ERROR", "The named tag must be a Boolean face tag.")
    selected = [index for index, value in enumerate(attribute.data) if value.value]
    if not selected:
        fail("SELECTION_EMPTY", "The face tag contains no faces.")
    return selected


def index_storage(obj):
    if obj.type == "MESH":
        return obj.data.polygons
    if obj.type in {"CURVE", "SURFACE"}:
        return obj.data.splines
    if obj.type == "FONT":
        return obj.data.body_format
    return ()


class SlotState:
    def __init__(self, obj, users):
        self.data = obj.data
        self.materials = tuple(obj.data.materials)
        self.overrides = [(user, [(slot.link, slot.material) for slot in user.material_slots],
                           user.active_material_index) for user in users]
        self.indices = tuple(element.material_index for element in index_storage(obj))
        self.obj = obj
        self.revisions = [(user, slots_revision(user)) for user in users]
        self.mesh_before = mesh_revision(obj.data) if obj.type == "MESH" else None

    def apply(self, materials, overrides, indices):
        authored = self.data.materials
        if tuple(authored) != tuple(materials):
            for index in range(len(authored) - 1, len(materials) - 1, -1):
                authored.pop(index=index)
            for index, item in enumerate(materials):
                if index == len(authored):
                    authored.append(item)
                elif authored[index] != item:
                    authored[index] = item
        for user, slots, active_index in overrides:
            for slot, (link, item) in zip(user.material_slots, slots):
                slot.link = link
                if link == "OBJECT":
                    slot.material = item
            if slots:
                user.active_material_index = active_index
        for element, index in zip(index_storage(self.obj), indices):
            if element.material_index != index:
                element.material_index = index

    def restore(self):
        self.apply(self.materials, self.overrides, self.indices)
        if any(slots_revision(user) != before for user, before in self.revisions):
            raise RuntimeError("Slot revision differs after rollback.")
        if self.mesh_before is not None and mesh_revision(self.data) != self.mesh_before:
            raise RuntimeError("Mesh revision differs after rollback.")


def reindex(state, args):
    source = args["slot_index"]
    order = list(range(len(state.materials)))
    order.remove(source)
    if args["action"] == "move_slot":
        order.insert(args["to_index"], source)
        replacement = None
    else:
        replacement = args.get("replacement_index")
        if replacement == source:
            fail("VALIDATION_ERROR", "Replacement must be a remaining slot.")
        if source in state.indices and order and replacement is None:
            fail("VALIDATION_ERROR", "Specify a replacement for the slot's assigned geometry.")
    positions = {old: new for new, old in enumerate(order)}
    positions.setdefault(source, positions.get(replacement, 0))
    state.apply([state.materials[index] for index in order],
                [(user, [slots[index] for index in order], positions.get(active, 0))
                 for user, slots, active in state.overrides],
                [positions.get(index, 0) for index in state.indices])


def copy_slots(state, source):
    src = list(source.data.materials)
    overrides = [(user, [(slot.link, slot.material) for slot in source.material_slots]
                  if user == state.obj else [(link, item) for link, item in slots[:len(src)]] +
                  [("DATA", item) for item in src[len(slots):]], min(active, max(0, len(src) - 1)))
                 for user, slots, active in state.overrides]
    state.apply(src, overrides, [min(index, max(0, len(src) - 1)) for index in state.indices])


def manage_material_slots(args, _context):
    import bpy
    action = args["action"]
    targets = args["targets"] if "targets" in args else [args]
    objects = [lookup(bpy, target["object_name"]) for target in targets]
    data_users = {obj.data: [] for obj in objects}
    for obj in bpy.data.objects:
        if obj.data in data_users:
            data_users[obj.data].append(obj)
    if action == "list":
        return describe(objects[0], data_users[objects[0].data])

    if len(data_users) != len(objects) and action == "copy_from":
        fail("VALIDATION_ERROR", "Copy targets must use distinct data blocks.")
    for obj, target in zip(objects, targets):
        verify(obj, target, mesh_required=action in {"move_slot", "remove_slot", "copy_from", "assign_faces"})
        users = data_users[obj.data]
        if any(not user.is_editable or user.mode != "OBJECT" for user in users) or not obj.data.is_editable:
            fail("VALIDATION_ERROR", "All affected slot data must be editable and in Object Mode.")
        # allow_shared confirms sharing inside the active scene only; other scenes are never reached.
        from ..scene_scope import ensure_data_unshared
        ensure_data_unshared(obj, action="change the slots of")
        if len(users) > 1 and not args.get("allow_shared"):
            fail("VALIDATION_ERROR", "Confirm changes to shared material data.",
                 shared_data_users=sorted(user.name for user in users))
    obj = objects[0]
    for field in ("slot_index", "to_index", "replacement_index"):
        if field in args:
            get_slot(obj, args[field])
    selected = face_selection(obj, args) if action == "assign_faces" else ()
    item = material(bpy, args["material_name"]) if "material_name" in args else None
    replacement = material(bpy, args["replacement_material_name"]) if action == "remap" else None
    matches = [(target, i) for target in objects for i, slot in enumerate(target.material_slots)
               if action == "remap" and slot.material == item]
    source = None
    if action == "copy_from":
        source = lookup(bpy, args["source_name"])
        verify(source, args)
        if source.data in data_users or any(target.type != source.type for target in objects):
            fail("VALIDATION_ERROR", "Copy slots between different data blocks of the same object type.")
    states = {target.data: SlotState(target, data_users[target.data]) for target in objects}
    before = [describe(target, data_users[target.data]) for target in objects]
    with Journal() as journal:
        for state in states.values():
            journal.rollback_with(state.obj.name, state.restore)
        if action == "add_slot":
            obj.data.materials.append(item)
        elif action in {"move_slot", "remove_slot"}:
            reindex(states[obj.data], args)
        elif action == "set_link":
            slot = get_slot(obj, args["slot_index"])
            previous = slot.material
            if slot.link != args["link"]:
                slot.link = args["link"]
                slot.material = previous
        elif action == "assign":
            get_slot(obj, args["slot_index"]).material = item
        elif action == "assign_faces":
            for index in selected:
                obj.data.polygons[index].material_index = args["slot_index"]
        elif action == "remap":
            for target, index in matches:
                target.material_slots[index].material = replacement
        else:
            for target in objects:
                copy_slots(states[target.data], source)
        after = [describe(target, data_users[target.data]) for target in objects]
        journal.commit()
    changed = before != after
    return {"changed": changed, "objects": after} if len(objects) > 1 or "targets" in args else {
        "changed": changed, **after[0],
    }
