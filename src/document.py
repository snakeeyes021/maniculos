# document.py
#
# Copyright 2026 Matthew Samson
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The image being marked up, its annotations and the undo history.

Each edit makes a new immutable ``State`` (base image plus a tuple of
annotations). Undo and redo just move along the list of states, so they
cover every kind of edit the same way, crop and rotate included.

Crop and rotate keep annotations as objects, moved into the new image's
coordinates, so text can still be reopened for editing. The exception is
redaction: everything up to and including the last redaction is flattened
into the new base image first, so redacted pixels never come back and the
marks above a redaction still draw over it in the same order.
"""

import io
import itertools
import math
from dataclasses import dataclass, field

import cairo

from .geometry import clamp_rect, rects_overlap

MAX_HISTORY = 100

# Sizes offered in the tool row, smallest first.
SIZE_LEVELS = 4
_PEN_WIDTHS = (2, 4, 7, 12)
_HIGHLIGHTER_WIDTHS = (10, 16, 24, 36)
_TEXT_SIZES = (14, 20, 30, 44)
_PIXEL_BLOCKS = (10, 14, 20, 30)
_BLUR_RADII = (12, 20, 30, 44)


_serials = itertools.count(1)


@dataclass(frozen=True)
class State:
    image: cairo.ImageSurface
    annotations: tuple = ()
    # Unique for every state ever made, so cached images never mix up.
    serial: int = field(default_factory=lambda: next(_serials), compare=False)


def copy_surface(surface):
    """A full ARGB32 copy of a Cairo image surface."""
    surface.flush()
    out = cairo.ImageSurface(cairo.FORMAT_ARGB32,
                             surface.get_width(), surface.get_height())
    cr = cairo.Context(out)
    cr.set_operator(cairo.OPERATOR_SOURCE)
    cr.set_source_surface(surface, 0, 0)
    cr.paint()
    out.flush()
    return out


def render(state):
    """Flatten a state into a new full-resolution surface."""
    out = copy_surface(state.image)
    for annotation in state.annotations:
        annotation.apply(out)
    return out


class Document:
    """An image plus its markup and history."""

    def __init__(self, surface):
        image = copy_surface(surface)
        self._states = [State(image, ())]
        self._index = 0
        self._composites = {}
        # Size unit, fixed for the life of the document so the same size
        # setting draws the same width after a crop.
        longest = max(image.get_width(), image.get_height())
        self.unit = max(1.0, longest / 1600.0)
        self.listeners = []

    # -- state ---------------------------------------------------------

    @property
    def state(self):
        return self._states[self._index]

    @property
    def width(self):
        return self.state.image.get_width()

    @property
    def height(self):
        return self.state.image.get_height()

    @property
    def annotations(self):
        return self.state.annotations

    @property
    def version(self):
        """Changes whenever the visible result does."""
        return self.state.serial

    def can_undo(self):
        return self._index > 0

    def can_redo(self):
        return self._index < len(self._states) - 1

    def history_length(self):
        return len(self._states)

    def _notify(self):
        for callback in list(self.listeners):
            callback(self)

    def _push(self, state, composite=None):
        del self._states[self._index + 1:]
        self._states.append(state)
        if len(self._states) > MAX_HISTORY:
            dropped = self._states.pop(0)
            self._composites.pop(dropped.serial, None)
        self._index = len(self._states) - 1
        live = {s.serial for s in self._states}
        for key in list(self._composites):
            if key not in live:
                del self._composites[key]
        if composite is not None:
            self._remember(state, composite)
        self._notify()

    def _remember(self, state, composite):
        self._composites[state.serial] = composite
        # Keep only a few flattened images around; they are large.
        while len(self._composites) > 3:
            oldest = next(iter(self._composites))
            if oldest == state.serial:
                break
            del self._composites[oldest]

    # -- edits ---------------------------------------------------------

    def add(self, annotation):
        old = self.state
        new = State(old.image, old.annotations + (annotation,))
        composite = None
        cached = self._composites.get(old.serial)
        if cached is not None:
            composite = copy_surface(cached)
            annotation.apply(composite)
        self._push(new, composite)

    def replace(self, index, annotation):
        """Swap annotation ``index`` for another, or remove it with None."""
        old = self.state
        items = list(old.annotations)
        if annotation is None:
            del items[index]
        else:
            items[index] = annotation
        self._push(State(old.image, tuple(items)))

    def crop(self, rect):
        """Crop to (x, y, w, h) in image pixels. Returns False if the
        rectangle leaves nothing or covers the whole image."""
        # Snap the edges to the nearest pixel rather than growing outwards.
        x, y, w, h = rect
        x1, y1 = round(x), round(y)
        clamped = clamp_rect((x1, y1, round(x + w) - x1, round(y + h) - y1),
                             self.width, self.height)
        if clamped is None:
            return False
        x, y, w, h = clamped
        if (x, y, w, h) == (0, 0, self.width, self.height):
            return False
        base, kept = self._split_at_redactions()
        out = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
        cr = cairo.Context(out)
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_surface(base, -x, -y)
        cr.paint()
        out.flush()
        # Marks wholly outside the new image are dropped; the rest move.
        crop_rect = (x, y, w, h)
        kept = tuple(a.moved(-x, -y) for a in kept
                     if rects_overlap(a.bounds(), crop_rect))
        self._push(State(out, kept))
        return True

    def rotate(self, clockwise=True):
        """Turn the image 90 degrees."""
        base, kept = self._split_at_redactions()
        w, h = base.get_width(), base.get_height()
        out = cairo.ImageSurface(cairo.FORMAT_ARGB32, h, w)
        cr = cairo.Context(out)
        if clockwise:
            cr.translate(h, 0)
            cr.rotate(math.pi / 2)
        else:
            cr.translate(0, w)
            cr.rotate(-math.pi / 2)
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_surface(base, 0, 0)
        cr.paint()
        out.flush()
        kept = tuple(a.rotated(clockwise, w, h) for a in kept)
        self._push(State(out, kept))

    def _split_at_redactions(self):
        """The image to crop or rotate, and the annotations to keep as
        objects on top of it.

        A redaction is flattened into the image together with everything
        drawn before it, so the pixels it hides are gone from the new base
        image and cannot return. Only the marks above the last redaction
        stay as objects.
        """
        state = self.state
        last = -1
        for index, annotation in enumerate(state.annotations):
            if annotation.is_filter:
                last = index
        if last < 0:
            return state.image, state.annotations
        below = State(state.image, state.annotations[:last + 1])
        return render(below), state.annotations[last + 1:]

    def undo(self):
        if self.can_undo():
            self._index -= 1
            self._notify()

    def redo(self):
        if self.can_redo():
            self._index += 1
            self._notify()

    # -- output --------------------------------------------------------

    def composite(self):
        """The flattened result at full resolution. Do not draw on it."""
        state = self.state
        cached = self._composites.get(state.serial)
        if cached is None:
            cached = render(state)
            self._remember(state, cached)
        return cached

    def render_without(self, index):
        """The flattened result with one annotation left out (used while
        that annotation is being edited)."""
        state = self.state
        items = state.annotations[:index] + state.annotations[index + 1:]
        return render(State(state.image, items))

    def export_surface(self):
        """A fresh flattened copy, safe to hand to the clipboard or disk."""
        return copy_surface(self.composite())

    def png_bytes(self):
        buf = io.BytesIO()
        self.export_surface().write_to_png(buf)
        return buf.getvalue()

    # -- sizes ---------------------------------------------------------

    def pen_width(self, level):
        return _PEN_WIDTHS[level] * self.unit

    def highlighter_width(self, level):
        return _HIGHLIGHTER_WIDTHS[level] * self.unit

    def text_size(self, level):
        return round(_TEXT_SIZES[level] * self.unit)

    def pixel_block(self, level):
        return max(4, round(_PIXEL_BLOCKS[level] * self.unit))

    def blur_radius(self, level):
        return max(4, round(_BLUR_RADII[level] * self.unit))
