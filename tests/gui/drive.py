#!/usr/bin/env python3
# drive.py
#
# Copyright 2026 Matthew Samson
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Drive the real window through every tool and save screenshots.

Run only through run-headless.sh, which puts it in a private, headless
compositor session. Usage:

    drive.py GRESOURCE OUTDIR            # empty state, paste, all tools, crop
    drive.py GRESOURCE OUTDIR IMAGE.png  # open a file from the command line
"""

import math
import os
import sys
import traceback

import gi
gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
gi.require_version('Graphene', '1.0')
from gi.repository import Gio, GLib, Graphene, Gtk  # noqa: E402

import cairo  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
sys.path.insert(0, ROOT)

GRESOURCE, OUTDIR = sys.argv[1], sys.argv[2]
OPEN_PATH = sys.argv[3] if len(sys.argv) > 3 else None
Gio.Resource.load(GRESOURCE)._register()

from src.main import ManiculosApplication  # noqa: E402
from src import imageio  # noqa: E402
from src.annotations import Text  # noqa: E402

failures = []


def check(condition, message):
    print(('PASS ' if condition else 'FAIL ') + message, flush=True)
    if not condition:
        failures.append(message)


def fake_screenshot(path=None):
    """A made-up settings window with something private on it."""
    w, h = 1600, 1000
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
    cr = cairo.Context(surface)
    cr.set_source_rgb(0.98, 0.98, 0.98)
    cr.paint()
    cr.set_source_rgb(0.92, 0.92, 0.92)
    cr.rectangle(0, 0, w, 70)
    cr.fill()
    cr.set_source_rgb(0.95, 0.95, 0.96)
    cr.rectangle(0, 70, 360, h - 70)
    cr.fill()
    cr.select_font_face('Sans', cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    cr.set_font_size(30)
    cr.set_source_rgb(0.15, 0.15, 0.15)
    cr.move_to(640, 46)
    cr.show_text('Account Settings')
    cr.select_font_face('Sans', cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
    cr.set_font_size(26)
    for i, item in enumerate(('Profile', 'Billing', 'Security', 'Notifications', 'Devices')):
        cr.move_to(40, 140 + i * 64)
        cr.show_text(item)
    rows = (('Name', 'Ada Example'), ('Email', 'ada@example.invalid'),
            ('Card number', '4929 1234 5678 9012'), ('Phone', '+1 555 0100 2233'),
            ('Plan', 'Family, renews 1 March'))
    for i, (label, value) in enumerate(rows):
        y = 170 + i * 110
        cr.set_source_rgb(0.45, 0.45, 0.45)
        cr.move_to(420, y)
        cr.show_text(label)
        cr.set_source_rgb(0.1, 0.1, 0.1)
        cr.move_to(700, y)
        cr.show_text(value)
        cr.set_source_rgb(0.88, 0.88, 0.88)
        cr.rectangle(420, y + 30, 1120, 2)
        cr.fill()
    cr.set_source_rgb(0.21, 0.52, 0.89)
    cr.rectangle(1300, 860, 240, 70)
    cr.fill()
    cr.set_source_rgb(1, 1, 1)
    cr.move_to(1345, 905)
    cr.show_text('Save plan')
    surface.flush()
    if path:
        surface.write_to_png(path)
    return surface


class FakeGesture:
    def set_state(self, _state):
        pass


def drag(canvas, points):
    """Press at the first image point, move through the rest, release."""
    g = FakeGesture()
    x0, y0 = canvas.to_widget(*points[0])
    canvas._on_drag_begin(g, x0, y0)
    dx = dy = 0
    for p in points[1:]:
        x, y = canvas.to_widget(*p)
        dx, dy = x - x0, y - y0
        canvas._on_drag_update(g, dx, dy)
    canvas._on_drag_end(g, dx, dy)


def shoot(win, name):
    width, height = win.get_width(), win.get_height()
    paintable = Gtk.WidgetPaintable.new(win.get_content())
    context = GLib.MainContext.default()
    # Let button transitions (about 200 ms in Adwaita) settle.
    settle_until = GLib.get_monotonic_time() + 500_000
    while GLib.get_monotonic_time() < settle_until:
        context.iteration(False)
    node = None
    for _attempt in range(200):
        # Let pending layout and drawing finish before taking the picture.
        while context.pending():
            context.iteration(False)
        snapshot = Gtk.Snapshot()
        paintable.snapshot(snapshot, width, height)
        node = snapshot.to_node()
        if node is not None:
            break
        context.iteration(True)
    if node is None:
        raise RuntimeError('window did not draw')
    rect = Graphene.Rect().init(0, 0, width, height)
    texture = win.get_renderer().render_texture(node, rect)
    path = os.path.join(OUTDIR, name)
    texture.save_to_png(path)
    print('SHOT ' + path, flush=True)


def steps_full(app, win):
    canvas = win.canvas

    def empty():
        check(win.stack.get_visible_child_name() == 'empty', 'starts on the empty page')
        check(not win.lookup_action('copy').get_enabled(), 'copy is off with no image')
        shoot(win, '01-empty-state.png')
        # Put an image on the clipboard the way another app would.
        imageio.set_clipboard_image(win.get_clipboard(), fake_screenshot())

    def paste():
        win.activate_action('win.paste', None)

    def pasted():
        check(win.document is not None, 'paste opened the clipboard image')
        if win.document is None:
            raise RuntimeError('nothing pasted')
        check((win.document.width, win.document.height) == (1600, 1000), 'pasted at full size')
        check(win.stack.get_visible_child_name() == 'editor', 'editor is showing')

    def tools():
        doc = win.document
        win.tool_group.set_active_name('pen')
        win._set_color((0.878, 0.106, 0.141, 1.0))
        circle = [(1450 + 150 * math.cos(t / 20 * 2 * math.pi),
                   895 + 70 * math.sin(t / 20 * 2 * math.pi)) for t in range(22)]
        drag(canvas, circle)
        win.tool_group.set_active_name('highlighter')
        win._set_color((0.965, 0.827, 0.176, 1.0))
        drag(canvas, [(690, 172), (900, 170), (1010, 171)])
        win.tool_group.set_active_name('arrow')
        win._set_color((0.878, 0.106, 0.141, 1.0))
        win.size_dropdown.set_selected(2)
        drag(canvas, [(1050, 720), (1150, 800), (1280, 880)])
        win.tool_group.set_active_name('rectangle')
        win._set_color((0.208, 0.518, 0.894, 1.0))
        win.size_dropdown.set_selected(1)
        drag(canvas, [(405, 255), (900, 300), (1100, 315)])
        win.tool_group.set_active_name('pixelate')
        drag(canvas, [(690, 370), (1000, 400), (1000, 410)])
        win.tool_group.set_active_name('blur')
        drag(canvas, [(690, 480), (1000, 510), (1000, 520)])
        check(len(doc.annotations) == 6, 'six annotations added by dragging')
        win.tool_group.set_active_name('text')
        win._set_color((0.878, 0.106, 0.141, 1.0))
        win.size_dropdown.set_selected(2)
        drag(canvas, [(1080, 640)])
        check(canvas.is_editing_text(), 'text tool opens an editable box')
        canvas.text_view.get_buffer().set_text('Café plan ☞ naïve')

    def text_editing():
        shoot(win, '03-text-editing.png')
        # Ctrl+Z inside the box is text undo, not image undo.
        before = len(win.document.annotations)
        win.activate_action('win.undo', None)
        check(len(win.document.annotations) == before, 'undo while typing leaves the image alone')
        canvas.text_view.get_buffer().set_text('Café plan ☞ naïve')
        canvas.commit_text()
        check(not canvas.is_editing_text(), 'text box closes on commit')
        last = win.document.annotations[-1]
        check(isinstance(last, Text) and last.text == 'Café plan ☞ naïve',
              'text annotation keeps accented letters')
        win.tool_group.set_active_name('pen')

    def annotated():
        shoot(win, '02-annotated.png')
        export = os.path.join(OUTDIR, 'export-annotated.png')
        with open(export, 'wb') as fh:
            fh.write(win.document.png_bytes())
        out = cairo.ImageSurface.create_from_png(export)
        check((out.get_width(), out.get_height()) == (1600, 1000), 'export is full resolution')
        # Copy puts the flattened image on the clipboard.
        win.activate_action('win.copy', None)
        check(not win.dirty, 'copy marks the image as handed off')

        def on_read(cb, result):
            try:
                texture = cb.read_texture_finish(result)
                ok = texture is not None and texture.get_width() == 1600
            except GLib.Error:
                ok = False
            check(ok, 'clipboard holds the 1600x1000 result after Copy')
        win.get_clipboard().read_texture_async(None, on_read)

    def re_edit_text():
        # Clicking an existing text box with the text tool reopens it.
        doc = win.document
        last = doc.annotations[-1]
        win.tool_group.set_active_name('text')
        drag(canvas, [(last.x + 10, last.y + 10)])
        check(canvas.is_editing_text() and canvas._edit_index == len(doc.annotations) - 1,
              'clicking existing text reopens it')
        canvas.text_view.get_buffer().set_text('Café plan ☞ naïve!')
        canvas.commit_text()
        check(doc.annotations[-1].text.endswith('!'), 'edited text replaces the old one')
        win.activate_action('win.undo', None)
        check(doc.annotations[-1].text == 'Café plan ☞ naïve', 'undo brings back the old text')
        win.tool_group.set_active_name('pen')

    def crop():
        win.tool_group.set_active_name('crop')
        check(win.crop_box.get_visible() and not win.style_box.get_visible(),
              'crop shows Crop and Cancel instead of colour and size')
        # Drag the top-left handle in, then the bottom-right one.
        drag(canvas, [(0, 0), (200, 80), (380, 100)])
        drag(canvas, [(1600, 1000), (1580, 960), (1560, 950)])
        rect = canvas.crop_rect
        check(rect is not None and abs(rect[0] - 380) < 1 and abs(rect[1] - 100) < 1,
              'handles move the crop edges')
        shoot(win, '04-crop.png')

    def crop_apply():
        win.activate_action('win.crop-apply', None)
        doc = win.document
        size = (doc.width, doc.height)
        check(abs(size[0] - 1180) <= 1 and abs(size[1] - 850) <= 1,
              'crop applied (%dx%d)' % size)
        check(canvas.tool == 'pen', 'back to the previous tool after cropping')
        win.activate_action('win.rotate-right', None)
        check((doc.width, doc.height) == (size[1], size[0]), 'rotated right')
        shoot(win, '05-cropped-rotated.png')

    def re_edit_after_crop_rotate():
        # Text added above the redactions is still an object after the crop
        # and rotate, and the text tool reopens it.
        doc = win.document
        texts = [(i, a) for i, a in enumerate(doc.annotations) if isinstance(a, Text)]
        check(len(texts) == 1 and texts[0][1].text == 'Café plan ☞ naïve',
              'text is still an object after crop and rotate')
        if not texts:
            return
        index, ann = texts[0]
        x, y, w, h = ann.bounds()
        check(0 <= x and x + w <= doc.width and 0 <= y and y + h <= doc.height,
              'rotated text lies inside the image')
        before = len(doc.annotations)
        win.tool_group.set_active_name('text')
        drag(canvas, [(x + w / 2, y + h / 2)])
        buf = canvas.text_view.get_buffer()
        shown = buf.get_text(buf.get_start_iter(), buf.get_end_iter(), False)
        check(canvas.is_editing_text() and canvas._edit_index == index
              and shown == 'Café plan ☞ naïve',
              'clicking the text after crop and rotate reopens it with its text')
        shoot(win, '05b-text-reopened-after-rotate.png')
        buf.set_text('Café plan ☞ naïve!')
        canvas.commit_text()
        edited = doc.annotations[index]
        check(len(doc.annotations) == before and edited.text.endswith('!')
              and (edited.x, edited.y) == (ann.x, ann.y),
              'edit after crop and rotate replaces the text in place')
        win.activate_action('win.undo', None)
        check(doc.annotations[index] == ann, 'undo brings back the text before the edit')
        win.tool_group.set_active_name('pen')

    def undo_all():
        doc = win.document
        win.activate_action('win.undo', None)
        win.activate_action('win.undo', None)
        check((doc.width, doc.height) == (1600, 1000), 'undo reverses rotate and crop')
        check(len(doc.annotations) == 7, 'annotations are back as objects after undo')
        win.activate_action('win.redo', None)
        check(abs(doc.width - 1180) <= 1 and abs(doc.height - 850) <= 1,
              'redo re-applies the crop')
        win.activate_action('win.undo', None)
        while doc.can_undo():
            doc.undo()
        check(doc.annotations == () and doc.width == 1600, 'undo all the way to the original')

    def dialogs():
        app.activate_action('shortcuts', None)
        dialog = win.get_visible_dialog()
        check(dialog is not None, 'keyboard shortcuts dialog opens')
        if dialog is not None:
            dialog.force_close()
        app.activate_action('about', None)
        dialog = win.get_visible_dialog()
        check(dialog is not None, 'about dialog opens')
        if dialog is not None:
            dialog.force_close()

    return [empty, paste, pasted, tools, text_editing, annotated, re_edit_text,
            crop, crop_apply, re_edit_after_crop_rotate, undo_all, dialogs]


def steps_open(app, win):
    def opened():
        check(win.document is not None, 'command-line file opened')
        if win.document is not None:
            check((win.document.width, win.document.height) == (1600, 1000), 'file at full size')
            check(win.window_title.get_subtitle() == os.path.basename(OPEN_PATH),
                  'file name shown in the title')
        shoot(win, '06-opened-from-command-line.png')
    return [opened]


def main():
    os.makedirs(OUTDIR, exist_ok=True)
    app = ManiculosApplication('test')
    state = {'steps': None}

    def run_next():
        win = app.props.active_window
        if win is None:
            return GLib.SOURCE_CONTINUE
        if state['steps'] is None:
            state['steps'] = (steps_open if OPEN_PATH else steps_full)(app, win)
        if not state['steps']:
            app.quit()
            return GLib.SOURCE_REMOVE
        step = state['steps'].pop(0)
        print('STEP ' + step.__name__, flush=True)
        try:
            step()
        except Exception:
            traceback.print_exc()
            failures.append(step.__name__)
            app.quit()
            return GLib.SOURCE_REMOVE
        return GLib.SOURCE_CONTINUE

    GLib.timeout_add(700, run_next)
    argv = ['maniculos'] + ([OPEN_PATH] if OPEN_PATH else [])
    app.run(argv)
    print('RESULT %s (%d failures)' % ('FAIL' if failures else 'OK', len(failures)), flush=True)
    return 1 if failures else 0


if __name__ == '__main__':
    if OPEN_PATH and not os.path.exists(OPEN_PATH):
        fake_screenshot(OPEN_PATH)
    sys.exit(main())
