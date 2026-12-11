"""Resolve shader patch targets and execute only after disposable preflight."""
from __future__ import annotations

from ..graph_codec import graph_revision
from ..graph_engine import GraphEdit, run_graph_patch
from ..shader_graph_state import snapshot_graph
from .graph_edit_ops import NodeOperations, fail


class BlenderGraph:
    def __init__(self, bpy, owner, kind, logical_tree_name, original=None):
        self.owner = owner
        self.kind = kind
        self.tree = owner if kind == "node_group" else owner.node_tree
        self.logical_tree_name = logical_tree_name
        self.logical_material_name = owner.name
        self.edits = NodeOperations(self.tree, kind, bpy, original)

    def snapshot(self):
        state = snapshot_graph(self.tree, self.kind, material=self.owner if self.kind == "material" else None)
        state["tree_name"] = self.logical_tree_name
        if self.kind == "material":
            state["settings"]["material_name"] = self.logical_material_name
        return state

    def prepare(self, operations):
        prepared = []
        for operation in operations:
            undo = []

            def apply(step=operation, rollback=undo):
                self.edits.apply(step, rollback)

            def restore(rollback=undo):
                errors = []
                for action in reversed(rollback):
                    try:
                        action()
                    except Exception as error:
                        errors.append(error)
                if errors:
                    raise RuntimeError("One or more Blender RNA restore actions failed") from errors[0]

            prepared.append(GraphEdit(apply, restore))
        prepared.append(GraphEdit(self.finish, lambda: None))
        return prepared

    def finish(self):
        # Check final invariants before irreversible removal of previously staged nodes.
        live = [node for node in self.tree.nodes if node.as_pointer() not in self.edits._hidden]
        outputs = {"material": "ShaderNodeOutputMaterial", "world": "ShaderNodeOutputWorld"}
        if self.kind in outputs:
            active = [node for node in live if node.bl_idname == outputs[self.kind] and node.is_active_output]
            if len(active) != 1:
                fail("VALIDATION_ERROR", "The patched graph must have exactly one active output node.")
        for node in live:
            if node.name in self.edits.created and node.bl_idname in {"ShaderNodeTexImage", "ShaderNodeTexEnvironment"} and node.image is None:
                fail("VALIDATION_ERROR", "New texture nodes require an existing image reference.", node=node.name)
        candidate = snapshot_graph(self.tree, self.kind, material=self.owner if self.kind == "material" else None,
                                   excluded=self.edits._hidden)
        candidate["tree_name"] = self.logical_tree_name
        graph_revision(candidate)
        self.edits.finish_removals()

    def patch(self, args, expected):
        result = run_graph_patch(self, args["ops"], expected_revision=expected)
        summary = self.snapshot()
        return {**result, "created_nodes": self.edits.created, "removed_nodes": self.edits.removed,
                "warnings": [], "validation": {"ok": True, "issues": []},
                "readback": {"nodes": [{"name": node["name"], "type": node["type"]}
                                       for node in sorted(summary["nodes"], key=lambda item: item["name"])[:16]],
                             "links": len(summary["links"])}}


def edit_material_graph(args, _context):
    import bpy

    kind = args["target_kind"]
    collection = {"material": bpy.data.materials, "node_group": bpy.data.node_groups, "world": bpy.data.worlds}[kind]
    name = args.get("target_name")
    owner = collection.get(name) if name is not None else bpy.context.scene.world
    created = False
    if owner is None:
        if not args["create_if_missing"]:
            fail("MATERIAL_NOT_FOUND" if kind == "material" else "VALIDATION_ERROR", "Graph target was not found.")
        if "expected_revision" in args:
            fail("REVISION_CONFLICT", "The graph target no longer exists.", current_revision=None)
        owner = collection.new(name, "ShaderNodeTree") if kind == "node_group" else collection.new(name)
        created = True
    copy = None
    committed = False
    try:
        tree = owner if kind == "node_group" else owner.node_tree
        if (owner.library is not None or not owner.is_editable or tree is None
                or tree.bl_idname != "ShaderNodeTree" or not tree.is_editable):
            fail("VALIDATION_ERROR", "The patch requires a local, editable ShaderNodeTree.")
        live = BlenderGraph(bpy, owner, kind, tree.name)
        before = graph_revision(live.snapshot())
        if not created and args.get("expected_revision") != before:
            fail("REVISION_CONFLICT", "Supply the current graph revision.", current_revision=before)
        if created and owner.name != name:
            fail("TARGET_ALREADY_EXISTS", "Blender could not retain the requested target name.")

        copy = owner.copy()
        temporary = BlenderGraph(bpy, copy, kind, tree.name, original=tree)
        temporary.logical_material_name = owner.name
        preview = temporary.patch(args, before)
        if args["validate_only"]:
            result = preview
        else:
            result = live.patch(args, before)
            committed = True
        return {**result, "target": {"kind": kind, "name": owner.name}, "dry_run": args["validate_only"]}
    finally:
        if copy is not None:
            collection.remove(copy)
        if created and not committed:
            collection.remove(owner)
