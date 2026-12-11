"""Import only packed font datablocks prepared by a bounded Blender child."""
import hashlib
import json
import os
from pathlib import Path
import subprocess

from .font_inspection import MAX_FONT_BYTES
from .protocol import BridgeError

FONT_WORKER_TIMEOUT = 15


def _prepare_library(binary, project, source, text, digest):
    script = Path(__file__).with_name("font_worker.py").resolve()
    request = project / "request.json"
    request.write_text(json.dumps({"file": source.name, "text": text, "digest": digest}), encoding="utf-8")
    keys = {"PATH", "SYSTEMROOT", "WINDIR", "SYSTEMDRIVE", "TMP", "TEMP", "TMPDIR", "HOME", "USERPROFILE"}
    environment = {key: value for key, value in os.environ.items() if key.upper() in keys}
    environment["BLENDER_USER_RESOURCES"] = str(project / "profile")
    library = project / "packed.blend"
    command = [binary, "--background", "--factory-startup", "--disable-autoexec", "--threads", "1",
               "--python-exit-code", "1", "--python", str(script), "--", str(request)]
    try:
        result = subprocess.run(command, cwd=project, env=environment, stdin=subprocess.DEVNULL,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                timeout=FONT_WORKER_TIMEOUT, check=False,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if (result.returncode != 0 or library.is_symlink() or
                not 0 < library.stat().st_size <= MAX_FONT_BYTES + 2 * 1024 * 1024):
            raise OSError("Unusable worker response")
    except (OSError, subprocess.TimeoutExpired) as error:
        raise BridgeError("FONT_UNSUPPORTED", "Isolated Blender font preparation failed or timed out.",
                          status=409) from error
    return library


def load_packed_font(bpy, project, snapshot, suffix, text, digest, existing=None):
    source = project / ("embedded" + suffix.lower())
    source.write_bytes(snapshot)
    library = _prepare_library(bpy.app.binary_path, project, source, text, digest)
    if existing is not None:
        return existing
    font = None
    try:
        with bpy.data.libraries.load(str(library), link=False) as (available, loaded):
            if available.fonts != ["Bridge packed font"]:
                raise RuntimeError("Unexpected worker font inventory")
            loaded.fonts = available.fonts
        font, = loaded.fonts
        if (font is None or font.packed_file is None
                or hashlib.sha256(font.packed_file.data).hexdigest() != digest):
            raise RuntimeError("Unexpected packed font")
        font.filepath = "//fonts/embedded-" + digest[:24] + suffix.lower()
        font.use_fake_user = False
        font["_bridge_font_sha256"] = digest
        return font
    except Exception as error:
        if font is not None:
            bpy.data.fonts.remove(font)
        raise BridgeError("FONT_UNSUPPORTED", "The isolated packed font could not be verified.", status=409) from error
