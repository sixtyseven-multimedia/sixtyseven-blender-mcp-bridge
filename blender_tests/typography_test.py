from pathlib import Path
from tempfile import TemporaryDirectory
import sys
import time

import bpy
import bmesh

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "blender_addon"))
from blender_chatgpt_bridge.dispatcher import BridgeContext, dispatch
from blender_chatgpt_bridge.protocol import BridgeError

def volume(name):
    bm = bmesh.new()
    try:
        bm.from_mesh(bpy.data.objects[name].data)
        assert bm.faces and all(edge.is_manifold for edge in bm.edges)
        return bm.calc_volume(signed=True)
    finally:
        bm.free()

def inventory():
    return tuple(len(getattr(bpy.data, name)) for name in
                 ("objects", "meshes", "curves", "fonts", "materials", "collections", "scenes"))

with TemporaryDirectory() as root:
    context = BridgeContext(project_root=root)
    folder = Path(root) / "svg"
    folder.mkdir()
    text = {"text": "Rock’n’Rolla 67", "size": .1, "extrude": .005, "bevel_depth": .001, "fit_width": .4}
    lettering = dispatch("create_text", dict(text, name="Lettering"), context)
    assert volume("Lettering") > 0
    assert abs(lettering["bounds_m"][1][0] - lettering["bounds_m"][0][0] - .4) < .003
    editable = dispatch("create_text", dict(text, name="Editable", result="curve"), context)
    dispatch("convert_to_mesh", {"name": "Editable", "new_name": "Variant", "expected_revision": editable["revision"]}, context)
    assert volume("Variant") > 0
    svg = folder / "logo.svg"
    svg.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="100mm" height="100mm" viewBox="0 0 100 100"><path fill-rule="evenodd" d="M0 0H100V100H0Z M25 25H75V75H25Z"/></svg>', encoding="utf-8")
    result = dispatch("import_svg", {"name": "Logo", "path": "svg/logo.svg", "extrude": .005, "mode": "mesh"}, context)
    print("SVG_RESULT", result)
    assert abs(volume("Logo") - .000075) < .000001
    before = inventory()
    svg.write_text('<!DOCTYPE svg [<!ENTITY x SYSTEM "file:///unavailable">]><svg>&x;</svg>', encoding="utf-8")
    try:
        dispatch("import_svg", {"name": "Unsafe", "path": "svg/logo.svg"}, context)
    except BridgeError as error:
        assert error.code == "SVG_UNSAFE_CONTENT"
    else:
        raise AssertionError("Unsafe SVG accepted")
    assert inventory() == before
    svg.write_text('<svg width="100mm" height="100mm" viewBox="0 0 100 100"><path d="M0 0H100V100H0Z M25 25H75V75H25Z"/></svg>', encoding="utf-8")
    dispatch("import_svg", {"name": "NonzeroSame", "path": "svg/logo.svg", "extrude": .005, "mode": "mesh"}, context)
    assert abs(volume("NonzeroSame") - .0001) < .000001
    svg.write_text('<svg width="100mm" height="100mm" viewBox="0 0 100 100"><path d="M0 0H100V100H0Z M25 25V75H75V25Z"/></svg>', encoding="utf-8")
    dispatch("import_svg", {"name": "NonzeroOpposite", "path": "svg/logo.svg", "extrude": .005, "mode": "mesh"}, context)
    assert abs(volume("NonzeroOpposite") - .000075) < .000001
    before = inventory()
    svg.write_text('<svg><path d="M0 0H100V100H0Z M50 50H150V150H50Z"/></svg>', encoding="utf-8")
    try:
        dispatch("import_svg", {"name": "Overlap", "path": "svg/logo.svg"}, context)
    except BridgeError as error:
        assert error.code == "SVG_UNSUPPORTED_ELEMENT"
    else:
        raise AssertionError("Overlapping nonzero contours accepted")
    assert inventory() == before
    svg.write_text('<svg><path fill="none" d="M0 0H96"/></svg>', encoding="utf-8")
    px = dispatch("import_svg", {"name": "PixelScale", "path": "svg/logo.svg"}, context)
    assert abs(px["bounds_m"][1][0] - px["bounds_m"][0][0] - .0254) < 1e-6
    from blender_chatgpt_bridge.operations import typography
    svg.write_text('<svg><rect width="100" height="100"/></svg>', encoding="utf-8")
    prior = typography._create_mesh
    def inject(*_):
        raise RuntimeError("Injected publication failure")
    typography._create_mesh = inject
    before = inventory()
    try:
        try:
            dispatch("import_svg", {"name": "Injected", "path": "svg/logo.svg", "mode": "mesh"}, context)
        except RuntimeError as error:
            assert str(error) == "Injected publication failure"
        else:
            raise AssertionError("Injected failure was not reached")
        assert inventory() == before
    finally:
        typography._create_mesh = prior
    commands = " ".join(f"L{i % 100} {i // 100}" for i in range(1499))
    svg.write_text(f'<svg xmlns="http://www.w3.org/2000/svg"><g fill="none"><path d="M0 1 {commands}"/><path d="M0 2 {commands}"/></g></svg>', encoding="utf-8")
    start = time.monotonic()
    stress = dispatch("import_svg", {"name": "Stress", "path": "svg/logo.svg", "join": False}, context)
    print("SVG_STRESS", stress["segments"], time.monotonic() - start)
print("TYPOGRAPHY_RUNTIME_OK")
