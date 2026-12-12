"""Generate the H9 authoring policy from reviewed node/field names and frozen RNA."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# Only these types and properties may become writable, even if Blender exposes more RNA.
FIELDS = {
    "ShaderNodeAddShader": (),
    "ShaderNodeAmbientOcclusion": ("inside", "only_local"),
    "ShaderNodeBevel": (),
    "ShaderNodeBrightContrast": (),
    "ShaderNodeBsdfDiffuse": (),
    "ShaderNodeBsdfGlass": ("distribution",),
    "ShaderNodeBsdfAnisotropic": ("distribution",),
    "ShaderNodeBsdfPrincipled": ("distribution", "subsurface_method"),
    "ShaderNodeBsdfRefraction": ("distribution",),
    "ShaderNodeBsdfSheen": (),
    "ShaderNodeBsdfTranslucent": (),
    "ShaderNodeBsdfTransparent": (),
    "ShaderNodeBump": ("invert",),
    "ShaderNodeCombineColor": ("mode",),
    "ShaderNodeCombineXYZ": (),
    "ShaderNodeEmission": (),
    "ShaderNodeFresnel": (),
    "ShaderNodeGamma": (),
    "ShaderNodeGroup": (),
    "ShaderNodeHueSaturation": (),
    "ShaderNodeInvert": (),
    "ShaderNodeLayerWeight": (),
    "ShaderNodeLightPath": (),
    "ShaderNodeMapping": ("vector_type",),
    "ShaderNodeMapRange": ("clamp", "data_type", "interpolation_type"),
    "ShaderNodeMath": ("operation", "use_clamp"),
    "ShaderNodeMix": ("data_type", "blend_type", "clamp_factor", "clamp_result", "factor_mode"),
    "ShaderNodeMixShader": (),
    "ShaderNodeNewGeometry": (),
    "ShaderNodeNormalMap": ("space", "uv_map"),
    "ShaderNodeObjectInfo": (),
    "ShaderNodeOutputMaterial": ("target", "is_active_output"),
    "ShaderNodeOutputWorld": ("target", "is_active_output"),
    "ShaderNodeRGB": (),
    "ShaderNodeRGBCurve": (),
    "ShaderNodeSeparateColor": ("mode",),
    "ShaderNodeSeparateXYZ": (),
    "ShaderNodeTexChecker": (),
    "ShaderNodeTexCoord": (),
    "ShaderNodeTexEnvironment": ("interpolation", "projection"),
    "ShaderNodeTexGradient": ("gradient_type",),
    "ShaderNodeTexImage": ("extension", "interpolation", "projection", "projection_blend"),
    "ShaderNodeTexNoise": ("noise_dimensions", "normalize"),
    "ShaderNodeTexVoronoi": ("distance", "feature", "voronoi_dimensions"),
    "ShaderNodeTexWave": ("bands_direction", "rings_direction", "wave_profile", "wave_type"),
    "ShaderNodeUVMap": ("uv_map",),
    "ShaderNodeValToRGB": (),
    "ShaderNodeValue": (),
    "ShaderNodeVectorMath": ("operation",),
    "ShaderNodeVolumeAbsorption": (),
    "ShaderNodeVolumeScatter": (),
    "ShaderNodeVolumePrincipled": (),
    "ShaderNodeVolumeCoefficients": (),
    "ShaderNodeVolumeInfo": (),
    "ShaderNodeTexSky": ("sky_type", "sun_disc"),
    "ShaderNodeBlackbody": (),
    "ShaderNodeLightFalloff": (),
    "ShaderNodeHoldout": (),
    "ShaderNodeBsdfMetallic": (),
    "ShaderNodeAttribute": ("attribute_name",),
    "ShaderNodeBackground": (),
}
DATA_TYPES = {"VALUE", "INT", "BOOLEAN", "VECTOR", "RGBA", "STRING", "SHADER"}
# These groups classify the concrete RNA identifiers, never an unknown numeric input.
UNIT_INPUTS = frozenset({
    "Alpha", "Anisotropic Rotation", "Backscatter", "Blend", "Blue", "Coat Roughness",
    "Coat Weight", "Detail Roughness", "Diffuse Roughness", "Fac", "Factor_Float",
    "Green", "Hue", "Metallic", "Randomness", "Red", "Roughness", "Sheen Roughness",
    "Sheen Weight", "Smoothness", "Specular IOR Level", "Subsurface Anisotropy",
    "Subsurface Weight", "Transmission Dispersion Scale", "Transmission Weight", "Weight",
})
NONNEGATIVE_INPUTS = frozenset({
    "Diameter", "Distance", "Exponent", "Filter Width", "Gain", "Gamma", "Lacunarity",
    "Radius", "Saturation", "Steps", "Subsurface Scale", "Thin Film Thickness", "Thickness",
    "Transmission Dispersion Abbe Number",
})
SIGNED_INPUTS = {
    "ShaderNodeBrightContrast": {"Bright", "Contrast"},
    "ShaderNodeBump": {"Height"},
    "ShaderNodeCombineXYZ": {"X", "Y", "Z"},
    "ShaderNodeMapRange": {"From Max", "From Min", "To Max", "To Min", "Value"},
    "ShaderNodeMath": {"Value", "Value_001", "Value_002"},
    "ShaderNodeMix": {"A_Float", "B_Float"},
    "ShaderNodeTexChecker": {"Scale"},
    "ShaderNodeTexNoise": {"Distortion", "Offset", "Scale", "W"},
    "ShaderNodeTexVoronoi": {"Scale", "W"},
    "ShaderNodeTexWave": {"Distortion", "Phase Offset", "Detail Scale", "Scale"},
    "ShaderNodeVectorMath": {"Scale"},
}
PARAMETER_RANGES = {
    ("ShaderNodeBsdfAnisotropic", "Anisotropy"): (-1, 1, "signed_anisotropy"),
    ("ShaderNodeBsdfGlass", "Anisotropy"): (0, 1, "unit_interval"),
    ("ShaderNodeBsdfPrincipled", "Anisotropic"): (0, 1, "unit_interval"),
    ("ShaderNodeBsdfAnisotropic", "Rotation"): (0, 1, "normalized_turn"),
    ("ShaderNodeBsdfGlass", "Rotation"): (0, 1, "normalized_turn"),
    ("ShaderNodeHueSaturation", "Value"): (0, 10000, "nonnegative_color_gain"),
    ("ShaderNodeVolumeScatter", "Anisotropy"): (-1, 1, "signed_anisotropy"),
    ("ShaderNodeTexNoise", "Detail"): (0, 15, "cycles_octaves"),
    ("ShaderNodeTexVoronoi", "Detail"): (0, 15, "cycles_octaves"),
    ("ShaderNodeTexWave", "Detail"): (0, 15, "cycles_octaves"),
}
SIGNED_VECTORS = frozenset({
    "A_Vector", "B_Vector", "Displacement", "From_Max_FLOAT3", "From_Min_FLOAT3",
    "Location", "Rotation", "Scale", "To_Max_FLOAT3", "To_Min_FLOAT3",
    "Vector", "Vector_001", "Vector_002",
})


def scalar_range(node_type, identifier):
    if node_type == "ShaderNodeBsdfMetallic" and identifier in {"Anisotropy", "Rotation", "Anisotropic Rotation"}:
        return 0, 1, "unit_interval"
    if identifier == "Blackbody Intensity":
        return 0, 1, "unit_interval"
    if node_type in {"ShaderNodeLightFalloff", "ShaderNodeVolumeCoefficients", "ShaderNodeAttribute"} and identifier in {"Smooth", "LightIndex", "Diameter"}:
        return 0, 1000, "nonnegative_quantity"
    if identifier == "Temperature":
        return 0, 40000, "kelvin"
    if node_type.startswith("ShaderNodeVolume") and identifier == "Anisotropy":
        return -1, 1, "signed_anisotropy"
    if (node_type, identifier) in PARAMETER_RANGES:
        return PARAMETER_RANGES[node_type, identifier]
    if identifier in UNIT_INPUTS:
        return 0, 1, "unit_interval"
    if identifier in NONNEGATIVE_INPUTS:
        return 0, 10000, "nonnegative_quantity"
    if identifier == "IOR" or identifier.endswith(" IOR"):
        return 1, 10, "index_of_refraction"
    if identifier in {"Density", "Strength", "Emission Strength"}:
        return 0, 1000, "nonnegative_intensity"
    if identifier in SIGNED_INPUTS.get(node_type, ()) or (node_type, identifier) == ("ShaderNodeValue", "Value"):
        return -10000, 10000, "signed_calculation_or_coordinate"
    raise ValueError(f"No numeric semantics classified for {node_type}.{identifier}")


def vector_range(node_type, identifier):
    if node_type == "ShaderNodeBsdfMetallic" and identifier in {"IOR", "Extinction", "K"}:
        return 0, 100, "optical_constants"
    if identifier.endswith(" Coefficients"):
        return 0, 1000, "nonnegative_components"
    if identifier == "Factor_Vector":
        return 0, 1, "unit_interval"
    if identifier in {"Normal", "Coat Normal", "Tangent"}:
        return -1, 1, "direction_components"
    if identifier in {"Subsurface Radius", "Steps_FLOAT3"}:
        return 0, 10000, "nonnegative_components"
    if identifier in SIGNED_VECTORS:
        return -10000, 10000, "signed_coordinate_or_calculation"
    raise ValueError(f"No vector semantics classified for {node_type}.{identifier}")


def socket_policy(node_type, socket, writable):
    kind = socket["type"]
    rule = {"type": kind}
    if not writable or kind == "SHADER":
        return rule
    if kind in {"VALUE", "INT", "VECTOR", "RGBA"}:
        identifier = socket["identifier"]
        if kind == "RGBA":
            minimum, maximum, semantics = 0, 100, "nonnegative_hdr_color"
        elif kind == "VECTOR":
            minimum, maximum, semantics = vector_range(node_type, identifier)
        else:
            minimum, maximum, semantics = scalar_range(node_type, identifier)
        rule.update(minimum=minimum, maximum=maximum, semantics=semantics)
        if kind in {"RGBA", "VECTOR"}:
            rule["size"] = 4 if kind == "RGBA" else 3
    rule["writable"] = True
    return rule


def generate(fixture):
    assert fixture["version"].split()[0] == "5.3.0"
    nodes = {}
    for name, properties in FIELDS.items():
        if name not in fixture["nodes"]:
            raise ValueError(f"Node type is absent from the pinned Blender fixture: {name}")
        recorded = fixture["nodes"][name]
        props = {}
        for prop in properties:
            item = recorded["properties"][prop]
            kind = item["type"]
            if kind == "ENUM":
                if not item["items"]:
                    raise ValueError(f"Unresolved enum property {name}.{prop}")
                props[prop] = {"type": kind, "choices": item["items"]}
            elif kind in {"BOOLEAN", "STRING"}:
                props[prop] = {"type": kind}
            elif prop == "projection_blend":
                props[prop] = {"type": kind, "minimum": 0, "maximum": 1}
            else:
                raise ValueError(f"No semantic range for {name}.{prop}")
        kinds = ["material", "node_group", "world"]
        if name == "ShaderNodeOutputMaterial":
            kinds = ["material"]
        elif name == "ShaderNodeOutputWorld":
            kinds = ["world"]
        nodes[name] = {
            "kinds": kinds, "properties": props,
            "inputs": {item["identifier"]: socket_policy(name, item, True)
                       for item in recorded["inputs"] if item["type"] in DATA_TYPES},
            "outputs": {item["identifier"]: socket_policy(name, item, name in {"ShaderNodeValue", "ShaderNodeRGB"})
                        for item in recorded["outputs"] if item["type"] in DATA_TYPES},
        }
    for name in ("NodeFrame", "NodeReroute", "NodeGroupInput", "NodeGroupOutput"):
        nodes[name] = {"kinds": ["node_group"] if name.startswith("NodeGroup") else ["material", "node_group", "world"],
                       "properties": {}, "inputs": {}, "outputs": {}}
    return {"blender": "5.3.0", "build_hash": fixture["build_hash"], "nodes": nodes}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixture", type=Path, default=ROOT / "docs/evidence/h9/shader-introspection-5.3.0.json")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    state = generate(json.loads(args.fixture.read_text(encoding="utf-8")))
    target = ROOT / "contract/shader-authoring-allowlist.json"
    payload = (json.dumps(state, indent=2, sort_keys=True) + "\n").encode()
    if args.check:
        if target.read_bytes().replace(b"\r\n", b"\n") != payload:
            raise SystemExit("Shader authoring policy differs from the frozen fixture.")
    else:
        target.write_bytes(payload)


if __name__ == "__main__":
    main()
