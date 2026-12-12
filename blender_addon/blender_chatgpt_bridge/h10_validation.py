"""Closed field sets for H10 operations."""
from uuid import UUID
from .validation import _bool, _name, _vec3, _color, _extras
from .graph_validation import invalid, OPERATION_ID
from .material_slots_validation import check_digest

ACTIONS = {
    "manage_lighting": "get set_linking clear_linking set_ray_visibility restore_ray_visibility rig_create rig_update rig_remove shaper_create shaper_remove",
    "manage_atmosphere": "get set_sky set_environment set_haze local_fog_create local_fog_update local_fog_remove light_shafts restore_light_shafts emissive_volume remove",
    "configure_compositor": "get set_bloom remove"
}
FIELDS = {
  "manage_lighting": {
    "name": "name",
    "names": "names",
    "cursor": [
      0,
      1000000,
      1
    ],
    "limit": [
      1,
      32,
      1
    ],
    "light": "name",
    "receivers": "names",
    "blockers": "names",
    "receiver_mode": [
      "include",
      "exclude"
    ],
    "blocker_mode": [
      "include",
      "exclude"
    ],
    "targets": "names",
    "camera": True,
    "diffuse": True,
    "glossy": True,
    "transmission": True,
    "volume_scatter": True,
    "shadow": True,
    "holdout": True,
    "shadow_catcher": True,
    "restore_token": "name",
    "rig": [
      "three_point",
      "product_softbox",
      "backlight_rim",
      "chrome_softboxes",
      "record_chamber_fill"
    ],
    "intensity": [
      0.05,
      20
    ],
    "temperature_k": [
      1000,
      40000
    ],
    "exposure_ev": [
      -10,
      10
    ],
    "visible_to_camera": True,
    "kind": [
      "flag",
      "reflector",
      "softbox_panel",
      "gobo_flag"
    ],
    "size": "vec",
    "location": "vec",
    "rotation_euler": "vec"
  },
  "manage_atmosphere": {
    "name": "name",
    "replace_foreign": True,
    "sun_elevation_deg": [
      -10,
      90
    ],
    "sun_rotation_deg": [
      0,
      360
    ],
    "sun_size_deg": [
      0.05,
      10
    ],
    "sun_intensity": [
      0,
      10
    ],
    "air": [
      0,
      10
    ],
    "aerosols": [
      0,
      10
    ],
    "ozone": [
      0,
      10
    ],
    "altitude_m": [
      0,
      60000
    ],
    "strength": [
      0,
      50
    ],
    "add_sun_light": True,
    "image": "name",
    "rotation_deg": [
      -360,
      360
    ],
    "visible_to_camera": True,
    "density": [
      0,
      5
    ],
    "anisotropy": [
      -0.9,
      0.9
    ],
    "color": "color",
    "absorption": [
      0,
      5
    ],
    "force": True,
    "shape": [
      "box",
      "sphere",
      "cylinder"
    ],
    "location": "vec",
    "size": "vec",
    "falloff": [
      "none",
      "linear_z",
      "radial",
      "noise"
    ],
    "falloff_scale": [
      0.01,
      100
    ],
    "noise_scale": [
      0.01,
      100
    ],
    "noise_detail": [
      0,
      15
    ],
    "light": "name",
    "fog": "name",
    "restore_token": "name",
    "volume_factor": [
      0,
      10
    ],
    "target": "name",
    "temperature_k": [
      1000,
      40000
    ]
  },
  "configure_compositor": {
    "name": "name",
    "type": [
      "bloom",
      "fog_glow",
      "streaks"
    ],
    "threshold": [
      0,
      1000
    ],
    "smoothness": [
      0,
      1
    ],
    "strength": [
      0,
      100
    ],
    "size": [
      0,
      1
    ],
    "quality": [
      "high",
      "medium",
      "low"
    ],
    "clamp_max": [
      0,
      10000
    ],
    "enable_for_render": True,
    "enable_for_preview": True
  }
}
OPTIONS = {
    "set_linking": "light receivers blockers receiver_mode blocker_mode",
    "clear_linking": "light",
    "set_ray_visibility": "targets camera diffuse glossy transmission volume_scatter shadow holdout shadow_catcher",
    "restore_ray_visibility": "restore_token",
    "rig_create": "name rig targets intensity temperature_k exposure_ev visible_to_camera",
    "rig_remove": "name",
    "shaper_create": "name kind size location rotation_euler light visible_to_camera intensity",
    "shaper_remove": "name",
    "set_sky": "sun_elevation_deg sun_rotation_deg sun_size_deg sun_intensity air aerosols ozone altitude_m strength add_sun_light",
    "set_environment": "image rotation_deg strength visible_to_camera",
    "set_haze": "density anisotropy color absorption force replace_foreign",
    "local_fog_create": "name shape location size density anisotropy color falloff falloff_scale noise_scale noise_detail absorption",
    "local_fog_remove": "name",
    "emissive_volume": "target name color strength temperature_k density",
    "restore_light_shafts": "restore_token",
    "light_shafts": "light fog name volume_factor density anisotropy size color",
    "set_bloom": "name type threshold smoothness strength size quality clamp_max enable_for_render enable_for_preview",
    "remove": "name",
    "rig_update": "name rig targets intensity temperature_k exposure_ev visible_to_camera",
    "local_fog_update": "name shape location size density anisotropy color falloff falloff_scale noise_scale noise_detail absorption"
}
REQUIRED = {
    "set_linking": ["light"], "clear_linking": ["light"], "set_ray_visibility": ["targets"],
    "restore_ray_visibility": ["restore_token"], "rig_create": ["name", "rig", "targets"],
    "rig_update": ["name"], "rig_remove": ["name"], "shaper_create": ["name", "kind"],
    "shaper_remove": ["name"], "set_environment": ["image"], "local_fog_create": ["name"],
    "local_fog_update": ["name"], "local_fog_remove": ["name"], "light_shafts": ["light"], "restore_light_shafts": ["restore_token"],
    "emissive_volume": ["target"]
}


def validate(operation, args):
    specs = FIELDS[operation]
    action = args.get("action")
    ids = {"operation_id", "expected_revision", "expected_session_id"}
    if action not in ACTIONS[operation].split() or args.keys() - specs.keys() - ids - {"action", "validate_only"}:
        invalid("Unknown H10 action or field.")
    if action == "get":
        if args.keys() - {"action", "names", "cursor", "limit", "name"}:
            invalid("Use only query fields with get.")
    else:
        if args.keys() - ids - {"action", "validate_only"} - set(OPTIONS[action].split()):
            invalid("Unsupported options for action.")
        if not ids.issubset(args) or not set(REQUIRED.get(action, [])).issubset(args):
            invalid("Missing action fields or revision and replay IDs.")
        check_digest(args["expected_revision"])
        if not isinstance(args["operation_id"], str) or not OPERATION_ID.fullmatch(args["operation_id"]):
            invalid("Invalid operation ID.")
        try:
            if str(UUID(str(args["expected_session_id"]))) != args["expected_session_id"]:
                invalid("Invalid session ID.")
        except ValueError:
            invalid("Invalid session ID.")
        if "validate_only" in args:
            _bool(args["validate_only"])
    result = dict(args)
    for k in specs.keys() & args.keys():
        spec, value = specs[k], args[k]
        if spec == "name":
            result[k] = _name(value, k)
            if len(result[k].encode()) > 63:
                invalid("Name exceeds the Blender byte limit.")
        elif spec == "names":
            maximum = 16 if action.startswith("rig_") else 32
            if not isinstance(value, list) or not 1 <= len(value) <= maximum:
                invalid("Invalid name list length.")
            result[k] = [_name(x, k) for x in value]
            if len(set(result[k])) != len(value):
                invalid("Duplicate name.")
        elif spec == "vec":
            result[k] = _vec3(value, k)
            if max(map(abs,result[k])) > 100000:
                invalid("Vector exceeds the operation limit.")
            if k == "size" and min(result[k]) <= 0:
                invalid("Size must be positive.")
        elif spec == "color":
            result[k] = _color(value, k, 3)
        else:
            result.update(_extras(args, {k: spec}))
    if action == "set_haze" and args.get("density", 0) > .5:
        invalid("Global density exceeds 0.5.")
    if operation == "manage_atmosphere" and action != "emissive_volume" and args.get("strength", 0) > 20:
        invalid("Environment strength exceeds 20.")
    return result
