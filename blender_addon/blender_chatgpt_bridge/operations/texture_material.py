"""Compile texture scans into portable, validated material graphs."""
from contextlib import contextmanager
import hashlib
from pathlib import Path
import re

from ..material_definition import FORMAT, check_definition
from ..texture_sets import scan, TARGET
from .graph_edit_ops import fail
from .images import resolved_texture, import_file, DIGEST, RELATIVE, ROLE, COLORS, MANAGED, MAX_IMAGES


def uv_warning(obj):
    return ["UV_MISSING"] if obj.type == "MESH" and not obj.data.uv_layers else []


@contextmanager
def source_images(bpy, definition, context, keep=False):
    created = []
    committed = False
    try:
        for image in definition.get("images", []):
            source = image.get("sources")
            if not source:
                continue
            path, name = source["relative_path"], image["image_name"]
            digest = source["sha256"]
            existing = bpy.data.images.get(name)
            if existing is None:
                result = import_file(bpy, dict(relative_path=path, image_name=name, role=image["role"]), context, expected_hash=digest)
                if not result["reused"]:
                    created.append(bpy.data.images[result["image_name"]])
                existing = bpy.data.images.get(name)
            else:
                _, data = resolved_texture(context, path)
                if hashlib.sha256(data).hexdigest() != digest:
                    fail("TEXTURE_CHANGED", "Texture content changed.", expected_relative_path=path)
            if (existing is None or existing.library is not None or not existing.get(MANAGED)
                    or existing.get(DIGEST) != digest or existing.get(RELATIVE) != path
                    or existing.get(ROLE) != image["role"] or not existing.packed_file
                    or existing.colorspace_settings.name != COLORS[image["colorspace"]]):
                fail("TARGET_ALREADY_EXISTS", "Image name is occupied by an incompatible texture binding.",
                     image_name=name, expected_role=image["role"], expected_colorspace=COLORS[image["colorspace"]])
        yield
        committed = keep
    finally:
        if not committed:
            for image in reversed(created):
                bpy.data.images.remove(image)


def compile_set(bpy, args, context):
    key, mapping = args["set_key"], args["mapping"]
    size = args["real_size_m"]
    if not key.startswith("textures/") or "\\" in key or ".." in key.split("/"):
        fail("PATH_OUTSIDE_PROJECT_ROOT", "Use a set key returned by scan.")
    files, incomplete = scan(context, {"relative_path": Path(key).parent.as_posix()}, whole=True)
    if incomplete:
        fail("BUDGET_EXCEEDED", "Texture scan is incomplete. Reduce the number of entries.")
    entries = [item for item in files if item["set_key"] == key]
    if entries:
        entries.extend(item for item in files if item["suggested_role"] == "unknown"
                       and item["set_key"].startswith(key + "_"))
    if not entries:
        fail("FILE_NOT_FOUND", "No matching texture set.")
    if bpy.data.materials.get(args["name"]) is not None:
        fail("TARGET_ALREADY_EXISTS", "Material name already exists.", material_name=args["name"])
    reserved = set()
    available = MAX_IMAGES - sum(bool(im.get(MANAGED)) for im in bpy.data.images)
    ops, images, warnings, imports = [], [], [], []
    roles = {}
    for item in entries:
        role = item["suggested_role"]
        roles.setdefault(role, []).append(item["relative_path"])
    for role, paths in roles.items():
        if role in TARGET and len(paths) > 1:
            fail("AMBIGUOUS_TEXTURE_SET", "Multiple maps for the same channel.", role=role, candidates=paths)

    def node(name, kind, x, y, **kwargs):
        ops.append(dict(op="add_node", node=name, type="ShaderNode" + kind, location=[x, y], **kwargs))

    def link(src, output, dst, socket):
        ops.append(dict(op="link", from_node=src, from_socket=output, to_node=dst, to_socket=socket))

    node("Coordinates", "TexCoord", -1400, 0)
    vector = "Coordinates"
    output = "UV"
    if mapping == "box":
        unit = bpy.context.scene.unit_settings.scale_length
        node("Scale", "Mapping", -1180, 0, values=[dict(socket="Scale", vector=[unit / size[0], unit / size[0], unit / size[1]])])
        link("Coordinates", "Object", "Scale", "Vector")
        vector, output = "Scale", "Vector"
    elif args.get("object_name"):
        obj = bpy.context.scene.objects.get(args["object_name"])
        if obj is None:
            fail("OBJECT_NOT_FOUND", "Expected an exact mesh name in the active scene.")
        warnings.extend(uv_warning(obj))
    else:
        warnings.append("UV_UNCHECKED")
    for item in entries:
        path, role = item["relative_path"], item["suggested_role"]
        warning = {"normal_unknown": "NORMAL_CONVENTION_UNKNOWN", "directx": "NORMAL_DIRECTX",
                   "ao": "AO_UNUSED", "arm": "PACKED_UNUSED", "orm": "PACKED_UNUSED",
                   "unknown": "UNKNOWN_MAP"}.get(role)
        if role == "normal" and mapping == "box":
            warning = "BOX_NORMAL_UNUSED"
        if role == "height" and args.get("height") != "bump":
            warning = "HEIGHT_DISABLED"
        space = "srgb" if role == "color" else "non_color"
        imports.append({**item, "colorspace": COLORS[space], "target": None if warning else TARGET[role],
                        "texels_per_m": [item["width"] / size[0], item["height"] / size[1]]})
        if warning:
            warnings.append(warning)
            continue
        _, data = resolved_texture(context, path)
        digest = hashlib.sha256(data).hexdigest()
        image_name = Path(path).name
        image_role = role if role in {"color", "normal", "height"} else "data"
        match = next((im for im in bpy.data.images
                      if im.library is None and im.get(MANAGED) and im.packed_file
                      and im.get(RELATIVE) == path and im.get(DIGEST) == digest
                      and im.get(ROLE) == image_role and im.colorspace_settings.name == COLORS[space]), None)
        if match is not None:
            image_name = match.name
        else:
            if len(image_name.encode()) > 63 or image_name in reserved or bpy.data.images.get(image_name):
                identity = f"{path}:{digest}:{image_role}:{space}"
                image_name = "Texture_" + hashlib.sha256(identity.encode()).hexdigest()[:32]
            if image_name in reserved or bpy.data.images.get(image_name):
                fail("TARGET_ALREADY_EXISTS", "Texture binding name occupied.", image_name=image_name)
            reserved.add(image_name)
            if len(reserved) > available:
                fail("BUDGET_EXCEEDED", "The managed image limit would be exceeded.")
        imports[-1].update(image_name=image_name, sha256=digest)
        images.append(dict(image_name=image_name, role=image_role,
                           colorspace=space, required=True, sources=dict(relative_path=path, sha256=digest,
                           origin="unknown", license="unknown")))
        label = "Map " + role
        props = {"props": [dict(name="projection", choice="BOX")]} if mapping == "box" else {}
        node(label, "TexImage", -880, 480 - len(images)*320,
             values=[dict(socket="Image", image_name=image_name)], **props)
        link(vector, output, label, "Vector")
        if role == "normal":
            node("Normals", "NormalMap", -540, -500)
            link(label, "Color", "Normals", "Color")
        elif role == "height":
            node("Relief", "Bump", -300, -650, values=[dict(socket="Distance", number=0.001)])
            link(label, "Color", "Relief", "Height")
        else:
            link(label, "Color", "Principled BSDF", TARGET[role])
    if not images:
        fail("DEFINITION_INVALID", "No usable maps.", warnings=warnings)
    normal = "normal" in roles and mapping == "uv"
    bump = "height" in roles and args.get("height") == "bump"
    if normal and bump:
        link("Normals", "Normal", "Relief", "Normal")
    if normal or bump:
        link("Relief" if bump else "Normals", "Normal", "Principled BSDF", "Normal")
    name = re.sub("[^a-z0-9_]", "_", args["name"].lower())
    definition = dict(format=FORMAT, name=(name if name[0].isalpha() else "m_"+name)[:48],
                      color_space="scene_linear_rec709", mapping=mapping, real_size_m=size,
                      graph={"ops":ops}, images=images)
    check_definition(definition)
    return dict(definition=definition, imports=imports, warnings=warnings,
                total_bytes=sum(i["bytes"] for i in imports if i["target"]))
