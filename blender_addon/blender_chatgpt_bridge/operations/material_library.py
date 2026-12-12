"""Read and instantiate bounded material definitions through the graph engine."""
from functools import lru_cache
import re

from ..graph_codec import graph_revision
from ..graph_engine import GraphEdit
from ..material_definition import FORMAT, KEY, LIMIT, check_definition, data_file, decode, encode, invalid_definition
from ..path_sandbox import SafePathResolver, SafeReadResolver
from ..protocol import BridgeError
from .graph_edit_ops import fail, material_node, set_field
from .graph_editing import BlenderGraph
from .images import COLORS, managed_image
from .material_lifecycle import lookup

SUFFIX = ".bridge-material.json"
HASH = "bridge_definition_sha256"
APPLIED = "bridge_definition_graph_revision"
FACTORY = {"ShaderNodeOutputMaterial": "Material Output", "ShaderNodeBsdfPrincipled": "Principled BSDF"}
NODE_FIELDS = ("node", "from_node", "to_node", "parent")


def prepare_factory(owner, bound):
    """Resolve portable factory references only on fresh trees, never on user materials."""
    explicit = bound["ops"][bound["surface_count"]:]
    names = {op[key] for op in explicit for key in NODE_FIELDS if op.get(key)}
    for kind, name in FACTORY.items():
        node = material_node(owner, kind)
        # Portable definitions use ASCII identifiers. Keep an explicitly addressed
        # local default unless the definition also needs the portable factory slot.
        if node.name not in names or name in names:
            node.name = name


def remap_nodes(ops, aliases):
    return [{key: aliases.get(value, value) if key in NODE_FIELDS else value
             for key, value in op.items()} for op in ops]


def existing_defaults(bpy, owner, ops):
    """Resolve reusable factory declarations before replaying a portable material graph."""
    nodes = owner.node_tree.nodes
    aliases = {}
    removed = {op["node"] for op in ops if op["op"] == "remove_node"}
    redundant = set()
    for op in ops:
        if (op["op"] != "add_node" or op.get("if_exists") != "reuse"
                or not {"label", "mute", "location"} <= op.keys()):
            continue
        kind, name = op["type"], op["node"]
        canonical = FACTORY.get(kind)
        if not canonical:
            continue
        # Older exports removed the English default before declaring its translation.
        if (canonical in removed and canonical not in nodes and name in nodes
                and nodes[name].bl_idname == kind and name == bpy.app.translations.pgettext_data(canonical)):
            redundant.add(canonical)
        if canonical != name or name in nodes or name in removed:
            continue
        matches = [node for node in nodes if node.bl_idname == kind]
        if not matches:
            continue
        if (len(matches) != 1 or matches[0].name != bpy.app.translations.pgettext_data(canonical)
                or any(step.get(key) == matches[0].name for step in ops for key in NODE_FIELDS)):
            invalid_definition("Portable factory node conflicts with an existing graph address.")
        aliases[name] = matches[0].name
    if redundant:
        ops = [op for op in ops if op["op"] != "remove_node" or op["node"] not in redundant]
    return remap_nodes(ops, aliases) if aliases else ops


def library_ops(owner, bound):
    ops = bound["ops"]
    if not ops:
        output = material_node(owner, "ShaderNodeOutputMaterial")
        return [{"op": "set_node", "node": output.name}]
    count = bound["surface_count"]
    if not count and not bound.get("builtin"):
        return ops
    shader = material_node(owner, "ShaderNodeBsdfPrincipled")
    result = [dict(op, node=shader.name) for op in ops[:count]]
    for op in ops[count:]:
        if bound.get("builtin") and op.get("to_node") == FACTORY["ShaderNodeBsdfPrincipled"]:
            op = dict(op, to_node=shader.name)
        result.append(op)
    return result


@lru_cache(maxsize=1)
def builtin():
    return decode(data_file("material-archetypes.json").read_bytes())


def project_directory(context):
    return SafePathResolver(context.project_root).root / "materials"


def read_definition(args, context):
    if "definition" in args:
        return decode(args["definition"].encode("utf-8"))
    name = args["definition_name"]
    if name in builtin():
        return builtin()[name]
    _, data = SafeReadResolver(context.project_root).read(f"materials/{name}{SUFFIX}", directory="materials",
                                                         suffixes={".json"}, max_bytes=LIMIT)
    definition = decode(data)
    if not isinstance(definition, dict) or definition.get("name") != name:
        invalid_definition("File key does not match the stored definition name.")
    return definition


def list_definitions(args, context):
    definitions = [{"name": name, "source": "builtin", "description": definition["description"]}
                   for name, definition in builtin().items()]
    if context.project_root:
        directory = project_directory(context)
        if directory.resolve() == directory and directory.is_dir():
            definitions.extend({"name": path.name[:-len(SUFFIX)], "source": "project"}
                               for path in directory.glob("*" + SUFFIX)
                               if KEY.fullmatch(path.name[:-len(SUFFIX)]) and path.name[:-len(SUFFIX)] not in builtin()
                               and path.is_file() and path.resolve().is_relative_to(directory))
    definitions.sort(key=lambda item: item["name"])
    offset, limit = args.get("offset", 0), args.get("limit", 24)
    return {"total": len(definitions), "definitions": definitions[offset:offset + limit]}


class LibraryGraph(BlenderGraph):
    def __init__(self, bpy, owner, tree_name, settings, original=None):
        super().__init__(bpy, owner, "material", tree_name, original)
        self.settings = settings

    def prepare(self, operations):
        undo = []

        def write():
            for key, value in self.settings.items():
                target = "diffuse_color" if key == "viewport_color" else key
                set_field(self.owner, target, value, undo)

        def restore():
            for step in reversed(undo):
                step()

        return [GraphEdit(write, restore), *super().prepare(operations)]


def check_images(bpy, definition):
    for image in definition.get("images", []):
        name = image.get("image_name")
        if name is None or (not image["required"] and bpy.data.images.get(name) is None):
            continue
        entry = managed_image(bpy, name)
        if entry.colorspace_settings.name != COLORS[image["colorspace"]]:
            invalid_definition("A declared image has the wrong color space.")


def apply_definition(bpy, owner, bound, expected):
    live = LibraryGraph(bpy, owner, owner.node_tree.name, bound["settings"])
    dry = owner.copy()
    try:
        temporary = LibraryGraph(bpy, dry, owner.node_tree.name, bound["settings"], original=owner.node_tree)
        temporary.logical_material_name = owner.name
        ops = existing_defaults(bpy, dry, library_ops(dry, bound))
        temporary.patch({"ops": ops}, expected)
        return live.patch({"ops": ops}, expected)
    finally:
        bpy.data.materials.remove(dry)


def verify_definition(bpy, definition, bound):
    check_images(bpy, definition)
    if not bound["ops"] and not bound["settings"]:
        return
    owner = bpy.data.materials.new("Bridge Definition Validation")
    try:
        prepare_factory(owner, bound)
        temporary = LibraryGraph(bpy, owner, owner.node_tree.name, bound["settings"])
        current = graph_revision(temporary.snapshot())
        ops = library_ops(owner, bound)
        temporary.patch({"ops": ops}, current)
    except BridgeError as error:
        if error.code == "ROLLBACK_INCOMPLETE":
            raise
        invalid_definition(f"Material graph preflight failed: {error}")
    finally:
        bpy.data.materials.remove(owner)


def instantiate(bpy, args, definition, bound):
    check_images(bpy, definition)
    name = args["material_name"]
    existing = bpy.data.materials.get(name)
    mode = args.get("if_exists", "error")
    owner = lookup(bpy, name) if existing else None
    if existing is not None:
        current = graph_revision(BlenderGraph(bpy, owner, "material", owner.node_tree.name).snapshot())
        if mode == "error":
            fail("TARGET_ALREADY_EXISTS", "Material name already exists.", material_name=name)
        if mode == "reuse":
            if owner.get(HASH) != bound["definition_sha256"] or owner.get(APPLIED) != current:
                fail("REVISION_CONFLICT", "The material differs from this definition.", current_revision=current)
            return {"material_name": name, "graph_revision": current, "reused": True, "changed": False}
        if args.get("expected_revision") != current:
            fail("REVISION_CONFLICT", "Supply the current graph revision.", current_revision=current)
    elif "expected_revision" in args:
        fail("REVISION_CONFLICT", "The target material no longer exists.")
    else:
        owner = bpy.data.materials.new(name)

    committed = False
    try:
        if existing is None:
            prepare_factory(owner, bound)
            current = graph_revision(BlenderGraph(bpy, owner, "material", owner.node_tree.name).snapshot())
        if owner.name != name:
            fail("TARGET_ALREADY_EXISTS", "Blender could not keep the exact material name.")
        result = apply_definition(bpy, owner, bound, current)
        owner[HASH] = bound["definition_sha256"]
        owner[APPLIED] = result["revision_after"]
        committed = True
        return {"material_name": name, "graph_revision": result["revision_after"], "reused": False,
                "changed": result["changed"] or existing is None, "definition_sha256": bound["definition_sha256"]}
    finally:
        if not committed and existing is None:
            bpy.data.materials.remove(owner)


def typed_value(key, value):
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, str):
        return "text"
    if isinstance(value, list):
        return "color" if len(value) == 4 or key.endswith("Color") else "vector"
    return "number"


def export(bpy, material_name, definition_name=None):
    from ..shader_graph_state import snapshot_graph

    owner = lookup(bpy, material_name)
    state = snapshot_graph(owner.node_tree, "material", material=owner)
    unsupported = []
    objects = {
        record["name"]: record for record in state["nodes"]
        if "props" in record
    }
    linked = {(link["to_node"], link["to_socket"]) for link in state["links"]}
    definition_name = definition_name or re.sub(r"[^a-z0-9_]+", "_", material_name.lower().strip()).strip("_")[:48]
    if not KEY.fullmatch(definition_name):
        definition_name = "material_export"
    ops = []
    for name in sorted(objects):
        record = objects[name]
        data = owner.node_tree.nodes[name]
        step = {"op": "add_node", "node": name, "type": record["type"], "if_exists": "reuse",
                "label": record["label"], "mute": record["mute"], "location": record["location"]}
        if record.get("group"):
            step["group_name"] = record["group"]["name"]
        props = [{"name": key, typed_value(key, value): value} for key, value in record["props"].items()]
        if props:
            step["props"] = props
        ops.append(step)
        values = []
        for direction in ("inputs", "outputs"):
            for key, value in record[direction].items():
                socket = next((socket for socket in getattr(data, direction) if socket.identifier == key), None)
                if socket is None or value is None or not socket.enabled or socket.is_unavailable                         or direction == "inputs" and (name, key) in linked:
                    continue
                values.append({"socket": key, typed_value(key, value): value})
        if record.get("image"):
            if data.image.get("bridge_image_managed"):
                values.append({"socket": "Image", "image_name": data.image.name})
            else:
                unsupported.append({"node": name, "reason": "unmanaged_image"})
        if values:
            ops.append({"op": "set_values", "node": name, "values": values})
        if "ramp" in record:
            ramp = record["ramp"]
            ops.append({"op": "set_ramp", "node": name, "ramp_interpolation": ramp["interpolation"],
                        "ramp_elements": [{"position": p, "color": color} for p, color in ramp["elements"]]})
            if ramp["color_mode"] != "RGB":
                unsupported.append({"node": name, "reason": "ramp_color_mode"})
        if "curve" in record:
            unsupported.append({"node": name, "reason": "curve_state"})
    for record in state["nodes"]:
        name = record["name"]
        if name not in objects:
            unsupported.append({"node": name, "reason": "foreign_node"})
        elif record["parent"] in objects:
            ops.append({"op": "set_node", "node": name, "parent": record["parent"], "location": record["location"]})
    for link in state["links"]:
        if {link["from_node"], link["to_node"]} <= objects.keys() and not link["mute"]:
            ops.append({"op": "link", "replace": True, **{key: value for key, value in link.items() if key != "mute"}})
        else:
            unsupported.append({"node": link["to_node"], "reason": "muted_or_foreign_link"})
    # Use portable addresses for translated defaults, including ASCII translations.
    aliases = {}
    for name, record in objects.items():
        canonical = FACTORY.get(record["type"])
        if (canonical and canonical not in owner.node_tree.nodes
                and name == bpy.app.translations.pgettext_data(canonical)):
            aliases[name] = canonical
    ops = remap_nodes(ops, aliases)
    for kind, name in FACTORY.items():
        if name not in aliases.values() and (name not in objects or objects[name]["type"] != kind):
            # Factory material contains these nodes; remove them if absent in the source.
            ops.insert(0, {"op": "remove_node", "node": name})
    settings = {key: value for key, value in state["settings"].items() if key not in {"material_name", "fake_user"}}
    if state["settings"]["fake_user"]:
        unsupported.append({"reason": "fake_user"})
    definition = {"format": FORMAT, "name": definition_name, "color_space": "scene_linear_rec709",
                  "graph": {"ops": ops}, "settings": settings}
    try:
        check_definition(definition)
    except BridgeError as error:
        unsupported.append({"reason": "nonrepresentable_payload", "detail": str(error)})
    return {"definition": definition, "unsupported": unsupported, "graph_revision": graph_revision(state)}


def save_definition(context, definition):
    payload = encode(definition)
    name = definition["name"]
    if name in builtin():
        fail("TARGET_ALREADY_EXISTS", "Project definitions cannot replace a built-in key.")
    directory = project_directory(context)
    if directory.resolve() != directory:
        fail("PATH_OUTSIDE_PROJECT_ROOT", "The materials directory must remain inside the project.")
    directory.mkdir(exist_ok=True)
    target = directory / (name + SUFFIX)
    try:
        with target.open("xb") as stream:
            try:
                if SafeReadResolver._opened_path(stream.fileno()) != target:
                    fail("PATH_OUTSIDE_PROJECT_ROOT", "Material file changed during open.")
                stream.write(payload)
            except Exception:
                stream.close()
                if directory.resolve() == directory:
                    target.unlink(missing_ok=True)
                raise
    except FileExistsError:
        fail("TARGET_ALREADY_EXISTS", "The project material file already exists.")
    return {"definition_name": name, "relative_path": f"materials/{name}{SUFFIX}", "byte_size": len(payload)}


def material_library(args, context):
    import bpy
    from .texture_material import compile_set, source_images
    action = args["action"]
    if action == "from_texture_set":
        plan = compile_set(bpy, args, context)
        dry = args.get("validate_only", True)
        if dry:
            return {**plan, "validate_only": True}
        definition = plan["definition"]
        bound = check_definition(definition)
        with source_images(bpy, definition, context, keep=True):
            result = instantiate(bpy, {"material_name": args["name"]}, definition, bound)
        return {**plan, **result, "validate_only": False}
    if action == "list":
        return list_definitions(args, context)
    if action == "export":
        return export(bpy, args["material_name"], args.get("definition_name"))
    if action == "save" and "material_name" in args:
        result = export(bpy, args["material_name"], args.get("definition_name"))
        if result["unsupported"]:
            invalid_definition("Material cannot be saved losslessly. Inspect the export diagnostics.")
        definition = result["definition"]
    else:
        definition = read_definition(args, context)
    parameters = decode(args["params"].encode("utf-8")) if "params" in args else None
    if "params" in args and not isinstance(parameters, dict):
        invalid_definition("Parameter bindings must be a JSON object.")
    bound = check_definition(definition, parameters)
    bound["builtin"] = action in {"validate", "instantiate"} and args.get("definition_name") in builtin()
    if action == "get":
        return {"definition": definition, "definition_sha256": bound["definition_sha256"]}
    if action == "validate":
        with source_images(bpy, definition, context):
            verify_definition(bpy, definition, bound)
        return {"valid": True, "definition_sha256": bound["definition_sha256"], "parameters": bound["parameters"]}
    if action == "save":
        with source_images(bpy, definition, context):
            verify_definition(bpy, definition, bound)
        return save_definition(context, definition)
    with source_images(bpy, definition, context, keep=True):
        return instantiate(bpy, args, definition, bound)
