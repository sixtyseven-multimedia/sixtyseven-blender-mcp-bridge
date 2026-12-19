"""Save lock sidecars without Blender: real operating-system locks across processes (audit R05).

Runs on every platform, so Linux CI covers the POSIX flock path and Windows the msvcrt path.
"""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "blender_addon"))
from blender_chatgpt_bridge.file_reservation import _MARKER, reserved_target  # noqa: E402
from blender_chatgpt_bridge.protocol import BridgeError  # noqa: E402

HOLDER = r"""
import os, sys
sys.path.insert(0, sys.argv[1])
from pathlib import Path
from blender_chatgpt_bridge.file_reservation import reserved_target
with reserved_target(Path(sys.argv[2])):
    print("HELD", flush=True)
    if sys.stdin.readline().strip() == "crash":
        os._exit(37)
print("DONE", flush=True)
"""


def refusal(target):
    try:
        with reserved_target(target):
            pass
    except BridgeError as exc:
        return exc.code
    return None


class Holder:
    """A second process that holds the reservation until told to release or crash."""

    def __init__(self, target):
        self.proc = subprocess.Popen([sys.executable, "-c", HOLDER, str(ROOT / "blender_addon"), str(target)],
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        line = self.proc.stdout.readline().strip()
        if line != "HELD":
            self.proc.kill()
            raise AssertionError(f"holder did not take the lock: {line!r}")

    def finish(self, how="release"):
        out, _ = self.proc.communicate(how + "\n", timeout=30)
        return self.proc.returncode, out.strip()


class ReservationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.target = Path(self.tmp.name) / "scene.blend"
        self.lock = self.target.with_name(self.target.name + ".bridge-lock")

    def tearDown(self):
        self.tmp.cleanup()

    def test_new_sidecar_stays_empty_and_is_kept(self):
        with reserved_target(self.target):
            self.assertTrue(self.lock.exists())
        self.assertEqual(self.lock.read_bytes(), b"")
        with reserved_target(self.target):  # an own empty leftover is taken over again
            pass
        self.assertEqual(self.lock.read_bytes(), b"")

    def test_living_writer_in_other_process_blocks(self):
        holder = Holder(self.target)
        try:
            for _ in range(3):
                self.assertEqual(refusal(self.target), "TARGET_ALREADY_EXISTS")
        finally:
            code, out = holder.finish()
        self.assertEqual((code, out), (0, "DONE"))
        self.assertEqual(self.lock.read_bytes(), b"")
        self.assertIsNone(refusal(self.target))

    def test_hard_exit_releases_the_lock(self):
        holder = Holder(self.target)
        self.assertEqual(refusal(self.target), "TARGET_ALREADY_EXISTS")
        code, _ = holder.finish("crash")
        self.assertEqual(code, 37)
        self.assertIsNone(refusal(self.target))
        self.assertEqual(self.lock.read_bytes(), b"")

    def test_old_marker_and_prefixes_are_reused_unchanged(self):
        for size in range(len(_MARKER) + 1):
            with self.subTest(size=size):
                self.lock.write_bytes(_MARKER[:size])
                self.assertIsNone(refusal(self.target))
                self.assertEqual(self.lock.read_bytes(), _MARKER[:size])

    def test_foreign_content_is_refused_and_untouched(self):
        for content in (b"FOREIGN", _MARKER + b"X", b"x" * 5000, _MARKER[:3] + b"FOREIGN"):
            with self.subTest(content=content[:20]):
                self.lock.write_bytes(content)
                self.assertEqual(refusal(self.target), "TARGET_ALREADY_EXISTS")
                self.assertEqual(self.lock.read_bytes(), content)

    def test_existing_target_is_refused(self):
        self.target.write_bytes(b"BLENDER-v504")
        self.assertEqual(refusal(self.target), "TARGET_ALREADY_EXISTS")
        self.assertEqual(self.target.read_bytes(), b"BLENDER-v504")

    def test_foreign_append_while_held_is_never_lost(self):
        holder = Holder(self.target)
        try:
            try:
                with open(self.lock, "ab") as foreign:
                    foreign.write(b"FOREIGN")
                appended = True
            except PermissionError:
                appended = False  # Windows: the lock on byte 0 refuses writes into the empty sidecar
        finally:
            code, _ = holder.finish()
        self.assertEqual(code, 0)
        if sys.platform == "win32":
            self.assertFalse(appended)
            self.assertEqual(self.lock.read_bytes(), b"")
            self.assertIsNone(refusal(self.target))
        else:
            # POSIX flock is advisory: the bytes land, stay intact and block the next save.
            self.assertTrue(appended)
            self.assertEqual(self.lock.read_bytes(), b"FOREIGN")
            self.assertEqual(refusal(self.target), "TARGET_ALREADY_EXISTS")
            self.assertEqual(self.lock.read_bytes(), b"FOREIGN")


if __name__ == "__main__":
    unittest.main()
