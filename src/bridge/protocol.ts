import { z } from "zod";
import { ERROR_CODES } from "../errors.js";

export const PROTOCOL_VERSION = "1.9.0";
export const MAX_BRIDGE_RESPONSE_BYTES = 16 * 1024 * 1024;
export const MAX_BRIDGE_REQUEST_BYTES = 32 * 1024 * 1024;

export const bridgeErrorSchema = z.object({
  code: z.enum(ERROR_CODES),
  message: z.string().max(512),
  details: z.record(z.string(), z.unknown()).optional().default({})
});

export const bridgeSuccessResponseSchema = z.object({
  ok: z.literal(true),
  request_id: z.string(),
  result: z.unknown(),
  warnings: z.array(z.string().max(512)).default([])
});

export const bridgeFailureResponseSchema = z.object({
  ok: z.literal(false),
  request_id: z.string().nullable().optional(),
  error: bridgeErrorSchema
});

export const bridgeResponseSchema = z.discriminatedUnion("ok", [
  bridgeSuccessResponseSchema,
  bridgeFailureResponseSchema
]);

export type BridgeSuccessResponse = z.infer<typeof bridgeSuccessResponseSchema>;
export type BridgeFailureResponse = z.infer<typeof bridgeFailureResponseSchema>;
export type BridgeResponse = z.infer<typeof bridgeResponseSchema>;

export const bridgeHealthSchema = z.object({
  ok: z.boolean(),
  bridge_version: z.string(),
  blender_version: z.string().nullable().optional(),
  status: z.string()
});

export type BridgeHealth = z.infer<typeof bridgeHealthSchema>;

export const bridgeStatusSchema = z.object({
  ok: z.boolean().optional(),
  bridge_version: z.string(),
  protocol_version: z.string().optional(),
  blender_version: z.string().nullable().optional(),
  status: z.string(),
  queue_depth: z.number().int().nonnegative().optional()
});

export type BridgeStatus = z.infer<typeof bridgeStatusSchema>;

export const operationNames = [
  "list_files", "manage_file", "manage_scenes", "purge_orphans", "scene_controls", "inspect_blend", "append",
  "start_export", "get_export", "cancel_export", "get_animation", "edit_animation", "evaluate_animation",
  "sweep_custom_profile",
  "evaluate_mesh",
  "analyze_geometry",
  "measure",
  "select_elements",
  "tag_elements",
  "create_solid",
  "organize_objects",
  "create_sweep",
  "mesh_deform",
  "mesh_construct",
  "mesh_cleanup",
  "manage_modifiers",
  "mesh_bevel",
  "apply_transform",
  "boolean",
  "create_text",
  "import_svg",
  "create_curve",
  "get_curve",
  "edit_curve",
  "sweep_profile",
  "loft_profiles",
  "convert_to_mesh",
  "get_mesh",
  "create_mesh",
  "edit_mesh",
  "set_shading",
  "get_status",
  "get_operation_status",
  "get_scene_summary",
  "get_object",
  "create_primitive",
  "duplicate_object",
  "rename_object",
  "set_transform",
  "set_visibility",
  "list_materials",
  "get_material",
  "get_material_graph",
  "edit_material_graph",
  "manage_materials",
  "manage_images",
  "manage_uv",
  "analyze_material",
  "material_library",
  "manage_material_slots",
  "list_shader_capabilities",
  "get_shader_capabilities",
  "create_or_update_material",
  "assign_material",
  "create_light",
  "update_light",
  "create_or_update_camera",
  "set_world",
  "add_modifier",
  "remove_modifier",
  "delete_objects",
  "render_preview",
  "manage_lighting", "manage_atmosphere", "configure_compositor", "configure_render",
  "save_copy"
] as const;

export type BridgeOperation = (typeof operationNames)[number];
