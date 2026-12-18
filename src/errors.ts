export const PREVIEW_ERROR_CODES = [
  "AUTH_REQUIRED",
  "AUTH_INVALID",
  "REQUEST_TOO_LARGE",
  "INVALID_JSON",
  "INVALID_REQUEST",
  "UNSUPPORTED_OPERATION",
  "VALIDATION_ERROR",
  "QUEUE_FULL",
  "COMMAND_TIMEOUT",
  "BRIDGE_STOPPING",
  "OBJECT_NOT_FOUND",
  "OBJECT_NAME_CONFLICT",
  "OBJECT_SHARED_ACROSS_SCENES",
  "MATERIAL_NOT_FOUND",
  "INVALID_OBJECT_TYPE",
  "CAMERA_NOT_FOUND",
  "PROJECT_ROOT_NOT_CONFIGURED",
  "PATH_OUTSIDE_PROJECT_ROOT",
  "TARGET_ALREADY_EXISTS",
  "RENDER_FAILED",
  "BLENDER_CONTEXT_ERROR",
  "PROTOCOL_VERSION_MISMATCH",
  "REVISION_CONFLICT",
  "ANIMATION_FOREIGN",
  "ANIMATED_CHANNEL",
  "NOT_AT_REST_FRAME",
  "TIMELINE_CONFLICT",
  "UNSUPPORTED_CHANNEL",
  "COUPLING_CYCLE",
  "HANDOVER_DISCONTINUITY",
  "REFERENCED_BY_ANIMATION",
  "SELECTION_EMPTY",
  "BUDGET_EXCEEDED",
  "GEOMETRY_REJECTED",
  "OPERATION_ABORTED",
  "ROLLBACK_INCOMPLETE",
  "OPERATION_CONFLICT",
  "INTERNAL_ERROR",
  "BRIDGE_UNAVAILABLE",
  "RESPONSE_TOO_LARGE",
  "REQUEST_ID_MISMATCH"
] as const;

export const ERROR_CODES = [...PREVIEW_ERROR_CODES,
  "UNSAVED_CHANGES",
  "FILE_CHANGED_EXTERNALLY",
  "FILE_UNREADABLE",
  "NO_ACTIVE_FILE",
  "SCENE_NOT_FOUND",
  "SCENE_PROTECTED",
  "SCENE_IN_USE",
  "PURGE_SET_CHANGED",
  "CONFIRMATION_REQUIRED",
  "CONTROL_NOT_FOUND",
  "CONTROL_TYPE_UNSUPPORTED",
  "CONTROL_OUT_OF_RANGE",
  "CONTROL_READ_ONLY",
  "CONTROL_DRIVEN",
  "CONTROL_ANIMATED",
  "CONTROL_NLA",
  "CONTROL_ACTION_SHARED",
  "CONTROL_REVISION_CONFLICT",
  "CONTROL_NO_DEFAULT",
  "CONTROL_BATCH_REJECTED",
  "CONTROL_BATCH_FAILED",
  "SAME_FILE",
  "LINKED_LIBRARY",
  "APPEND_ITEM_NOT_FOUND",
  "APPEND_PREFLIGHT_FAILED",
  "APPEND_FAILED",
  "SVG_UNSAFE_CONTENT",
  "SVG_TOO_COMPLEX",
  "SVG_PARSE_ERROR",
  "SVG_EMPTY",
  "SVG_UNSUPPORTED_ELEMENT",
  "TEXT_INVALID",
  "TEXT_TOO_LONG",
  "FONT_UNSUPPORTED",
  "FONT_LICENSE_RESTRICTED",
  "GLYPH_MISSING",
  "RESULT_TOO_LARGE",
  "FOREIGN_TARGET", "FOREIGN_GRAPH", "HAZE_KILLS_SUN", "UNSUPPORTED_BLENDER_VERSION", "INVALID_ARGUMENT", "UNSUPPORTED_OBJECT_TYPE",
  "EVALUATION_UNAVAILABLE", "GRAPH_LIMIT_EXCEEDED",
  "NODE_TYPE_NOT_ALLOWED", "NODE_PROPERTY_NOT_ALLOWED", "SOCKET_NOT_FOUND", "LINK_INVALID", "GRAPH_CYCLE", "UNSUPPORTED_NODES_PRESENT", "MATERIAL_IN_USE", "DEFINITION_INVALID", "TEXTURE_DIR_MISSING", "FILE_NOT_FOUND", "AMBIGUOUS_TEXTURE_SET", "TEXTURE_CHANGED"] as const;

export type ErrorCode = (typeof ERROR_CODES)[number];

export const CONFIG_REASONS = [
  "preview_ui_invalid",
  "preview_bundle_missing",
  "token_source_missing",
  "token_source_conflict",
  "token_file_not_absolute",
  "token_format",
  "token_protection_ts1",
  "token_protection_ts2",
  "token_protection_ts3",
  "token_protection_ts4",
  "token_protection_ts5",
  "token_protection_ts6",
  "token_protection_ts7",
  "token_protection_ts8",
  "bridge_url_invalid",
  "timeout_invalid",
  "log_level_invalid",
  "env_proxy",
  "unsafe_override",
  "catalog_invalid",
  "skills_blocklist_empty_entry",
  "skills_blocklist_syntax",
  "skills_blocklist_duplicate",
  "skills_blocklist_too_many",
  "skills_blocklist_too_long",
  "config_invalid"
] as const;

export type ConfigReason = (typeof CONFIG_REASONS)[number];

export const CONFIG_SETTINGS = [
  "BLENDER_PREVIEW_UI",
  "BLENDER_SKILLS_BLOCKLIST",
  "BLENDER_BRIDGE_TOKEN",
  "BLENDER_BRIDGE_TOKEN_FILE",
  "BLENDER_BRIDGE_URL",
  "BLENDER_COMMAND_TIMEOUT_MS",
  "BLENDER_RENDER_TIMEOUT_MS",
  "BLENDER_ALLOW_UNSAFE_BRIDGE_URL",
  "LOG_LEVEL",
  "NODE_USE_ENV_PROXY",
  "NODE_OPTIONS",
  "execArgv",
  "catalog",
  "unknown"
] as const;

export type ConfigSetting = (typeof CONFIG_SETTINGS)[number];

export class ConfigError extends Error {
  readonly reason: ConfigReason;
  readonly setting: ConfigSetting;
  readonly tool: string | undefined;

  constructor(message: string, reason: ConfigReason = "config_invalid", setting: ConfigSetting = "unknown", tool?: string) {
    super(message);
    this.name = "ConfigError";
    this.reason = reason;
    this.setting = setting;
    this.tool = tool;
  }
}

export class BridgeError extends Error {
  readonly code: ErrorCode;
  readonly status: number | undefined;
  readonly details: Record<string, unknown> | undefined;
  readonly requestId: string | undefined;

  constructor(options: {
    code: ErrorCode;
    message: string;
    status?: number;
    details?: Record<string, unknown>;
    requestId?: string;
  }) {
    super(options.message);
    this.name = "BridgeError";
    this.code = options.code;
    this.status = options.status;
    this.details = options.details;
    this.requestId = options.requestId;
  }
}

export const isErrorCode = (value: string): value is ErrorCode =>
  (ERROR_CODES as readonly string[]).includes(value);

export const normalizeErrorCode = (value: unknown): ErrorCode => {
  if (typeof value === "string" && isErrorCode(value)) {
    return value;
  }
  return "INTERNAL_ERROR";
};

export const safeErrorMessage = (error: unknown): string => {
  if (error instanceof BridgeError) {
    return error.message;
  }
  if (error instanceof Error && error.message) {
    return error.message.replace(/[A-Za-z0-9_-]{32,}/g, "[redacted]");
  }
  return "Unexpected internal failure.";
};
