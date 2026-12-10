"""Resampling and optional closed caps for the existing ruled loft operation."""
from time import monotonic

from .protocol import BridgeError


def _reject(message, code="GEOMETRY_REJECTED"):
    raise BridgeError(code, message, status=409)


def _resample(points, count, closed, np):
    p = np.vstack((points, points[0])) if closed else points
    lengths = np.linalg.norm(np.diff(p, axis=0), axis=1)
    if np.any(lengths <= 1e-8):
        _reject("Loft profile has coincident consecutive points.")
    lengths = np.concatenate(([0.0], np.cumsum(lengths)))
    samples = np.linspace(0, lengths[-1], count, endpoint=not closed)
    return np.column_stack([np.interp(samples, lengths, p[:, axis]) for axis in range(3)])


def _cap(points, np):
    relative = points - points[0]
    normal = np.cross(relative, np.roll(relative, -1, axis=0)).sum(axis=0)
    length = float(np.linalg.norm(normal))
    if length <= 1e-10 or np.max(np.abs(relative @ (normal / length))) > 1e-5:
        _reject("Loft caps require a planar profile with positive geometric area.")
    plane = np.delete(relative, int(np.argmax(np.abs(normal))), axis=1)

    def cross(a, b, c):
        return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])

    ends = np.roll(plane, -1, axis=0)
    for i, (a, b) in enumerate(zip(plane, ends)):
        if np.linalg.norm(b - a) <= 1e-8:
            _reject("Loft cap contains a zero-length side.")
        for j in range(i + 2, len(plane)):
            if i == 0 and j == len(plane) - 1:
                continue
            c, d = plane[j], ends[j]
            if np.any(np.maximum(np.minimum(a, b), np.minimum(c, d)) > np.minimum(np.maximum(a, b), np.maximum(c, d))):
                continue
            if cross(a, b, c) * cross(a, b, d) <= 0 and cross(c, d, a) * cross(c, d, b) <= 0:
                _reject("Loft cap loops must not self-intersect or touch.")


def prepare_loft(profiles, closed, *, resample=0, align="as_given", interpolation="linear", caps=False):
    """Return local profile rows before any Blender datablock is allocated."""
    import numpy as np

    width = resample or len(profiles[0])
    divisions = 4 if interpolation == "smooth" else 1
    row_count = (len(profiles) - 1) * divisions + 1
    if width * row_count > 262_144:
        _reject("Loft exceeds the derived vertex budget.", "BUDGET_EXCEEDED")
    if align == "nearest" and (len(profiles) - 1) * width * width > 4_000_000:
        _reject("Loft exceeds the profile alignment budget.", "BUDGET_EXCEEDED")
    if caps and (not closed or not 3 <= width <= 64):
        _reject("Loft caps require closed profiles with 3 to 64 points.")
    deadline = monotonic() + 9

    def time_check():
        if monotonic() >= deadline:
            _reject("Loft preparation exceeds the time budget.", "BUDGET_EXCEEDED")

    rows = []
    for profile in profiles:
        time_check()
        points = np.asarray(profile, dtype=float)
        if resample:
            points = _resample(points, resample, closed, np)
        if align == "nearest" and rows:
            prev = rows[-1] - rows[-1].mean(axis=0)
            current = points - points.mean(axis=0)
            shifts = range(len(points)) if closed else range(1)
            best = min(shifts, key=lambda offset: float(np.square(prev - np.roll(current, offset, axis=0)).sum()))
            points = np.roll(points, best, axis=0)
            if not closed and np.square(prev - current[::-1]).sum() < np.square(prev - current).sum():
                points = points[::-1]
        rows.append(points)
    if caps:
        _cap(rows[0], np)
        _cap(rows[-1], np)
    if divisions == 1:
        return [row.tolist() for row in rows]
    result = []
    for i, (start, end) in enumerate(zip(rows, rows[1:])):
        time_check()
        previous, following = rows[max(0, i - 1)], rows[min(len(rows) - 1, i + 2)]
        for step in range(divisions):
            t = step / divisions
            segment = 0.5 * (2 * start + (-previous + end) * t
                             + (2 * previous - 5 * start + 4 * end - following) * t * t
                             + (-previous + 3 * start - 3 * end + following) * t * t * t)
            result.append(segment.tolist())
    result.append(rows[-1].tolist())
    return result
