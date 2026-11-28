# test_render.py
#
# Copyright 2026 Matthew Samson
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Export renders every annotation at the image's full resolution."""

import io

import cairo

from helpers import pixel, solid

from src.annotations import (Arrow, Rectangle, Redaction, Stroke, Text,
                             text_extents)
from src.document import Document

RED = (1.0, 0.0, 0.0, 1.0)
YELLOW = (1.0, 1.0, 0.0, 1.0)


def exported(doc):
    return cairo.ImageSurface.create_from_png(io.BytesIO(doc.png_bytes()))


def test_export_keeps_full_resolution():
    doc = Document(solid(3000, 2000))
    doc.add(Rectangle(100, 100, 400, 300, RED, 8))
    out = exported(doc)
    assert (out.get_width(), out.get_height()) == (3000, 2000)
    # The rectangle edge sits exactly where it was placed, in image pixels.
    assert pixel(out, 100, 250)[:3] == (255, 0, 0)
    assert pixel(out, 300, 250)[:3] == (255, 255, 255)


def test_pen_and_highlighter():
    doc = Document(solid(200, 100))
    doc.add(Stroke(((10, 20), (190, 20)), RED, 6))
    doc.add(Stroke(((10, 70), (190, 70)), YELLOW, 20, highlighter=True))
    out = exported(doc)
    assert pixel(out, 100, 20)[:3] == (255, 0, 0)
    r, g, b, _ = pixel(out, 100, 70)
    # Highlighter is see-through: yellow tint over white keeps some blue.
    assert r == 255 and g == 255 and 120 < b < 190


def test_highlighter_crossing_itself_stays_even():
    doc = Document(solid(100, 100))
    doc.add(Stroke(((10, 50), (90, 50), (50, 10), (50, 90)), YELLOW, 10,
                   highlighter=True))
    out = exported(doc)
    assert pixel(out, 50, 50) == pixel(out, 30, 50)


def test_arrow_has_a_head():
    doc = Document(solid(200, 100))
    doc.add(Arrow(10, 50, 190, 50, RED, 4))
    out = exported(doc)
    assert pixel(out, 100, 50)[:3] == (255, 0, 0)
    # The head is wider than the shaft.
    assert pixel(out, 176, 56)[:3] == (255, 0, 0)
    assert pixel(out, 100, 56)[:3] == (255, 255, 255)


def test_text_is_drawn_and_measured():
    doc = Document(solid(300, 100))
    text = Text(10, 10, 'Café ☞ naïve', RED, 30)
    doc.add(text)
    out = exported(doc)
    w, h = text_extents(text.text, text.size)
    assert w > 50 and 25 < h < 60
    reds = sum(1 for y in range(10, 10 + h) for x in range(10, 10 + w)
               if pixel(out, x, y)[:3] == (255, 0, 0))
    assert reds > 50
    assert pixel(out, 290, 90)[:3] == (255, 255, 255)


def test_redaction_covers_annotations_beneath_it():
    doc = Document(solid(80, 80))
    doc.add(Rectangle(10, 10, 60, 60, RED, 6))
    doc.add(Redaction(0, 0, 80, 80, 'pixelate', 40))
    out = exported(doc)
    # Inside one 40px block the red edge is gone: one flat colour.
    assert pixel(out, 10, 45) == pixel(out, 30, 75) == pixel(out, 0, 79)


def test_annotation_order_is_kept():
    doc = Document(solid(80, 80))
    doc.add(Redaction(0, 0, 80, 80, 'pixelate', 40))
    doc.add(Rectangle(10, 10, 60, 60, RED, 6))
    out = exported(doc)
    assert pixel(out, 10, 40)[:3] == (255, 0, 0)


def test_size_levels_scale_with_image():
    small = Document(solid(800, 600))
    big = Document(solid(3200, 1800))
    assert small.unit == 1.0
    assert big.unit == 2.0
    assert big.pen_width(1) == 2 * small.pen_width(1)
    assert small.pen_width(0) < small.pen_width(3)
