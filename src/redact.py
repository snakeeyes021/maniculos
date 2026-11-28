# redact.py
#
# Copyright 2026 Matthew Samson
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Pixelate and blur a rectangle of a Cairo image surface, in place.

Both filters first shrink the region to a much smaller image and build the
result only from that small image, so the pixels that were there before are
gone for good: the result holds far less information than the original and
cannot be turned back into it.
"""

import math

import cairo


def _copy_region(surface, x, y, w, h):
    """Copy a region into its own surface, padded at the edges so filters
    never pull in transparent pixels."""
    region = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
    cr = cairo.Context(region)
    cr.set_operator(cairo.OPERATOR_SOURCE)
    cr.set_source_surface(surface, -x, -y)
    cr.paint()
    region.flush()
    return region


def _shrink(source, w, h, factor):
    """Box-average a w x h source down by an integer factor."""
    sw = max(1, int(math.ceil(w / factor)))
    sh = max(1, int(math.ceil(h / factor)))
    small = cairo.ImageSurface(cairo.FORMAT_ARGB32, sw, sh)
    cr = cairo.Context(small)
    cr.set_operator(cairo.OPERATOR_SOURCE)
    cr.scale(1.0 / factor, 1.0 / factor)
    pattern = cairo.SurfacePattern(source)
    pattern.set_extend(cairo.EXTEND_PAD)
    pattern.set_filter(cairo.FILTER_GOOD)
    cr.set_source(pattern)
    cr.paint()
    small.flush()
    return small


def _paint_back(surface, small, x, y, w, h, factor, filt):
    surface.flush()
    cr = cairo.Context(surface)
    cr.set_operator(cairo.OPERATOR_SOURCE)
    cr.rectangle(x, y, w, h)
    cr.clip()
    cr.translate(x, y)
    cr.scale(factor, factor)
    pattern = cairo.SurfacePattern(small)
    pattern.set_extend(cairo.EXTEND_PAD)
    pattern.set_filter(filt)
    cr.set_source(pattern)
    cr.paint()
    surface.flush()
    surface.mark_dirty()


def pixelate(surface, x, y, w, h, block):
    """Replace each block x block square of the region with its average."""
    block = max(2, int(block))
    region = _copy_region(surface, x, y, w, h)
    small = _shrink(region, w, h, block)
    _paint_back(surface, small, x, y, w, h, block, cairo.FILTER_NEAREST)


def _box_blur(source, w, h, radius, horizontal):
    """Average each pixel with its neighbours along one axis.

    Built by repeated halving: averaging a copy with itself shifted by
    1, 2, 4... pixels gives a box of width 2**k.
    """
    current = source
    step = 1
    while step <= radius:
        out = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
        cr = cairo.Context(out)
        cr.set_operator(cairo.OPERATOR_ADD)
        for offset in (-step / 2.0, step / 2.0):
            dx, dy = (offset, 0) if horizontal else (0, offset)
            pattern = cairo.SurfacePattern(current)
            pattern.set_extend(cairo.EXTEND_PAD)
            pattern.set_filter(cairo.FILTER_BILINEAR)
            pattern.set_matrix(cairo.Matrix(x0=-dx, y0=-dy))
            cr.set_source(pattern)
            cr.paint_with_alpha(0.5)
        out.flush()
        current = out
        step *= 2
    return current


def blur(surface, x, y, w, h, radius):
    """Blur the region: shrink it, grow it back smoothly, then soften the
    remaining edges with a box blur."""
    radius = max(2, int(radius))
    factor = max(2, radius // 2)
    region = _copy_region(surface, x, y, w, h)
    small = _shrink(region, w, h, factor)
    # Grow back with bilinear filtering into a full-size buffer.
    grown = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
    cr = cairo.Context(grown)
    cr.set_operator(cairo.OPERATOR_SOURCE)
    # Each small pixel's centre lands on the centre of the block it stands for.
    cr.scale(factor, factor)
    pattern = cairo.SurfacePattern(small)
    pattern.set_extend(cairo.EXTEND_PAD)
    pattern.set_filter(cairo.FILTER_BILINEAR)
    cr.set_source(pattern)
    cr.paint()
    grown.flush()
    smooth = _box_blur(grown, w, h, factor, horizontal=True)
    smooth = _box_blur(smooth, w, h, factor, horizontal=False)
    _paint_back(surface, smooth, x, y, w, h, 1, cairo.FILTER_NEAREST)
