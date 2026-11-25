#!/usr/bin/env python3
from __future__ import annotations

import shutil
import subprocess
import sys
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def find_blender() -> str | None:
    override = os.environ.get("BLENDER_BIN")
    if override:
        return override

    blender = shutil.which("blender")
    if blender is not None:
        return blender

    for candidate in (
        "/Applications/Blender.app/Contents/MacOS/Blender",
        str(Path.home() / "Applications/Blender.app/Contents/MacOS/Blender"),
    ):
        if Path(candidate).is_file():
            return candidate

    return None


def main() -> int:
    blender = find_blender()
    if blender is None:
        print(
            "Blender executable not found. Set BLENDER_BIN or run manually: "
            "blender --background --factory-startup --python blender_tests/smoke_test.py"
        )
        return 1
    for test in ("blender_tests/smoke_test.py", "blender_tests/mesh_form_test.py", "scripts/test_curve_runtime.py", "scripts/test_form_runtime.py"):
        result = subprocess.call(
        [
            blender,
            "--background",
            "--gpu-backend", "opengl",
            "--factory-startup",
            "--python-exit-code", "1",
            "--python",
            str(ROOT / test),
        ],
        cwd=ROOT,
        )
        if result:
            return result
    return 0


if __name__ == "__main__":
    sys.exit(main())
