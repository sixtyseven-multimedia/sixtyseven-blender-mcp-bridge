"""Revision-bound material lifecycle operations."""
from __future__ import annotations

from ..graph_codec import graph_revision
from ..shader_graph_state import snapshot_graph
from ..transaction import Journal
from .graph_edit_ops import fail, set_field


def revision(material):
    state = snapshot_graph(material.node_tree, "material", material=material)
    if state is None:
        fail("VALIDATION_ERROR", "Material has no shader tree.")
    return graph_revision(state)


def lookup(bpy, name):
    material = bpy.data.materials.get(name)
    if material is None:
        fail("MATERIAL_NOT_FOUND", "Exact material not found.", material_name=name)
    if material.library is not None or not material.is_editable:
        fail("VALIDATION_ERROR", "Material must be local and editable.", material_name=name)
    return material


def verify(material, expected):
    current = revision(material)
    if expected != current:
        fail("REVISION_CONFLICT", "The material revision changed.", current_revision=current)


def describe(material):
    return {"material_name": material.name, "users": material.users,
            "fake_user": material.use_fake_user, "graph_revision": revision(material)}


def reserve(bpy, name, except_material=None):
    existing = bpy.data.materials.get(name)
    if existing is not None and existing != except_material:
        fail("TARGET_ALREADY_EXISTS", "Material name already exists.", material_name=name)


def copy_groups(bpy, material, undo):
    clones = {}
    active = set()

    def copy_tree(group):
        pointer = group.as_pointer()
        if pointer in active:
            fail("GRAPH_CYCLE", "Cannot duplicate a recursive shader group.")
        if pointer in clones:
            return clones[pointer]
        if group.library is not None:
            fail("VALIDATION_ERROR", "A linked group cannot be deep-copied.")
        active.add(pointer)
        try:
            clone = group.copy()
            undo.append(clone)
            clones[pointer] = clone
            for node in clone.nodes:
                if node.bl_idname == "ShaderNodeGroup" and node.node_tree is not None:
                    node.node_tree = copy_tree(node.node_tree)
            return clone
        finally:
            active.remove(pointer)

    for node in material.node_tree.nodes:
        if node.bl_idname == "ShaderNodeGroup" and node.node_tree is not None:
            node.node_tree = copy_tree(node.node_tree)


def allocate(bpy, args, source=None):
    name = args["material_name"] if source is None else args["new_name"]
    reserve(bpy, name)
    created = bpy.data.materials.new(name) if source is None else source.copy()
    extra_groups = []
    committed = False
    try:
        if source is not None:
            created.name = name
            if args.get("deep"):
                copy_groups(bpy, created, extra_groups)
        elif args.get("template") == "empty":
            created.node_tree.nodes.clear()
        if created.name != name:
            fail("TARGET_ALREADY_EXISTS", "Blender changed the requested material name.")
        if created.users and source is None and not created.use_fake_user:
            fail("BLENDER_CONTEXT_ERROR", "New material unexpectedly acquired a user.")
        result = {**describe(created), "created": True, "changed": True}
        committed = True
        return result
    finally:
        if not committed:
            bpy.data.materials.remove(created)
            for group in reversed(extra_groups):
                bpy.data.node_groups.remove(group)


def can_delete(material):
    return material.users == 0 and not material.use_fake_user


def purge_unused(bpy, args):
    targets = args.get("targets", [])
    if targets:
        materials = []
        for target in targets:
            material = lookup(bpy, target["material_name"])
            verify(material, target["expected_revision"])
            if not can_delete(material):
                fail("MATERIAL_IN_USE", "A purge target is still in use.", material_name=material.name,
                     users=material.users)
            materials.append(material)
    else:
        materials = sorted((m for m in bpy.data.materials if m.library is None and m.is_editable and can_delete(m)),
                           key=lambda m: m.name)[:args["limit"]]
    result = {"dry_run": args["dry_run"], "materials": [describe(material) for material in materials],
              "changed": bool(materials) and not args["dry_run"]}
    if result["changed"]:
        bpy.data.batch_remove(ids=set(materials))
    return result


def manage_materials(args, _context):
    import bpy
    action = args["action"]
    if action == "create_empty":
        return allocate(bpy, args)
    if action == "purge_unused":
        return purge_unused(bpy, args)
    material = lookup(bpy, args["source_name"] if action == "duplicate" else args["material_name"])
    verify(material, args["expected_revision"])
    if action == "duplicate":
        return allocate(bpy, args, source=material)
    if action == "delete":
        result = {**describe(material), "dry_run": args["dry_run"], "changed": not args["dry_run"]}
        if not can_delete(material):
            fail("MATERIAL_IN_USE", "Cannot delete a material that is still in use.", users=material.users)
        if result["changed"]:
            bpy.data.materials.remove(material)
        return result

    undo = []
    with Journal() as journal:
        def restore():
            problems = []
            for step in reversed(undo):
                try:
                    step()
                except Exception as error:
                    problems.append(error)
            if problems or revision(material) != args["expected_revision"]:
                raise RuntimeError("Material rollback did not restore its revision")
        journal.rollback_with("material lifecycle", restore)
        if action == "rename":
            reserve(bpy, args["new_name"], material)
            set_field(material, "name", args["new_name"], undo)
        elif action == "set_fake_user":
            set_field(material, "use_fake_user", args["fake_user"], undo)
        else:
            for key, value in args["settings"].items():
                field = "diffuse_color" if key == "viewport_color" else key
                if not hasattr(material, field):
                    fail("VALIDATION_ERROR", "Material setting is unavailable in this Blender.", setting=key)
                set_field(material, field, value, undo)
        result = describe(material)
        result["changed"] = result["graph_revision"] != args["expected_revision"]
        journal.commit()
        return result
