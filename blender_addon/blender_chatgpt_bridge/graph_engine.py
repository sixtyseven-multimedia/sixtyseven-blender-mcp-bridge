"""Run preflighted shader graph edits with reverse-order rollback."""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Protocol

from .graph_codec import graph_revision
from .protocol import BridgeError

MAX_OPERATIONS = 128
MAX_PATCH_BYTES = 256 * 1024


@dataclass(frozen=True)
class GraphEdit:
    """One edit with captured undo state, including failure partway through apply."""

    apply: Callable[[], None]
    undo: Callable[[], None]


class GraphPort(Protocol):
    def snapshot(self) -> Mapping[str, Any]:
        """Read a canonicalizable graph projection."""
        ...

    def prepare(self, operations: Sequence[Mapping[str, Any]]) -> Sequence[GraphEdit]:
        """Validate all operations using a detached logical graph and prepare edits."""
        ...


def run_graph_patch(
    graph: GraphPort,
    operations: Sequence[Mapping[str, Any]],
    *,
    expected_revision: str,
    checkpoint: Callable[[], None] | None = None,
) -> dict[str, Any]:
    """Apply edits to the supplied graph. Dry runs supply a disposable graph."""
    if not 1 <= len(operations) <= MAX_OPERATIONS:
        raise BridgeError("GRAPH_LIMIT_EXCEEDED", "Graph patch must contain 1 to 128 operations.", status=409)
    try:
        payload = json.dumps(operations, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")
    except (TypeError, ValueError, UnicodeError) as error:
        raise BridgeError("VALIDATION_ERROR", "Graph patch is not finite UTF-8 JSON.", status=409) from error
    if len(payload) > MAX_PATCH_BYTES:
        raise BridgeError("BUDGET_EXCEEDED", "Graph patch exceeds 256 KiB.", status=409)

    before = graph_revision(graph.snapshot())
    if expected_revision != before:
        raise BridgeError("REVISION_CONFLICT", "Shader graph changed before the patch.", status=409,
                          details={"current_revision": before})

    if checkpoint is not None:
        checkpoint()
    planned = tuple(graph.prepare(operations))
    attempted: list[GraphEdit] = []
    try:
        for edit in planned:
            if checkpoint is not None:
                checkpoint()
            attempted.append(edit)
            edit.apply()
        if checkpoint is not None:
            checkpoint()
        after = graph_revision(graph.snapshot())
    except Exception as error:
        failed_undo_steps = []
        for index in range(len(attempted) - 1, -1, -1):
            try:
                attempted[index].undo()
            except Exception:
                failed_undo_steps.append(index)
        try:
            restored = graph_revision(graph.snapshot())
        except Exception:
            restored = None
        if failed_undo_steps or restored != before:
            raise BridgeError("ROLLBACK_INCOMPLETE", "Shader graph rollback could not be verified.", status=500,
                              details={"inspect": {"revision_before": before, "current_revision": restored,
                                                   "failed_undo_steps": failed_undo_steps}}) from error
        raise

    return {"revision_before": before, "revision_after": after,
            "changed": before != after, "applied_ops": len(operations)}
