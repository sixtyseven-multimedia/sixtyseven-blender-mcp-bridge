"""H8.0 transaction journal and memory-only checkpoint store."""
from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass
from typing import Callable
from uuid import uuid4

from .protocol import BridgeError

CHECKPOINT_COUNT = 10
CHECKPOINT_BYTES = 256 * 1024 * 1024


@dataclass(frozen=True)
class Checkpoint:
    session_id: str
    target_id: int
    before: str
    after: str
    payload: bytes


class Checkpoints:
    def __init__(self, session_id: str):
        self.session_id = session_id
        self._entries: OrderedDict[str, Checkpoint] = OrderedDict()
        self._bytes = 0

    def remember(self, target_id: int, before: str, after: str, payload: bytes) -> str:
        if len(payload) > CHECKPOINT_BYTES:
            raise BridgeError("BUDGET_EXCEEDED", "Checkpoint exceeds storage budget.", status=409)
        while len(self._entries) >= CHECKPOINT_COUNT or self._bytes + len(payload) > CHECKPOINT_BYTES:
            _, evicted = self._entries.popitem(last=False)
            self._bytes -= len(evicted.payload)
        checkpoint_id = uuid4().hex
        self._entries[checkpoint_id] = Checkpoint(self.session_id, target_id, before, after, payload)
        self._bytes += len(payload)
        return checkpoint_id

    def verify(self, checkpoint_id: str, session_id: str, target_id: int, current: str) -> Checkpoint:
        entry = self._entries.get(checkpoint_id)
        if entry is None or entry.session_id != session_id or entry.target_id != target_id or entry.after != current:
            raise BridgeError("REVISION_CONFLICT", "Checkpoint is unavailable or the target revision changed.", status=409)
        return entry


@dataclass(frozen=True)
class _Undo:
    name: str
    callback: Callable[[], None]


class Journal:
    """Declare cleanup before each allocation or publication can escape the transaction."""

    def __init__(self):
        self._undo: list[_Undo] = []
        self._cleanup: list[_Undo] = []
        self._changes = {kind: set() for kind in ("created", "modified", "hidden", "deleted")}
        self._published = False
        self._finished = False

    def note_change(self, kind, name):
        self._changes[kind].add(name)

    def changes(self):
        return {kind: sorted(names) for kind, names in self._changes.items()}

    def rollback_with(self, name: str, callback: Callable[[], None]) -> None:
        self._undo.append(_Undo(name, callback))

    def cleanup_after_commit(self, name: str, callback: Callable[[], None]) -> None:
        self._cleanup.append(_Undo(name, callback))

    def commit(self) -> None:
        self._published = True

    @staticmethod
    def _run(steps):
        leftovers = []
        for step in reversed(steps):
            try:
                step.callback()
            except Exception:
                leftovers.append(step.name)
        return leftovers

    def __enter__(self):
        if self._finished:
            raise RuntimeError("Transaction journal is single-use.")
        return self

    def __exit__(self, kind, error, _trace):
        self._finished = True
        if kind is not None or not self._published:
            leftovers = self._run(self._undo)
            if leftovers:
                raise BridgeError("ROLLBACK_INCOMPLETE", "Transaction rollback was incomplete.", status=500,
                                  details={"leftover_names": leftovers}) from error
            if isinstance(error, BridgeError):
                error.details = {**(error.details or {}), "recovery": "rolled_back"}
            return False
        leftovers = self._run(self._cleanup)
        if leftovers:
            raise CommitCleanupError(leftovers)
        return False


class CommitCleanupError(Exception):
    """The transaction published successfully and a cleanup action failed."""

    def __init__(self, leftover_names):
        super().__init__("Transaction committed with incomplete cleanup.")
        self.leftover_names = leftover_names
