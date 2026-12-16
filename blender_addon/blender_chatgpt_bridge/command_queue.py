from __future__ import annotations

import hashlib
import json
import re
import threading
import time
from collections import OrderedDict, deque
from dataclasses import dataclass, field
from datetime import datetime, timezone
from uuid import uuid4
from typing import Any, Callable, Literal

from . import budgets
from .h8_fields import H8_FIELDS
from .protocol import BridgeError, error_response, success_response
from .transaction import Checkpoints, CommitCleanupError

REGISTER_CAPACITY = H8_FIELDS["MAX_OPERATION_RECORDS"]
STATUS_RESULT_BYTES = H8_FIELDS["MAX_STATUS_RESULT_BYTES"]
BLOCKING_RECOVERY = {"rollback_incomplete", "committed_cleanup_failed"}


def _timestamp():
    return datetime.now(timezone.utc).isoformat()


def _without_images(value):
    if isinstance(value, dict):
        return {key: _without_images(item) for key, item in value.items()
                if key not in {"image_base64", "base64"}}
    if isinstance(value, list):
        return [_without_images(item) for item in value]
    return value


@dataclass
class CommandJob:
    request_id: str
    operation: str
    args: dict[str, Any]
    mutating: bool
    created_at: float = field(default_factory=time.monotonic)
    queued_at: str = field(default_factory=_timestamp)
    started_at: str | None = None
    finished_at: str | None = None
    operation_id: str | None = None
    event: threading.Event = field(default_factory=threading.Event)
    started: bool = False
    canceled: bool = False
    budget: tuple[str,float,float] = ("read",2.,10.)
    session_id: str | None = None
    clock_start: float = 0.
    slow: bool = False
    response: dict[str, Any] | None = None

    def set_error(self, error: BridgeError) -> None:
        self.response = error_response(error.code, error.message, self.request_id, error.details)

    def set_result(self, result: Any) -> None:
        self.response = success_response(self.request_id, result)


class CommandQueue:
    def __init__(self, max_size: int = 100, dedupe_seconds: float = 300.0):
        self.max_size = max_size
        self.dedupe_seconds = dedupe_seconds
        self._queue: deque[CommandJob] = deque()
        self._inflight: dict[str, CommandJob] = {}
        self._completed: OrderedDict[str, tuple[float, dict[str, Any]]] = OrderedDict()
        self._lock = threading.Lock()
        self._stopping = False
        self.session_id = str(uuid4())
        self.checkpoints = Checkpoints(self.session_id)
        self._request_history: OrderedDict[str, dict[str, Any]] = OrderedDict()
        self._operation_jobs: dict[str, tuple[str, CommandJob]] = {}
        self._operation_history: dict[str, dict[str, Any]] = {}
        self._writes_blocked = False
        self.current_job: CommandJob | None = None
        self._carry: tuple[str, str, str, CommandJob] | None = None

    @property
    def depth(self) -> int:
        with self._lock:
            return len(self._queue)

    def submit(self, request_id: str, operation: str, args: dict[str, Any], mutating: bool,
               *, operation_id: str | None = None, expected_session_id: str | None = None) -> CommandJob:
        with self._lock:
            if operation_id is not None:
                if (
                    not mutating or len(operation_id) > H8_FIELDS["MAX_OPERATION_ID"]
                    or re.fullmatch(r"[A-Za-z0-9_-]+", operation_id) is None
                ):
                    raise BridgeError("OPERATION_CONFLICT", "Operation or session identifier is invalid.", status=409)
                payload = json.dumps([operation, args], sort_keys=True, separators=(",", ":"), allow_nan=False)
                fingerprint = hashlib.sha256(payload.encode()).hexdigest()
                carry = self._carry
                if carry is not None and expected_session_id == carry[0] and operation_id == carry[1]:
                    # Retry of the request that switched the document: replay its outcome.
                    if carry[2] != fingerprint:
                        raise BridgeError("OPERATION_CONFLICT", "Operation identifier is already bound.", status=409)
                    return carry[3]
                if expected_session_id != self.session_id:
                    raise BridgeError("OPERATION_CONFLICT", "Operation or session identifier is invalid.", status=409,
                                      details={"reason": "session_mismatch"})
                if operation in ("edit_animation", "start_export") and args.get("validate_only"):
                    operation_id = None
                existing = self._operation_jobs.get(operation_id)
                if existing is not None:
                    if existing[0] != fingerprint:
                        raise BridgeError("OPERATION_CONFLICT", "Operation identifier is already bound.", status=409)
                    return existing[1]
                if len(self._operation_jobs) >= REGISTER_CAPACITY:
                    raise BridgeError("BUDGET_EXCEEDED", "Session operation register is full.", status=429,
                                      details={"reason": "operation_register_full"})
            self._prune_completed_locked()
            if request_id in self._completed:
                job = CommandJob(request_id, operation, args, mutating)
                job.response = self._completed[request_id][1]
                job.event.set()
                return job
            if request_id in self._inflight:
                return self._inflight[request_id]
            if self._stopping:
                raise BridgeError("BRIDGE_STOPPING", "Bridge is stopping.", status=503)
            if mutating and self._writes_blocked:
                raise BridgeError("ROLLBACK_INCOMPLETE", "Writes are blocked pending bridge restart and recovery.", status=503)
            if len(self._queue) >= self.max_size:
                raise BridgeError("QUEUE_FULL", "Command queue is full.", status=429)
            job = CommandJob(request_id, operation, args, mutating, operation_id=operation_id,
                             session_id=self.session_id)
            if operation_id is not None:
                self._operation_jobs[operation_id] = (fingerprint, job)
            self._queue.append(job)
            self._inflight[request_id] = job
            return job

    def operation_status(self, *, operation_id: str | None = None, request_id: str | None = None) -> dict[str, Any]:
        with self._lock:
            if operation_id is not None:
                if operation_id in self._operation_history:
                    return self._operation_history[operation_id].copy()
                record = self._operation_jobs.get(operation_id)
                job = record[1] if record is not None else None
            else:
                if request_id in self._request_history:
                    return self._request_history[request_id].copy()
                job = self._inflight.get(request_id)
            if job is None:
                return {"session_id": self.session_id, "state": "unknown", "recovery": "unknown",
                        "operation": None, "queued_at": None}
            return self._status_locked(job)

    def _status_locked(self, job: CommandJob) -> dict[str, Any]:
        state, recovery = "queued", "pending"
        if job.canceled:
            state, recovery = "not_started", "not_needed"
        elif job.started:
            state = "running"
        response = job.response
        if response is not None and not job.canceled:
            state, recovery = ("succeeded", "not_needed") if response["ok"] else ("failed", "not_needed")
            if not response["ok"]:
                error = response["error"]["code"]
                if error == "ROLLBACK_INCOMPLETE":
                    recovery = "rollback_incomplete"
                elif error == "OPERATION_ABORTED":
                    state, recovery = "aborted", "rolled_back"
                elif response["error"]["details"].get("recovery") == "rolled_back":
                    recovery = "rolled_back"
            elif isinstance(response["result"], dict) and response["result"].get("recovery") == "committed_cleanup_failed":
                recovery = "committed_cleanup_failed"
        result = {"session_id": self.session_id, "state": state, "recovery": recovery,
                  "operation": job.operation, "queued_at": job.queued_at}
        if job.started_at:
            result["started_at"] = job.started_at
        if job.finished_at:
            result["finished_at"] = job.finished_at
        if response is not None and response["ok"]:
            payload = _without_images(response["result"])
            if len(json.dumps(payload, ensure_ascii=False).encode()) <= STATUS_RESULT_BYTES:
                result["result"] = payload
            else:
                result["result_omitted"] = True
        elif response is not None:
            result["error"] = _without_images(response["error"])
        if response is not None and recovery in BLOCKING_RECOVERY:
            source = response["result"] if response["ok"] else response["error"]["details"]
            result["leftover_names"] = source.get("leftover_names", [])
        return result

    def expire_wait(self, job: CommandJob) -> Literal["not_started", "running"] | None:
        """Resolve the wait deadline atomically with the timer's claim of the job."""
        with self._lock:
            if job.response is not None:
                return None
            if job.started:
                if job.operation in budgets.H10 or job.operation in ("render_preview", "evaluate_animation", "edit_animation", "get_animation"):
                    job.canceled = True
                return "running"
            job.canceled = True
            return "not_started"

    def execute_pending(self, dispatcher: Callable[[str, dict[str, Any]], Any], limit: int = 4) -> int:
        count = 0
        while count < limit:
            with self._lock:
                if not self._queue:
                    return count
                job = self._queue.popleft()
                blocked = job.mutating and self._writes_blocked
                job.started = not job.canceled and not blocked
                if job.started:
                    job.started_at = _timestamp()
            if blocked:
                job.set_error(BridgeError("ROLLBACK_INCOMPLETE", "Writes are blocked pending recovery.", status=503))
                self._finish(job)
                count += 1
                continue
            if not job.started:
                job.set_error(BridgeError(
                    "COMMAND_TIMEOUT", "Command timed out before execution.", status=504,
                    details={"execution_state": "not_started"},
                ))
                self._finish(job)
                count += 1
                continue
            if job.mutating and job.session_id != self.session_id:
                # Queued before a document switch: never apply it to the newly loaded file.
                job.set_error(BridgeError("OPERATION_CONFLICT", "The document changed before this write ran.",
                                          status=409, details={"reason": "session_mismatch"}))
                self._finish(job)
                count += 1
                continue
            try:
                self.current_job = job
                with budgets.scope(job):
                    result = dispatcher(job.operation, job.args)
                    if not job.mutating:
                        budgets.check()
                    job.set_result(result)
                    if job.slow:
                        job.response["warnings"].append("SOFT_BUDGET_EXCEEDED")
            except CommitCleanupError as exc:
                job.set_result({"recovery": "committed_cleanup_failed", "leftover_names": exc.leftover_names})
            except BridgeError as exc:
                job.set_error(exc)
            except Exception as exc:  # noqa: BLE001 - sanitized at the bridge boundary.
                job.set_error(BridgeError("INTERNAL_ERROR", "Unexpected Blender operation failure.", status=500, details={"type": type(exc).__name__}))
            finally:
                self.current_job = None
                self._finish(job)
                count += 1
        return count

    def rotate_session(self, carry_job: CommandJob | None = None) -> tuple[str, str]:
        """Start a new session for a newly loaded document; old checkpoints and operation ids lapse."""
        with self._lock:
            previous = self.session_id
            record = None
            if carry_job is not None and carry_job.operation_id is not None:
                record = self._operation_jobs.get(carry_job.operation_id)
            self.session_id = str(uuid4())
            self.checkpoints = Checkpoints(self.session_id)
            self._operation_jobs = {}
            self._operation_history = {}
            self._carry = None
            if record is not None and record[1] is carry_job:
                self._carry = (previous, carry_job.operation_id, record[0], carry_job)
                self._operation_jobs[carry_job.operation_id] = record
            return previous, self.session_id

    def shutdown(self) -> None:
        with self._lock:
            self._stopping = True
            jobs = list(self._queue)
            self._queue.clear()
        for job in jobs:
            if not job.event.is_set():
                job.canceled = True
                job.set_error(BridgeError("BRIDGE_STOPPING", "Bridge is stopping.", status=503))
                self._finish(job)

    def _finish(self, job: CommandJob) -> None:
        with self._lock:
            self._inflight.pop(job.request_id, None)
            if job.operation == "import_svg" and "svg_content" in job.args:
                job.args = {k:v for k,v in job.args.items() if k != "svg_content"}
            if job.response is not None:
                job.finished_at = _timestamp()
                try:
                    snapshot = self._status_locked(job)
                except (TypeError, ValueError, OverflowError, RecursionError):
                    # An invalid result must not escape the main-thread timer.
                    # Writes may already have taken effect, so preserve the recovery block.
                    if job.mutating:
                        self._writes_blocked = True
                    job.set_error(BridgeError(
                        "ROLLBACK_INCOMPLETE" if job.mutating else "INTERNAL_ERROR",
                        "Blender operation returned an invalid response.", status=500,
                    ))
                    snapshot = self._status_locked(job)
                if snapshot["recovery"] in BLOCKING_RECOVERY:
                    self._writes_blocked = True
                self._request_history[job.request_id] = snapshot
                if len(self._request_history) > REGISTER_CAPACITY:
                    self._request_history.popitem(last=False)
                if job.operation_id is not None:
                    self._operation_history[job.operation_id] = snapshot
                self._completed[job.request_id] = (time.monotonic(), job.response)
                if len(self._completed) > REGISTER_CAPACITY:
                    self._completed.popitem(last=False)
            self._prune_completed_locked()
            job.event.set()

    def _prune_completed_locked(self) -> None:
        cutoff = time.monotonic() - self.dedupe_seconds
        while self._completed and next(iter(self._completed.values()))[0] < cutoff:
            self._completed.popitem(last=False)
