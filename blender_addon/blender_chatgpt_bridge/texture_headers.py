"""Read-only validation of supported texture containers before handing them to Blender."""
from dataclasses import dataclass
import re
import struct

from .protocol import BridgeError

MAX_FILE_BYTES = 128 * 1024 * 1024
MAX_HEADER_BYTES = 1024 * 1024
MAX_PIXELS = 268_000_000
SUFFIXES = {".png": "PNG", ".jpg": "JPEG", ".jpeg": "JPEG", ".exr": "EXR", ".hdr": "HDR"}


@dataclass(frozen=True)
class Header:
    width: int
    height: int
    channels: int
    bits: int


def reject():
    raise BridgeError("VALIDATION_ERROR", "Malformed or unsupported texture header.", status=400)


def png(data):
    if len(data) < 33 or not data.startswith(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"):
        reject()
    width, height, bits, color, compression, filtering, interlace = struct.unpack_from(">IIBBBBB", data, 16)
    modes = {0: (1, {1, 2, 4, 8, 16}), 2: (3, {8, 16}), 3: (1, {1, 2, 4, 8}),
             4: (2, {8, 16}), 6: (4, {8, 16})}
    if color not in modes or bits not in modes[color][1] or compression or filtering or interlace not in (0, 1):
        reject()
    return Header(width, height, modes[color][0], bits)


def jpeg(data):
    if not data.startswith(b"\xff\xd8"):
        reject()
    position = 2
    while position + 4 <= len(data) and data[position] == 255:
        position += 1
        while position < len(data) and data[position] == 255:
            position += 1
        if position + 3 > len(data):
            reject()
        marker = data[position]
        length = int.from_bytes(data[position + 1:position + 3], "big")
        end = position + 1 + length
        if length < 2 or end > len(data) or marker in {0, 0xD8, 0xD9, 0xDA}:
            reject()
        if marker in {0xC0, 0xC1, 0xC2}:
            if length < 8:
                reject()
            bits, height, width, channels = struct.unpack_from(">BHHB", data, position + 3)
            if channels not in (1, 3, 4) or length != 8 + 3 * channels or bits != 8:
                reject()
            return Header(width, height, channels, bits)
        position = end
    reject()


def string_at(data, start):
    end = data.find(b"\x00", start, start + 256)
    if end < 0:
        reject()
    return data[start:end], end + 1


def exr_channels(data):
    position = 0
    channels = []
    sizes = {0: 32, 1: 16, 2: 32}
    while position < len(data):
        name, position = string_at(data, position)
        if not name:
            if position != len(data) or not channels:
                reject()
            return channels
        if position + 16 > len(data) or len(channels) == 4:
            reject()
        pixel_type, _, x_sampling, y_sampling = struct.unpack_from("<i4sii", data, position)
        if pixel_type not in sizes or x_sampling != 1 or y_sampling != 1:
            reject()
        channels.append(sizes[pixel_type])
        position += 16
    reject()


def exr(data):
    if len(data) < 9 or not data.startswith(b"\x76\x2f\x31\x01"):
        reject()
    version = int.from_bytes(data[4:8], "little")
    if version & ~0x602 or version & 255 != 2:
        reject()
    position = 8
    attributes = {}
    while position < len(data):
        name, position = string_at(data, position)
        if not name:
            break
        if name in attributes or len(attributes) == 128:
            reject()
        kind, position = string_at(data, position)
        if position + 4 > len(data):
            reject()
        length = int.from_bytes(data[position:position + 4], "little")
        position += 4
        if position + length > len(data):
            reject()
        attributes[name] = (kind, data[position:position + length])
        position += length
    else:
        reject()
    window_type, window = attributes.get(b"dataWindow", (None, b""))
    display_type, display = attributes.get(b"displayWindow", (None, b""))
    channels_type, raw_channels = attributes.get(b"channels", (None, b""))
    if window_type != b"box2i" or len(window) != 16 or display_type != b"box2i" or len(display) != 16 or channels_type != b"chlist":
        reject()
    x0, y0, x1, y1 = struct.unpack("<iiii", window)
    dx0, dy0, dx1, dy1 = struct.unpack("<iiii", display)
    if not (-16384 <= x0 <= x1 <= 16384 and -16384 <= y0 <= y1 <= 16384
            and -16384 <= dx0 <= dx1 <= 16384 and -16384 <= dy0 <= dy1 <= 16384):
        reject()
    enforce_limits(Header(dx1 - dx0 + 1, dy1 - dy0 + 1, 4, 32), True)
    channels = exr_channels(raw_channels)
    return Header(x1 - x0 + 1, y1 - y0 + 1, len(channels), max(channels))


def hdr(data):
    if not data.startswith((b"#?RADIANCE\n", b"#?RGBE\n")):
        reject()
    header, separator, body = data.partition(b"\n\n")
    if not separator or b"FORMAT=32-bit_rle_rgbe" not in header.splitlines():
        reject()
    size = re.fullmatch(rb"-Y ([1-9][0-9]{0,5}) \+X ([1-9][0-9]{0,5})", body.split(b"\n", 1)[0])
    if size is None:
        reject()
    return Header(int(size[2]), int(size[1]), 3, 32)


def enforce_limits(header, is_hdr):
    edge = 16384 if is_hdr else 8192
    if not (1 <= header.width <= edge and 1 <= header.height <= edge
            and header.width * header.height <= MAX_PIXELS):
        raise BridgeError("BUDGET_EXCEEDED", "Texture dimensions exceed the import budget.", status=409)


def inspect_header(suffix, data):
    codec = SUFFIXES.get(suffix.lower())
    if codec is None:
        reject()
    read = {"PNG": png, "JPEG": jpeg, "EXR": exr, "HDR": hdr}[codec]
    header = read(data[:MAX_HEADER_BYTES])
    enforce_limits(header, codec in {"EXR", "HDR"})
    return header
