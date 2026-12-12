"""Targeted regression checks for the H10 independent review. Factory startup only."""
from pathlib import Path
import tempfile
import sys
import warnings
from uuid import uuid4

import bpy

assert bpy.app.background and not bpy.data.filepath
sys.path.insert(0, str(Path("blender_addon").resolve()))
from blender_chatgpt_bridge.dispatcher import BridgeContext, dispatch
from blender_chatgpt_bridge.protocol import BridgeError

warnings.simplefilter("error", DeprecationWarning)
A, L = "manage_atmosphere", "manage_lighting"


def write(op, action, **args):
    revision = dispatch(op, {"action":"get"}, ctx)["revision"]
    return dispatch(op, dict(action=action, expected_revision=revision, operation_id=uuid4().hex,
                             expected_session_id=str(uuid4()), **args), ctx)


def rejected(code, op, action, **args):
    try:
        write(op, action, **args)
    except BridgeError as error:
        assert error.code == code, error
    else:
        raise AssertionError(action)


def reopen():
    path = str(Path(root)/"delta.blend")
    bpy.ops.wm.save_as_mainfile(filepath=path)
    bpy.ops.wm.open_mainfile(filepath=path, load_ui=False)


with tempfile.TemporaryDirectory() as root:
    ctx = BridgeContext(project_root=root, temp_dir=root)
    d = bpy.data
    write(A, "set_haze", density=.05)
    original = bpy.context.scene.world
    before = len(d.worlds), len(d.objects), len(d.lights)
    rejected("HAZE_KILLS_SUN", A, "set_sky", add_sun_light=True)
    rejected("HAZE_KILLS_SUN", A, "set_environment", image="image")
    assert bpy.context.scene.world == original
    assert before == (len(d.worlds), len(d.objects), len(d.lights))
    write(A, "remove")
    write(A, "set_sky", add_sun_light=True)
    rejected("HAZE_KILLS_SUN", A, "set_haze", density=.05)
    write(A, "remove")
    print("B1 OK")

    def visibility():
        return [(d.objects[n].visible_camera,d.objects[n].visible_glossy) for n in ("Cube","Light")]
    previous = visibility()
    token = write(L, "set_ray_visibility", targets=["Cube","Light"], camera=False, glossy=False)["restore_token"]
    reopen()
    assert not d.objects["Cube"].visible_camera
    write(L, "restore_ray_visibility", restore_token=token, validate_only=True)
    assert not d.objects["Cube"].visible_camera
    write(L, "restore_ray_visibility", restore_token=token)
    assert visibility() == previous, (previous,visibility())
    assert not any(key.startswith("h10_ray_") for key in bpy.context.scene.keys())
    print("B2 OK")

    spot = dispatch("create_light", dict(name="UserSpot", light_type="spot"), ctx)
    for manual in (False, True):
        write(A, "light_shafts", name="Beam", light="UserSpot", volume_factor=3, validate_only=True)
        assert d.objects["UserSpot"].data.volume_factor == 1 and "Beam" not in d.objects
        result = write(A, "light_shafts", name="Beam", light="UserSpot", volume_factor=3)
        assert d.objects["UserSpot"].data.volume_factor == 3
        reopen()
        d.objects["UserSpot"].data.volume_factor = 2
        rejected("REVISION_CONFLICT", A, "restore_light_shafts", restore_token=result["restore_token"])
        assert "Beam" in d.objects and d.objects["UserSpot"].data.volume_factor == 2
        d.objects["UserSpot"].data.volume_factor = 3
        write(A, "restore_light_shafts", restore_token=result["restore_token"], validate_only=True)
        assert d.objects["UserSpot"].data.volume_factor == 3
        if manual:
            write(A, "restore_light_shafts", restore_token=result["restore_token"])
            assert d.objects["UserSpot"].data.volume_factor == 1
            assert "Beam" in d.objects
        write(A, "local_fog_remove", name="Beam")
        assert d.objects["UserSpot"].data.volume_factor == 1
        assert d.objects["UserSpot"].data.users == 1
        rejected("FOREIGN_TARGET", A, "restore_light_shafts", restore_token=result["restore_token"])
    for case in ("edited", "shared", "deleted"):
        write(A, "light_shafts", name="Beam", light="UserSpot", volume_factor=3)
        emitter = d.objects["UserSpot"]
        if case == "edited":
            emitter.data.volume_factor = 5
        elif case == "shared":
            other = emitter.copy()
            bpy.context.scene.collection.objects.link(other)
        else:
            d.objects.remove(emitter, do_unlink=True)
            dispatch("create_light", dict(name="UserSpot", light_type="spot"), ctx)
        expected = d.objects["UserSpot"].data.volume_factor
        for dry in (True, False):
            result = write(A, "local_fog_remove", name="Beam", validate_only=dry)
            assert result["warnings"] == ["RESTORE_SKIPPED"], result
            assert ("Beam" in d.objects) == dry
            assert d.objects["UserSpot"].data.volume_factor == expected
        if case == "shared":
            d.objects.remove(other, do_unlink=True)
    print("B3 OK")

    d.objects["Cube"].modifiers.new("Bevel","BEVEL")
    r=dispatch("render_preview",dict(width=128,height=128,view_mode="solid",view="iso",
                                    evaluate_modifiers=False,focus_names=["Cube"]),ctx)
    assert r["evaluation_mode"]=="base_mesh" and "MODIFIERS_SKIPPED" in r["warnings"]
    print("B5 OK")
    token=write(L,"set_ray_visibility",targets=["Cube"],camera=False)["restore_token"]
    d.objects.remove(d.objects["Cube"],do_unlink=True)
    replacement=d.objects.new("Cube",None)
    bpy.context.scene.collection.objects.link(replacement)
    rejected("FOREIGN_TARGET", L, "restore_ray_visibility",restore_token=token)
    print("Replacement protected")
