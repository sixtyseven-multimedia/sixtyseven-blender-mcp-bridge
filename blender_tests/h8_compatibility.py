"""Check both local cross-version directions through authenticated STDIO and Blender HTTP."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from uuid import uuid4

import bpy

root = Path(__file__).resolve().parents[1]
other = Path(sys.argv[sys.argv.index("--") + 1])
mode = sys.argv[sys.argv.index("--") + 2]
assert bpy.app.background and not bpy.data.filepath and mode in {"old-addon", "old-server"}
addon_root, server_root = (other, root) if mode == "old-addon" else (root, other)
sys.path.insert(0, str(addon_root / "blender_addon"))
from blender_chatgpt_bridge import bridge_server

scratch = root / ".tmp" / "h8-compatibility"
scratch.mkdir(parents=True, exist_ok=True)
token = uuid4().hex + uuid4().hex
bridge = bridge_server.start_bridge(0, token, str(scratch), 10, 10, f"{uuid4().hex}.jsonl")
node = shutil.which("node")
assert node, "Local Node executable required."
env = {name: os.environ[name] for name in ("SystemRoot", "PATH", "TEMP", "TMP", "HOME") if name in os.environ}
env_file = scratch / f"{uuid4().hex}.env"
env_file.write_text(f"BLENDER_BRIDGE_TOKEN={token}\n"
                    f"BLENDER_BRIDGE_URL=http://127.0.0.1:{bridge.server.server_address[1]}\n"
                    "BLENDER_PREVIEW_UI=off\n", encoding="utf-8")
child = subprocess.Popen([node, f"--env-file={env_file}", str(server_root / "dist" / "stdio.js")],
                         cwd=server_root, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                         encoding="utf-8", text=True)


def call(pool, rid, method, params):
    message = {"jsonrpc": "2.0", "method": method, "params": params}
    if rid is not None:
        message["id"] = rid
    child.stdin.write(json.dumps(message) + "\n")
    child.stdin.flush()
    if rid is None:
        return None
    future = pool.submit(child.stdout.readline)
    deadline = time.monotonic() + 15
    while not future.done():
        if time.monotonic() >= deadline:
            child.kill()
            raise RuntimeError(f"No STDIO response for {method}.")
        bridge.execute_pending()
        time.sleep(0.005)
    response = json.loads(future.result())
    assert response["id"] == rid, response
    return response


try:
    with ThreadPoolExecutor(max_workers=1) as pool:
        call(pool, 1, "initialize", {"protocolVersion": "2025-11-25", "capabilities": {},
                                    "clientInfo": {"name": "h8-compatibility", "version": "1"}})
        call(pool, None, "notifications/initialized", {})
        stat = call(pool, 2, "tools/call", {"name": "blender_get_status", "arguments": {}})
        assert stat.get("result") and not stat["result"].get("isError"), stat
        assert ("tag_elements" in stat["result"]["structuredContent"]["result"]["capabilities"]) == (mode == "old-server"), stat
        names = {tool["name"] for tool in call(pool, 3, "tools/list", {})["result"]["tools"]}
        assert ("blender_select_elements" in names) == (mode == "old-addon")
        missing = call(pool, 4, "tools/call", {"name": "blender_select_elements",
            "arguments": {"name": "Cube", "selection": {"domain": "faces", "criteria": [{"by": "everything"}]}}})
        assert missing.get("error") or missing.get("result", {}).get("isError"), missing
        obj = call(pool, 5, "tools/call", {"name": "blender_get_object", "arguments": {"name": "Cube"}})
        assert obj.get("result") and not obj["result"].get("isError"), obj
        assert len(bpy.context.scene.objects) == 3
        print(f"PASS: {mode}, unknown H8 operation denied and compatible reads handled before and after")
finally:
    child.stdin.close()
    try:
        child.wait(timeout=5)
    except subprocess.TimeoutExpired:
        child.kill()
        child.wait(timeout=5)
    env_file.unlink(missing_ok=True)
    bridge_server.stop_bridge()
