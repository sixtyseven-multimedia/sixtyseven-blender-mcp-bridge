"""H8 field vocabulary mirrored by src/bridge/h8-fields.ts."""
H8_FIELDS = {
    "PREVIEW_MODES": ["scene", "solid", "matcap", "wireframe", "solid_wire", "material", "lighting"],
    "PREVIEW_VIEWS": ["camera", "front", "back", "left", "right", "top", "iso"],
    "MAX_FOCUS_NAMES": 32,
    "MAX_OPERATION_ID": 64,
    "MAX_OPERATION_RECORDS": 500,
    "MAX_STATUS_RESULT_BYTES": 65536,
}
CAPABILITIES = (
    "operation_status", "preview_views", "mesh_revision_v2", "evaluation_revision",
    "select_elements", "tag_elements", "modifier_readback", "weighted_normal", "boolean_solver",
    "apply_transform", "mesh_deform", "mesh_construct", "mesh_cleanup", "manage_modifiers", "mesh_bevel", "create_solid", "create_sweep", "loft_options", "organize_objects",
)
