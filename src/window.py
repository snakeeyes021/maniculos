# window.py
#
# Copyright 2026 Matthew Samson
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Main window for Maniculos."""

import os
from gettext import gettext as _

from gi.repository import Adw, Gdk, Gio, GLib, Gtk

from .canvas import Canvas
from .document import Document
from . import imageio

PALETTE = (
    ('#e01b24', _('Red')),
    ('#ff7800', _('Orange')),
    ('#f6d32d', _('Yellow')),
    ('#33d17a', _('Green')),
    ('#3584e4', _('Blue')),
    ('#9141ac', _('Purple')),
    ('#000000', _('Black')),
    ('#ffffff', _('White')),
)

IMAGE_TYPES = ('image/png', 'image/jpeg', 'image/webp', 'image/gif',
               'image/bmp', 'image/tiff')


def _hex_to_rgba(value):
    rgba = Gdk.RGBA()
    rgba.parse(value)
    return (rgba.red, rgba.green, rgba.blue, rgba.alpha)


def _set_accessible_label(widget, label):
    widget.update_property([Gtk.AccessibleProperty.LABEL], [label])


def _label_menu_button(button, label):
    """Name a menu button and the toggle button inside it."""
    _set_accessible_label(button, label)
    inner = button.get_first_child()
    if isinstance(inner, Gtk.ToggleButton):
        _set_accessible_label(inner, label)


class ColorSwatch(Gtk.DrawingArea):
    """A small filled circle showing one colour."""

    def __init__(self, rgba, size=16):
        # Only decoration: the button around it carries the colour's name.
        super().__init__(accessible_role=Gtk.AccessibleRole.PRESENTATION)
        self.rgba = rgba
        self.set_content_width(size)
        self.set_content_height(size)
        self.set_draw_func(self._draw)

    def set_rgba(self, rgba):
        self.rgba = rgba
        self.queue_draw()

    def _draw(self, _area, cr, width, height):
        radius = min(width, height) / 2 - 1
        cr.arc(width / 2, height / 2, radius, 0, 6.2832)
        cr.set_source_rgba(*self.rgba)
        cr.fill_preserve()
        cr.set_source_rgba(0.5, 0.5, 0.5, 0.6)
        cr.set_line_width(1)
        cr.stroke()


@Gtk.Template(resource_path='/tech/redfoxlabs/Maniculos/window.ui')
class ManiculosWindow(Adw.ApplicationWindow):
    __gtype_name__ = 'ManiculosWindow'

    toast_overlay = Gtk.Template.Child()
    window_title = Gtk.Template.Child()
    tool_bar = Gtk.Template.Child()
    tool_group = Gtk.Template.Child()
    style_box = Gtk.Template.Child()
    crop_box = Gtk.Template.Child()
    menu_button = Gtk.Template.Child()
    color_button = Gtk.Template.Child()
    size_dropdown = Gtk.Template.Child()
    stack = Gtk.Template.Child()
    canvas_box = Gtk.Template.Child()

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.document = None
        self.source_name = None
        self._clean_version = None
        self._previous_tool = 'pen'
        self._syncing = False

        self.canvas = Canvas()
        self.canvas.on_state_changed = self._sync_from_canvas
        self.canvas_box.append(self.canvas)

        self._add_action('open', self.on_open)
        self._add_action('paste', self.on_paste)
        self._add_action('copy', self.on_copy)
        self._add_action('save', self.on_save)
        self._add_action('undo', self.on_undo)
        self._add_action('redo', self.on_redo)
        self._add_action('rotate-left', lambda *_: self._rotate(False))
        self._add_action('rotate-right', lambda *_: self._rotate(True))
        self._add_action('crop-apply', self.on_crop_apply)
        self._add_action('crop-cancel', self.on_crop_cancel)

        self.tool_group.connect('notify::active-name', self._on_tool_changed)
        self.size_dropdown.connect('notify::selected', self._on_size_changed)
        self._build_color_popover()
        _label_menu_button(self.menu_button, _('Main Menu'))

        keys = Gtk.EventControllerKey()
        keys.connect('key-pressed', self._on_key_pressed)
        self.add_controller(keys)

        self.connect('close-request', self._on_close_request)
        self._update_actions()

    # -- setup ------------------------------------------------------------

    def _add_action(self, name, callback):
        action = Gio.SimpleAction.new(name, None)
        action.connect('activate', callback)
        self.add_action(action)

    def _enable(self, name, enabled):
        self.lookup_action(name).set_enabled(enabled)

    def _build_color_popover(self):
        self.color_swatch = ColorSwatch(self.canvas.color, 18)
        self.color_button.set_child(self.color_swatch)
        _label_menu_button(self.color_button, _('Colour'))
        grid = Gtk.Grid(column_spacing=6, row_spacing=6)
        grid.add_css_class('color-swatch-grid')
        for i, (value, name) in enumerate(PALETTE):
            button = Gtk.Button(tooltip_text=name)
            _set_accessible_label(button, name)
            button.add_css_class('flat')
            button.set_child(ColorSwatch(_hex_to_rgba(value), 22))
            button.connect('clicked', self._on_swatch_clicked, value)
            grid.attach(button, i % 4, i // 4, 1, 1)
        custom = Gtk.Button(label=_('Custom…'))
        custom.connect('clicked', self._on_custom_color)
        grid.attach(custom, 0, 2, 4, 1)
        grid.set_margin_top(6)
        grid.set_margin_bottom(6)
        grid.set_margin_start(6)
        grid.set_margin_end(6)
        popover = Gtk.Popover()
        popover.set_child(grid)
        self.color_button.set_popover(popover)

    # -- loading ----------------------------------------------------------

    def load_surface(self, surface, name):
        """Show a new image. Call through ``_replace_image`` to keep edits
        safe."""
        self.canvas.cancel_text()
        if self.document is not None:
            self.document.listeners.remove(self._on_document_changed)
        self.document = Document(surface)
        self.document.listeners.append(self._on_document_changed)
        self.source_name = name
        self.mark_clean()
        self.canvas.set_document(self.document)
        self.window_title.set_subtitle(name or '')
        self.stack.set_visible_child_name('editor')
        self.tool_bar.set_visible(True)
        self.canvas.area.grab_focus()
        self._update_actions()

    def _replace_image(self, load):
        """Run ``load`` now, or after asking if unsaved edits may go."""
        self.canvas.commit_text()
        if not self.dirty:
            load()
            return
        self._confirm_discard(load)

    def open_file(self, gfile):
        def load():
            try:
                surface = imageio.load_file(gfile)
            except GLib.Error as err:
                self._toast(_('Could not open the image: {}').format(err.message))
                return
            self.load_surface(surface, gfile.get_basename())
        self._replace_image(load)

    def _confirm_discard(self, then):
        dialog = Adw.AlertDialog(
            heading=_('Discard Changes?'),
            body=_('The marked-up image has not been copied or saved.'))
        dialog.add_response('cancel', _('_Cancel'))
        dialog.add_response('discard', _('_Discard'))
        dialog.set_response_appearance('discard', Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.set_default_response('cancel')
        dialog.set_close_response('cancel')

        def on_response(_dialog, response):
            if response == 'discard':
                self.mark_clean()
                then()
        dialog.connect('response', on_response)
        dialog.present(self)

    # -- actions ----------------------------------------------------------

    def on_open(self, *_args):
        dialog = Gtk.FileDialog(title=_('Open Image'), modal=True)
        image_filter = Gtk.FileFilter(name=_('Images'))
        for mime in IMAGE_TYPES:
            image_filter.add_mime_type(mime)
        filters = Gio.ListStore.new(Gtk.FileFilter)
        filters.append(image_filter)
        dialog.set_filters(filters)
        dialog.set_default_filter(image_filter)

        def on_done(dlg, result):
            try:
                gfile = dlg.open_finish(result)
            except GLib.Error:
                return  # dismissed
            if gfile is not None:
                self.open_file(gfile)
        dialog.open(self, None, on_done)

    def on_paste(self, *_args):
        if self.canvas.is_editing_text():
            self.canvas.text_view.emit('paste-clipboard')
            return
        clipboard = self.get_clipboard()

        def on_texture(cb, result):
            try:
                texture = cb.read_texture_finish(result)
            except GLib.Error:
                texture = None
            if texture is None:
                self._toast(_('The clipboard has no image'))
                return
            surface = imageio.texture_to_surface(texture)
            self._replace_image(lambda: self.load_surface(surface, _('Pasted Image')))
        clipboard.read_texture_async(None, on_texture)

    def on_copy(self, *_args):
        if self.canvas.is_editing_text():
            buf = self.canvas.text_view.get_buffer()
            if buf.get_has_selection():
                self.canvas.text_view.emit('copy-clipboard')
                return
            self.canvas.commit_text()
        if self.document is None:
            return
        imageio.set_clipboard_image(self.get_clipboard(), self.document.export_surface())
        self.mark_clean()
        self._toast(_('Image copied'))

    def _suggested_name(self):
        stem = os.path.splitext(self.source_name or '')[0]
        if not stem or self.source_name == _('Pasted Image'):
            stem = _('Screenshot')
        return _('{} (marked up)').format(stem) + '.png'

    def on_save(self, *_args):
        self.canvas.commit_text()
        if self.document is None:
            return
        dialog = Gtk.FileDialog(title=_('Save Image'), modal=True)
        dialog.set_initial_name(self._suggested_name())
        png_filter = Gtk.FileFilter(name=_('PNG Image'))
        png_filter.add_mime_type('image/png')
        filters = Gio.ListStore.new(Gtk.FileFilter)
        filters.append(png_filter)
        dialog.set_filters(filters)
        data = self.document.png_bytes()
        saved_version = self.document.version

        def on_written(gfile, result):
            try:
                gfile.replace_contents_finish(result)
            except GLib.Error as err:
                self._toast(_('Could not save the image: {}').format(err.message))
                return
            self.mark_clean(saved_version)
            self._toast(_('Saved as {}').format(gfile.get_basename()))

        def on_done(dlg, result):
            try:
                gfile = dlg.save_finish(result)
            except GLib.Error:
                return  # dismissed
            if gfile is None:
                return
            gfile.replace_contents_bytes_async(
                GLib.Bytes.new(data), None, False,
                Gio.FileCreateFlags.REPLACE_DESTINATION, None, on_written)
        dialog.save(self, None, on_done)

    def on_undo(self, *_args):
        if self.canvas.is_editing_text():
            buf = self.canvas.text_view.get_buffer()
            if buf.get_can_undo():
                buf.undo()
            return
        if self.document is not None:
            self.document.undo()

    def on_redo(self, *_args):
        if self.canvas.is_editing_text():
            buf = self.canvas.text_view.get_buffer()
            if buf.get_can_redo():
                buf.redo()
            return
        if self.document is not None:
            self.document.redo()

    def _rotate(self, clockwise):
        self.canvas.commit_text()
        if self.document is not None:
            self.document.rotate(clockwise)

    def on_crop_apply(self, *_args):
        self.canvas.apply_crop()
        self._leave_crop()

    def on_crop_cancel(self, *_args):
        self.canvas.reset_crop()
        self._leave_crop()

    def _leave_crop(self):
        self.tool_group.set_active_name(self._previous_tool)

    def _on_key_pressed(self, _controller, keyval, _keycode, _state):
        if self.canvas.tool != 'crop' or self.document is None:
            return False
        if keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter):
            self.on_crop_apply()
            return True
        if keyval == Gdk.KEY_Escape:
            self.on_crop_cancel()
            return True
        return False

    # -- tool row -----------------------------------------------------------

    def _on_tool_changed(self, group, _pspec):
        tool = group.get_active_name() or 'pen'
        if tool == 'crop' and self.canvas.tool != 'crop':
            self._previous_tool = self.canvas.tool
        self.canvas.set_tool(tool)
        cropping = tool == 'crop'
        self.style_box.set_visible(not cropping)
        self.crop_box.set_visible(cropping)
        self._update_actions()

    def _on_size_changed(self, dropdown, _pspec):
        if not self._syncing:
            self.canvas.set_size_level(dropdown.get_selected())

    def _set_color(self, rgba):
        self.canvas.set_color(rgba)
        self.color_swatch.set_rgba(rgba)

    def _on_swatch_clicked(self, _button, value):
        self.color_button.popdown()
        self._set_color(_hex_to_rgba(value))

    def _on_custom_color(self, _button):
        self.color_button.popdown()
        dialog = Gtk.ColorDialog(title=_('Choose a Colour'), with_alpha=False)
        initial = Gdk.RGBA()
        initial.red, initial.green, initial.blue, initial.alpha = self.canvas.color

        def on_done(dlg, result):
            try:
                rgba = dlg.choose_rgba_finish(result)
            except GLib.Error:
                return
            self._set_color((rgba.red, rgba.green, rgba.blue, 1.0))
        dialog.choose_rgba(self, initial, None, on_done)

    def _sync_from_canvas(self):
        """The canvas changed something the tool row shows."""
        self._syncing = True
        if self.size_dropdown.get_selected() != self.canvas.size_level:
            self.size_dropdown.set_selected(self.canvas.size_level)
        self.color_swatch.set_rgba(self.canvas.color)
        self._syncing = False
        self._update_actions()

    # -- state ------------------------------------------------------------

    @property
    def dirty(self):
        """True when the image has edits that were neither copied nor saved."""
        return (self.document is not None
                and self.document.version != self._clean_version)

    def mark_clean(self, version=None):
        if self.document is not None:
            self._clean_version = version or self.document.version

    def _on_document_changed(self, _doc):
        self._update_actions()

    def _update_actions(self):
        has_doc = self.document is not None
        cropping = self.canvas.tool == 'crop'
        for name in ('copy', 'save', 'rotate-left', 'rotate-right'):
            self._enable(name, has_doc)
        self._enable('undo', has_doc and (self.document.can_undo()
                                          or self.canvas.is_editing_text()))
        self._enable('redo', has_doc and (self.document.can_redo()
                                          or self.canvas.is_editing_text()))
        self._enable('crop-apply', has_doc and cropping)
        self._enable('crop-cancel', has_doc and cropping)

    def _toast(self, message):
        self.toast_overlay.add_toast(Adw.Toast(title=message, timeout=2))

    def _on_close_request(self, _window):
        self.canvas.commit_text()
        if not self.dirty:
            return False
        self._confirm_discard(self.close)
        return True
