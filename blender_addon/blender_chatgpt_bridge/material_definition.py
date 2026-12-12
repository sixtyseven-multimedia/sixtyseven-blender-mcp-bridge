"""Normalize and validate bridge-material/1 definitions."""
import hashlib
import json
from pathlib import Path
import re

from .graph_policy import check_property, check_socket_value, node_rule
from .graph_validation import number, record, string, validate_graph_patch
from .material_lifecycle_validation import validate_settings
from .principled_fields import principled_fields
from .protocol import BridgeError

FORMAT = "bridge-material/1"
LIMIT = 256 * 1024
KEY = re.compile(r"[a-z][a-z0-9_]{0,47}")
SIMPLE = {
    "base_color": ("Base Color", "color"), "base_metalness": ("Metallic", "number"),
    "specular_roughness": ("Roughness", "number"), "specular_ior_level": ("Specular IOR Level", "number"),
    "transmission_weight": ("Transmission Weight", "number"), "alpha": ("Alpha", "number"),
    "emission_color": ("Emission Color", "color"), "emission_strength": ("Emission Strength", "number"),
}
TYPES = {"VALUE": "number", "VECTOR": "vector", "RGBA": "color", "BOOLEAN": "boolean"}


def invalid_definition(message):
    raise BridgeError("DEFINITION_INVALID", message, status=400)


def encode(definition):
    try:
        data = json.dumps(definition, ensure_ascii=False, allow_nan=False, sort_keys=True,
                          separators=(",", ":")).encode("utf-8")
    except (ValueError, TypeError, UnicodeError, RecursionError) as error:
        raise BridgeError("DEFINITION_INVALID", "Material definition must be finite UTF-8 JSON.", status=400) from error
    if len(data) > LIMIT:
        invalid_definition("Material definition exceeds 256 KiB.")
    return data


def decode(data):
    def unique(pairs):
        result = dict(pairs)
        if len(result) != len(pairs):
            invalid_definition("Material definition contains a duplicate key.")
        return result

    try:
        return json.loads(data.decode("utf-8"), object_pairs_hook=unique)
    except (UnicodeError, ValueError, RecursionError) as error:
        raise BridgeError("DEFINITION_INVALID", "Invalid UTF-8 material definition.", status=400) from error


def parameter_value(spec, value):
    if spec["type"] == "float":
        number(value, spec["min"], spec["max"])
    elif spec["type"] == "color":
        if not isinstance(value, list) or len(value) != 3:
            invalid_definition("Expected a three-channel linear parameter color.")
        for channel in value:
            number(channel, 0, 1)
    else:
        invalid_definition("Unsupported parameter type.")
    return value


def bind(value, parameters):
    if isinstance(value, str) and value.startswith("$param:"):
        name = value[7:]
        if name not in parameters:
            invalid_definition("Reference to an undefined material parameter.")
        return parameters[name]
    if isinstance(value, dict):
        return {key: bind(item, parameters) for key, item in value.items()}
    if isinstance(value, list):
        return [bind(item, parameters) for item in value]
    return value


def surface_values(surface):
    rule = node_rule("ShaderNodeBsdfPrincipled", "material")
    mapping = principled_fields()
    sockets = {}
    properties = []
    settings = {}
    for key, value in surface.items():
        name = "coat_tint" if key == "coat_color" else key
        entry = mapping.get(name)
        if key in SIMPLE:
            identifier, kind = SIMPLE[key]
        elif entry and entry["target"] == "socket":
            identifier, kind = entry["identifier"], TYPES[entry["type"]]
        elif entry and entry["target"] == "shader":
            check_property(rule, entry["identifier"], value)
            properties.append({"name": entry["identifier"], "text": value})
            continue
        elif entry and entry["target"] == "material":
            settings[entry["identifier"]] = value
            continue
        else:
            invalid_definition(f"Unsupported surface field: {key}.")
        if identifier in sockets:
            invalid_definition(f"Multiple surface fields address {identifier}.")
        rgba = [*value, 1] if kind == "color" and isinstance(value, list) and len(value) == 3 else value
        check_socket_value(rule, "inputs", identifier, rgba)
        sockets[identifier] = {"socket": identifier, kind: value}
    return list(sockets.values()), properties, settings


def check_definition(definition, supplied=None):
    try:
        return validated(definition, supplied or {})
    except BridgeError as error:
        if error.code == "DEFINITION_INVALID":
            raise
        raise BridgeError("DEFINITION_INVALID", str(error), status=400, details=error.details) from error


def validated(definition, supplied):
    encode(definition)
    record(definition, ("format", "name", "color_space"),
           ("description", "license", "surface", "settings", "parameters", "graph", "images", "learning", "mapping", "real_size_m"))
    if definition["format"] != FORMAT or definition["color_space"] != "scene_linear_rec709":
        invalid_definition("Unsupported material format or color space.")
    name = definition["name"]
    if not isinstance(name, str) or not KEY.fullmatch(name):
        invalid_definition("Invalid definition key.")
    for key in ("description", "license"):
        if key in definition:
            string(definition[key], 512 if key == "description" else 32)
    specs = definition.get("parameters", {})
    if not isinstance(specs, dict) or len(specs) > 24 or not isinstance(supplied, dict) or supplied.keys() - specs.keys():
        invalid_definition("Parameter definitions or supplied keys are invalid.")
    parameters = {}
    for key, spec in specs.items():
        if not KEY.fullmatch(key):
            invalid_definition("Invalid parameter key.")
        record(spec, ("type", "default"), ("min", "max", "label"))
        if "label" in spec:
            string(spec["label"], 80)
        if spec["type"] == "float":
            number(spec.get("min"), -1e6, 1e6)
            number(spec.get("max"), spec["min"], 1e6)
        elif "min" in spec or "max" in spec:
            invalid_definition("Color parameter bounds are fixed at zero to one.")
        parameter_value(spec, spec["default"])
        parameters[key] = parameter_value(spec, supplied.get(key, spec["default"]))
    surface = bind(definition.get("surface", {}), parameters)
    settings = bind(definition.get("settings", {}), parameters)
    if not isinstance(surface, dict) or not isinstance(settings, dict):
        invalid_definition("Surface and settings must be objects.")
    values, properties, surface_settings = surface_values(surface)
    if surface_settings.keys() & settings.keys():
        invalid_definition("Duplicate surface and material setting.")
    settings = {**surface_settings, **settings}
    if settings:
        settings = validate_settings(settings)
    graph = definition.get("graph", {"ops": []})
    record(graph, ("ops",))
    ops = bind(graph["ops"], parameters)
    if not isinstance(ops, list):
        invalid_definition("Graph operations must be an array.")
    # Keep generated surface edits distinct from literal user graph addresses.
    # A temporary name lets the normal graph validator enforce the combined budget.
    generated = []
    if properties:
        generated.append({"op": "set_node", "node": "Surface", "props": properties})
    if values:
        generated.append({"op": "set_values", "node": "Surface", "values": values})
    ops = generated + ops
    if ops:
        validate_graph_patch({"target_kind": "material", "target_name": "Definition",
                              "create_if_missing": True, "validate_only": True, "ops": ops})
        for operation in ops:
            if operation["op"] == "add_node":
                node_rule(operation["type"], "material")
    if "real_size_m" in definition or "mapping" in definition:
        size = definition.get("real_size_m")
        if definition.get("mapping") not in ("uv", "box") or not isinstance(size, list) or len(size) != 2:
            invalid_definition("Expected a mapping and real texture dimensions.")
        for v in size:
            number(v, 0.0001, 10000)
    images = definition.get("images", [])
    if not isinstance(images, list) or len(images) > 32:
        invalid_definition("Image declarations must form a bounded array.")
    for image in images:
        record(image, ("role", "colorspace", "required"), ("image_name", "sources"))
        if "sources" in image:
            source = image["sources"]
            record(source, ("relative_path", "sha256", "origin", "license"), ())
            if not image.get("image_name") or not re.fullmatch("[0-9a-f]{64}", str(source["sha256"])):
                invalid_definition("An image source requires a name and a SHA-256 digest.")
            for key in ("relative_path","origin","license"):
                string(source[key], 512)
            if not re.fullmatch(r"textures/[A-Za-z0-9_./ -]+", source["relative_path"]) or ".." in source["relative_path"].split("/"):
                invalid_definition("Expected a project texture path.")
        if image["role"] not in ("color", "data", "normal", "height", "mask", "hdri") or type(image["required"]) is not bool:
            invalid_definition("Invalid image role or required flag.")
        if image["colorspace"] not in ("srgb", "non_color", "linear_rec709", "scene_linear"):
            invalid_definition("Invalid declared image color space.")
        if "image_name" in image:
            string(image["image_name"])
        elif image["required"]:
            invalid_definition("A required image must have an exact managed image name.")
    if "learning" in definition:
        learning = definition["learning"]
        record(learning, ("purpose", "parameters", "common_mistakes", "compare_with"))
        string(learning["purpose"], 512)
        for key in ("parameters", "common_mistakes", "compare_with"):
            if not isinstance(learning[key], list) or len(learning[key]) > 24:
                invalid_definition("Learning arrays must be bounded.")
    return {"ops": ops, "surface_count": len(generated), "settings": settings, "parameters": parameters,
            "definition_sha256": hashlib.sha256(encode([definition, parameters])).hexdigest()}


def data_file(name):
    packaged = Path(__file__).with_name(name)
    return packaged if packaged.is_file() else Path(__file__).resolve().parents[2] / "contract" / name
