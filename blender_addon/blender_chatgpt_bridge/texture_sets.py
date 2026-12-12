"""Bounded project texture discovery. No Blender data access."""
import os
import re
from pathlib import Path
from .path_sandbox import SafeReadResolver
from .texture_headers import MAX_HEADER_BYTES, MAX_FILE_BYTES, SUFFIXES, inspect_header
from .protocol import BridgeError

SUFFIX = re.compile(r"_(nor_gl|normal_gl|nor_dx|normal_dx|nor|normal|diff|col|color|basecolor|albedo|rough|roughness|metal|metallic|ao|disp|height|arm|orm)$", re.I)
TARGET = {"color": "Base Color", "roughness": "Roughness", "metallic": "Metallic",
          "normal": "Normal", "height": "Height"}


def classify(path):
    stem = re.sub(r"_[0-9]+k$", "", Path(path).stem, flags=re.I)
    match = SUFFIX.search(stem)
    tag = match[1].lower() if match else ""
    role = ("color" if tag in {"diff", "col", "color", "basecolor", "albedo"} else
            "roughness" if tag.startswith("rough") else "metallic" if tag.startswith("metal") else
            "normal" if tag.endswith("_gl") else "directx" if tag.endswith("_dx") else
            "normal_unknown" if tag in {"nor", "normal"} else "height" if tag in {"disp", "height"}
            else tag or "unknown")
    key = stem[:match.start()] if match else stem
    return role, (Path(path).parent / key).as_posix()


def scan(context, args, *, whole=False):
    resolver = SafeReadResolver(context.project_root)
    base = args.get("relative_path", "textures").replace("\\", "/")
    if not base.startswith("textures/") and base != "textures":
        base = "textures/" + base
    parts = base.split("/")
    if len(parts) > 4 or any(not resolver._COMPONENT.fullmatch(p) or p.endswith((" ", "."))
                             or resolver._DEVICE.fullmatch(p.split(".")[0]) for p in parts):
        raise BridgeError("PATH_OUTSIDE_PROJECT_ROOT", "Invalid textures directory.", status=400)
    files, skipped = [], []
    count = 0
    truncated = False

    def safe(directory):
        if directory.is_symlink() or getattr(directory.lstat(), "st_file_attributes", 0) & 1024:
            raise BridgeError("PATH_OUTSIDE_PROJECT_ROOT", "Directory links are not allowed.", status=400)

    def visit(directory, depth):
        nonlocal count, truncated
        safe(directory)
        with os.scandir(directory) as entries:
            for entry in entries:
                if count >= 256:
                    truncated = True
                    return
                count += 1
                path = Path(entry.path)
                rel = path.relative_to(resolver.root).as_posix()
                if (not resolver._COMPONENT.fullmatch(entry.name) or entry.name.endswith((" ", "."))
                        or resolver._DEVICE.fullmatch(entry.name.split(".")[0]) or len(rel) > 512):
                    skipped.append({"reason": "INVALID_NAME"})
                    continue
                try:
                    safe(path)
                    if entry.is_dir(follow_symlinks=False):
                        if depth < 3:
                            visit(path, depth + 1)
                        else:
                            skipped.append({"relative_path": rel, "reason": "DEPTH_LIMIT"})
                    elif path.suffix.lower() not in SUFFIXES or not entry.is_file(follow_symlinks=False):
                        skipped.append({"relative_path": rel, "reason": "UNSUPPORTED"})
                    else:
                        _, data, size = resolver.read(rel, directory="textures", suffixes=SUFFIXES,
                                                       max_bytes=MAX_FILE_BYTES, header_bytes=MAX_HEADER_BYTES)
                        header = inspect_header(path.suffix.lower(), data)
                        role, key = classify(rel)
                        files.append(dict(relative_path=rel, format=SUFFIXES[path.suffix.lower()], width=header.width,
                                          height=header.height, bytes=size, suggested_role=role, set_key=key))
                except (BridgeError, OSError) as exc:
                    skipped.append({"relative_path": rel, "reason": getattr(exc, "code", "UNAVAILABLE")})
                if truncated:
                    return

    try:
        folder = resolver.root
        for part in parts:
            folder /= part
            safe(folder)
        visit(folder, len(parts)-1)
    except FileNotFoundError as exc:
        raise BridgeError("TEXTURE_DIR_MISSING", "Texture directory missing.", status=404,
                          details={"expected_relative_path": base}) from exc
    except OSError as exc:
        raise BridgeError("VALIDATION_ERROR", "Texture directory unavailable.", status=400) from exc
    files.sort(key=lambda f: f["relative_path"])
    if whole:
        return files, truncated
    start = args.get("offset", 0)
    end = start + args.get("limit", 64)
    return dict(files=files[start:end], total=len(files), skipped=skipped, truncated=truncated or end < len(files),
                scan_incomplete=truncated, next_offset=end if end < len(files) else None)
