"""Run a bounded headless bridge for one private A/B arm."""
import json
from pathlib import Path
import sys
import time
from uuid import uuid4

import bpy

arm = Path(sys.argv[sys.argv.index("--") + 1]).resolve()
assert bpy.app.background and Path(bpy.data.filepath).resolve() == arm / "neutral-start.blend"
assert arm.name in {"arm-a","arm-b"}
root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/"blender_addon"))
from blender_chatgpt_bridge import bridge_server
from blender_chatgpt_bridge.protocol import PROTOCOL_VERSION

if PROTOCOL_VERSION != "1.2.0" or not Path(bridge_server.__file__).resolve().is_relative_to(root / "blender_addon"):
    raise RuntimeError("Start this trial with factory settings and the isolated H9 source.")
if bridge_server.get_status()["status"] != "stopped":
    raise RuntimeError("The A/B process must start without an existing Blender bridge.")


config = arm/"local-session.json"
stop = arm/"stop.request"
assert not config.exists() and not stop.exists()
token = uuid4().hex + uuid4().hex
controller = bridge_server.start_bridge(0,token,str(arm),30,120)
try:
    with config.open("x", encoding="utf-8") as file:
        json.dump({"BLENDER_BRIDGE_URL":f"http://127.0.0.1:{controller.server.server_address[1]}",
                   "BLENDER_BRIDGE_TOKEN":token,"BLENDER_PREVIEW_UI":"on"},file)
    deadline=time.monotonic()+5400
    while time.monotonic()<deadline and not stop.exists():
        controller.execute_pending()
        time.sleep(.025)
finally:
    config.unlink(missing_ok=True)
    bridge_server.stop_bridge()
