# imageio.py
#
# Copyright 2026 Matthew Samson
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Moving images between Cairo surfaces, GDK textures and files."""

import sys

import cairo
import gi

gi.require_version('Gdk', '4.0')
from gi.repository import Gdk, GLib, GObject  # noqa: E402

# Cairo's ARGB32 is one native-endian 32-bit word per pixel.
if sys.byteorder == 'little':
    _CAIRO_FORMAT = Gdk.MemoryFormat.B8G8R8A8_PREMULTIPLIED
else:
    _CAIRO_FORMAT = Gdk.MemoryFormat.A8R8G8B8_PREMULTIPLIED


def texture_to_surface(texture):
    """Copy a Gdk.Texture into a new ARGB32 Cairo image surface."""
    width, height = texture.get_width(), texture.get_height()
    downloader = Gdk.TextureDownloader.new(texture)
    downloader.set_format(_CAIRO_FORMAT)
    data, stride = downloader.download_bytes()
    raw = data.get_data()
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, width, height)
    dest = surface.get_data()
    dest_stride = surface.get_stride()
    row = width * 4
    if stride == dest_stride:
        dest[:stride * height] = raw[:stride * height]
    else:
        for y in range(height):
            dest[y * dest_stride:y * dest_stride + row] = raw[y * stride:y * stride + row]
    surface.mark_dirty()
    return surface


def surface_to_texture(surface):
    """Wrap a copy of a Cairo image surface as a Gdk.MemoryTexture."""
    surface.flush()
    data = bytes(surface.get_data())
    return Gdk.MemoryTexture.new(surface.get_width(), surface.get_height(),
                                 _CAIRO_FORMAT, GLib.Bytes.new(data),
                                 surface.get_stride())


def set_clipboard_image(clipboard, surface):
    """Put a copy of the surface on a Gdk.Clipboard as an image. GDK
    offers it to other apps as PNG, TIFF and the other image formats."""
    texture = surface_to_texture(surface)
    value = GObject.Value(Gdk.Texture, texture)
    clipboard.set_content(Gdk.ContentProvider.new_for_value(value))


def load_file(gfile):
    """Load any image GDK can read (PNG, JPEG, TIFF and the gdk-pixbuf
    formats) from a Gio.File into a Cairo surface. Raises GLib.Error."""
    texture = Gdk.Texture.new_from_file(gfile)
    return texture_to_surface(texture)
