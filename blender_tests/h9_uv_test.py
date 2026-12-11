"""Run UV changes on a test mesh with a different object active."""
import sys
import uuid
from pathlib import Path
import bpy

assert bpy.app.background and not bpy.data.filepath
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "blender_addon"))
from blender_chatgpt_bridge.dispatcher import BridgeContext, dispatch

obj = bpy.context.scene.objects["Cube"]
active = bpy.context.scene.objects["Camera"]
bpy.context.view_layer.objects.active = active
session = str(uuid.uuid4())

def user_context():
    return (bpy.context.scene.name, bpy.context.view_layer.objects.active.name, bpy.context.mode,
            tuple(sorted(item.name for item in bpy.context.selected_objects)),
            tuple(vert.select for vert in obj.data.vertices), tuple(vert.hide for vert in obj.data.vertices),
            len(bpy.data.scenes), len(bpy.data.objects), len(bpy.data.meshes))

before = user_context()

def uv(action, old=None, **args):
    if old is not None:
        args.update(expected_mesh_revision=old["mesh_revision"], expected_session_id=session, operation_id=uuid.uuid4().hex)
    return dispatch("manage_uv", {"action": action, "object_name": obj.name, **args}, BridgeContext())

listed = uv("list_layers")
added = uv("add_layer", listed, layer="WP8UV")
projected = uv("project", added, layer="WP8UV", method="box", scale=[0.35, 0.35], offset_uv=[0.5, 0.5])
assert projected["mesh_revision"] != added["mesh_revision"]
report = uv("analyze", layer="WP8UV")
assert report["island_count"] > 0 and report["texel_density_px_per_m"] > 0
marked = uv("mark_seams", projected, angle_limit=40)
assert all(edge.use_seam for edge in obj.data.edges)
unwrapped = uv("unwrap", marked, layer="WP8UV", method="smart_project")
assert unwrapped["mesh_revision"] != marked["mesh_revision"]
packed = uv("pack_islands", unwrapped, layer="WP8UV")
assert user_context() == before, (user_context(), before)
print("PASS: projection, analysis, seams, smart unwrap, pack and scene context preservation")


from contextlib import contextmanager
from unittest.mock import patch
from blender_chatgpt_bridge import uv_context as operator_context
from blender_chatgpt_bridge.operations import uv as implementation
from blender_chatgpt_bridge.protocol import BridgeError

original = operator_context.uv_context

@contextmanager
def failing(*args, **kwargs):
    with original(*args, **kwargs) as copied:
        assert copied != obj.data
        raise BridgeError("OPERATION_ABORTED","Injected inside the isolated edit-mode context.",status=409)
        yield copied


def assert_rolled_back(operation, code, **kwargs):
    old = uv("list_layers")
    try:
        uv(operation, old, **kwargs)
    except BridgeError as error:
        assert error.code == code and error.details["recovery"] == "rolled_back", (error.code,error.details)
    else:
        raise AssertionError("UV fault injection did not fail.")
    assert uv("list_layers") == old
    assert user_context() == before

with patch.object(operator_context,"uv_context",failing):
    assert_rolled_back("unwrap","OPERATION_ABORTED",layer="WP8UV")

initial = implementation.edit_uv

def fail_after_write(*args, **kwargs):
    initial(*args, **kwargs)
    raise BridgeError("OPERATION_ABORTED","Injected after writing UVs.",status=409)

with patch.object(implementation,"edit_uv",fail_after_write):
    assert_rolled_back("project","OPERATION_ABORTED",layer="WP8UV",method="box",scale=[.17,.23])
print("PASS: rollback after published UV write and cleanup after an exception in disposable Edit Mode")
