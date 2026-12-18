from __future__ import annotations

from dataclasses import dataclass
from typing import Any

BRIDGE_VERSION = "1.0.0"
PROTOCOL_VERSION = "1.9.0"
MAX_REQUEST_BYTES = 32 * 1024 * 1024
MAX_SCENE_OBJECTS = 5000
MAX_MATERIAL_SLOTS = 32
MAX_PREVIEW_BYTES = 4 * 1024 * 1024

ERROR_CODES = {
    "FOREIGN_TARGET", "FOREIGN_GRAPH", "HAZE_KILLS_SUN", "UNSUPPORTED_BLENDER_VERSION", "INVALID_ARGUMENT",
    "UNSUPPORTED_OBJECT_TYPE",
    "EVALUATION_UNAVAILABLE",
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
    "MATERIAL_IN_USE",
    "DEFINITION_INVALID", "TEXTURE_DIR_MISSING", "FILE_NOT_FOUND", "AMBIGUOUS_TEXTURE_SET", "TEXTURE_CHANGED",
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
    "GRAPH_LIMIT_EXCEEDED",
    "NODE_TYPE_NOT_ALLOWED",
    "NODE_PROPERTY_NOT_ALLOWED",
    "SOCKET_NOT_FOUND",
    "LINK_INVALID",
    "GRAPH_CYCLE",
    "UNSUPPORTED_NODES_PRESENT",
    "GEOMETRY_REJECTED",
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
    "OPERATION_ABORTED",
    "ROLLBACK_INCOMPLETE",
    "OPERATION_CONFLICT",
    "UNSAVED_CHANGES", "FILE_CHANGED_EXTERNALLY", "FILE_UNREADABLE", "NO_ACTIVE_FILE",
    "SCENE_NOT_FOUND", "SCENE_PROTECTED", "SCENE_IN_USE", "PURGE_SET_CHANGED", "CONFIRMATION_REQUIRED",
    "CONTROL_NOT_FOUND", "CONTROL_TYPE_UNSUPPORTED", "CONTROL_OUT_OF_RANGE", "CONTROL_READ_ONLY",
    "CONTROL_DRIVEN", "CONTROL_ANIMATED", "CONTROL_NLA", "CONTROL_ACTION_SHARED", "CONTROL_REVISION_CONFLICT",
    "CONTROL_NO_DEFAULT", "CONTROL_BATCH_REJECTED", "CONTROL_BATCH_FAILED",
    "SAME_FILE", "LINKED_LIBRARY", "APPEND_ITEM_NOT_FOUND", "APPEND_PREFLIGHT_FAILED", "APPEND_FAILED",
    "INTERNAL_ERROR",
}


@dataclass
class BridgeError(Exception):
    code: str
    message: str
    status: int = 400
    details: dict[str, Any] | None = None

    def __post_init__(self) -> None:
        if self.code not in ERROR_CODES:
            self.code = "INTERNAL_ERROR"
        Exception.__init__(self, self.message)


def success_response(request_id: str, result: Any, warnings: list[str] | None = None) -> dict[str, Any]:
    return {
        "ok": True,
        "request_id": request_id,
        "result": result,
        "warnings": warnings or [],
    }


def error_response(
    code: str,
    message: str,
    request_id: str | None = None,
    details: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "ok": False,
        "request_id": request_id,
        "error": {
            "code": code if code in ERROR_CODES else "INTERNAL_ERROR",
            "message": message,
            "details": details or {},
        },
    }
