# geometry.py
#
# Copyright 2026 Matthew Samson
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Pure geometry helpers shared by the document model and the canvas."""

import math

# Handle names for the crop rectangle, as (dx, dy) edge flags.
# -1 means the left/top edge moves, 1 the right/bottom edge, 0 neither.
CROP_HANDLES = {
    'nw': (-1, -1), 'n': (0, -1), 'ne': (1, -1),
    'w': (-1, 0), 'e': (1, 0),
    'sw': (-1, 1), 's': (0, 1), 'se': (1, 1),
}


def normalize_rect(x1, y1, x2, y2):
    """Return (x, y, w, h) with a non-negative width and height."""
    x = min(x1, x2)
    y = min(y1, y2)
    return (x, y, abs(x2 - x1), abs(y2 - y1))


def clamp_rect(rect, width, height):
    """Clip a rectangle to the image and snap it to whole pixels.

    Returns (x, y, w, h) as ints, or None if nothing of it is left.
    """
    x, y, w, h = rect
    x1 = max(0, int(math.floor(x)))
    y1 = max(0, int(math.floor(y)))
    x2 = min(width, int(math.ceil(x + w)))
    y2 = min(height, int(math.ceil(y + h)))
    if x2 - x1 < 1 or y2 - y1 < 1:
        return None
    return (x1, y1, x2 - x1, y2 - y1)


def fit_scale(img_w, img_h, avail_w, avail_h, max_scale=1.0):
    """Scale that fits an image inside the available area, never enlarging
    it past max_scale."""
    if img_w <= 0 or img_h <= 0 or avail_w <= 0 or avail_h <= 0:
        return 1.0
    return min(avail_w / img_w, avail_h / img_h, max_scale)


def rotate_point_cw(x, y, old_height):
    """Where a point lands after the image turns 90 degrees clockwise."""
    return (old_height - y, x)


def rotate_point_ccw(x, y, old_width):
    """Where a point lands after the image turns 90 degrees anticlockwise."""
    return (y, old_width - x)


def rotate_point(x, y, clockwise, old_width, old_height):
    """Where a point lands after the image turns 90 degrees either way."""
    if clockwise:
        return rotate_point_cw(x, y, old_height)
    return rotate_point_ccw(x, y, old_width)


def rotate_rect(rect, clockwise, old_width, old_height):
    """Where an (x, y, w, h) rectangle lands after the image turns 90
    degrees: its corners turn and width and height swap."""
    x, y, w, h = rect
    ax, ay = rotate_point(x, y, clockwise, old_width, old_height)
    bx, by = rotate_point(x + w, y + h, clockwise, old_width, old_height)
    return normalize_rect(ax, ay, bx, by)


def rects_overlap(a, b):
    """True if two (x, y, w, h) rectangles share any area."""
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    return ax < bx + bw and bx < ax + aw and ay < by + bh and by < ay + ah


def point_in_rect(px, py, rect, margin=0.0):
    x, y, w, h = rect
    return (x - margin <= px <= x + w + margin
            and y - margin <= py <= y + h + margin)


def crop_handle_at(px, py, rect, tolerance):
    """Name of the crop handle (or 'move') under a point, or None.

    Corners win over edges, edges over the inside of the rectangle.
    """
    x, y, w, h = rect
    near_l = abs(px - x) <= tolerance
    near_r = abs(px - (x + w)) <= tolerance
    near_t = abs(py - y) <= tolerance
    near_b = abs(py - (y + h)) <= tolerance
    inside_x = x - tolerance <= px <= x + w + tolerance
    inside_y = y - tolerance <= py <= y + h + tolerance
    if not (inside_x and inside_y):
        return None
    vert = 'n' if near_t else ('s' if near_b else '')
    horiz = 'w' if near_l else ('e' if near_r else '')
    name = vert + horiz
    if name:
        return name
    if x < px < x + w and y < py < y + h:
        return 'move'
    return None


def adjust_crop(rect, handle, dx, dy, width, height, min_size=1.0):
    """Move one handle of a crop rectangle by (dx, dy) in image pixels.

    The result always stays inside the image and keeps at least min_size.
    """
    x, y, w, h = rect
    if handle == 'move':
        nx = min(max(0.0, x + dx), width - w)
        ny = min(max(0.0, y + dy), height - h)
        return (nx, ny, w, h)
    ex, ey = CROP_HANDLES[handle]
    x1, y1, x2, y2 = x, y, x + w, y + h
    if ex < 0:
        x1 = min(max(0.0, x1 + dx), x2 - min_size)
    elif ex > 0:
        x2 = max(min(float(width), x2 + dx), x1 + min_size)
    if ey < 0:
        y1 = min(max(0.0, y1 + dy), y2 - min_size)
    elif ey > 0:
        y2 = max(min(float(height), y2 + dy), y1 + min_size)
    return (x1, y1, x2 - x1, y2 - y1)
