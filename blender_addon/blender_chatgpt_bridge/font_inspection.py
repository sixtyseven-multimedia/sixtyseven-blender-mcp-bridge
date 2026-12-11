"""Inspect a bounded standalone OpenType font before native loading."""
from __future__ import annotations

import hashlib
import struct
from dataclasses import dataclass

from .protocol import BridgeError

MAX_FONT_BYTES = 16 * 1024 * 1024
_UNSUPPORTED = {b"fvar", b"gvar", b"CFF2", b"COLR", b"CPAL", b"CBDT", b"CBLC", b"sbix", b"SVG "}


def unsupported():
    raise BridgeError("FONT_UNSUPPORTED", "Unsupported or malformed static OpenType font.", status=400)


def u16(data, offset):
    return struct.unpack_from(">H", data, offset)[0]


def u32(data, offset):
    return struct.unpack_from(">I", data, offset)[0]


@dataclass(frozen=True)
class FontInfo:
    sha256: str
    fs_type: int
    license_records: dict
    embedding_warnings: tuple[str, ...]
    outline: str
    point_budget: int

    def summary(self):
        return {"kind": "external", "sha256": self.sha256, "fs_type": self.fs_type,
                "license_metadata": self.license_records, "embedding_warnings": list(self.embedding_warnings),
                "outline": self.outline}


def _tables(data):
    count = u16(data, 4)
    if not 1 <= count <= 96 or 12 + count * 16 > len(data):
        unsupported()
    tables = {}
    ranges = []
    for index in range(count):
        tag, _, offset, length = struct.unpack_from(">4sIII", data, 12 + index * 16)
        if (tag in tables or tag in _UNSUPPORTED or offset < 12 + count * 16 or
                offset % 4 or offset + length > len(data)):
            unsupported()
        tables[tag] = memoryview(data)[offset:offset + length]
        if length:
            ranges.append((offset, offset + length))
    ranges.sort()
    if any(first[1] > second[0] for first, second in zip(ranges, ranges[1:])):
        unsupported()
    if not {b"cmap", b"head", b"hhea", b"hmtx", b"maxp", b"name", b"OS/2"}.issubset(tables):
        unsupported()
    return tables


_NAME_ENCODINGS = {0: range(7), 1: range(33), 2: range(3), 3: {0, 1, 2, 3, 4, 5, 6, 10}}


def _names(data):
    version, count, offset = struct.unpack_from(">HHH", data)
    if version not in {0, 1} or count > 4096 or not 6 + 12 * count <= offset <= len(data):
        unsupported()
    wanted = {0: "copyright", 13: "license_description", 14: "license_url"}
    chosen = {}
    for index in range(count):
        platform, encoding, lang, name, size, start = struct.unpack_from(">6H", data, 6 + 12 * index)
        if (platform not in _NAME_ENCODINGS or encoding not in _NAME_ENCODINGS[platform]
                or offset + start + size > len(data) or platform in {0, 3} and size % 2):
            unsupported()
        if name not in wanted or not size or size > 4096:
            continue
        codec = "utf-16-be" if platform in {0, 3} else "mac_roman" if (platform, encoding) == (1, 0) else None
        if codec is None:
            continue
        try:
            raw = bytes(data[offset + start:offset + start + size]).decode(codec)
        except UnicodeError:
            unsupported()
        text = " ".join(raw.split())[:1024]
        if not text or not all(c.isprintable() for c in text):
            continue
        priority = 2 if platform == 3 and lang == 0x409 else 1 if platform in {0, 3} else 0
        if name not in chosen or priority > chosen[name][0]:
            chosen[name] = (priority, text)
    return {wanted[key]: pair[1] for key, pair in chosen.items()}


def _cmap12(data, points):
    if u16(data, 2):
        unsupported()
    size = u32(data, 4)
    count = u32(data, 12)
    if count > 65536 or not 16 + count * 12 <= size <= len(data):
        unsupported()
    resolved = {}
    prior = -1
    point_index = 0
    for index in range(count):
        first, last, glyph = struct.unpack_from(">III", data, 16 + index * 12)
        if not prior < first <= last <= 0x10FFFF or glyph + last - first > 65535:
            unsupported()
        prior = last
        while point_index < len(points) and points[point_index] <= last:
            point = points[point_index]
            if point >= first:
                resolved[point] = glyph + point - first
            point_index += 1
    return resolved


def _cmap4(data, points):
    size = u16(data, 2)
    doubled = u16(data, 6)
    count = doubled // 2
    if doubled % 2 or not 1 <= count <= 8192 or not 16 + 8 * count <= size <= len(data):
        unsupported()
    start, delta, offsets = 16 + 2 * count, 16 + 4 * count, 16 + 6 * count
    resolved = {}
    prior = -1
    point_index = 0
    for index in range(count):
        end = u16(data, 14 + 2 * index)
        first = u16(data, start + 2 * index)
        if not prior < first <= end:
            unsupported()
        prior = end
        entry = offsets + 2 * index
        relative = u16(data, entry)
        if relative and (relative % 2 or entry + relative < 16 + 8 * count or
                         entry + relative + 2 * (end - first + 1) > size):
            unsupported()
        while point_index < len(points) and points[point_index] <= end:
            point = points[point_index]
            if point >= first:
                glyph = u16(data, entry + relative + (point - first) * 2) if relative else point
                resolved[point] = (glyph + u16(data, delta + 2 * index)) & 0xFFFF if glyph else 0
            point_index += 1
    if prior != 0xFFFF:
        unsupported()
    return resolved


def _coverage(data, text, glyph_count):
    version, count = struct.unpack_from(">HH", data)
    if version != 0 or not 1 <= count <= 96:
        unsupported()
    candidates = []
    for index in range(count):
        platform, encoding, offset = struct.unpack_from(">HHI", data, 4 + index * 8)
        if not 4 + count * 8 <= offset <= len(data) - 2:
            unsupported()
        fmt = u16(data, offset)
        if fmt in {4, 12} and (platform == 0 or platform == 3 and encoding in {1, 10}):
            candidates.append((fmt, platform == 3, offset))
    if not candidates:
        unsupported()
    fmt, _, offset = max(candidates)
    points = sorted({ord(char) for char in text})
    mapping = (_cmap12 if fmt == 12 else _cmap4)(data[offset:], points)
    missing = [f"U+{point:04X}" for point in points if not 0 < mapping.get(point, 0) < glyph_count]
    if missing:
        raise BridgeError("GLYPH_MISSING", "External font lacks required glyphs.", status=400,
                          details={"codepoints": missing})
    return mapping


def _check_truetype(tables, glyph_count, mapping, text):
    loc_format = struct.unpack_from(">h", tables[b"head"], 50)[0]
    if loc_format not in {0, 1} or len(tables[b"maxp"]) < 32 or u32(tables[b"maxp"], 0) != 0x10000:
        unsupported()
    if any(u16(tables[b"maxp"], offset) > limit for offset, limit in
           ((6, 4096), (8, 1024), (10, 4096), (12, 1024), (28, 64), (30, 12))):
        unsupported()
    loca, glyf = tables[b"loca"], tables[b"glyf"]
    step = (2, 4)[loc_format]
    if len(loca) != step * (glyph_count + 1):
        unsupported()
    positions = [u32(loca, i * step) if loc_format else 2 * u16(loca, i * step)
                 for i in range(glyph_count + 1)]
    if positions[-1] > len(glyf) or any(left > right for left, right in zip(positions, positions[1:])):
        unsupported()
    visiting = set()
    checked = {}

    def inspect(index, depth=0):
        if index >= glyph_count or depth > 12 or index in visiting:
            unsupported()
        if index in checked:
            return checked[index]
        outline = glyf[positions[index]:positions[index + 1]]
        if not outline:
            return 0
        if len(outline) > 65536:
            unsupported()
        contours = struct.unpack_from(">h", outline)[0]
        if contours >= 0:
            end = 10 + 2 * contours
            if len(outline) < end + 2 or contours > 1024 or end + 2 + u16(outline, end) > len(outline):
                unsupported()
            capacity = u16(outline, end - 2) + 1 if contours else 0
        elif contours == -1:
            visiting.add(index)
            capacity = 0
            offset = 10
            count = 0
            while True:
                flags, component = struct.unpack_from(">HH", outline, offset)
                offset += 4 + (4 if flags & 1 else 2)
                offset += 8 if flags & 128 else 4 if flags & 64 else 2 if flags & 8 else 0
                count += 1
                if count > 64 or offset > len(outline):
                    unsupported()
                capacity += inspect(component, depth + 1)
                if capacity > 4096:
                    unsupported()
                if not flags & 32:
                    break
            if flags & 256 and offset + 2 + u16(outline, offset) > len(outline):
                unsupported()
            visiting.remove(index)
        else:
            unsupported()
        if capacity > 4096:
            unsupported()
        checked[index] = capacity
        return capacity

    size = sum(inspect(mapping[ord(char)]) for char in text)
    if size > 16384:
        unsupported()
    return size



def _cff_index(data, start, max_items=65535):
    count = u16(data, start)
    if count > max_items:
        unsupported()
    if not count:
        return [], start + 2
    width = data[start + 2]
    base = start + 3 + (count + 1) * width
    if width not in {1, 2, 3, 4} or base > len(data):
        unsupported()
    positions = [int.from_bytes(data[start + 3 + index * width:start + 3 + (index + 1) * width], "big")
                 for index in range(count + 1)]
    if (positions[0] != 1 or base + positions[-1] - 1 > len(data) or
            any(a > b for a, b in zip(positions, positions[1:]))):
        unsupported()
    return [data[base + a - 1:base + b - 1] for a, b in zip(positions, positions[1:])], base + positions[-1] - 1


def _cff_dictionary(data):
    entries = {}
    args = []
    position = 0
    while position < len(data):
        token = data[position]
        position += 1
        if token <= 21:
            key = token
            if token == 12:
                key = (12, data[position])
                position += 1
            if key in entries:
                unsupported()
            entries[key] = args
            args = []
        elif token == 28:
            args.append(struct.unpack_from(">h", data, position)[0])
            position += 2
        elif token == 29:
            args.append(struct.unpack_from(">i", data, position)[0])
            position += 4
        elif token == 30:
            while True:
                byte = data[position]
                position += 1
                if byte >> 4 == 15 or byte & 15 == 15:
                    break
            args.append(None)
        elif 32 <= token <= 246:
            args.append(token - 139)
        elif 247 <= token <= 254:
            value = (token - (247 if token <= 250 else 251)) * 256 + data[position] + 108
            args.append(value if token <= 250 else -value)
            position += 1
        else:
            unsupported()
        if len(args) > 48:
            unsupported()
    if args:
        unsupported()
    return entries


def _subroutine_budget(subroutines):
    if any(len(part) > 4096 for part in subroutines) or sum(map(len, subroutines)) > 262144:
        unsupported()


def _check_cff(data, glyph_count, mapping, text):
    if len(data) < 4 or len(data) > 4 * 1024 * 1024 or data[0] != 1 or not 4 <= data[2] <= len(data):
        unsupported()
    names, offset = _cff_index(data, data[2], 1)
    dictionaries, offset = _cff_index(data, offset, 1)
    if len(names) != 1 or len(dictionaries) != 1 or len(dictionaries[0]) > 4096:
        unsupported()
    _, offset = _cff_index(data, offset, 8192)
    subroutines, _ = _cff_index(data, offset, 8192)
    _subroutine_budget(subroutines)
    top = _cff_dictionary(dictionaries[0])
    if (12, 30) in top:  # CID-keyed fonts require separate FDArray validation.
        unsupported()
    (charstrings_offset,) = top.get(17, (None,))
    if type(charstrings_offset) is not int or charstrings_offset < offset:
        unsupported()
    charstrings, _ = _cff_index(data, charstrings_offset)
    if len(charstrings) != glyph_count or any(len(part) > 4096 for part in charstrings):
        unsupported()
    if 18 in top:
        private_size, private_offset = top[18]
        if (type(private_size) is not int or type(private_offset) is not int or
                not 0 <= private_size <= 4096 or not offset <= private_offset <= len(data) - private_size):
            unsupported()
        private = _cff_dictionary(data[private_offset:private_offset + private_size])
        if 19 in private:
            (relative,) = private[19]
            if type(relative) is not int or relative < private_size:
                unsupported()
            local, _ = _cff_index(data, private_offset + relative, 8192)
            _subroutine_budget(local)
    points = sum(max(144, len(charstrings[mapping[ord(char)]])) for char in text)
    if points > 16384:
        unsupported()
    return points


def inspect_font(data, text, suffix):
    if len(data) > MAX_FONT_BYTES or len(data) < 12:
        unsupported()
    signature = bytes(data[:4])
    if (signature, suffix.lower()) not in {(b"\x00\x01\x00\x00", ".ttf"), (b"OTTO", ".otf")}:
        unsupported()
    try:
        tables = _tables(data)
        flags = u16(tables[b"OS/2"], 8)
        if flags & 0x0002 or flags & 0x0200:
            raise BridgeError("FONT_LICENSE_RESTRICTED", "Font does not permit the required outline embedding.", status=400)
        if len(tables[b"head"]) < 54 or u32(tables[b"head"], 12) != 0x5F0F3CF5:
            unsupported()
        glyph_count = u16(tables[b"maxp"], 4)
        metrics = u16(tables[b"hhea"], 34)
        if not 1 <= metrics <= glyph_count or len(tables[b"hmtx"]) < 4 * metrics + 2 * (glyph_count - metrics):
            unsupported()
        coverage = _coverage(tables[b"cmap"], text, glyph_count)
        if signature == b"OTTO":
            point_budget = _check_cff(tables[b"CFF "], glyph_count, coverage, text)
            outline = "cff"
        else:
            point_budget = _check_truetype(tables, glyph_count, coverage, text)
            outline = "truetype"
        names = _names(tables[b"name"])
    except (struct.error, IndexError, KeyError, ValueError):
        unsupported()
    warnings = []
    if flags & 4:
        warnings.append("preview_and_print_embedding")
    if flags & 8:
        warnings.append("editable_embedding")
    if flags & 256:
        warnings.append("no_subsetting")
    if "license_description" not in names:
        warnings.append("license_description_missing")
    return FontInfo(hashlib.sha256(data).hexdigest(), flags, names, tuple(warnings), outline, point_budget)
