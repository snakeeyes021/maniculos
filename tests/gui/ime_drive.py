#!/usr/bin/env python3
# ime_drive.py
#
# Copyright 2026 Matthew Samson
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Type into the text box through a real input method.

Run only through run-ime.sh, which starts a private IBus daemon in a
private, headless compositor session. Keys are real key presses from a
Wayland virtual keyboard inside that session, so they go through GTK's
input method module exactly as typing does. Usage:

    ime_drive.py GRESOURCE OUTDIR IMAGE.png ibus     # IBus engines
    ime_drive.py GRESOURCE OUTDIR IMAGE.png simple   # GTK's own dead keys
"""

import os
import sys
import time
import traceback

import gi
gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
gi.require_version('Graphene', '1.0')
from gi.repository import Gio, GLib, Graphene, Gtk  # noqa: E402

import cairo  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

GRESOURCE, OUTDIR, IMAGE, MODE = sys.argv[1:5]
Gio.Resource.load(GRESOURCE)._register()

from src.main import ManiculosApplication  # noqa: E402
from src.annotations import Text, text_extents  # noqa: E402
from vkbd import VirtualKeyboard  # noqa: E402

RED = (0.878, 0.106, 0.141, 1.0)
failures = []


def check(condition, message):
    print(('PASS ' if condition else 'FAIL ') + message, flush=True)
    if not condition:
        failures.append(message)


def note(message):
    print('NOTE ' + message, flush=True)


def plain_image(path):
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, 1200, 700)
    cr = cairo.Context(surface)
    cr.set_source_rgb(0.97, 0.97, 0.97)
    cr.paint()
    surface.write_to_png(path)


def pump(ms):
    """Run the main loop for ms milliseconds."""
    context = GLib.MainContext.default()
    end = GLib.get_monotonic_time() + ms * 1000
    while GLib.get_monotonic_time() < end:
        if not context.iteration(False):
            time.sleep(0.002)


def wait_for(predicate, ms=5000):
    end = GLib.get_monotonic_time() + ms * 1000
    while GLib.get_monotonic_time() < end:
        if predicate():
            return True
        pump(20)
    return predicate()


def shoot(win, name):
    pump(400)
    paintable = Gtk.WidgetPaintable.new(win.get_content())
    snapshot = Gtk.Snapshot()
    paintable.snapshot(snapshot, win.get_width(), win.get_height())
    node = snapshot.to_node()
    rect = Graphene.Rect().init(0, 0, win.get_width(), win.get_height())
    texture = win.get_renderer().render_texture(node, rect)
    path = os.path.join(OUTDIR, name)
    texture.save_to_png(path)
    print('SHOT ' + path, flush=True)


class FakeGesture:
    def set_state(self, _state):
        pass


def click(canvas, ix, iy):
    x, y = canvas.to_widget(ix, iy)
    g = FakeGesture()
    canvas._on_drag_begin(g, x, y)
    canvas._on_drag_end(g, 0, 0)


class Session:
    def __init__(self, win):
        self.win = win
        self.canvas = win.canvas
        self.view = self.canvas.text_view
        self.preedits = []
        self.view.connect('preedit-changed', lambda _v, s: self.preedits.append(s))
        self.vk = VirtualKeyboard()

    def text(self):
        buf = self.view.get_buffer()
        return buf.get_text(buf.get_start_iter(), buf.get_end_iter(), False)

    def preedit(self):
        return self.preedits[-1] if self.preedits else ''

    def type(self, chars, gap=60):
        for ch in chars:
            self.vk.char(ch)
            pump(gap)
        pump(200)

    def key(self, name, shift=False):
        self.vk.key(name, shift)
        pump(300)

    def open_box(self, ix, iy):
        self.win.tool_group.set_active_name('text')
        self.win._set_color(RED)
        self.win.size_dropdown.set_selected(2)
        click(self.canvas, ix, iy)
        pump(300)
        self.preedits.clear()
        return self.canvas.is_editing_text() and self.view.has_focus()

    def finish_with_enter(self, expected, label):
        """Enter with nothing composing finishes the box."""
        count = len(self.win.document.annotations)
        self.key('Return')
        check(not self.canvas.is_editing_text(), label + ': a second Enter finishes the box')
        anns = self.win.document.annotations
        ok = len(anns) == count + 1 and isinstance(anns[-1], Text) and anns[-1].text == expected
        check(ok, label + ': the annotation holds %r (got %r)'
              % (expected, anns[-1].text if anns else None))


def ibus_bus():
    gi.require_version('IBus', '1.0')
    from gi.repository import IBus
    IBus.init()
    address = IBus.get_address() or ''
    private = os.environ['XDG_RUNTIME_DIR']
    check(address.startswith('unix:path=' + private + '/'),
          'IBus address is inside the private session (%s)' % address)
    if not address.startswith('unix:path=' + private + '/'):
        raise SystemExit('refusing to type: IBus address is not private')
    bus = IBus.Bus.new()
    check(bus.is_connected(), 'connected to the private IBus daemon')
    return bus


def set_engine(bus, name):
    if name not in [e.get_name() for e in bus.list_engines()]:
        note('IBus engine %s is not installed: skipped' % name)
        return False
    bus.set_global_engine(name)
    pump(300)
    engine = bus.get_global_engine()
    got = engine.get_name() if engine else None
    check(got == name, 'IBus engine is %s (got %s)' % (name, got))
    return got == name


def steps_ibus(s, bus):
    win, canvas = s.win, s.canvas

    check(s.open_box(150, 120), 'text box opens and has keyboard focus')
    check(wait_for(lambda: bool(bus.current_input_context())),
          'the text box has a focused IBus input context: GTK uses the ibus module')
    note('focused input context: %s' % bus.current_input_context())

    # 1. m17n Latin postfix: e' é, n~ ñ, u" ü, each composed in a preedit.
    if set_engine(bus, 'm17n:t:latn-post'):
        s.type("Cafe'")
        check(s.preedit() == 'é', "m17n: e' composes é in the preedit (got %r)" % s.preedit())
        shoot(win, '08-ime-m17n-composing.png')
        s.type(' man~ana u"ber nai"ve')
        note('m17n preedits seen: %r' % s.preedits)
        check(s.text() == 'Café mañana über naïv' and s.preedit() == 'e',
              'm17n: the text is committed but for the last letter, still composing '
              '(%r + preedit %r)' % (s.text(), s.preedit()))
        shoot(win, '08-ime-m17n-typed.png')
        # m17n commits the pending letter on Enter and passes the key on,
        # so one Enter finishes the box with the whole text in it.
        count = len(win.document.annotations)
        s.key('Return')
        anns = win.document.annotations
        check(not canvas.is_editing_text() and len(anns) == count + 1
              and anns[-1].text == 'Café mañana über naïve',
              'm17n: Enter commits the pending letter and finishes the box (got %r)'
              % (anns[-1].text if len(anns) > count else s.text()))

    # 2. IBus's own compose: the simple engine with a US international
    #    layout, whose ' " ~ keys are dead keys.
    if set_engine(bus, 'xkb:us:intl:eng'):
        check(s.open_box(150, 260), 'second text box opens')
        s.vk.set_keymap('us', 'intl')
        s.type("'e")
        note('dead key preedits seen: %r' % s.preedits)
        s.type(' ~n "u')
        got = s.text()
        check(got == 'é ñ ü', 'IBus dead keys compose é ñ ü (got %r)' % got)
        s.vk.set_keymap('us')
        s.finish_with_enter('é ñ ü', 'dead keys')

    # 3. Pinyin: a preedit with candidates, committed by Space and by Enter.
    if set_engine(bus, 'libpinyin'):
        check(s.open_box(150, 400), 'third text box opens')
        s.type('nihao', gap=150)
        note('pinyin preedit after "nihao": %r' % s.preedit())
        check(s.preedit() != '' and s.text() == '',
              'pinyin: "nihao" is a preedit, not yet text (preedit %r)' % s.preedit())
        need = text_extents(s.preedit(), canvas._text_size())[0] * canvas._layout()[0]
        check(s.view.get_width() >= need,
              'pinyin: the box is wide enough for the preedit (%d >= %.0f px)'
              % (s.view.get_width(), need))
        shoot(win, '08-ime-pinyin-preedit.png')
        s.key('space')
        check(s.text() == '你好', 'pinyin: Space commits the first candidate (got %r)' % s.text())
        s.type('shijie', gap=150)
        note('pinyin preedit after "shijie": %r' % s.preedit())
        shoot(win, '08-ime-pinyin-preedit-2.png')
        s.key('Return')
        after = s.text()
        note('pinyin text after Enter while composing: %r, open %s'
             % (after, canvas.is_editing_text()))
        check(canvas.is_editing_text(), 'pinyin: Enter while composing leaves the box open')
        check(after.startswith('你好') and len(after) > 2 and '\n' not in after,
              'pinyin: Enter commits the composition into the box (got %r)' % after)
        shoot(win, '08-ime-pinyin-committed.png')
        s.finish_with_enter(after, 'pinyin')

        # Fast typing: the whole word and Enter in one burst, before the
        # input method has answered the first key.
        check(s.open_box(650, 400), 'fourth text box opens')
        for ch in 'nihao':
            s.vk.char(ch)
        s.vk.key('Return')
        pump(1500)
        burst = s.text()
        note('pinyin burst: text %r, preedit %r, open %s'
             % (burst, s.preedit(), canvas.is_editing_text()))
        check(canvas.is_editing_text() and burst != '' and '\n' not in burst,
              'pinyin: a fast burst ending in Enter commits into the box (got %r)' % burst)
        if canvas.is_editing_text():
            # Escape while composing drops the composition, not the box.
            s.type('zhong', gap=150)
            check(s.preedit() != '', 'pinyin: "zhong" is composing (%r)' % s.preedit())
            s.key('Escape')
            check(canvas.is_editing_text() and s.text() == burst and s.preedit() == '',
                  'pinyin: Escape while composing cancels it and keeps the box open '
                  '(text %r, preedit %r)' % (s.text(), s.preedit()))
            s.finish_with_enter(burst, 'pinyin burst')


def steps_simple(s):
    check(s.open_box(150, 120), 'text box opens and has keyboard focus')
    s.vk.set_keymap('us', 'intl')
    s.type("Caf'e")
    note('dead key preedits seen: %r' % s.preedits)
    s.type(' ma~nana "uber na"ive')
    got = s.text()
    check(got == 'Café mañana über naïve', 'GTK dead keys compose é ñ ü ï (got %r)' % got)
    shoot(s.win, '08-ime-gtk-dead-keys.png')
    s.vk.set_keymap('us')
    s.finish_with_enter('Café mañana über naïve', 'GTK dead keys')


def check_export(win):
    doc = win.document
    path = os.path.join(OUTDIR, '08-ime-export-%s.png' % MODE)
    with open(path, 'wb') as fh:
        fh.write(doc.png_bytes())
    print('SHOT ' + path, flush=True)
    out = cairo.ImageSurface.create_from_png(path)
    stride, data = out.get_stride(), out.get_data()
    for ann in doc.annotations:
        if not isinstance(ann, Text):
            continue
        x, y, w, h = (int(v) for v in ann.bounds())
        red = 0
        for py in range(max(0, y), min(out.get_height(), y + h)):
            for px in range(max(0, x), min(out.get_width(), x + w)):
                b, g, r = data[py * stride + px * 4:py * stride + px * 4 + 3]
                if r > 150 and g < 110 and b < 110:
                    red += 1
        check(red > 200, 'export draws %r (%d text pixels)' % (ann.text, red))


def main():
    os.makedirs(OUTDIR, exist_ok=True)
    if not os.path.exists(IMAGE):
        plain_image(IMAGE)
    app = ManiculosApplication('test')

    def run():
        win = app.props.active_window
        if win is None or win.document is None:
            return GLib.SOURCE_CONTINUE
        try:
            pump(500)
            s = Session(win)
            if MODE == 'ibus':
                steps_ibus(s, ibus_bus())
            else:
                steps_simple(s)
            shoot(win, '08-ime-%s-final.png' % MODE)
            check_export(win)
            s.vk.close()
        except BaseException:
            traceback.print_exc()
            failures.append('exception')
        app.quit()
        return GLib.SOURCE_REMOVE

    GLib.timeout_add(700, run)
    app.run(['maniculos', IMAGE])
    print('RESULT %s (%d failures)' % ('FAIL' if failures else 'OK', len(failures)), flush=True)
    return 1 if failures else 0


if __name__ == '__main__':
    sys.exit(main())
