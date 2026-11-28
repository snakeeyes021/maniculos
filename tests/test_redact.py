# test_redact.py
#
# Copyright 2026 Matthew Samson
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Pixelate and blur: the original pixels must not survive."""

import io

import cairo

from helpers import checkerboard, gradient, pixel, region_bytes, solid

from src.annotations import Redaction
from src.document import Document
from src import redact


def test_pixelate_makes_uniform_blocks():
    img = gradient(64, 48)
    redact.pixelate(img, 0, 0, 64, 48, 8)
    for by in range(0, 48, 8):
        for bx in range(0, 64, 8):
            block = set(region_bytes(img, bx, by, 8, 8))
            assert len(block) == 1, (bx, by, block)


def test_pixelate_averages_each_block():
    # A 1-pixel checkerboard averages to mid grey, not to black or white.
    img = checkerboard(32, 32)
    redact.pixelate(img, 0, 0, 32, 32, 8)
    r, g, b, a = pixel(img, 4, 4)
    assert 110 <= r <= 145 and r == g == b and a == 255


def test_pixelate_output_depends_only_on_block_averages():
    # Two different images with the same 8x8 averages come out the same,
    # so nothing of the detail under the blocks can be recovered.
    a = checkerboard(32, 32, cell=1)
    b = checkerboard(32, 32, cell=2)
    redact.pixelate(a, 0, 0, 32, 32, 8)
    redact.pixelate(b, 0, 0, 32, 32, 8)
    for pa, pb in zip(region_bytes(a, 0, 0, 32, 32), region_bytes(b, 0, 0, 32, 32)):
        assert all(abs(ca - cb) <= 3 for ca, cb in zip(pa, pb))


def test_pixelate_leaves_outside_alone():
    img = gradient(40, 40)
    before = region_bytes(img, 0, 0, 40, 10)
    redact.pixelate(img, 10, 10, 20, 20, 6)
    assert region_bytes(img, 0, 0, 40, 10) == before


def test_pixelate_partial_edge_blocks():
    img = gradient(30, 30)
    redact.pixelate(img, 5, 5, 13, 13, 8)  # 13 is not a multiple of 8
    assert len(set(region_bytes(img, 5, 5, 8, 8))) == 1
    assert len(set(region_bytes(img, 13, 13, 5, 5))) == 1


def test_blur_smooths_and_removes_detail():
    img = checkerboard(64, 64)
    redact.blur(img, 0, 0, 64, 64, 10)
    values = [p[0] for p in region_bytes(img, 8, 8, 48, 48)]
    assert max(values) - min(values) < 20
    assert 100 < sum(values) / len(values) < 155


def test_blur_output_depends_only_on_coarse_content():
    a = checkerboard(64, 64, cell=1)
    b = checkerboard(64, 64, cell=2)
    redact.blur(a, 0, 0, 64, 64, 16)
    redact.blur(b, 0, 0, 64, 64, 16)
    for pa, pb in zip(region_bytes(a, 0, 0, 64, 64), region_bytes(b, 0, 0, 64, 64)):
        assert all(abs(ca - cb) <= 4 for ca, cb in zip(pa, pb))


def test_exported_png_has_no_original_under_pixelation():
    secret = gradient(48, 32)
    doc = Document(secret)
    doc.add(Redaction(0, 0, 48, 32, 'pixelate', 8))
    png = doc.png_bytes()
    out = cairo.ImageSurface.create_from_png(io.BytesIO(png))
    # Exactly one colour per 8x8 block in the exported file.
    for by in range(0, 32, 8):
        for bx in range(0, 48, 8):
            assert len(set(region_bytes(out, bx, by, 8, 8))) == 1
    # And the export is a single flat image: no layers, no hidden copy.
    assert png.count(b'IHDR') == 1 and png.count(b'IEND') == 1
    assert out.get_width() == 48 and out.get_height() == 32


def test_redaction_clips_to_image():
    img = solid(20, 20)
    Redaction(15, 15, 40, 40, 'pixelate', 4).apply(img)
    Redaction(30, 30, 5, 5, 'blur', 4).apply(img)  # entirely outside: no-op
