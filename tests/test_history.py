# test_history.py
#
# Copyright 2026 Matthew Samson
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Undo and redo across every kind of edit."""

from helpers import solid, pixel

from src.annotations import Rectangle, Stroke, Redaction, Text
from src.document import Document, MAX_HISTORY

RED = (1.0, 0.0, 0.0, 1.0)


def test_undo_redo_annotations():
    doc = Document(solid(100, 80))
    assert not doc.can_undo() and not doc.can_redo()
    rect = Rectangle(10, 10, 30, 20, RED, 2)
    doc.add(rect)
    stroke = Stroke(((0, 0), (50, 50)), RED, 3)
    doc.add(stroke)
    assert doc.annotations == (rect, stroke)
    doc.undo()
    assert doc.annotations == (rect,)
    assert doc.can_redo()
    doc.redo()
    assert doc.annotations == (rect, stroke)
    assert not doc.can_redo()


def test_new_edit_drops_redo():
    doc = Document(solid(50, 50))
    doc.add(Rectangle(1, 1, 5, 5, RED, 1))
    doc.add(Rectangle(2, 2, 5, 5, RED, 1))
    doc.undo()
    doc.add(Text(3, 3, 'hi', RED, 12))
    assert not doc.can_redo()
    assert [type(a).__name__ for a in doc.annotations] == ['Rectangle', 'Text']


def test_undo_covers_crop_and_rotate():
    doc = Document(solid(100, 60))
    doc.add(Rectangle(5, 5, 10, 10, RED, 2))
    assert doc.crop((10, 10, 40, 30))
    assert (doc.width, doc.height) == (40, 30)
    # Still an object, moved into the cropped image's coordinates.
    assert doc.annotations == (Rectangle(-5, -5, 10, 10, RED, 2),)
    doc.rotate(clockwise=True)
    assert (doc.width, doc.height) == (30, 40)
    doc.undo()
    assert (doc.width, doc.height) == (40, 30)
    doc.undo()
    assert (doc.width, doc.height) == (100, 60)
    assert len(doc.annotations) == 1  # still an object before the crop
    doc.redo()
    doc.redo()
    assert (doc.width, doc.height) == (30, 40)


def test_undo_restores_pixels_after_redaction():
    img = solid(40, 40, (1, 1, 1))
    doc = Document(img)
    before = pixel(doc.composite(), 5, 5)
    doc.add(Stroke(((0, 5), (39, 5)), (0, 0, 0, 1), 4))
    doc.add(Redaction(0, 0, 40, 40, 'pixelate', 8))
    assert pixel(doc.composite(), 5, 5) != before
    doc.undo()
    doc.undo()
    assert pixel(doc.composite(), 5, 5) == before


def test_cached_composite_matches_full_render():
    # Adding uses an incremental composite; undo then redo renders afresh.
    doc = Document(solid(60, 60))
    doc.composite()
    doc.add(Rectangle(10, 10, 20, 20, RED, 4))
    doc.add(Redaction(5, 5, 30, 30, 'blur', 6))
    incremental = bytes(doc.composite().get_data())
    doc.undo()
    doc.redo()
    doc._composites.clear()
    assert bytes(doc.composite().get_data()) == incremental


def test_replace_and_remove():
    doc = Document(solid(50, 50))
    doc.add(Text(1, 1, 'old', RED, 10))
    doc.replace(0, Text(1, 1, 'new', RED, 10))
    assert doc.annotations[0].text == 'new'
    doc.replace(0, None)
    assert doc.annotations == ()
    doc.undo()
    assert doc.annotations[0].text == 'new'
    doc.undo()
    assert doc.annotations[0].text == 'old'


def test_history_is_bounded():
    doc = Document(solid(10, 10))
    for i in range(MAX_HISTORY + 20):
        doc.add(Rectangle(i % 10, 0, 1, 1, RED, 1))
    assert doc.history_length() == MAX_HISTORY
    steps = 0
    while doc.can_undo():
        doc.undo()
        steps += 1
    assert steps == MAX_HISTORY - 1


def test_listeners_hear_every_change():
    doc = Document(solid(20, 20))
    seen = []
    doc.listeners.append(lambda d: seen.append(d.version))
    doc.add(Rectangle(1, 1, 2, 2, RED, 1))
    doc.rotate()
    doc.undo()
    doc.redo()
    assert len(seen) == 4
    assert seen[0] != seen[1]
    assert seen[2] == seen[0] and seen[3] == seen[1]
