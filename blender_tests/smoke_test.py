from __future__ import annotations

import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import uuid4

import bpy

ROOT = Path(__file__).resolve().parents[1]
ADDON_PARENT = ROOT / "blender_addon"
sys.path.insert(0, str(ADDON_PARENT))

from blender_chatgpt_bridge import bridge_server
from blender_chatgpt_bridge.dispatcher import BridgeContext, dispatch
from blender_chatgpt_bridge.protocol import PROTOCOL_VERSION


def assert_true(value: bool, message: str) -> None:
    if not value:
        raise AssertionError(message)


def check_delete_name_boundaries() -> None:
    token = uuid4().hex
    controller = bridge_server.start_bridge(0, token, None, 5, 5)
    port = controller.server.server_address[1]

    def delete(names: list[str]) -> tuple[int, dict]:
        request = Request(
            f"http://127.0.0.1:{port}/v1/commands",
            json.dumps({
                "protocol_version": PROTOCOL_VERSION,
                "request_id": str(uuid4()),
                "operation": "delete_objects",
                "args": {"names": names},
            }, ensure_ascii=True).encode("ascii"),
            {"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        )
        try:
            response = urlopen(request, timeout=8)
        except HTTPError as error:
            response = error
        with response:
            return response.status, json.load(response)

    long_name = "\U0001f680" * 128
    decoy = bpy.data.objects.new(long_name, None)
    assert decoy.name != long_name, "expected Blender to truncate the fixture name"
    snapshot = {obj.name: obj.as_pointer() for obj in bpy.data.objects}
    cases = (
        ("lone high surrogate", "\ud800", 500, "INTERNAL_ERROR"),
        ("over Blender byte limit", long_name, 409, "OBJECT_NOT_FOUND"),
    )
    try:
        with ThreadPoolExecutor(max_workers=1) as executor:
            for label, name, status, code in cases:
                pending = executor.submit(delete, ["MCPSmokeCube", name])
                while not pending.done():
                    controller.execute_pending()
                    time.sleep(0.01)
                observed_status, response = pending.result()
                assert snapshot == {obj.name: obj.as_pointer() for obj in bpy.data.objects}, label
                assert (observed_status, response.get("error", {}).get("code")) == (status, code), (label, observed_status, response)
                print(f"PASS: delete boundary {label}: HTTP {status} {code}, no objects removed", flush=True)
    finally:
        bridge_server.stop_bridge()
        bpy.data.objects.remove(decoy, do_unlink=True)


def main() -> None:
    context = BridgeContext(project_root=str(ROOT), temp_dir=str(ROOT / "dist" / "preview-tests"))
    dispatch(
        "create_primitive",
        {
            "primitive_type": "cube",
            "name": "MCPSmokeCube",
            "location": [0, 0, 0],
            "rotation_euler": [0, 0, 0],
            "scale": [1, 1, 1],
            "name_conflict": "error",
        },
        context,
    )
    dispatch("set_transform", {"name": "MCPSmokeCube", "location": [1, 2, 3]}, context)
    dispatch(
        "create_or_update_material",
        {
            "material_name": "MCPSmokeMaterial",
            "base_color": [0.2, 0.4, 0.8, 1.0],
            "roughness": 0.5,
        },
        context,
    )
    dispatch(
        "assign_material",
        {
            "object_name": "MCPSmokeCube",
            "material_name": "MCPSmokeMaterial",
            "replace_existing": True,
        },
        context,
    )
    dispatch(
        "create_or_update_camera",
        {
            "camera_name": "MCPSmokeCamera",
            "location": [4, -6, 4],
            "rotation_euler": [1.1, 0, 0.6],
            "set_active": True,
        },
        context,
    )
    dispatch(
        "create_light",
        {
            "name": "MCPSmokeLight",
            "light_type": "area",
            "location": [2, -3, 4],
            "energy": 200,
            "color": [1, 1, 1],
        },
        context,
    )
    summary = dispatch("get_scene_summary", {"max_objects": 10}, context)
    assert_true(any(obj["name"] == "MCPSmokeCube" for obj in summary["objects"]), "cube missing")
    if not (os.environ.get("BLENDER_MCP_SKIP_RENDER") or os.environ.get("BLENDER_CHATGPT_SKIP_RENDER")):
        preview = dispatch("render_preview", {"width": 64, "height": 64, "samples": 1, "format": "jpeg"}, context)
        assert_true(preview["byte_size"] > 0, "preview is empty")
    check_delete_name_boundaries()
    dispatch("delete_objects", {"names": ["MCPSmokeCube", "MCPSmokeCamera", "MCPSmokeLight"]}, context)
    material = bpy.data.materials.get("MCPSmokeMaterial")
    if material:
        bpy.data.materials.remove(material)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"SMOKE TEST FAILED: {type(exc).__name__}: {exc}")
        sys.exit(1)
    sys.exit(0)
