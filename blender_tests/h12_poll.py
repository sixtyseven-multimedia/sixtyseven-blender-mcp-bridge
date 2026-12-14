"""Regression R1. Hammer the status reader across real Windows rename windows."""
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"blender_addon"))
from blender_chatgpt_bridge.dispatcher import BridgeContext, dispatch
from blender_chatgpt_bridge.operations import exports

with tempfile.TemporaryDirectory() as scratch:
    root = Path(scratch).resolve()
    ctx = BridgeContext(project_root=str(root))
    count = 0
    for name in ("poll1","poll2","poll3"):
        dispatch("start_export",dict(name=name,format="png",engine="CYCLES",frame_start=1,
                 frame_end=60,width=64,height=64,samples=1,operation_id=uuid4().hex,
                 expected_session_id=str(uuid4())),ctx)
        folder = root/"exports"/name
        proc = exports.PROCESSES[folder]
        deadline = time.monotonic()+180
        while proc.poll() is None:
            result = dispatch("get_export",dict(name=name),ctx)
            assert result["state"] in ("running","done"),result
            assert time.monotonic()<deadline
            count += 1
        final = dispatch("get_export",dict(name=name),ctx)
        assert final["state"]=="done" and final["done"]==60,final
    assert count>0
    with patch.object(exports,"read",side_effect=[PermissionError(),PermissionError(),final]):
        assert exports.status(folder)["state"]=="done"
    with exports.lock(folder/"worker.lock"),patch.object(exports,"read",side_effect=PermissionError()):
        assert exports.status(folder)["state"]=="running"
        assert exports.busy(ctx)
    (folder/"progress.json").write_text("{")
    assert exports.status(folder)["state"]=="failed"
    assert not exports.busy(ctx)
    print("PASS: 3 x 60 frames,",count,"polls, no false failures, retries and lock fallback verified")
