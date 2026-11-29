# vkbd.py
#
# Copyright 2026 Matthew Samson
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""A tiny Wayland virtual keyboard (zwp_virtual_keyboard_v1) client.

It speaks the Wayland wire protocol directly over the compositor socket
named by WAYLAND_DISPLAY, so it needs nothing beyond the standard library.
Keys go only to that compositor: run it only inside the private cage
session that run-ime.sh starts.
"""

import os
import socket
import struct
import time

# evdev key codes for a US layout, and whether Shift is needed.
_PLAIN = {
    '1': 2, '2': 3, '3': 4, '4': 5, '5': 6, '6': 7, '7': 8, '8': 9, '9': 10, '0': 11,
    '-': 12, '=': 13, 'q': 16, 'w': 17, 'e': 18, 'r': 19, 't': 20, 'y': 21, 'u': 22,
    'i': 23, 'o': 24, 'p': 25, '[': 26, ']': 27, 'a': 30, 's': 31, 'd': 32, 'f': 33,
    'g': 34, 'h': 35, 'j': 36, 'k': 37, 'l': 38, ';': 39, "'": 40, '`': 41, '\\': 43,
    'z': 44, 'x': 45, 'c': 46, 'v': 47, 'b': 48, 'n': 49, 'm': 50, ',': 51, '.': 52,
    '/': 53, ' ': 57,
}
_SHIFTED = {
    '!': '1', '@': '2', '#': '3', '$': '4', '%': '5', '^': '6', '&': '7', '*': '8',
    '(': '9', ')': '0', '_': '-', '+': '=', '{': '[', '}': ']', ':': ';', '"': "'",
    '~': '`', '|': '\\', '<': ',', '>': '.', '?': '/',
}
KEYS = {'Return': 28, 'Escape': 1, 'BackSpace': 14, 'Tab': 15, 'space': 57}
SHIFT = 42
SHIFT_MASK = 1


def keymap_text(layout='us', variant=''):
    symbols = f'pc+{layout}({variant})' if variant else f'pc+{layout}'
    return ('xkb_keymap {\n'
            ' xkb_keycodes { include "evdev+aliases(qwerty)" };\n'
            ' xkb_types { include "complete" };\n'
            ' xkb_compat { include "complete" };\n'
            f' xkb_symbols {{ include "{symbols}+inet(evdev)" }};\n'
            '};\n')


def _string(s):
    data = s.encode() + b'\0'
    pad = (-len(data)) % 4
    return struct.pack('=I', len(data)) + data + b'\0' * pad


class VirtualKeyboard:
    def __init__(self, display=None, layout='us', variant=''):
        display = display or os.environ.get('WAYLAND_DISPLAY', 'wayland-0')
        path = display if display.startswith('/') else os.path.join(
            os.environ['XDG_RUNTIME_DIR'], display)
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.connect(path)
        self._buf = b''
        self._next_id = 2
        self._start = time.monotonic()
        self.globals = {}

        registry = self._new_id()
        self._send(1, 1, struct.pack('=I', registry))  # wl_display.get_registry
        self.roundtrip()
        seat = self._bind('wl_seat', 1)
        manager = self._bind('zwp_virtual_keyboard_manager_v1', 1)
        self.kbd = self._new_id()
        self._send(manager, 0, struct.pack('=II', seat, self.kbd))
        self.set_keymap(layout, variant)

    # -- wire protocol ------------------------------------------------------

    def _new_id(self):
        self._next_id += 1
        return self._next_id - 1

    def _send(self, obj, opcode, payload=b'', fds=()):
        header = struct.pack('=II', obj, ((8 + len(payload)) << 16) | opcode)
        if fds:
            self.sock.sendmsg([header + payload],
                              [(socket.SOL_SOCKET, socket.SCM_RIGHTS, struct.pack('=%di' % len(fds), *fds))])
        else:
            self.sock.sendall(header + payload)

    def _bind(self, interface, version):
        if interface not in self.globals:
            raise RuntimeError('compositor has no %s' % interface)
        new = self._new_id()
        self._send(2, 0, struct.pack('=I', self.globals[interface]) + _string(interface)
                   + struct.pack('=II', version, new))
        return new

    def _read_event(self):
        while len(self._buf) < 8:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise RuntimeError('compositor closed the connection')
            self._buf += chunk
        obj, word = struct.unpack_from('=II', self._buf)
        size, opcode = word >> 16, word & 0xffff
        while len(self._buf) < size:
            self._buf += self.sock.recv(4096)
        payload, self._buf = self._buf[8:size], self._buf[size:]
        return obj, opcode, payload

    def roundtrip(self):
        """Wait until the compositor has handled every request so far."""
        callback = self._new_id()
        self._send(1, 0, struct.pack('=I', callback))  # wl_display.sync
        while True:
            obj, opcode, payload = self._read_event()
            if obj == 1 and opcode == 0:
                _o, code = struct.unpack_from('=II', payload)
                raise RuntimeError('Wayland error %d: %s' % (code, payload[12:].rstrip(b'\0')))
            if obj == 2 and opcode == 0:  # wl_registry.global
                name, length = struct.unpack_from('=II', payload)
                interface = payload[8:8 + length - 1].decode()
                self.globals[interface] = name
            if obj == callback and opcode == 0:
                return

    # -- keyboard -----------------------------------------------------------

    def set_keymap(self, layout='us', variant=''):
        data = keymap_text(layout, variant).encode() + b'\0'
        fd = os.memfd_create('vkbd-keymap', os.MFD_CLOEXEC)
        try:
            os.write(fd, data)
            os.lseek(fd, 0, os.SEEK_SET)
            self._send(self.kbd, 0, struct.pack('=I', 1) + struct.pack('=I', len(data)), fds=[fd])
        finally:
            os.close(fd)
        self.roundtrip()

    def _time(self):
        return int((time.monotonic() - self._start) * 1000) & 0xffffffff

    def _key(self, code, pressed):
        self._send(self.kbd, 1, struct.pack('=III', self._time(), code, 1 if pressed else 0))

    def _modifiers(self, depressed):
        self._send(self.kbd, 2, struct.pack('=IIII', depressed, 0, 0, 0))

    def tap(self, code, shift=False):
        if shift:
            self._key(SHIFT, True)
            self._modifiers(SHIFT_MASK)
        self._key(code, True)
        self._key(code, False)
        if shift:
            self._key(SHIFT, False)
            self._modifiers(0)
        self.roundtrip()

    def key(self, name, shift=False):
        self.tap(KEYS[name], shift)

    def char(self, ch):
        """Press the US-layout key that types ch (the keymap decides what it
        means: with a dead-key layout ' is a dead acute)."""
        if ch in _PLAIN:
            self.tap(_PLAIN[ch])
        elif ch.lower() in _PLAIN and ch.isupper():
            self.tap(_PLAIN[ch.lower()], shift=True)
        elif ch in _SHIFTED:
            self.tap(_PLAIN[_SHIFTED[ch]], shift=True)
        else:
            raise ValueError('no key for %r' % ch)

    def close(self):
        self._send(self.kbd, 3)  # destroy
        self.roundtrip()
        self.sock.close()
