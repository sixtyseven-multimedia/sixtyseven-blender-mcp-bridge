from __future__ import annotations

import base64
import time
from contextlib import nullcontext
from pathlib import Path
from typing import Any

from .. import budgets
from ..protocol import MAX_PREVIEW_BYTES, BridgeError
from .preview_stats import neutral, measure
from .preview_views import modeling_scene
from .material_preview import material_scene, statistics


def _bpy() -> Any:
    import bpy

    return bpy


def _camera(name: str | None) -> Any:
    bpy = _bpy()
    if name:
        obj = bpy.context.scene.objects.get(name)
        if obj is None or obj.type != "CAMERA":
            raise BridgeError("CAMERA_NOT_FOUND", f"Camera not found: {name}", status=409)
        return obj
    if bpy.context.scene.camera is None:
        raise BridgeError("CAMERA_NOT_FOUND", "No active camera is configured.", status=409)
    return bpy.context.scene.camera


def _snapshot(scene: Any) -> dict[str, Any]:
    render = scene.render
    image_settings = render.image_settings
    return {
        "resolution_x": render.resolution_x,
        "resolution_y": render.resolution_y,
        "resolution_percentage": render.resolution_percentage,
        "filepath": render.filepath,
        "film_transparent": render.film_transparent,
        "file_format": image_settings.file_format,
        "quality": image_settings.quality,
        "camera": scene.camera,
        "engine": render.engine,
        "eevee_samples": getattr(getattr(scene, "eevee", None), "taa_render_samples", None),
        "cycles_samples": getattr(getattr(scene, "cycles", None), "samples", None),
    }


def _restore(scene: Any, snapshot: dict[str, Any]) -> None:
    render = scene.render
    image_settings = render.image_settings
    render.resolution_x = snapshot["resolution_x"]
    render.resolution_y = snapshot["resolution_y"]
    render.resolution_percentage = snapshot["resolution_percentage"]
    render.filepath = snapshot["filepath"]
    render.film_transparent = snapshot["film_transparent"]
    image_settings.file_format = snapshot["file_format"]
    image_settings.quality = snapshot["quality"]
    scene.camera = snapshot["camera"]
    if snapshot["eevee_samples"] is not None:
        scene.eevee.taa_render_samples = snapshot["eevee_samples"]
    if snapshot["cycles_samples"] is not None and hasattr(scene, "cycles"):
        scene.cycles.samples = snapshot["cycles_samples"]


def _cleanup_stale(temp_dir: Path) -> None:
    now = time.time()
    for path in temp_dir.glob("preview-*"):
        try:
            if now - path.stat().st_mtime > 3600:
                path.unlink(missing_ok=True)
        except OSError:
            pass


def render_preview(args: dict[str, Any], context: Any) -> dict[str, Any]:
    bpy = _bpy()
    mode = args.get("view_mode", "scene")
    if "frames" in args:
        from .animation import restore_time
        with restore_time(bpy.context.scene):
            return _sheet(bpy, args, context)
    if "views" in args:
        return _sheet(bpy, args, context)
    if mode == "lighting":
        with neutral(bpy) as scene:
            return _render(args, context, scene, _camera(args.get("camera_name")))
    if mode == "material":
        with material_scene(bpy, args) as (scene, camera):
            return _render(args, context, scene, camera)
    info = {"evaluated": [], "modifier_count": 0} if mode != "scene" else {}
    view_context = (
        nullcontext((bpy.context.scene, _camera(args.get("camera_name"))))
        if mode == "scene" else modeling_scene(bpy, mode, args.get("view", "iso"), args.get("focus_names"), args["samples"],
                                               args.get("evaluate_modifiers", True), info, args)
    )
    if args.get("view") == "custom":
        info["cells"] = [_cell(args, "custom")]
    with view_context as (scene, camera):
        return {**_render(args, context, scene, camera), **info}


def _render(args: dict[str, Any], context: Any, scene: Any, camera: Any) -> dict[str, Any]:
    bpy = _bpy()
    temp_dir = Path(context.temp_dir or Path.home() / ".cache" / "blender-mcp-bridge")
    temp_dir.mkdir(parents=True, exist_ok=True)
    _cleanup_stale(temp_dir)
    suffix = ".jpg" if args["format"] == "jpeg" else ".png"
    target = temp_dir / f"preview-{time.time_ns()}{suffix}"
    snapshot = _snapshot(scene)
    started = time.monotonic()
    effects = [(e,e.enable_for_render) for e in getattr(scene,"compositor_effects",[])
               if e.node_group and e.node_group.get("h10_role") == "glare" and e.node_group.get("bridge_h10")]
    try:
        for effect,_ in effects:
            effect.enable_for_render = effect.enable_for_preview
        scene.camera = camera
        scene.render.resolution_x = args["width"]
        scene.render.resolution_y = args["height"]
        scene.render.resolution_percentage = 100
        scene.render.filepath = str(target)
        scene.render.film_transparent = args.get("transparent_background", False)
        scene.render.image_settings.file_format = "JPEG" if args["format"] == "jpeg" else "PNG"
        scene.render.image_settings.quality = args["quality"]
        if hasattr(scene, "eevee"):
            scene.eevee.taa_render_samples = args["samples"]
        if hasattr(scene, "cycles"):
            scene.cycles.samples = args["samples"]
        budgets.render_budget(scene)
        budgets.check()
        bpy.ops.render.render(scene=scene.name, write_still=True)
        budgets.check()
        if not target.exists():
            raise BridgeError("RENDER_FAILED", "Preview file was not produced.", status=500)
        data = target.read_bytes()
        if "max_bytes" in args:
            budget = args["max_bytes"]
            if len(data) > budget:
                image = bpy.data.images.get("Render Result")
                if image is None:
                    raise BridgeError("RENDER_FAILED", "Preview render result is unavailable.", status=500)
                for quality in (70, 55, 40, 30):
                    if quality >= args["quality"]:
                        continue
                    scene.render.image_settings.quality = quality
                    image.save_render(filepath=str(target), scene=scene)
                    data = target.read_bytes()
                    if len(data) <= budget:
                        break
            if len(data) > budget:
                raise BridgeError("BUDGET_EXCEEDED", "Preview exceeds the UI byte budget.", status=409)
        elif len(data) > MAX_PREVIEW_BYTES and args["format"] == "jpeg":
            image = bpy.data.images.get("Render Result")
            if image is None:
                raise BridgeError("RENDER_FAILED", "Preview render result is unavailable.", status=500)
            for quality in (70, 55, 40, 30):
                # Re-encode the finished render; never run the renderer again (audit R04).
                scene.render.image_settings.quality = quality
                image.save_render(filepath=str(target), scene=scene)
                data = target.read_bytes()
                if len(data) <= MAX_PREVIEW_BYTES:
                    break
        if len(data) > MAX_PREVIEW_BYTES:
            raise BridgeError("RENDER_FAILED", "Preview image exceeded the 4 MB output limit.", status=500)
        mime_type = "image/jpeg" if args["format"] == "jpeg" else "image/png"
        return {
            **({"stats": measure(bpy,target,args.get("rois", []))} if args.get("stats") else {}),
            "mime_type": mime_type,
            "width": args["width"],
            "height": args["height"],
            "byte_size": len(data),
            "render_duration_ms": int((time.monotonic() - started) * 1000),
            "camera_name": camera.name,
            "image_base64": base64.b64encode(data).decode("ascii"),
            **({"statistics": statistics(bpy, target, args)}
               if args.get("view_mode") == "material" and "max_bytes" not in args else {}),
        }
    except BridgeError:
        raise
    except Exception as exc:
        raise BridgeError("RENDER_FAILED", "Preview render failed.", status=500, details={"type": type(exc).__name__}) from exc
    finally:
        try:
            try:
                for effect,enabled in effects:
                    effect.enable_for_render = enabled
            finally:
                _restore(scene, snapshot)
        finally:
            try:
                target.unlink(missing_ok=True)
            except OSError:
                pass


def _cell(args, view):
    return {"view": view, **({k: args[k] for k in ("azimuth_deg","elevation_deg")} if view == "custom" else {})}


def _label(pixels, frame):
    # Three columns per digit, high row first. Blender buffers start at bottom left.
    digits = ("75557","26227","71747","71717","55711","74717","74757","71111","75757","75717")
    scale = min(4, pixels.shape[1]//18, pixels.shape[0]//8)
    if not scale:
        raise BridgeError("BUDGET_EXCEEDED", "Increase contact sheet resolution.")
    pixels[:7*scale, :(4*len(str(frame))+1)*scale, :3] = 0
    for i, digit in enumerate(str(frame)):
        for y, row in enumerate(reversed(digits[int(digit)]), 1):
            for x in range(3):
                if int(row) & (4 >> x):
                    col = scale*(1+x+4*i)
                    pixels[y*scale:(y+1)*scale, col:col+scale, :3] = 1


def _sheet(bpy, args, context):
    """Render cells sequentially. The requested size and byte budget cover the whole sheet."""
    import numpy as np
    from tempfile import TemporaryDirectory
    started = time.monotonic()
    frames = args.get("frames")
    views = [args.get("view", "camera")]*len(frames) if frames else args["views"]
    width, height = args["width"], args["height"]
    cols = (1 if len(views) == 1 else 2 if len(views) <= 4 or width < height else 3 if len(views) <= 6 else 4)
    rows = (len(views) + cols - 1) // cols
    w, h = width // cols, height // rows
    pixels = np.zeros((height, width, 4), dtype=np.float32)
    pixels[:, :, 3] = 1
    warnings = set()
    sheet = bpy.data.images.new("Bridge contact sheet", width=width, height=height, alpha=True, float_buffer=True)
    scene = None
    try:
        scene = bpy.data.scenes.new("Bridge sheet encoding")
        # PNG cells already contain display-encoded RGB. Preserve their bytes.
        scene.view_settings.view_transform = "Raw"
        scene.render.dither_intensity = 0
        jpeg = args["format"] == "jpeg"
        scene.render.image_settings.file_format = "JPEG" if jpeg else "PNG"
        with TemporaryDirectory(dir=context.temp_dir) as directory:
            target = Path(directory) / "cell.png"
            for i, view in enumerate(views):
                budgets.check()
                cell = {k:v for k,v in args.items() if k not in {"views","frames","max_bytes","stats","rois"}}
                cell.update(view=view, width=w, height=h, format="png", _sheet_cell=True)
                if frames:
                    bpy.context.scene.frame_set(frames[i])
                result = render_preview(cell, context)
                warnings.update(result.get("warnings", []))
                target.write_bytes(base64.b64decode(result["image_base64"]))
                image = bpy.data.images.load(str(target), check_existing=False)
                try:
                    values = np.empty(w*h*4, dtype=np.float32)
                    image.pixels.foreach_get(values)
                    x, y = (i%cols)*w, height-(i//cols+1)*h
                    pixels[y:y+h, x:x+w] = values.reshape(h,w,4)
                    if frames:
                        _label(pixels[y:y+h, x:x+w], frames[i])
                finally:
                    bpy.data.images.remove(image)
            sheet.pixels.foreach_set(pixels.ravel())
            sheet.update()
            target = Path(directory) / ("sheet.jpg" if jpeg else "sheet.png")
            limit = args.get("max_bytes", MAX_PREVIEW_BYTES)
            for quality in [args["quality"]] + [q for q in (70,55,40,30) if jpeg and q < args["quality"]]:
                budgets.check()
                scene.render.image_settings.quality = quality
                sheet.save_render(filepath=str(target), scene=scene)
                data = target.read_bytes()
                if len(data) <= limit:
                    break
            else:
                raise BridgeError("BUDGET_EXCEEDED", "Contact sheet exceeds preview budget.", status=409)
            return dict(width=width, height=height, byte_size=len(data), image_base64=base64.b64encode(data).decode("ascii"),
                        mime_type="image/jpeg" if jpeg else "image/png", cells=[dict(_cell(args,v), frame=frames[i]) if frames else _cell(args,v) for i,v in enumerate(views)],
                        render_duration_ms=int((time.monotonic()-started)*1000), warnings=sorted(warnings),
                        section_uncapped="SECTION_UNCAPPED" in warnings, camera_name="Contact sheet",
                        evaluation_mode=result.get("evaluation_mode", "scene"),
                        **({"stats":measure(bpy,target,args.get("rois",[]))} if args.get("stats") else {}))
    finally:
        if scene is not None:
            bpy.data.scenes.remove(scene)
        bpy.data.images.remove(sheet)
