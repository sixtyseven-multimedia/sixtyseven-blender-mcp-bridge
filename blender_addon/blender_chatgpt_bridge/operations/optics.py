"""Static Blender property bindings for lights and camera optics."""
import math
from ..protocol import BridgeError

LIGHT = {
    "temperature_k": "temperature", "sun_angle_deg": "angle", "area_shape": "shape",
    "size_y": "size_y", "spread_deg": "spread", "soft_falloff": "use_soft_falloff",
    "show_cone": "show_cone", "cast_shadow": "use_shadow", "cutoff_distance": "cutoff_distance",
    "normalize": "normalize", "exposure_ev": "exposure", "diffuse_factor": "diffuse_factor",
    "specular_factor": "specular_factor", "transmission_factor": "transmission_factor",
    "volume_factor": "volume_factor",
}
CYCLES = {"cycles_max_bounces": "max_bounces", "cycles_mis": "use_multiple_importance_sampling",
          "cycles_portal": "is_portal", "cycles_caustics": "is_caustics_light"}
DOF = {"dof_enabled": "use_dof", "dof_focus_distance_m": "focus_distance",
       "dof_fstop": "aperture_fstop", "dof_blades": "aperture_blades",
       "dof_rotation_deg": "aperture_rotation", "dof_ratio": "aperture_ratio"}


def apply_fields(owner, fields, args):
    for key, prop in fields.items():
        if key in args:
            value = args[key]
            setattr(owner, prop, math.radians(value) if key.endswith("_deg") else value)


def read_fields(owner, fields):
    result = {}
    for key, prop in fields.items():
        if hasattr(owner, prop):
            value = getattr(owner, prop)
            result[key] = math.degrees(value) if key.endswith("_deg") else value
    return result


def configure_light(data, args):
    cycles = getattr(data, "cycles", None)
    for owner, fields in ((data, LIGHT), (cycles, CYCLES)):
        for key, prop in fields.items():
            if key in args and (not hasattr(owner, prop) or (key == "cycles_portal" and data.type != "AREA")):
                raise BridgeError("VALIDATION_ERROR", f"{key} unavailable for {data.type}.")
    apply_fields(data, LIGHT, args)
    apply_fields(cycles, CYCLES, args)
    if "temperature_k" in args:
        data.use_temperature = True
    if "cutoff_distance" in args:
        data.use_custom_distance = args["cutoff_distance"] > 0


def light_summary(obj, result, args, engine):
    data = obj.data
    config = read_fields(data, LIGHT) | read_fields(getattr(data, "cycles", None), CYCLES)
    config["use_temperature"] = getattr(data,"use_temperature",False)
    if hasattr(data,"shadow_soft_size"):
        config["radius"] = data.shadow_soft_size
    if not getattr(data, "use_custom_distance", False):
        config["cutoff_distance"] = 0
    result["light"].update(config)
    if "spread_deg" in args and engine == "BLENDER_EEVEE":
        result["warnings"] = ["SPREAD_CYCLES_ONLY"]
    return result
