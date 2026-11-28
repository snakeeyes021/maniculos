# annotations.py
#
# Copyright 2026 Matthew Samson
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Markup objects drawn on top of the image.

Every annotation is an immutable value in image pixel coordinates, so the
undo history can keep old ones around safely. Each one knows how to draw
itself onto a Cairo context (``draw``) or, for the redaction filters, how
to change the pixels of the surface below it (``apply``).
"""

import math
from dataclasses import dataclass

import cairo
import gi

gi.require_version('Pango', '1.0')
gi.require_version('PangoCairo', '1.0')
from gi.repository import Pango, PangoCairo  # noqa: E402

from . import redact  # noqa: E402

HIGHLIGHTER_ALPHA = 0.4
TEXT_FONT_FAMILY = 'Sans'


def _set_rgba(cr, color, alpha_scale=1.0):
    r, g, b, a = color
    cr.set_source_rgba(r, g, b, a * alpha_scale)


class Annotation:
    """Base class. Filters override ``apply``; shapes override ``draw``."""

    is_filter = False

    def apply(self, surface):
        cr = cairo.Context(surface)
        self.draw(cr)
        surface.flush()

    def draw(self, cr):
        raise NotImplementedError

    def bounds(self):
        """(x, y, w, h) that the annotation covers, in image pixels."""
        raise NotImplementedError


@dataclass(frozen=True)
class Stroke(Annotation):
    """A freehand pen or highlighter line."""

    points: tuple
    color: tuple
    width: float
    highlighter: bool = False

    def draw(self, cr):
        if not self.points:
            return
        cr.save()
        cr.set_line_width(self.width)
        cr.set_line_join(cairo.LINE_JOIN_ROUND)
        if self.highlighter:
            cr.set_line_cap(cairo.LINE_CAP_SQUARE)
            _set_rgba(cr, self.color, HIGHLIGHTER_ALPHA)
        else:
            cr.set_line_cap(cairo.LINE_CAP_ROUND)
            _set_rgba(cr, self.color)
        pts = self.points
        if len(pts) == 1:
            x, y = pts[0]
            cr.move_to(x, y)
            cr.line_to(x + 0.01, y)
        else:
            # Smooth the line by curving through the midpoints.
            cr.move_to(*pts[0])
            for i in range(1, len(pts) - 1):
                x0, y0 = pts[i]
                x1, y1 = pts[i + 1]
                mx, my = (x0 + x1) / 2.0, (y0 + y1) / 2.0
                cx, cy = cr.get_current_point()
                cr.curve_to(cx + 2.0 / 3.0 * (x0 - cx), cy + 2.0 / 3.0 * (y0 - cy),
                            mx + 2.0 / 3.0 * (x0 - mx), my + 2.0 / 3.0 * (y0 - my),
                            mx, my)
            cr.line_to(*pts[-1])
        # One path, one stroke: a highlighter crossing itself stays even.
        cr.stroke()
        cr.restore()

    def bounds(self):
        xs = [p[0] for p in self.points]
        ys = [p[1] for p in self.points]
        pad = self.width
        return (min(xs) - pad, min(ys) - pad,
                max(xs) - min(xs) + 2 * pad, max(ys) - min(ys) + 2 * pad)


@dataclass(frozen=True)
class Arrow(Annotation):
    x1: float
    y1: float
    x2: float
    y2: float
    color: tuple
    width: float

    def head_size(self):
        length = math.hypot(self.x2 - self.x1, self.y2 - self.y1)
        head = max(10.0, self.width * 4.0)
        return min(head, length)

    def draw(self, cr):
        length = math.hypot(self.x2 - self.x1, self.y2 - self.y1)
        if length < 0.5:
            return
        ux = (self.x2 - self.x1) / length
        uy = (self.y2 - self.y1) / length
        head = self.head_size()
        half = head * 0.55
        bx = self.x2 - ux * head
        by = self.y2 - uy * head
        cr.save()
        _set_rgba(cr, self.color)
        cr.set_line_width(self.width)
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        # Shaft stops inside the head so its round cap never pokes out.
        sx = self.x2 - ux * head * 0.5
        sy = self.y2 - uy * head * 0.5
        if length > head * 0.5:
            cr.move_to(self.x1, self.y1)
            cr.line_to(sx, sy)
            cr.stroke()
        cr.move_to(self.x2, self.y2)
        cr.line_to(bx - uy * half, by + ux * half)
        cr.line_to(bx + uy * half, by - ux * half)
        cr.close_path()
        cr.set_line_join(cairo.LINE_JOIN_ROUND)
        cr.set_line_width(max(1.0, self.width * 0.5))
        cr.fill_preserve()
        cr.stroke()
        cr.restore()

    def bounds(self):
        pad = self.head_size() + self.width
        x, y = min(self.x1, self.x2), min(self.y1, self.y2)
        return (x - pad, y - pad, abs(self.x2 - self.x1) + 2 * pad,
                abs(self.y2 - self.y1) + 2 * pad)


@dataclass(frozen=True)
class Rectangle(Annotation):
    x: float
    y: float
    w: float
    h: float
    color: tuple
    width: float

    def draw(self, cr):
        cr.save()
        _set_rgba(cr, self.color)
        cr.set_line_width(self.width)
        cr.set_line_join(cairo.LINE_JOIN_ROUND)
        cr.rectangle(self.x, self.y, self.w, self.h)
        cr.stroke()
        cr.restore()

    def bounds(self):
        pad = self.width
        return (self.x - pad, self.y - pad, self.w + 2 * pad, self.h + 2 * pad)


def text_font(size):
    desc = Pango.FontDescription.from_string(TEXT_FONT_FAMILY + ' Bold')
    desc.set_absolute_size(size * Pango.SCALE)
    return desc


def _text_layout(cr, text, size):
    layout = PangoCairo.create_layout(cr)
    # Keep text crisp and identical at any zoom.
    options = cairo.FontOptions()
    options.set_hint_metrics(cairo.HINT_METRICS_OFF)
    options.set_hint_style(cairo.HINT_STYLE_NONE)
    PangoCairo.context_set_font_options(layout.get_context(), options)
    layout.set_font_description(text_font(size))
    layout.set_text(text, -1)
    return layout


def text_extents(text, size):
    """Logical width and height of a text annotation, in image pixels."""
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, 1, 1)
    cr = cairo.Context(surface)
    layout = _text_layout(cr, text or ' ', size)
    _ink, logical = layout.get_pixel_extents()
    return (logical.width, logical.height)


@dataclass(frozen=True)
class Text(Annotation):
    x: float
    y: float
    text: str
    color: tuple
    size: float

    def draw(self, cr):
        if not self.text:
            return
        cr.save()
        cr.move_to(self.x, self.y)
        layout = _text_layout(cr, self.text, self.size)
        _set_rgba(cr, self.color)
        PangoCairo.show_layout(cr, layout)
        cr.restore()

    def bounds(self):
        w, h = text_extents(self.text, self.size)
        return (self.x, self.y, w, h)


@dataclass(frozen=True)
class Redaction(Annotation):
    """Pixelate or blur a rectangle of everything beneath it."""

    x: int
    y: int
    w: int
    h: int
    mode: str  # 'pixelate' or 'blur'
    strength: int

    is_filter = True

    def apply(self, surface):
        x = max(0, self.x)
        y = max(0, self.y)
        x2 = min(surface.get_width(), self.x + self.w)
        y2 = min(surface.get_height(), self.y + self.h)
        if x2 - x < 1 or y2 - y < 1:
            return
        if self.mode == 'pixelate':
            redact.pixelate(surface, x, y, x2 - x, y2 - y, self.strength)
        else:
            redact.blur(surface, x, y, x2 - x, y2 - y, self.strength)

    def draw(self, cr):
        # Filters change pixels and cannot be drawn as a plain shape; the
        # canvas shows an outline while one is being dragged out.
        pass

    def bounds(self):
        return (self.x, self.y, self.w, self.h)
