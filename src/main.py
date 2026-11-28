# main.py
#
# Copyright 2026 Matthew Samson
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Application entry point and lifecycle manager for Maniculos."""

import os
import sys
from gettext import gettext as _

import gi

gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')

from gi.repository import Adw, Gdk, Gio, Gtk  # noqa: E402

from .window import ManiculosWindow  # noqa: E402

APP_ID = 'tech.redfoxlabs.Maniculos'

SHORTCUTS = (
    (_('Image'), (
        (_('Paste image'), '<Control>v'),
        (_('Open image'), '<Control>o'),
        (_('Copy image'), '<Control>c'),
        (_('Save as PNG'), '<Control>s'),
    )),
    (_('Editing'), (
        (_('Undo'), '<Control>z'),
        (_('Redo'), '<Control><Shift>z'),
        (_('Finish text'), 'Return'),
        (_('New line in text'), '<Shift>Return'),
        (_('Apply crop'), 'Return'),
        (_('Cancel crop'), 'Escape'),
    )),
    (_('General'), (
        (_('Keyboard shortcuts'), '<Control>question'),
        (_('Quit'), '<Control>q'),
    )),
)


class ManiculosApplication(Adw.Application):
    """The main application singleton class."""

    def __init__(self, version='0.1.0'):
        super().__init__(
            application_id=APP_ID,
            flags=Gio.ApplicationFlags.HANDLES_OPEN,
            resource_base_path='/tech/redfoxlabs/Maniculos'
        )
        self.version = version
        self.create_action('quit', self.on_quit_action, ['<control>q'])
        self.create_action('about', self.on_about_action)
        self.create_action('shortcuts', self.on_shortcuts_action, ['<control>question'])

        self.set_accels_for_action('win.open', ['<control>o'])
        self.set_accels_for_action('win.paste', ['<control>v'])
        self.set_accels_for_action('win.copy', ['<control>c'])
        self.set_accels_for_action('win.save', ['<control>s'])
        self.set_accels_for_action('win.undo', ['<control>z'])
        self.set_accels_for_action('win.redo', ['<control><shift>z', '<control>y'])

    def _load_css(self):
        if getattr(self, '_css_loaded', False):
            return
        self._css_loaded = True
        provider = Gtk.CssProvider()
        try:
            provider.load_from_resource('/tech/redfoxlabs/Maniculos/style.css')
        except Exception:
            css_path = os.path.join(os.path.dirname(__file__), 'style.css')
            if os.path.exists(css_path):
                provider.load_from_path(css_path)
        display = Gdk.Display.get_default()
        if display:
            Gtk.StyleContext.add_provider_for_display(
                display, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

    def _window(self):
        self._load_css()
        win = self.props.active_window
        if not win:
            win = ManiculosWindow(application=self)
        return win

    def do_activate(self):
        self._window().present()

    def do_open(self, files, n_files, hint):
        win = self._window()
        win.present()
        if files:
            win.open_file(files[0])

    def on_quit_action(self, *_args):
        win = self.props.active_window
        if win:
            win.close()
        else:
            self.quit()

    def on_about_action(self, *_args):
        about = Adw.AboutDialog(
            application_name='Maniculos',
            application_icon=APP_ID,
            developer_name='Matthew Samson',
            version=self.version,
            comments=_('Mark up screenshots'),
            translator_credits=_('translator-credits'),
            developers=['Matthew Samson'],
            copyright='© 2026 Matthew Samson',
            license_type=Gtk.License.GPL_3_0,
        )
        about.present(self.props.active_window)

    def on_shortcuts_action(self, *_args):
        if not hasattr(Adw, 'ShortcutsDialog'):
            return
        dialog = Adw.ShortcutsDialog()
        for title, items in SHORTCUTS:
            section = Adw.ShortcutsSection(title=title)
            for label, accel in items:
                section.add(Adw.ShortcutsItem(title=label, accelerator=accel))
            dialog.add(section)
        dialog.present(self.props.active_window)

    def create_action(self, name, callback, shortcuts=None):
        action = Gio.SimpleAction.new(name, None)
        action.connect('activate', callback)
        self.add_action(action)
        if shortcuts:
            self.set_accels_for_action(f'app.{name}', shortcuts)


def main(version):
    """The application's entry point."""
    app = ManiculosApplication(version)
    return app.run(sys.argv)
