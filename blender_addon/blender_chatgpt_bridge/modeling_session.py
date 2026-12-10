"""Operation/session bindings for replay-safe mesh transactions."""
from .h8_fields import H8_FIELDS
from .selection_validation import _pattern

FIELDS = {"operation_id", "expected_session_id"}
SESSION = r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[89ab][0-9a-f]{3}-[0-9a-f]{12}"


def validate_binding(value):
    return {"operation_id": _pattern(value.get("operation_id"),
                                     r"[A-Za-z0-9_-]{1," + str(H8_FIELDS["MAX_OPERATION_ID"]) + r"}", "Invalid operation ID."),
            "expected_session_id": _pattern(value.get("expected_session_id"), SESSION, "Invalid session ID.")}
