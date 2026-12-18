from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

from .protocol import BridgeError
from .operations import typography, h10, animation, exports, documents, scene_controls, append
from .validation import validate_operation_args
from .operations import graph_editing, material_lifecycle, material_slots, images, uv, material_analysis, material_library, render_configuration
from .operations import apply_transform, cleanup, construct, manage_modifiers, mesh_bevel, deform, organize, selection_tools, solid, sweep
from .operations import camera, files, lights, materials, objects, render, scene, status, mesh, curves, forms, material_inspection, shader_inspection, measure


@dataclass
class BridgeContext:
    project_root: str | None = None
    temp_dir: str | None = None
    normal_timeout: float = 30.0
    render_timeout: float = 120.0
    queue: Any = None


OperationHandler = Callable[[dict[str, Any], BridgeContext], Any]

OPERATIONS: dict[str, tuple[OperationHandler, bool]] = {
    "sweep_custom_profile": (forms.sweep_custom_profile, True),
    "evaluate_mesh": (forms.evaluate_mesh, False),
    "measure": (measure.measure, False),
    "select_elements": (selection_tools.select_elements, False),
    "tag_elements": (selection_tools.tag_elements, True),
    "create_solid": (solid.create_solid, True),
    "organize_objects": (organize.organize_objects, True),
    "create_sweep": (sweep.create_sweep, True),
    "mesh_deform": (deform.mesh_deform, True),
    "mesh_construct": (construct.mesh_construct, True),
    "mesh_cleanup": (cleanup.mesh_cleanup, True),
    "manage_modifiers": (manage_modifiers.manage_modifiers, True),
    "mesh_bevel": (mesh_bevel.mesh_bevel, True),
    "apply_transform": (apply_transform.apply_transform, True),
    "analyze_geometry": (forms.analyze_geometry, False),
    "boolean": (forms.boolean, True),
    "create_text": (typography.create_text, True),
    "import_svg": (typography.import_svg, True),
    "create_curve": (curves.create_curve, True),
    "get_curve": (curves.get_curve, False),
    "edit_curve": (curves.edit_curve, True),
    "sweep_profile": (curves.sweep_profile, True),
    "loft_profiles": (curves.loft_profiles, True),
    "convert_to_mesh": (curves.convert_to_mesh, True),
    "get_mesh": (mesh.get_mesh, False),
    "create_mesh": (mesh.create_mesh, True),
    "edit_mesh": (mesh.edit_mesh, True),
    "set_shading": (mesh.set_shading, True),
    "start_export": (exports.start, True),
    "get_export": (exports.get, False),
    "cancel_export": (exports.cancel, True),
    "get_animation": (animation.get_animation, False),
    "edit_animation": (animation.edit_animation, True),
    "evaluate_animation": (animation.evaluate_animation, False),
    "get_status": (status.get_status, False),
    "get_operation_status": (status.get_operation_status, False),
    "get_scene_summary": (status.get_scene_summary, False),
    "get_object": (objects.get_object, False),
    "create_primitive": (objects.create_primitive, True),
    "duplicate_object": (objects.duplicate_object, True),
    "rename_object": (objects.rename_object, True),
    "set_transform": (objects.set_transform, True),
    "set_visibility": (objects.set_visibility, True),
    "list_materials": (material_inspection.list_materials, False),
    "get_material": (material_inspection.get_material, False),
    "get_material_graph": (material_inspection.get_material_graph, False),
    "edit_material_graph": (graph_editing.edit_material_graph, True),
    "manage_material_slots": (material_slots.manage_material_slots, True),
    "material_library": (material_library.material_library, True),
    "analyze_material": (material_analysis.analyze_material, False),
    "manage_uv": (uv.manage_uv, True),
    "manage_images": (images.manage_images, True),
    "manage_materials": (material_lifecycle.manage_materials, True),
    "list_shader_capabilities": (shader_inspection.list_shader_capabilities, False),
    "get_shader_capabilities": (shader_inspection.get_shader_capabilities, False),
    "create_or_update_material": (materials.create_or_update_material, True),
    "assign_material": (materials.assign_material, True),
    "create_light": (lights.create_light, True),
    "update_light": (lights.update_light, True),
    "create_or_update_camera": (camera.create_or_update_camera, True),
    "set_world": (scene.set_world, True),
    "add_modifier": (objects.add_modifier, True),
    "remove_modifier": (objects.remove_modifier, True),
    "delete_objects": (objects.delete_objects, True),
    "manage_lighting": (h10.manage_lighting, True),
    "manage_atmosphere": (h10.manage_atmosphere, True),
    "configure_compositor": (h10.configure_compositor, True),
    "configure_render": (render_configuration.configure_render, True),
    "render_preview": (render.render_preview, False),
    "save_copy": (files.save_copy, True),
    "list_files": (documents.list_files, False),
    "manage_file": (documents.manage_file, True),
    "manage_scenes": (documents.manage_scenes, True),
    "purge_orphans": (documents.purge_orphans, True),
    "scene_controls": (scene_controls.scene_controls, True),
    "inspect_blend": (append.inspect_blend, False),
    "append": (append.append, True),
}


def is_mutating(operation: str) -> bool:
    entry = OPERATIONS.get(operation)
    if not entry:
        raise BridgeError("UNSUPPORTED_OPERATION", "Operation is not supported.", status=400)
    return entry[1]


def dispatch(operation: str, args: dict[str, Any], context: BridgeContext) -> Any:
    entry = OPERATIONS.get(operation)
    if not entry:
        raise BridgeError("UNSUPPORTED_OPERATION", "Operation is not supported.", status=400)
    validated = validate_operation_args(operation, args)
    if entry[1] and operation not in ("edit_animation", "start_export", "cancel_export", "manage_file", "purge_orphans", "manage_scenes", "scene_controls", "append"):
        animation.require_rest()
    if entry[1]:
        from .scene_scope import guard_shared_targets

        guard_shared_targets(operation, validated)
    try:
        return entry[0](validated, context)
    finally:
        if entry[1] and not (operation == "purge_orphans" and validated.get("action") == "preview"
                             or operation == "scene_controls" and validated.get("action") in ("list", "get")
                             or operation == "append" and validated.get("dry_run")):
            documents.mark_modified(operation)
