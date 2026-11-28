# helpers.py
#
# Copyright 2026 Matthew Samson
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Small image helpers for the tests."""

import os
import sys
import struct

import cairo

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))


def solid(w, h, rgb=(1.0, 1.0, 1.0)):
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
    cr = cairo.Context(surface)
    cr.set_source_rgb(*rgb)
    cr.paint()
    surface.flush()
    return surface


def pixel(surface, x, y):
    """(r, g, b, a) bytes of one pixel, unpremultiplied enough for tests
    on opaque images."""
    surface.flush()
    stride = surface.get_stride()
    data = surface.get_data()
    offset = y * stride + x * 4
    (value,) = struct.unpack_from('=I', data, offset)
    a = (value >> 24) & 0xFF
    r = (value >> 16) & 0xFF
    g = (value >> 8) & 0xFF
    b = value & 0xFF
    return (r, g, b, a)


def set_pixel(surface, x, y, rgb):
    surface.flush()
    stride = surface.get_stride()
    data = surface.get_data()
    r, g, b = rgb
    struct.pack_into('=I', data, y * stride + x * 4,
                     (0xFF << 24) | (r << 16) | (g << 8) | b)
    surface.mark_dirty()


def checkerboard(w, h, cell=1):
    surface = solid(w, h, (0, 0, 0))
    for y in range(h):
        for x in range(w):
            if ((x // cell) + (y // cell)) % 2 == 0:
                set_pixel(surface, x, y, (255, 255, 255))
    return surface


def gradient(w, h):
    """A different colour at every pixel: a good stand-in for detail."""
    surface = solid(w, h, (0, 0, 0))
    for y in range(h):
        for x in range(w):
            set_pixel(surface, x, y, ((x * 7) % 256, (y * 11) % 256, (x * y) % 256))
    return surface


def region_bytes(surface, x, y, w, h):
    return [pixel(surface, xx, yy) for yy in range(y, y + h) for xx in range(x, x + w)]
