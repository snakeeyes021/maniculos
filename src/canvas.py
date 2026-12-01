# canvas.py
#
# Copyright 2026 Matthew Samson
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The drawing surface: shows the document and turns pointer input into
annotations, crops and text boxes."""

import math
from gettext import gettext as _

import cairo
from gi.repository import Gdk, GLib, Gtk

from .annotations import (Arrow, Rectangle, Redaction, Stroke, Text, TEXT_FONT_FAMILY,
                          text_extents)
from .geometry import (adjust_crop, clamp_rect, crop_handle_at, fit_scale,
                       normalize_rect)

PADDING = 24          # space around the image, in logical pixels
HANDLE_TOLERANCE = 12  # how close the pointer must be to a crop handle
HANDLE_SIZE = 8

_CURSORS = {
    'nw': 'nw-resize', 'n': 'n-resize', 'ne': 'ne-resize',
    'w': 'w-resize', 'e': 'e-resize',
    'sw': 'sw-resize', 's': 's-resize', 'se': 'se-resize',
    'move': 'move',
}


class Canvas(Gtk.Overlay):
    """Shows a Document and lets the user draw on it."""

    def __init__(self):
        super().__init__()
        self.set_hexpand(True)
        self.set_vexpand(True)

        self.document = None
        self.tool = 'pen'
        self.color = (0.878, 0.106, 0.141, 1.0)
        self.size_level = 1

        # Called with no arguments when the crop rectangle or text editing
        # state changes, so the window can update its buttons.
        self.on_state_changed = None

        self._current = None        # annotation being dragged out
        self._drag_start = None     # image point where the drag began
        self._crop_rect = None      # (x, y, w, h) in image pixels
        self._crop_handle = None
        self._crop_start_rect = None
        self._display_cache = None  # (key, surface)

        self._edit_index = None     # index of the Text being re-edited
        self._edit_origin = None    # image point of the text box
        self._preedit = ''          # what the input method is composing

        self.area = Gtk.DrawingArea(accessible_role=Gtk.AccessibleRole.IMG)
        self.area.update_property(
            [Gtk.AccessibleProperty.LABEL, Gtk.AccessibleProperty.DESCRIPTION],
            [_('Image'), _('The image being marked up')])
        self.area.set_hexpand(True)
        self.area.set_vexpand(True)
        self.area.set_focusable(True)
        self.area.set_draw_func(self._draw)
        self.area.connect('resize', lambda *_: self._place_text_view())
        self.set_child(self.area)

        drag = Gtk.GestureDrag()
        drag.set_button(Gdk.BUTTON_PRIMARY)
        drag.connect('drag-begin', self._on_drag_begin)
        drag.connect('drag-update', self._on_drag_update)
        drag.connect('drag-end', self._on_drag_end)
        self.area.add_controller(drag)

        motion = Gtk.EventControllerMotion()
        motion.connect('motion', self._on_motion)
        self.area.add_controller(motion)

        self._build_text_view()

    # -- public API -------------------------------------------------------

    def set_document(self, document):
        self.cancel_text()
        if self.document is not None:
            self.document.listeners.remove(self._on_document_changed)
        self.document = document
        self._display_cache = None
        self._current = None
        if document is not None:
            document.listeners.append(self._on_document_changed)
        self._reset_crop()
        self.area.queue_draw()

    def set_tool(self, tool):
        if tool == self.tool:
            return
        self.commit_text()
        self.tool = tool
        self._current = None
        self._reset_crop()
        self._update_cursor(None)
        self.area.queue_draw()
        self._emit_state()

    def set_color(self, rgba):
        self.color = rgba
        self._style_text_view()

    def set_size_level(self, level):
        self.size_level = level
        self._style_text_view()

    @property
    def crop_rect(self):
        return self._crop_rect

    def set_crop_rect(self, rect):
        self._crop_rect = rect
        self.area.queue_draw()

    def apply_crop(self):
        """Crop the document to the crop rectangle. True if it changed."""
        if self.document is None or self._crop_rect is None:
            return False
        changed = self.document.crop(self._crop_rect)
        self._reset_crop()
        return changed

    def reset_crop(self):
        self._reset_crop()
        self.area.queue_draw()

    # -- view transform ---------------------------------------------------

    def _layout(self):
        """(scale, offset_x, offset_y) mapping image pixels to the widget."""
        doc = self.document
        w = self.area.get_width()
        h = self.area.get_height()
        scale = fit_scale(doc.width, doc.height, w - 2 * PADDING, h - 2 * PADDING)
        scale = max(scale, 0.01)
        ox = math.floor((w - doc.width * scale) / 2)
        oy = math.floor((h - doc.height * scale) / 2)
        return scale, ox, oy

    def to_image(self, x, y):
        scale, ox, oy = self._layout()
        return ((x - ox) / scale, (y - oy) / scale)

    def to_widget(self, x, y):
        scale, ox, oy = self._layout()
        return (ox + x * scale, oy + y * scale)

    # -- drawing ----------------------------------------------------------

    def _on_document_changed(self, _doc):
        self._display_cache = None
        if self.tool == 'crop' and not self._crop_matches_image():
            self._reset_crop()
        self.area.queue_draw()

    def _source_surface(self):
        if self._edit_index is not None:
            return self.document.render_without(self._edit_index)
        return self.document.composite()

    def _display_surface(self, scale, factor):
        """The document scaled once to screen size, cached between frames."""
        doc = self.document
        key = (doc.version, self._edit_index, round(scale, 5), factor)
        if self._display_cache and self._display_cache[0] == key:
            return self._display_cache[1]
        source = self._source_surface()
        dw = max(1, int(math.ceil(doc.width * scale * factor)))
        dh = max(1, int(math.ceil(doc.height * scale * factor)))
        surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, dw, dh)
        cr = cairo.Context(surface)
        cr.scale(scale * factor, scale * factor)
        pattern = cairo.SurfacePattern(source)
        pattern.set_filter(cairo.FILTER_GOOD if scale < 1 else cairo.FILTER_NEAREST)
        cr.set_source(pattern)
        cr.paint()
        self._display_cache = (key, surface)
        return surface

    def _draw(self, _area, cr, _width, _height):
        if self.document is None:
            return
        doc = self.document
        scale, ox, oy = self._layout()
        factor = self.area.get_scale_factor()
        iw, ih = doc.width * scale, doc.height * scale

        # A soft shadow so white screenshots stand apart from the window.
        cr.save()
        for i, alpha in ((3, 0.04), (2, 0.06), (1, 0.12)):
            cr.rectangle(ox - i, oy - i + 1, iw + 2 * i, ih + 2 * i)
            cr.set_source_rgba(0, 0, 0, alpha)
            cr.fill()
        cr.restore()

        # Transparent parts of an image show on light grey.
        cr.rectangle(ox, oy, iw, ih)
        cr.set_source_rgb(0.9, 0.9, 0.9)
        cr.fill()

        surface = self._display_surface(scale, factor)
        cr.save()
        cr.translate(ox, oy)
        cr.scale(1.0 / factor, 1.0 / factor)
        cr.set_source_surface(surface, 0, 0)
        cr.paint()
        cr.restore()

        cr.save()
        cr.rectangle(ox, oy, iw, ih)
        cr.clip()
        cr.translate(ox, oy)
        cr.scale(scale, scale)
        current = self._current
        if isinstance(current, Redaction):
            self._draw_redaction_preview(cr, current, scale)
        elif current is not None:
            current.draw(cr)
        cr.restore()

        if self.tool == 'crop' and self._crop_rect is not None:
            self._draw_crop(cr, scale, ox, oy)

    def _draw_redaction_preview(self, cr, red, scale):
        cr.rectangle(red.x, red.y, red.w, red.h)
        cr.set_source_rgba(0.5, 0.5, 0.5, 0.35)
        cr.fill_preserve()
        cr.set_line_width(1.5 / scale)
        cr.set_dash([4 / scale, 4 / scale])
        cr.set_source_rgba(0, 0, 0, 0.8)
        cr.stroke_preserve()
        cr.set_dash([4 / scale, 4 / scale], 4 / scale)
        cr.set_source_rgba(1, 1, 1, 0.8)
        cr.stroke()

    def _draw_crop(self, cr, scale, ox, oy):
        doc = self.document
        x, y, w, h = self._crop_rect
        rx, ry = ox + x * scale, oy + y * scale
        rw, rh = w * scale, h * scale
        cr.save()
        cr.set_fill_rule(cairo.FILL_RULE_EVEN_ODD)
        cr.rectangle(ox, oy, doc.width * scale, doc.height * scale)
        cr.rectangle(rx, ry, rw, rh)
        cr.set_source_rgba(0, 0, 0, 0.55)
        cr.fill()
        # Rule-of-thirds guides.
        cr.set_line_width(1)
        cr.set_source_rgba(1, 1, 1, 0.35)
        for i in (1, 2):
            cr.move_to(rx + rw * i / 3, ry)
            cr.line_to(rx + rw * i / 3, ry + rh)
            cr.move_to(rx, ry + rh * i / 3)
            cr.line_to(rx + rw, ry + rh * i / 3)
        cr.stroke()
        cr.set_source_rgba(1, 1, 1, 0.95)
        cr.set_line_width(1.5)
        cr.rectangle(rx, ry, rw, rh)
        cr.stroke()
        half = HANDLE_SIZE / 2
        for hx in (rx, rx + rw / 2, rx + rw):
            for hy in (ry, ry + rh / 2, ry + rh):
                if hx == rx + rw / 2 and hy == ry + rh / 2:
                    continue
                cr.rectangle(hx - half, hy - half, HANDLE_SIZE, HANDLE_SIZE)
        cr.set_source_rgb(1, 1, 1)
        cr.fill_preserve()
        cr.set_source_rgba(0, 0, 0, 0.6)
        cr.set_line_width(1)
        cr.stroke()
        cr.restore()

    # -- pointer input ----------------------------------------------------

    def _width_for_tool(self):
        doc = self.document
        if self.tool == 'highlighter':
            return doc.highlighter_width(self.size_level)
        return doc.pen_width(self.size_level)

    def _on_drag_begin(self, gesture, x, y):
        if self.document is None:
            gesture.set_state(Gtk.EventSequenceState.DENIED)
            return
        self.area.grab_focus()
        ix, iy = self.to_image(x, y)
        self._drag_start = (ix, iy)
        tool = self.tool
        if tool == 'text':
            gesture.set_state(Gtk.EventSequenceState.CLAIMED)
            self.commit_text()
            self._start_text_at(ix, iy)
            return
        self.commit_text()
        if tool in ('pen', 'highlighter'):
            self._current = Stroke(((ix, iy),), self.color, self._width_for_tool(),
                                   highlighter=(tool == 'highlighter'))
        elif tool == 'crop':
            scale = self._layout()[0]
            handle = None
            if self._crop_rect is not None:
                handle = crop_handle_at(ix, iy, self._crop_rect, HANDLE_TOLERANCE / scale)
            if handle is None:
                # Start a new rectangle from the press point.
                cx = min(max(ix, 0.0), float(self.document.width))
                cy = min(max(iy, 0.0), float(self.document.height))
                self._crop_rect = (cx, cy, 0.0, 0.0)
                self._crop_start_rect = None
                self._drag_start = (cx, cy)
            else:
                self._crop_start_rect = self._crop_rect
            self._crop_handle = handle
        self.area.queue_draw()

    def _on_drag_update(self, gesture, dx, dy):
        if self.document is None or self._drag_start is None:
            return
        scale = self._layout()[0]
        sx, sy = self._drag_start
        ix, iy = sx + dx / scale, sy + dy / scale
        tool = self.tool
        doc = self.document
        if tool in ('pen', 'highlighter') and self._current is not None:
            last = self._current.points[-1]
            if math.hypot(ix - last[0], iy - last[1]) * scale >= 1.0:
                pts = self._current.points + ((ix, iy),)
                self._current = Stroke(pts, self._current.color, self._current.width,
                                       self._current.highlighter)
        elif tool == 'arrow':
            self._current = Arrow(sx, sy, ix, iy, self.color, self._width_for_tool())
        elif tool == 'rectangle':
            self._current = Rectangle(*normalize_rect(sx, sy, ix, iy), self.color,
                                      self._width_for_tool())
        elif tool in ('blur', 'pixelate'):
            x, y, w, h = normalize_rect(sx, sy, ix, iy)
            strength = (doc.pixel_block(self.size_level) if tool == 'pixelate'
                        else doc.blur_radius(self.size_level))
            self._current = Redaction(round(x), round(y), round(w), round(h), tool, strength)
        elif tool == 'crop':
            if self._crop_handle is None:
                cx = min(max(ix, 0.0), float(doc.width))
                cy = min(max(iy, 0.0), float(doc.height))
                self._crop_rect = normalize_rect(sx, sy, cx, cy)
            else:
                self._crop_rect = adjust_crop(self._crop_start_rect, self._crop_handle,
                                              dx / scale, dy / scale, doc.width, doc.height,
                                              min_size=min(8.0, doc.width, doc.height))
            self._emit_state()
        self.area.queue_draw()

    def _on_drag_end(self, gesture, dx, dy):
        if self.document is None:
            return
        current = self._current
        self._current = None
        self._drag_start = None
        doc = self.document
        scale = self._layout()[0]
        if isinstance(current, Stroke):
            doc.add(current)
        elif isinstance(current, Arrow):
            if math.hypot(current.x2 - current.x1, current.y2 - current.y1) * scale >= 4:
                doc.add(current)
        elif isinstance(current, Rectangle):
            if current.w * scale >= 3 and current.h * scale >= 3:
                doc.add(current)
        elif isinstance(current, Redaction):
            clamped = clamp_rect((current.x, current.y, current.w, current.h),
                                 doc.width, doc.height)
            if clamped and clamped[2] * scale >= 3 and clamped[3] * scale >= 3:
                doc.add(Redaction(*clamped, current.mode, current.strength))
        elif self.tool == 'crop':
            rect = self._crop_rect
            if rect is None or rect[2] < 1 or rect[3] < 1:
                self._reset_crop()
            self._emit_state()
        self.area.queue_draw()

    def _on_motion(self, _controller, x, y):
        if self.document is None:
            return
        handle = None
        if self.tool == 'crop' and self._crop_rect is not None:
            ix, iy = self.to_image(x, y)
            scale = self._layout()[0]
            handle = crop_handle_at(ix, iy, self._crop_rect, HANDLE_TOLERANCE / scale)
        self._update_cursor(handle)

    def _update_cursor(self, handle):
        if self.tool == 'crop':
            name = _CURSORS.get(handle, 'crosshair')
        elif self.tool == 'text':
            name = 'text'
        else:
            name = 'crosshair'
        self.area.set_cursor(Gdk.Cursor.new_from_name(name, None))

    # -- crop helpers -----------------------------------------------------

    def _reset_crop(self):
        if self.tool == 'crop' and self.document is not None:
            self._crop_rect = (0.0, 0.0, float(self.document.width),
                               float(self.document.height))
        else:
            self._crop_rect = None
        self._crop_handle = None
        self._crop_start_rect = None

    def _crop_matches_image(self):
        if self._crop_rect is None or self.document is None:
            return False
        x, y, w, h = self._crop_rect
        return x + w <= self.document.width and y + h <= self.document.height

    def crop_is_whole_image(self):
        if self._crop_rect is None or self.document is None:
            return True
        return clamp_rect(self._crop_rect, self.document.width,
                          self.document.height) in (None, (0, 0, self.document.width,
                                                           self.document.height))

    def _emit_state(self):
        if self.on_state_changed:
            self.on_state_changed()

    # -- text editing -----------------------------------------------------

    def _build_text_view(self):
        view = Gtk.TextView()
        view.update_property([Gtk.AccessibleProperty.LABEL], [_('Text')])
        view.add_css_class('maniculos-text')
        view.set_wrap_mode(Gtk.WrapMode.NONE)
        view.set_accepts_tab(False)
        view.set_left_margin(0)
        view.set_right_margin(0)
        view.set_top_margin(0)
        view.set_bottom_margin(0)
        view.set_halign(Gtk.Align.START)
        view.set_valign(Gtk.Align.START)
        view.set_visible(False)
        view.connect('preedit-changed', self._on_preedit_changed)
        view.get_buffer().connect('changed', lambda *_: self._size_text_view())
        keys = Gtk.EventControllerKey()
        keys.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        keys.connect('key-pressed', self._on_text_key)
        view.add_controller(keys)
        self.add_overlay(view)
        self.text_view = view

        self._text_css = Gtk.CssProvider()
        display = Gdk.Display.get_default()
        if display is not None:
            Gtk.StyleContext.add_provider_for_display(
                display, self._text_css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 1)

    def is_editing_text(self):
        return self.text_view.get_visible()

    def _on_preedit_changed(self, _view, preedit):
        self._preedit = preedit
        self._size_text_view()

    def _on_text_key(self, controller, keyval, _keycode, state):
        enter = keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter, Gdk.KEY_ISO_Enter)
        if not (enter or keyval == Gdk.KEY_Escape):
            return False
        if enter and state & Gdk.ModifierType.SHIFT_MASK:
            return False  # Shift+Enter starts a new line
        # The input method sees the key first: one that is composing uses
        # Enter to commit and Escape to cancel. Some (like m17n's Latin
        # methods) commit what they hold and pass the key on, and then it
        # still finishes the box instead of adding a new line.
        event = controller.get_current_event()
        if event is not None and self.text_view.im_context_filter_keypress(event):
            return True
        self.commit_text()
        return True

    def _text_size(self):
        return self.document.text_size(self.size_level)

    def _style_text_view(self):
        if self.document is None:
            return
        scale = self._layout()[0] if self.area.get_width() > 0 else 1.0
        settings = Gtk.Settings.get_default()
        # GTK grows CSS font sizes with the desktop's text scaling; undo
        # that so the box shows the text at the size it will be drawn.
        dpi = settings.props.gtk_xft_dpi if settings else -1
        text_scale = dpi / 1024.0 / 96.0 if dpi and dpi > 0 else 1.0
        size = max(1.0, self._text_size() * scale / text_scale)
        r, g, b, a = self.color
        self._text_css.load_from_string(
            'textview.maniculos-text, textview.maniculos-text > text {'
            f' font-family: "{TEXT_FONT_FAMILY}"; font-size: {size:.2f}px;'
            f' color: rgba({round(r * 255)}, {round(g * 255)}, {round(b * 255)}, {a:.3f});'
            f' caret-color: rgba({round(r * 255)}, {round(g * 255)}, {round(b * 255)}, 1);'
            ' }')
        self._size_text_view()

    def _size_text_view(self):
        """Make the box exactly as big as the text will be when drawn,
        with room for the caret and the next letter."""
        if self.document is None or self.area.get_width() <= 0:
            return
        buf = self.text_view.get_buffer()
        text = buf.get_text(buf.get_start_iter(), buf.get_end_iter(), False)
        if self._preedit:
            # Make room for what the input method is composing at the caret.
            at = buf.get_iter_at_mark(buf.get_insert()).get_offset()
            text = text[:at] + self._preedit + text[at:]
        size = self._text_size()
        w, h = text_extents(text + 'M', size)
        scale = self._layout()[0]
        self.text_view.set_size_request(math.ceil(w * scale) + 2, math.ceil(h * scale))

    def _start_text_at(self, ix, iy):
        """Open the text box at an image point, or re-open the text
        annotation under it."""
        doc = self.document
        for index in range(len(doc.annotations) - 1, -1, -1):
            ann = doc.annotations[index]
            if isinstance(ann, Text):
                x, y, w, h = ann.bounds()
                if x <= ix <= x + w and y <= iy <= y + h:
                    self._open_text_editor(index, ann)
                    return
        if not (0 <= ix <= doc.width and 0 <= iy <= doc.height):
            return
        # Put the click at the middle of the first line.
        line_height = self._text_size() * 1.2
        self._edit_index = None
        self._edit_origin = (ix, iy - line_height / 2)
        self.text_view.get_buffer().set_text('')
        self._show_text_view()

    def _open_text_editor(self, index, ann):
        self._edit_index = index
        self._edit_origin = (ann.x, ann.y)
        self.color = ann.color
        self.size_level = self._closest_size_level(ann.size)
        self.text_view.get_buffer().set_text(ann.text)
        self._display_cache = None
        self._show_text_view()
        self.area.queue_draw()
        # Let the window show this text's colour and size in the tool row.
        self._emit_state()

    def _closest_size_level(self, size):
        doc = self.document
        levels = range(4)
        return min(levels, key=lambda lv: abs(doc.text_size(lv) - size))

    def _show_text_view(self):
        self._style_text_view()
        self._place_text_view()
        self.text_view.set_visible(True)
        self.text_view.grab_focus()
        buf = self.text_view.get_buffer()
        buf.place_cursor(buf.get_end_iter())
        self._emit_state()

    def _place_text_view(self):
        if self.document is None or self._edit_origin is None:
            return
        wx, wy = self.to_widget(*self._edit_origin)
        self.text_view.set_margin_start(max(0, round(wx)))
        self.text_view.set_margin_top(max(0, round(wy)))
        GLib.idle_add(self._restyle_once)

    def _restyle_once(self):
        if self.is_editing_text():
            self._style_text_view()
        return GLib.SOURCE_REMOVE

    def commit_text(self):
        """Finish the open text box, if any, adding it to the document."""
        if not self.is_editing_text():
            return
        buf = self.text_view.get_buffer()
        text = buf.get_text(buf.get_start_iter(), buf.get_end_iter(), False).rstrip()
        index = self._edit_index
        origin = self._edit_origin
        self._hide_text_view()
        doc = self.document
        if doc is None or origin is None:
            return
        new = Text(origin[0], origin[1], text, self.color, self._text_size()) if text.strip() else None
        if index is None:
            if new is not None:
                doc.add(new)
        elif new != doc.annotations[index]:
            doc.replace(index, new)
        self.area.queue_draw()

    def cancel_text(self):
        if self.is_editing_text():
            self._hide_text_view()
            self.area.queue_draw()

    def _hide_text_view(self):
        self.text_view.set_visible(False)
        self._edit_index = None
        self._edit_origin = None
        self._preedit = ''
        self._display_cache = None
        self.area.grab_focus()
        self._emit_state()
