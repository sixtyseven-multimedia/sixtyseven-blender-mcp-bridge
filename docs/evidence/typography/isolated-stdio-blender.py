"""Headless fixture for the local typography protocol check."""
import os
from pathlib import Path
import sys
import time

import bpy

root = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(root / "blender_addon"))
from blender_chatgpt_bridge import bridge_server
from blender_chatgpt_bridge.protocol import PROTOCOL_VERSION

project = Path(sys.argv[-1]).resolve()
assert bpy.app.background and not bpy.data.filepath
assert project.name.startswith("typography-protocol-")
assert PROTOCOL_VERSION == "1.3.0"
assert Path(bridge_server.__file__).resolve().is_relative_to(root / "blender_addon")
assert bridge_server.get_status()["status"] == "stopped"
controller = bridge_server.start_bridge(0, os.environ["TYPOGRAPHY_QS_TOKEN"], str(project), 10, 30)
try:
    (project / "port").write_text(str(controller.server.server_address[1]), encoding="ascii")
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline and not (project / "stop.request").exists():
        controller.execute_pending()
        time.sleep(.025)
finally:
    bridge_server.stop_bridge()
