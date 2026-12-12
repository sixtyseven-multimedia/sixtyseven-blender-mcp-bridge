"""Validate texture import without using a persistent scene or project."""
import struct
import sys
import tempfile
import zlib
from pathlib import Path
import bpy

assert bpy.app.background and not bpy.data.filepath
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "blender_addon"))
from blender_chatgpt_bridge.dispatcher import BridgeContext, dispatch
from blender_chatgpt_bridge.protocol import BridgeError

def chunk(typ, data):
    return struct.pack(">I", len(data)) + typ + data + struct.pack(">I", zlib.crc32(typ + data))

def png(width=1):
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, 1, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(b"\x00\xff\x00\x00")) + chunk(b"IEND", b""))

with tempfile.TemporaryDirectory() as work:
    root = Path(work)
    textures = root / "textures"
    textures.mkdir()
    context = BridgeContext(project_root=work)

    def image(action, **args):
        return dispatch("manage_images", {"action": action, **args}, context)

    (textures / "red.png").write_bytes(png())
    imported = image("import_file", relative_path="textures/red.png")
    assert imported["width"] == 1 and imported["packed"] and not imported["reused"]
    loaded = bpy.data.images[imported["image_name"]]
    assert loaded.pixels[:][0] == 1.0, loaded.pixels[:]
    reused = image("import_file", relative_path="textures/red.png", role="normal")
    assert reused["reused"] and reused["warnings"] == ["ROLE_CONFLICT"]
    assert not loaded.filepath_raw
    (textures / "red.png").write_bytes(png(8193))
    loaded.reload()
    assert loaded.size[:] == (1, 1) and loaded.pixels[:][0] == 1.0
    assert image("pack", image_name=loaded.name)["packed"]
    assert image("remove", image_name=loaded.name)["removed"]
    assert image("create_generated", image_name="Grid", width=16, height=16, kind="checker")["width"] == 16

    (textures / "size.png").write_bytes(png(8193))
    (textures / "magic.jpg").write_bytes(png())
    for bad_path, code in (("textures/../red.png", "PATH_OUTSIDE_PROJECT_ROOT"),
                           ("textures/size.png", "BUDGET_EXCEEDED"),
                           ("textures/magic.jpg", "VALIDATION_ERROR")):
        try:
            image("import_file", relative_path=bad_path)
        except BridgeError as error:
            assert error.code == code, (error.code, error.details)
        else:
            raise AssertionError(f"Unexpectedly imported {bad_path}")
print("PASS: PNG bytes, managed reuse, role warning, packing, checker, traversal, magic and dimension budget")


with tempfile.TemporaryDirectory() as work, tempfile.TemporaryDirectory() as outside:
    root = Path(work)
    textures = root/"textures"
    textures.mkdir()
    context = BridgeContext(project_root=work)
    source = bpy.data.images.new("Codec Source",width=4,height=4)
    source.generated_color = (0.25,0.5,0.75,1)
    scene = bpy.context.scene
    original = scene.render.image_settings.file_format
    try:
        for ext, codec in (("jpg","JPEG"),("exr","OPEN_EXR")):
            scene.render.image_settings.file_format = codec
            source.save_render(filepath=str(textures/f"codec.{ext}"),scene=scene)
    finally:
        scene.render.image_settings.file_format = original
    (textures/"codec.hdr").write_bytes(b"#?RADIANCE\nFORMAT=32-bit_rle_rgbe\n\n-Y 1 +X 1\n" + bytes([128,128,128,129]))
    for ext, expected in (("jpg",(4,4)),("exr",(4,4)),("hdr",(1,1))):
        result = dispatch("manage_images",{"action":"import_file","relative_path":f"textures/codec.{ext}"},context)
        assert (result["width"],result["height"]) == expected,(ext,result)
    exterior = Path(outside)/"outside.png"
    exterior.write_bytes(png())
    link = textures/"escape"
    if sys.platform == "win32":
        import subprocess
        command = "New-Item -ItemType Junction -Path $args[0] -Target $args[1] | Out-Null"
        subprocess.run(["powershell.exe","-NoProfile","-Command","& {"+command+"}",str(link),outside],
                       check=True,capture_output=True)
    else:
        link.symlink_to(outside,target_is_directory=True)
    try:
        scanned = dispatch("manage_images", {"action":"scan"}, context)
        assert {"relative_path":"textures/escape","reason":"PATH_OUTSIDE_PROJECT_ROOT"} in scanned["skipped"]
        assert not any(item["relative_path"].startswith("textures/escape/") for item in scanned["files"])
        dispatch("manage_images",{"action":"import_file","relative_path":"textures/escape/outside.png"},context)
    except BridgeError as error:
        assert error.code == "PATH_OUTSIDE_PROJECT_ROOT", (error.code,error.details)
    else:
        raise AssertionError("Texture resolver accepted a directory link escaping the project.")
    finally:
        link.rmdir() if sys.platform == "win32" else link.unlink()
print("PASS: Blender decodes validated JPEG, EXR and HDR snapshots; directory link escape refused")
