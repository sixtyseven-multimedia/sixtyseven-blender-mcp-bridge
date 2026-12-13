import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "blender_addon"))
from blender_chatgpt_bridge import export_worker as worker


class DeviceTests(unittest.TestCase):
    def test_device_before_and_after_first_background_render(self):
        gpu = Mock()
        gpu.platform.renderer_get.side_effect = [SystemError(), "Test renderer"]
        with patch.dict(sys.modules, {"gpu":gpu}):
            self.assertEqual(worker.graphics_device(), "GPU (renderer unavailable)")
            self.assertEqual(worker.graphics_device(), "Test renderer")


class AwakeTests(unittest.TestCase):
    def test_windows_lifetime(self):
        for error in (None,worker.Canceled,RuntimeError):
            kernel = Mock()
            with patch.object(sys,"platform","win32"),patch("ctypes.windll",create=True) as win:
                win.kernel32 = kernel
                call = kernel.SetThreadExecutionState
                try:
                    with worker.awake() as state:
                        self.assertEqual(state,"active")
                        call.assert_called_once_with(0x80000001)
                        if error:
                            raise error()
                except (worker.Canceled,RuntimeError):
                    pass
                self.assertEqual([args.args[0] for args in call.call_args_list],[0x80000001,0x80000000])
                call.return_value = 0
                with worker.awake() as state:
                    self.assertEqual(state,"unavailable")
