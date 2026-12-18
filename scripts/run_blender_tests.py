#!/usr/bin/env python3
from __future__ import annotations

import argparse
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
    parser = argparse.ArgumentParser(description="Run Blender runtime regression suites")
    parser.add_argument("--suite", choices=("all", "typography"), default="all")
    parser.add_argument("--require-font-fixtures", action="store_true")
    options = parser.parse_args()
    blender = find_blender()
    if blender is None:
        print(
            "Blender executable not found. Set BLENDER_BIN or run manually: "
            "blender --background --factory-startup --python blender_tests/smoke_test.py"
        )
        return 1
    tests = (
        "blender_tests/file_scene_test.py",
        "blender_tests/scene_controls_test.py",
        "blender_tests/append_test.py",
        "blender_tests/scene_scope_test.py",
        "blender_tests/save_copy_race_test.py",
        "blender_tests/scene_scope_indirect_test.py",
        "blender_tests/export_cancel_test.py",
        "blender_tests/h12_poll.py",
        "blender_tests/h12_evaluated_bake.py",
        "blender_tests/h12_recovery.py",
        "blender_tests/h12_source.py",
        "blender_tests/h12_bake.py",
        "blender_tests/h12_export.py",
        "blender_tests/h12_cleanup.py",
        "blender_tests/h12_glb.py",
        "blender_tests/h11_visibility.py",
        "blender_tests/h11_regression.py",
        "blender_tests/h11_general.py",
        "blender_tests/h11_test.py",
        "blender_tests/smoke_test.py",
        "blender_tests/mesh_form_test.py",
        "blender_tests/scale_limits_test.py",
        "blender_tests/measure_vectors.py",
        "blender_tests/geometry_checks_test.py",
        "scripts/test_curve_runtime.py",
        "scripts/test_form_runtime.py",
        "tests/python/blender_material_inspection_runtime.py",
        "tests/python/blender_material_write_runtime.py",
        "scripts/test_shader_runtime.py",
        "tests/python/blender_primitive_mode_runtime.py",
        "blender_tests/h8_core_test.py",
        "blender_tests/h8_loft_test.py",
        "blender_tests/h8_solid_test.py",
        "blender_tests/h8_sweep_test.py",
        "blender_tests/h8_organize_test.py",
        "blender_tests/h8_modifier_test.py",
        "blender_tests/h8_transform_test.py",
        "blender_tests/h8_manage_test.py",
        "blender_tests/h8_mesh_bevel_test.py",
        "blender_tests/h8_tag_test.py",
        "blender_tests/h8_deform_test.py",
        "blender_tests/h8_construct_test.py",
        "blender_tests/h8_cleanup_test.py",
        "blender_tests/h9_graph_patch_test.py",
        "blender_tests/h9_material_lifecycle_test.py",
        "blender_tests/h9_material_slots_test.py",
        "blender_tests/h9_images_test.py",
        "blender_tests/h9_uv_test.py",
        "blender_tests/h9_library_test.py",
        "blender_tests/localized_materials_test.py",
        "blender_tests/h9_material_preview_test.py",
        "blender_tests/h9_render_configuration_test.py",
        "blender_tests/set_world_test.py",
        "blender_tests/h9_practical_materials_test.py",
        "blender_tests/h9_p12_test.py",
        "blender_tests/h91_texture_test.py",
        "blender_tests/h91_views_test.py",
        "blender_tests/h91_scale_test.py",
        "blender_tests/h9_p13_test.py",
        "blender_tests/typography_test.py",
        "blender_tests/typography_guards_test.py",
        "scripts/h10_smoke.py",
        "scripts/h10_grid_test.py",
        "scripts/h10_delta.py",
    )

    if options.suite == "typography":
        tests = tuple(test for test in tests if "/typography_" in test)
    fixtures = os.environ.get("BRIDGE_TEST_FONTS", "").strip()
    if fixtures:
        if any(not entry or not Path(entry).is_file() or Path(entry).suffix.lower() not in {".ttf", ".otf"}
               for entry in fixtures.split(os.pathsep)):
            parser.error("BRIDGE_TEST_FONTS must list existing TTF/OTF files")
    elif options.require_font_fixtures:
        parser.error("--require-font-fixtures requires BRIDGE_TEST_FONTS")

    if fixtures:
        tests += ("blender_tests/typography_fonts_test.py",)
    else:
        print("SKIP: optional font fixtures (set BRIDGE_TEST_FONTS)", flush=True)

    for test in tests:
        print(f"START: {test}", flush=True)
        result = subprocess.call(
        [
            blender,
            "--background",
            "--gpu-backend", "opengl",
            "--factory-startup", "--disable-autoexec",
            "--python-exit-code", "1",
            "--python-expr", "if not __debug__: raise RuntimeError('Assertions disabled')",
            "--python",
            str(ROOT / test),
        ],
        cwd=ROOT,
        )
        if result:
            print(f"FAIL: {test} (exit code {result})", flush=True)
            return result

        print(f"PASS: {test}", flush=True)

    print(f"PASS: {len(tests)}/{len(tests)} Blender runtime suites", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
