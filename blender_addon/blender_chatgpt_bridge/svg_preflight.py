"""Bounded SVG geometry for the native Blender path importer."""
from __future__ import annotations

import math
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass

from .protocol import BridgeError

MAX_BYTES = 512 * 1024
MAX_SEGMENTS = 3000
MAX_PATH_CHARS = 32768
NS = "http://www.w3.org/2000/svg"
NUMBER = r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?"
TOKEN = re.compile(rf"{NUMBER}|[A-Za-z]|[\s,]+")
ARITY = dict(M=2, L=2, H=1, V=1, C=6, S=4, Q=4, T=2, A=7, Z=0)
SHAPES = {
    "path": {"d"}, "rect": {"x", "y", "width", "height", "rx", "ry"},
    "circle": {"cx", "cy", "r"}, "ellipse": {"cx", "cy", "rx", "ry"},
    "polygon": {"points"}, "polyline": {"points"}, "line": {"x1", "y1", "x2", "y2"},
}
TRANSFORMS = {"matrix": {6}, "translate": {1, 2}, "scale": {1, 2},
              "rotate": {1, 3}, "skewX": {1}, "skewY": {1}}
FILL = re.compile(r"#[a-fA-F0-9]{3}(?:[a-fA-F0-9]{3})?|[a-zA-Z]{1,24}")


@dataclass(frozen=True)
class SafeSVG:
    xml: bytes
    paths: int
    segments: int
    source_unit: str
    shape_rules: tuple[str, ...]
    geometry_scale: float
    origin_m: tuple[float, float]


def fail(code, message):
    raise BridgeError(code, message, status=400)


def value(token):
    if not re.fullmatch(NUMBER, token):
        fail("SVG_PARSE_ERROR", "Malformed SVG number.")
    number = float(token)
    if not math.isfinite(number) or abs(number) > 1e6:
        fail("SVG_TOO_COMPLEX", "SVG coordinate is outside the permitted range.")
    return number


def tokens(text):
    parts = TOKEN.findall(text)
    if "".join(parts) != text:
        fail("SVG_PARSE_ERROR", "Malformed SVG geometry.")
    return [part for part in parts if not re.fullmatch(r"[\s,]+", part)]


def path_segments(text, *, allow_grille=False):
    if len(text) > MAX_PATH_CHARS:
        fail("SVG_TOO_COMPLEX", "SVG path data is too long.")
    parts = tokens(text)
    if not parts or parts[0] not in ("M", "m"):
        fail("SVG_PARSE_ERROR", "SVG path must start with a move.")
    commands = []
    count = index = 0
    command = None
    while index < len(parts):
        if parts[index].isalpha():
            command = parts[index].upper()
            index += 1
            if command not in ARITY:
                fail("SVG_PARSE_ERROR", "Unsupported SVG path command.")
            if command == "Z":
                commands.append(command)
                count += 1
                command = None
                continue
        if command is None:
            fail("SVG_PARSE_ERROR", "SVG path command is missing.")
        commands.append(command)
        end = index + ARITY[command]
        if end > len(parts):
            fail("SVG_PARSE_ERROR", "SVG path command has missing coordinates.")
        arguments = [value(part) for part in parts[index:end]]
        if command == "A" and (min(arguments[:2]) < 0 or arguments[3:5] not in ([0, 0], [0, 1], [1, 0], [1, 1])):
            fail("SVG_PARSE_ERROR", "Invalid SVG arc.")
        # One arc can expand into as many as four cubic spans.
        count += 4 if command == "A" else 1
        index = end
        if command == "M":
            command = "L"
    if allow_grille and count > MAX_SEGMENTS:
        # Count expanded commands, including implicit repetitions. Only a
        # closed frame and up to 400 two-arc loops qualify for the extra work.
        if not re.fullmatch(r"M[HLV]{3}Z(?:MAAZ){1,400}", "".join(commands)):
            fail("SVG_TOO_COMPLEX", "SVG path or segment limit exceeded.")
    return count


def transform(text):
    if len(text) > 512:
        fail("SVG_TOO_COMPLEX", "SVG transform is too long.")
    pos = count = 0
    while pos < len(text):
        match = re.match(r"\s*,?\s*([A-Za-z]+)\s*\(([^()]*)\)\s*", text[pos:])
        if match is None:
            fail("SVG_PARSE_ERROR", "Malformed SVG transform.")
        args = [value(part) for part in tokens(match[2])]
        if len(args) not in TRANSFORMS.get(match[1], ()):
            fail("SVG_PARSE_ERROR", "Unsupported SVG transform.")
        count += 1
        if count > 8:
            fail("SVG_TOO_COMPLEX", "Too many SVG transforms.")
        pos += match.end()


def viewport(attrs, units, dpi):
    unit = units
    meters = {"mm": .001, "cm": .01, "m": 1, "px": .0254 / dpi}
    dimensions = []
    for key in ("width", "height"):
        dimension = attrs.pop(key, None)
        if dimension is None:
            dimensions.append(None)
            continue
        match = re.fullmatch(rf"({NUMBER})(mm|cm|m|px)?", dimension)
        if match is None or value(match[1]) <= 0:
            fail("SVG_PARSE_ERROR", "SVG viewport requires positive supported dimensions.")
        source = match[2] or units or "px"
        unit = unit or source
        dimensions.append(value(match[1]) * meters[units or source])
    viewport_box = attrs.pop("viewBox", None)
    if viewport_box is None:
        return units or "px", meters[units or "px"], (0.0, dimensions[1] or 0.0)
    box = [value(part) for part in tokens(viewport_box)]
    if len(box) != 4 or min(box[2:]) <= 0:
        fail("SVG_PARSE_ERROR", "SVG viewBox must have positive dimensions.")
    width, height = (dimension if dimension is not None else box[axis + 2] * meters[units or "px"]
                     for axis, dimension in enumerate(dimensions))
    # Default SVG xMidYMid meet, expressed in world meters. Keep the native
    # importer out of viewport/unit conversion by emitting no viewport attrs.
    scale = min(width / box[2], height / box[3])
    x = (width - box[2] * scale) / 2 - box[0] * scale
    y = (height + box[3] * scale) / 2 + box[1] * scale
    return unit or "px", scale, (x, y)


def preflight(data, *, units=None, dpi=96, shape_prefix=None):
    if len(data) > MAX_BYTES:
        fail("SVG_TOO_COMPLEX", "SVG exceeds the byte limit.")
    try:
        text = data.decode("utf-8-sig")
    except UnicodeError:
        fail("SVG_PARSE_ERROR", "SVG must be UTF-8.")
    if re.search(r"<!|<\?(?!xml\s)|\x00", text, re.I):
        fail("SVG_UNSAFE_CONTENT", "SVG declarations, entities and processing instructions are excluded.")
    declaration = re.match(r"\s*<\?xml\s+([^?]*)\?>", text, re.I)
    if declaration:
        encoding = re.search(r"encoding\s*=\s*['\"]([^'\"]+)", declaration[1], re.I)
        if encoding and encoding[1].lower() not in ("utf-8", "us-ascii"):
            fail("SVG_PARSE_ERROR", "SVG must declare UTF-8 or ASCII.")
    try:
        root = ET.fromstring(text)
    except ET.ParseError:
        fail("SVG_PARSE_ERROR", "Invalid SVG XML.")
    if root.tag not in ("svg", f"{{{NS}}}svg"):
        fail("SVG_PARSE_ERROR", "Expected an SVG document.")
    paths = segments = elements = 0
    shape_rules = []

    def clean(node, depth, inherited_rule, inherited_fill):
        nonlocal paths, segments, elements
        elements += 1
        if elements > 256 or depth > 8:
            fail("SVG_TOO_COMPLEX", "SVG element or nesting limit exceeded.")
        tag = node.tag.removeprefix(f"{{{NS}}}")
        if tag in {"script", "image", "use", "foreignObject", "style"}:
            fail("SVG_UNSAFE_CONTENT", "SVG active or referenced content is excluded.")
        if tag in {"title", "desc"}:
            if len(node) or node.attrib:
                fail("SVG_UNSUPPORTED_ELEMENT", "Nested SVG metadata is excluded.")
            return None
        if tag not in SHAPES and tag not in {"svg", "g"} or tag == "svg" and depth:
            fail("SVG_UNSUPPORTED_ELEMENT", "Unsupported SVG element.")
        attrs = dict(node.attrib)
        allowed = {"fill", "fill-rule", "transform", "id"} | SHAPES.get(tag, set())
        if tag == "svg":
            allowed |= {"width", "height", "viewBox"}
        for name, content in attrs.items():
            if name.lower().startswith("on") or "href" in name.lower() or re.search(r"url\s*\(|@import", content, re.I):
                fail("SVG_UNSAFE_CONTENT", "SVG external or active attributes are excluded.")
            if name not in allowed:
                fail("SVG_UNSUPPORTED_ELEMENT", "Unsupported SVG attribute.")
        attrs.pop("id", None)
        if tag == "svg" and "transform" in attrs:
            fail("SVG_UNSUPPORTED_ELEMENT", "SVG root transforms are unsupported.")
        if "transform" in attrs:
            transform(attrs["transform"])
        rule = attrs.get("fill-rule", inherited_rule)
        fill = attrs.get("fill", inherited_fill)
        if rule not in {"nonzero", "evenodd"} or FILL.fullmatch(fill) is None:
            fail("SVG_UNSUPPORTED_ELEMENT", "Unsupported SVG fill.")
        if tag in SHAPES:
            if len(node):
                fail("SVG_UNSUPPORTED_ELEMENT", "SVG shapes cannot contain nested elements.")
            paths += 1
            grille = paths == 1 and tag == "path" and rule == "evenodd" and fill != "none"
            if tag == "path":
                segments += path_segments(attrs.get("d", ""), allow_grille=grille)
            elif tag in {"polygon", "polyline"}:
                coordinates = [value(part) for part in tokens(attrs.get("points", ""))]
                if len(coordinates) < (6 if tag == "polygon" else 4) or len(coordinates) % 2:
                    fail("SVG_PARSE_ERROR", "Invalid SVG point list.")
                segments += len(coordinates) // 2
            else:
                for key in SHAPES[tag] & attrs.keys():
                    value(attrs[key])
                required = {"rect": {"width", "height"}, "circle": {"r"}, "ellipse": {"rx", "ry"}}.get(tag, set())
                if any(key not in attrs or value(attrs[key]) <= 0 for key in required):
                    fail("SVG_PARSE_ERROR", "Missing or nonpositive SVG shape dimension.")
                segments += 8
            if paths > 64 or (segments > MAX_SEGMENTS and not grille):
                fail("SVG_TOO_COMPLEX", "SVG path or segment limit exceeded.")
            if shape_prefix is not None:
                attrs["id"] = f"{shape_prefix}{paths}"
            attrs["fill-rule"] = rule
            attrs["fill"] = "none" if fill == "none" else "black"
            shape_rules.append(rule)
        if (node.text or "").strip() or any((child.tail or "").strip() for child in node):
            fail("SVG_UNSUPPORTED_ELEMENT", "SVG text content is excluded.")
        clean_node = ET.Element(tag, attrs)
        for child in node:
            checked = clean(child, depth + 1, rule, fill)
            if checked is not None:
                clean_node.append(checked)
        return clean_node

    sanitized = clean(root, 0, "nonzero", "black")
    if not paths:
        fail("SVG_EMPTY", "SVG contains no geometry.")
    source_unit, meters_per_unit, origin = viewport(sanitized.attrib, units, dpi)
    sanitized.set("xmlns", NS)
    scale = meters_per_unit * 90 / .0254
    return SafeSVG(ET.tostring(sanitized, encoding="utf-8"), paths, segments, source_unit, tuple(shape_rules), scale, origin)
