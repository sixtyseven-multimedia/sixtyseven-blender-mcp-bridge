from __future__ import annotations

import os
import re
from pathlib import Path

from .protocol import BridgeError


class SafePathResolver:
    def __init__(self, project_root: str | os.PathLike[str] | None):
        if not project_root:
            raise BridgeError("PROJECT_ROOT_NOT_CONFIGURED", "Project root is not configured.", status=409)
        self.root = Path(project_root).expanduser().resolve()

    def resolve_new_file(self, relative_path: str, create_directories: bool = False, suffix: str = ".blend") -> Path:
        self._validate_relative_path(relative_path, suffix)
        target = (self.root / relative_path).resolve(strict=False)
        try:
            common = os.path.commonpath([str(self.root), str(target)])
        except ValueError as exc:
            raise BridgeError("PATH_OUTSIDE_PROJECT_ROOT", "Target path is outside the project root.", status=400) from exc
        if common != str(self.root):
            raise BridgeError("PATH_OUTSIDE_PROJECT_ROOT", "Target path is outside the project root.", status=400)
        if target.exists():
            raise BridgeError("TARGET_ALREADY_EXISTS", "Target file already exists.", status=409)
        parent = target.parent
        if not parent.exists():
            if create_directories:
                parent.mkdir(parents=True, exist_ok=True)
            else:
                raise BridgeError("INVALID_REQUEST", "Target parent directory does not exist.", status=400)
        return target

    @staticmethod
    def _validate_relative_path(relative_path: str, suffix: str) -> None:
        if not isinstance(relative_path, str) or not relative_path:
            raise BridgeError("VALIDATION_ERROR", "A relative path is required.", status=400)
        if "\0" in relative_path:
            raise BridgeError("VALIDATION_ERROR", "Path contains a null byte.", status=400)
        if Path(relative_path).is_absolute() or re.match(r"^[A-Za-z]:[\\/]", relative_path):
            raise BridgeError("PATH_OUTSIDE_PROJECT_ROOT", "Absolute paths are not allowed.", status=400)
        parts = re.split(r"[\\/]+", relative_path)
        if any(part in ("", ".", "..") for part in parts):
            raise BridgeError("PATH_OUTSIDE_PROJECT_ROOT", "Path traversal is not allowed.", status=400)
        if not relative_path.lower().endswith(suffix):
            raise BridgeError("VALIDATION_ERROR", f"Path must end in {suffix}.", status=400)


class SafeReadResolver(SafePathResolver):
    """Resolve existing regular files inside a fixed project subdirectory."""

    _COMPONENT = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_. -]{0,127}", re.ASCII)
    _DEVICE = re.compile(r"CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9]", re.IGNORECASE | re.ASCII)

    def resolve(self, relative_path, *, directory, suffixes):
        if not isinstance(relative_path, str) or not 1 <= len(relative_path) <= 512:
            raise BridgeError("VALIDATION_ERROR", "A bounded relative path is required.", status=400)
        parts = re.split(r"[/\\]", relative_path)
        if parts[0] != directory or len(parts) < 2 or any(
            not self._COMPONENT.fullmatch(part) or part.endswith((".", " "))
            or self._DEVICE.fullmatch(part.split(".")[0]) for part in parts
        ):
            raise BridgeError("PATH_OUTSIDE_PROJECT_ROOT", "Path must use approved names under the project directory.", status=400)
        if Path(parts[-1]).suffix.lower() not in suffixes:
            raise BridgeError("VALIDATION_ERROR", "Unsupported file extension.", status=400)
        lexical = self.root.joinpath(*parts)
        try:
            if directory == "textures":
                entry = self.root
                for part in parts:
                    entry /= part
                    if entry.is_symlink() or getattr(entry.lstat(), "st_file_attributes", 0) & 1024:
                        raise BridgeError("PATH_OUTSIDE_PROJECT_ROOT", "Texture links are not allowed.", status=400)
            target = lexical.resolve(strict=True)
            if not target.is_relative_to(self.root / directory):
                raise BridgeError("PATH_OUTSIDE_PROJECT_ROOT", "Path exits the allowed project directory.", status=400)
            if not target.is_file() or target.suffix.lower() not in suffixes:
                raise BridgeError("VALIDATION_ERROR", "Expected a supported regular file.", status=400)
        except FileNotFoundError as error:
            if directory != "textures":
                raise BridgeError("VALIDATION_ERROR", "Project file is unavailable.", status=400) from error
            missing = not (self.root / directory).is_dir()
            raise BridgeError("TEXTURE_DIR_MISSING" if missing else "FILE_NOT_FOUND",
                              "Texture directory missing." if missing else "Texture file missing.",
                              details={"expected_relative_path": directory if missing else "/".join(parts)}, status=404) from error
        except (OSError, RuntimeError) as error:
            raise BridgeError("VALIDATION_ERROR", "Project file is unavailable.", status=400) from error
        return target


    def read(self, relative_path, *, directory, suffixes, max_bytes, header_bytes=None):
        import stat

        target = self.resolve(relative_path, directory=directory, suffixes=suffixes)
        try:
            with target.open("rb") as stream:
                info = os.fstat(stream.fileno())
                if not stat.S_ISREG(info.st_mode):
                    raise BridgeError("VALIDATION_ERROR", "Expected a supported regular file.", status=400)
                if info.st_size > max_bytes:
                    raise BridgeError("BUDGET_EXCEEDED", "Project file exceeds the byte limit.", status=409)
                actual = self._opened_path(stream.fileno())
                if actual != target or not actual.is_relative_to(self.root / directory):
                    raise BridgeError("PATH_OUTSIDE_PROJECT_ROOT", "Project file changed during open.", status=400)
                data = stream.read(header_bytes or max_bytes + 1)
                final = os.fstat(stream.fileno())
                if len(data) > max_bytes:
                    raise BridgeError("BUDGET_EXCEEDED", "Project file exceeds the byte limit.", status=409)
                if (final.st_size, final.st_mtime_ns) != (info.st_size, info.st_mtime_ns) or len(data) != min(info.st_size, header_bytes or info.st_size):
                    raise BridgeError("REVISION_CONFLICT", "Project file changed during read.", status=409)
        except OSError as error:
            raise BridgeError("VALIDATION_ERROR", "Project file is unavailable.", status=400) from error
        return (target, data, info.st_size) if header_bytes else (target, data)

    @staticmethod
    def _opened_path(fd):
        import sys

        if sys.platform == "win32":
            import ctypes
            from ctypes import wintypes
            import msvcrt

            final_path = ctypes.WinDLL("kernel32", use_last_error=True).GetFinalPathNameByHandleW
            final_path.argtypes = [wintypes.HANDLE, wintypes.LPWSTR, wintypes.DWORD, wintypes.DWORD]
            final_path.restype = wintypes.DWORD
            buffer = ctypes.create_unicode_buffer(32768)
            length = final_path(msvcrt.get_osfhandle(fd), buffer, len(buffer), 0)
            if not length or length >= len(buffer):
                raise OSError("File handle path is unavailable.")
            name = buffer.value
            if name.startswith("\\\\?\\UNC\\"):
                name = "\\\\" + name[8:]
            elif name.startswith("\\\\?\\"):
                name = name[4:]
            return Path(name)
        if sys.platform == "darwin":
            import fcntl

            return Path(os.fsdecode(fcntl.fcntl(fd, fcntl.F_GETPATH, bytes(1024)).split(b"\0", 1)[0]))
        return Path(os.readlink(f"/proc/self/fd/{fd}"))
