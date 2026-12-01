# test_crop_rotate.py
#
# Copyright 2026 Matthew Samson
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Crop and rotate keep marks as objects, and keep redactions flat."""

import io

import cairo

from helpers import checkerboard, gradient, pixel, region_bytes, solid

from src.annotations import Arrow, Rectangle, Redaction, Stroke, Text
from src.document import Document

RED = (1.0, 0.0, 0.0, 1.0)
BLUE = (0.0, 0.0, 1.0, 1.0)


def _centre(ann):
    x, y, w, h = ann.bounds()
    return (x + w / 2.0, y + h / 2.0)


def _close(a, b, tol=1e-6):
    return all(abs(p - q) <= tol for p, q in zip(a, b))


def test_text_survives_crop_at_the_same_spot():
    doc = Document(gradient(200, 100))
    doc.add(Text(120, 40, 'Hi', RED, 20))
    before = doc.composite()
    assert doc.crop((100, 30, 80, 50))
    (text,) = doc.annotations
    assert isinstance(text, Text) and text.text == 'Hi'
    assert (text.x, text.y) == (20, 10)
    # The cropped result looks exactly like that part of the old one.
    after = doc.composite()
    assert region_bytes(after, 0, 0, 80, 50) == region_bytes(before, 100, 30, 80, 50)


def test_text_stays_upright_at_the_same_spot_after_rotate():
    doc = Document(solid(200, 100))
    original = Text(120, 40, 'Hello', RED, 20)
    doc.add(original)
    cx, cy = _centre(original)
    doc.rotate(clockwise=True)
    assert (doc.width, doc.height) == (100, 200)
    (text,) = doc.annotations
    assert text.text == 'Hello' and text.size == 20 and text.color == RED
    # Same spot in the picture: the centre turns with the image.
    assert _close(_centre(text), (100 - cy, cx))
    # Same box size, so the text is drawn upright, not turned.
    assert _close(text.bounds()[2:], original.bounds()[2:])
    doc.rotate(clockwise=False)
    assert _close((doc.annotations[0].x, doc.annotations[0].y), (120, 40))


def test_four_turns_come_back_to_the_start():
    doc = Document(solid(120, 70))
    text = Text(30, 20, 'abc', RED, 14)
    doc.add(text)
    for _ in range(4):
        doc.rotate(clockwise=True)
    (back,) = doc.annotations
    assert _close((back.x, back.y), (text.x, text.y))


def test_shapes_turn_with_the_image():
    doc = Document(solid(100, 60))
    doc.add(Rectangle(10, 20, 30, 5, RED, 2))
    doc.add(Arrow(10, 10, 50, 30, RED, 3))
    doc.add(Stroke(((0, 0), (20, 40)), RED, 4))
    doc.rotate(clockwise=True)
    rect, arrow, stroke = doc.annotations
    # Clockwise: (x, y) -> (old_height - y, x), corners swap.
    assert (rect.x, rect.y, rect.w, rect.h) == (35, 10, 5, 30)
    assert (arrow.x1, arrow.y1, arrow.x2, arrow.y2) == (50, 10, 30, 50)
    assert stroke.points == ((60, 0), (20, 20))
    doc.undo()
    doc.rotate(clockwise=False)
    rect, arrow, stroke = doc.annotations
    # Anticlockwise: (x, y) -> (y, old_width - x).
    assert (rect.x, rect.y, rect.w, rect.h) == (20, 60, 5, 30)
    assert (arrow.x1, arrow.y1) == (10, 90)


def test_rotated_shapes_draw_like_the_rotated_picture():
    doc = Document(solid(80, 50))
    doc.add(Rectangle(10, 12, 30, 20, BLUE, 2))
    before = doc.composite()
    doc.rotate(clockwise=True)
    after = doc.composite()
    for y in range(50):
        for x in range(80):
            p, q = pixel(before, x, y), pixel(after, 50 - 1 - y, x)
            assert all(abs(a - b) <= 2 for a, b in zip(p, q)), (x, y, p, q)


def test_crop_drops_marks_wholly_outside():
    doc = Document(solid(200, 200))
    doc.add(Rectangle(150, 150, 20, 20, RED, 2))   # outside
    doc.add(Text(5, 5, 'in', RED, 12))             # inside
    doc.add(Arrow(0, 50, 120, 50, RED, 2))          # crosses the edge
    assert doc.crop((0, 0, 100, 100))
    assert [type(a).__name__ for a in doc.annotations] == ['Text', 'Arrow']
    assert doc.annotations[1].x2 == 120  # kept whole, clipped when drawn


def test_undo_redo_across_crop_and_rotate():
    doc = Document(solid(200, 100))
    doc.add(Text(120, 40, 'Hi', RED, 20))
    doc.crop((100, 30, 80, 50))
    doc.rotate(clockwise=True)
    rotated = doc.annotations[0]
    # Edit the text after the rotate, as the text tool would.
    doc.replace(0, Text(rotated.x, rotated.y, 'Hi!', RED, 20))
    assert doc.annotations[0].text == 'Hi!'
    doc.undo()
    assert doc.annotations == (rotated,)
    doc.undo()
    assert (doc.width, doc.height) == (80, 50)
    assert (doc.annotations[0].x, doc.annotations[0].y) == (20, 10)
    doc.undo()
    assert (doc.width, doc.height) == (200, 100)
    assert (doc.annotations[0].x, doc.annotations[0].y) == (120, 40)
    doc.redo()
    doc.redo()
    assert doc.annotations == (rotated,)
    doc.redo()
    assert doc.annotations[0].text == 'Hi!'
    assert not doc.can_redo()


def test_marks_below_a_redaction_are_flattened_with_it():
    doc = Document(gradient(64, 48))
    doc.add(Text(4, 4, 'secret', RED, 12))           # under the redaction
    doc.add(Redaction(0, 0, 64, 24, 'pixelate', 8))
    doc.add(Text(8, 30, 'note', BLUE, 12))           # above it
    before = doc.composite()
    assert doc.crop((8, 0, 48, 48))
    # Only the mark above the redaction is still an object.
    assert [(type(a).__name__, getattr(a, 'text', '')) for a in doc.annotations] == \
        [('Text', 'note')]
    assert (doc.annotations[0].x, doc.annotations[0].y) == (0, 30)
    # Same picture as before, in the same order.
    assert region_bytes(doc.composite(), 0, 0, 48, 48) == region_bytes(before, 8, 0, 48, 48)


def test_exported_png_has_no_original_under_pixelation_after_crop_and_rotate():
    secret = gradient(64, 48)
    doc = Document(secret)
    doc.add(Redaction(0, 0, 32, 48, 'pixelate', 8))
    doc.add(Text(40, 4, 'hi', RED, 10))
    assert doc.crop((8, 0, 56, 48))
    doc.rotate(clockwise=True)
    assert (doc.width, doc.height) == (48, 56)
    assert isinstance(doc.annotations[-1], Text)
    png = doc.png_bytes()
    out = cairo.ImageSurface.create_from_png(io.BytesIO(png))
    # The redacted part (x < 32 before, x < 24 after the crop) now lies in
    # the top 24 rows. One colour per 8x8 block there, nothing finer.
    for by in range(0, 24, 8):
        for bx in range(0, 48, 8):
            assert len(set(region_bytes(out, bx, by, 8, 8))) == 1, (bx, by)
    assert png.count(b'IHDR') == 1 and png.count(b'IEND') == 1


def _redacted_after_edits(secret, mode, strength):
    doc = Document(secret)
    doc.add(Redaction(0, 0, 64, 64, mode, strength))
    doc.add(Rectangle(70, 70, 10, 10, RED, 2))
    doc.crop((0, 0, 72, 64))
    doc.rotate(clockwise=False)
    out = cairo.ImageSurface.create_from_png(io.BytesIO(doc.png_bytes()))
    # Anticlockwise: the redacted 64x64 square lands at (0, 72 - 64).
    return region_bytes(out, 0, 8, 64, 64)


def test_redacted_pixels_depend_only_on_coarse_content_after_crop_and_rotate():
    for mode, strength, tol in (('pixelate', 8, 3), ('blur', 16, 4)):
        a = _redacted_after_edits(checkerboard(80, 64, cell=1), mode, strength)
        b = _redacted_after_edits(checkerboard(80, 64, cell=2), mode, strength)
        for pa, pb in zip(a, b):
            assert all(abs(ca - cb) <= tol for ca, cb in zip(pa, pb)), mode


def test_redaction_still_covers_the_same_patch_after_crop_and_rotate():
    secret = gradient(64, 48)
    doc = Document(secret)
    doc.add(Redaction(16, 8, 16, 16, 'pixelate', 8))
    assert doc.crop((8, 0, 48, 40))
    doc.rotate(clockwise=True)
    assert (doc.width, doc.height) == (40, 48)
    out = cairo.ImageSurface.create_from_png(io.BytesIO(doc.png_bytes()))
    # The patch was at (16, 8, 16, 16); after the crop it is at (8, 8),
    # and turning clockwise puts it at (40 - 24, 8) = (16, 8) again.
    px, py, pw, ph = 16, 8, 16, 16
    for by in range(py, py + ph, 8):
        for bx in range(px, px + pw, 8):
            block = region_bytes(out, bx, by, 8, 8)
            assert len(set(block)) == 1, (bx, by)

    def original(nx, ny):
        # New pixel (nx, ny) shows cropped pixel (ny, 39 - nx), which is
        # original pixel (ny + 8, 39 - nx).
        return pixel(secret, ny + 8, 39 - nx)

    inside = 0
    for ny in range(48):
        for nx in range(40):
            if px <= nx < px + pw and py <= ny < py + ph:
                inside += pixel(out, nx, ny) != original(nx, ny)
            else:
                # Neighbours of the patch are untouched.
                assert pixel(out, nx, ny) == original(nx, ny), (nx, ny)
    assert inside > pw * ph * 0.9  # and the patch itself really changed
