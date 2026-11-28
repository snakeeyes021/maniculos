#!/usr/bin/env python3
# render_icons.py
#
# Copyright 2026 Matthew Samson
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Render the app and tool icons to one PNG sheet for a visual check.

Usage: render_icons.py OUTPUT.png
"""

import glob
import os
import sys

import gi
gi.require_version('GdkPixbuf', '2.0')
from gi.repository import GdkPixbuf  # noqa: E402

import io

import cairo  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))


def main(out):
    app = os.path.join(ROOT, 'data/icons/hicolor/scalable/apps/tech.redfoxlabs.Maniculos.svg')
    symbolic = sorted(glob.glob(os.path.join(ROOT, 'src/icons/scalable/*/*-symbolic.svg')))
    sheet = cairo.ImageSurface(cairo.FORMAT_ARGB32, 256 + 128 + 20, 256 + 20 + 80)
    cr = cairo.Context(sheet)
    cr.set_source_rgb(0.96, 0.96, 0.96)
    cr.paint()

    def paint(path, size, x, y):
        pb = GdkPixbuf.Pixbuf.new_from_file_at_size(path, size, size)
        png = pb.save_to_bufferv('png', [], [])[1]
        img = cairo.ImageSurface.create_from_png(io.BytesIO(png))
        cr.set_source_surface(img, x, y)
        cr.paint()

    paint(app, 256, 10, 10)
    paint(app, 64, 276, 10)
    paint(app, 32, 276, 84)
    paint(app, 16, 276, 126)
    for i, path in enumerate(symbolic):
        col, row = i % 8, i // 8
        paint(path, 32, 10 + col * 48, 286 + row * 40)
    sheet.write_to_png(out)
    print('\n'.join(os.path.basename(p) for p in symbolic))


if __name__ == '__main__':
    main(sys.argv[1])
