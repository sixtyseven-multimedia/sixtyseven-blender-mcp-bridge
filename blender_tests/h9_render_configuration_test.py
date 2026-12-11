"""Exercise render configuration and rollback in an isolated factory scene."""
import sys
import uuid
from pathlib import Path
import bpy

assert bpy.app.background and not bpy.data.filepath
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "blender_addon"))
from blender_chatgpt_bridge.dispatcher import BridgeContext, dispatch
from blender_chatgpt_bridge.protocol import BridgeError

session = str(uuid.uuid4())

def configure(action, **args):
    if action == "set":
        args.update(operation_id=uuid.uuid4().hex, expected_session_id=session)
    return dispatch("configure_render", {"action": action, **args}, BridgeContext())

def rejects(revision, code, **changes):
    try:
        configure("set", expected_revision=revision, **changes)
    except BridgeError as error:
        assert error.code == code, (error.code, error.details)
    else:
        raise AssertionError("Unexpectedly accepted render configuration")

before = configure("get")
rejects(before["render_revision"], "VALIDATION_ERROR", engine="CYCLES", view_transform="Standard", look="Unknown Look")
assert configure("get") == before
updated = configure("set", expected_revision=before["render_revision"], engine="CYCLES", view_transform="ACES 2.0",
                    exposure=1.5, gamma=1.25, cycles_max_bounces=4, eevee_raytracing=True, film_transparent=True)
assert updated["changed"] and updated["settings"]["engine"] == "CYCLES"
assert updated["settings"]["view_transform"] == "ACES 2.0" and updated["settings"]["cycles_max_bounces"] == 4
assert updated["settings"]["eevee_raytracing"] and updated["settings"]["film_transparent"]
rejects(before["render_revision"], "REVISION_CONFLICT", exposure=0)
assert configure("get")["render_revision"] == updated["render_revision"]
print("PASS: Blender 5.3 render changes, ACES, exact rollback and stale revision rejection")
