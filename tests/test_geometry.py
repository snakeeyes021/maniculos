# test_geometry.py
#
# Copyright 2026 Matthew Samson
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Crop and rotate geometry."""

from helpers import solid, pixel, set_pixel

from src.document import Document
from src.geometry import (adjust_crop, clamp_rect, crop_handle_at, fit_scale,
                          normalize_rect, rotate_point_ccw, rotate_point_cw)


def test_normalize_and_clamp():
    assert normalize_rect(30, 40, 10, 5) == (10, 5, 20, 35)
    assert clamp_rect((-5.5, 2.2, 20, 200), 100, 50) == (0, 2, 15, 48)
    assert clamp_rect((120, 0, 10, 10), 100, 50) is None
    assert clamp_rect((10, 10, 0.0, 5), 100, 50) is None


def test_fit_scale_never_enlarges():
    assert fit_scale(200, 100, 1000, 1000) == 1.0
    assert fit_scale(2000, 1000, 1000, 1000) == 0.5
    assert fit_scale(1000, 2000, 1000, 500) == 0.25


def test_crop_takes_the_right_pixels():
    img = solid(50, 40)
    set_pixel(img, 20, 15, (255, 0, 0))
    doc = Document(img)
    assert doc.crop((10, 10, 25, 20))
    assert (doc.width, doc.height) == (25, 20)
    assert pixel(doc.composite(), 10, 5)[:3] == (255, 0, 0)
    assert pixel(doc.composite(), 0, 0)[:3] == (255, 255, 255)


def test_crop_whole_image_or_nothing_is_refused():
    doc = Document(solid(30, 30))
    assert not doc.crop((0, 0, 30, 30))
    assert not doc.crop((40, 40, 5, 5))
    assert doc.history_length() == 1


def test_crop_is_clipped_to_image():
    doc = Document(solid(30, 30))
    assert doc.crop((-10, 20, 100, 100))
    assert (doc.width, doc.height) == (30, 10)


def test_rotate_moves_pixels_like_the_point_maths():
    img = solid(40, 20)
    set_pixel(img, 3, 5, (0, 0, 255))
    doc = Document(img)
    doc.rotate(clockwise=True)
    assert (doc.width, doc.height) == (20, 40)
    nx, ny = rotate_point_cw(3.5, 5.5, 20)
    assert pixel(doc.composite(), int(nx), int(ny))[:3] == (0, 0, 255)
    doc.undo()
    doc.rotate(clockwise=False)
    nx, ny = rotate_point_ccw(3.5, 5.5, 40)
    assert pixel(doc.composite(), int(nx), int(ny))[:3] == (0, 0, 255)


def test_four_turns_give_back_the_image():
    img = solid(17, 9)
    set_pixel(img, 2, 7, (10, 200, 30))
    doc = Document(img)
    original = bytes(doc.composite().get_data())
    for _ in range(4):
        doc.rotate(clockwise=True)
    assert bytes(doc.composite().get_data()) == original
    for _ in range(4):
        doc.rotate(clockwise=False)
    assert bytes(doc.composite().get_data()) == original


def test_crop_handles():
    rect = (100, 100, 200, 100)
    assert crop_handle_at(100, 100, rect, 8) == 'nw'
    assert crop_handle_at(305, 200, rect, 8) == 'se'
    assert crop_handle_at(200, 96, rect, 8) == 'n'
    assert crop_handle_at(200, 150, rect, 8) == 'move'
    assert crop_handle_at(50, 50, rect, 8) is None


def test_adjust_crop_stays_inside_image():
    rect = (10, 10, 50, 50)
    assert adjust_crop(rect, 'move', -100, 0, 200, 200) == (0, 10, 50, 50)
    assert adjust_crop(rect, 'se', 500, 500, 200, 200) == (10, 10, 190, 190)
    x, y, w, h = adjust_crop(rect, 'w', 100, 0, 200, 200, min_size=4)
    assert w == 4 and x == 56
