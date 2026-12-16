"""File and scene management without Blender: paths, validation and document sessions."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "blender_addon"))
from blender_chatgpt_bridge.command_queue import CommandQueue  # noqa: E402
from blender_chatgpt_bridge.operations.documents import validate  # noqa: E402
from blender_chatgpt_bridge.path_sandbox import BlendPathResolver  # noqa: E402
from blender_chatgpt_bridge.protocol import BridgeError  # noqa: E402

SESSION = "a1087f22-0339-4239-8c31-f90e86f34eff"


def code(call):
    try:
        call()
    except BridgeError as exc:
        return exc.code
    return None


def link(target, name):
    if sys.platform == "win32":
        import _winapi
        _winapi.CreateJunction(str(target), str(name))
    else:
        os.symlink(target, name)


class PathTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.root = base / "project"
        (self.root / "sub").mkdir(parents=True)
        (base / "outside").mkdir()
        (base / "outside" / "x.blend").write_bytes(b"BLENDER-v504")
        (self.root / "a.blend").write_bytes(b"BLENDER-v504")
        (self.root / "fake.blend").write_bytes(b"not blender")
        (self.root / "sub" / "c.blend").write_bytes(b"\x28\xb5\x2f\xfd")  # zstd-compressed .blend
        link(base / "outside", self.root / "linked")
        self.resolver = BlendPathResolver(self.root)

    def tearDown(self):
        self.tmp.cleanup()

    def test_existing_files(self):
        self.assertEqual(self.resolver.existing_blend("a.blend").name, "a.blend")
        self.assertEqual(self.resolver.existing_blend("sub\\c.blend").name, "c.blend")
        for path, expected in (("../outside/x.blend", "PATH_OUTSIDE_PROJECT_ROOT"), ("linked/x.blend", "PATH_OUTSIDE_PROJECT_ROOT"),
                               ("C:/x.blend", "PATH_OUTSIDE_PROJECT_ROOT"), ("\\\\srv\\share\\x.blend", "PATH_OUTSIDE_PROJECT_ROOT"),
                               ("/a.blend", "PATH_OUTSIDE_PROJECT_ROOT"), ("sub/./c.blend", "PATH_OUTSIDE_PROJECT_ROOT"),
                               ("CON.blend", "PATH_OUTSIDE_PROJECT_ROOT"), ("a.blend.", "PATH_OUTSIDE_PROJECT_ROOT"),
                               ("a.txt", "VALIDATION_ERROR"), ("missing.blend", "FILE_NOT_FOUND"),
                               ("fake.blend", "FILE_UNREADABLE"), ("a\0.blend", "VALIDATION_ERROR"), ("x" * 600, "VALIDATION_ERROR")):
            with self.subTest(path=path):
                self.assertEqual(code(lambda: self.resolver.existing_blend(path)), expected)

    def test_new_files_never_overwrite(self):
        self.assertEqual(code(lambda: self.resolver.new_blend("a.blend")), "TARGET_ALREADY_EXISTS")
        self.assertEqual(code(lambda: self.resolver.new_blend("linked/new.blend")), "PATH_OUTSIDE_PROJECT_ROOT")
        self.assertEqual(code(lambda: self.resolver.new_blend("deep/new.blend")), "INVALID_REQUEST")
        target = self.resolver.new_blend("deep/new.blend", create_directories=True)
        self.assertTrue(target.parent.is_dir())
        self.assertEqual(self.resolver.relative(target), "deep/new.blend")

    def test_directories(self):
        self.assertEqual(self.resolver.directory("sub").name, "sub")
        self.assertEqual(code(lambda: self.resolver.directory("linked")), "PATH_OUTSIDE_PROJECT_ROOT")
        self.assertEqual(code(lambda: self.resolver.directory("a.blend")), "VALIDATION_ERROR")
        self.assertEqual(code(lambda: self.resolver.directory("..")), "PATH_OUTSIDE_PROJECT_ROOT")


class ValidationTests(unittest.TestCase):
    def test_file_actions(self):
        bind = {"operation_id": "op", "expected_session_id": SESSION}
        self.assertEqual(validate("manage_file", {"action": "save_as", "relative_path": "a.blend", **bind})["compress"], True)
        for args in ({"action": "open", **bind}, {"action": "save"}, {"action": "new", "relative_path": "a.blend", **bind},
                     {"action": "save", "discard_unsaved": True, **bind}, {"action": "open", "relative_path": 3, **bind}):
            with self.subTest(args=args):
                self.assertEqual(code(lambda: validate("manage_file", args)), "VALIDATION_ERROR")

    def test_scene_and_purge(self):
        bind = {"operation_id": "op", "expected_session_id": SESSION}
        self.assertEqual(validate("manage_scenes", {"action": "create", "name": "A", **bind})["mode"], "empty")
        self.assertEqual(code(lambda: validate("manage_scenes", {"action": "create", "name": "A\n", **bind})), "VALIDATION_ERROR")
        self.assertEqual(validate("purge_orphans", {"action": "preview"})["recursive"], True)
        self.assertEqual(code(lambda: validate("purge_orphans", {"action": "apply", **bind})), "VALIDATION_ERROR")

    def test_listing(self):
        self.assertEqual(validate("list_files", {}), {"subfolder": None, "sort": "name", "offset": 0, "limit": 50,
                                                      "include_backups": False})
        self.assertEqual(code(lambda: validate("list_files", {"limit": 0})), "VALIDATION_ERROR")


class SessionTests(unittest.TestCase):
    def test_switch_rotates_and_replays(self):
        queue = CommandQueue()
        old = queue.session_id
        args = {"action": "open", "relative_path": "b.blend", "operation_id": "open-b", "expected_session_id": old}
        switch = queue.submit("r1", "manage_file", args, True, operation_id="open-b", expected_session_id=old)
        stale = queue.submit("r2", "create_primitive", {"primitive_type": "cube"}, True)
        reader = queue.submit("r3", "get_status", {}, False)

        def dispatch(operation, _args):
            if operation == "manage_file":
                queue.rotate_session(queue.current_job)
            return {"operation": operation}

        queue.execute_pending(dispatch)
        self.assertNotEqual(queue.session_id, old)
        self.assertTrue(switch.response["ok"])
        self.assertEqual(stale.response["error"]["code"], "OPERATION_CONFLICT")
        self.assertTrue(reader.response["ok"])
        # A retry with the old session id gets the same outcome without running again.
        self.assertIs(queue.submit("r4", "manage_file", args, True, operation_id="open-b", expected_session_id=old), switch)
        self.assertEqual(queue.operation_status(operation_id="open-b")["state"], "succeeded")
        changed = dict(args, discard_unsaved=True)
        self.assertEqual(code(lambda: queue.submit("r5", "manage_file", changed, True, operation_id="open-b",
                                                   expected_session_id=old)), "OPERATION_CONFLICT")
        self.assertEqual(code(lambda: queue.submit("r6", "create_primitive", {"operation_id": "x"}, True, operation_id="x",
                                                   expected_session_id=old)), "OPERATION_CONFLICT")


if __name__ == "__main__":
    unittest.main()
