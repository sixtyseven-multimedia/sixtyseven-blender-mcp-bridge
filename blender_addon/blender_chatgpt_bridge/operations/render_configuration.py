"""Read and transactionally change bounded render settings on the current scene."""
import hashlib
import json
import math

from ..transaction import Journal
from .graph_edit_ops import fail

ENGINE = {"EEVEE": "BLENDER_EEVEE", "CYCLES": "CYCLES", "WORKBENCH": "BLENDER_WORKBENCH"}
TRANSFORMS = {"Standard", "AgX", "Khronos PBR Neutral", "Filmic", "ACES 1.3", "ACES 2.0", "Raw"}
FAST_GI = {"AMBIENT_OCCLUSION_ONLY", "GLOBAL_ILLUMINATION"}
FIELDS = {
    "engine": ("render", "engine"),
    "view_transform": ("view_settings", "view_transform"),
    "look": ("view_settings", "look"),
    "exposure": ("view_settings", "exposure"),
    "gamma": ("view_settings", "gamma"),
    "film_transparent": ("render", "film_transparent"),
    "resolution_x": ("render", "resolution_x"),
    "resolution_y": ("render", "resolution_y"),
    "resolution_percentage": ("render", "resolution_percentage"),
    "cycles_samples": ("cycles", "samples"),
    "cycles_denoise": ("cycles", "use_denoising"),
    "cycles_max_bounces": ("cycles", "max_bounces"),
    "cycles_transmission_bounces": ("cycles", "transmission_bounces"),
    "cycles_transparent_bounces": ("cycles", "transparent_max_bounces"),
    "cycles_reflective_caustics": ("cycles", "caustics_reflective"),
    "cycles_refractive_caustics": ("cycles", "caustics_refractive"),
    "eevee_samples": ("eevee", "taa_render_samples"),
    "eevee_raytracing": ("eevee", "use_raytracing"),
    "eevee_shadows": ("eevee", "use_shadows"),
    "eevee_fast_gi": ("eevee", "use_fast_gi"),
    "eevee_fast_gi_method": ("eevee", "fast_gi_method"),
    "eevee_fast_gi_quality": ("eevee", "fast_gi_quality"),
}


def read(scene):
    values = {}
    for key, (group, field) in FIELDS.items():
        owner = getattr(scene, group, None)
        if hasattr(owner, field):
            values[key] = getattr(owner, field)
    values["engine"] = next((name for name, engine in ENGINE.items() if engine == values["engine"]), values["engine"])
    return values


def revision(scene, settings):
    payload = json.dumps([scene.session_uid, scene.name, settings], sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(payload.encode()).hexdigest()


def write(scene, key, value):
    group, field = FIELDS[key]
    owner = getattr(scene, group, None)
    if not hasattr(owner, field):
        fail("VALIDATION_ERROR", "Render setting is unavailable in this Blender.", field=key)
    native = ENGINE.get(value, value) if key == "engine" else value
    try:
        setattr(owner, field, native)
    except (TypeError, ValueError, RuntimeError):
        fail("VALIDATION_ERROR", "Blender rejected the render setting in the active configuration.", field=key)
    actual = getattr(owner, field)
    matches = math.isclose(actual, native, rel_tol=1e-6, abs_tol=1e-7) if type(native) is float else actual == native
    if not matches:
        fail("VALIDATION_ERROR", "Blender did not retain the requested render setting.", field=key)


def configure_render(args, _context):
    import bpy
    scene = bpy.context.scene
    before = read(scene)
    current = revision(scene, before)
    if args["action"] == "get":
        return {"scene_name": scene.name, "render_revision": current, "settings": before}
    if not scene.is_editable:
        fail("VALIDATION_ERROR", "Render settings require an editable scene.")
    if args["expected_revision"] != current:
        fail("REVISION_CONFLICT", "The render configuration changed.", current_revision=current)
    requested = dict(args)
    if requested.get("view_transform", before["view_transform"]) != before["view_transform"]:
        requested.setdefault("look", "None")
    with Journal() as journal:
        def restore():
            for field in FIELDS:
                if field in before and read(scene).get(field) != before[field]:
                    write(scene, field, before[field])
            if revision(scene, read(scene)) != current:
                raise RuntimeError("Render settings differ after rollback.")
        journal.rollback_with(scene.name, restore)
        for field in FIELDS:
            if field in requested and requested[field] != read(scene).get(field):
                write(scene, field, requested[field])
        after = read(scene)
        updated = revision(scene, after)
        journal.commit()
    return {"scene_name": scene.name, "render_revision": updated, "settings": after, "changed": updated != current}
