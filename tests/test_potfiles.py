# test_potfiles.py
#
# Copyright 2026 Matthew Samson
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""po/POTFILES.in must list every file with translatable strings, and only
files that exist, so nothing is left out of the translation template."""

import os
import re

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))

# A gettext call such as _('Open') or _("Open"), not a name like __init__(.
PY_STRING = re.compile(r'(?<![\w.])_\(\s*[\'"]')
UI_STRING = re.compile(r'translatable="yes"')


def listed():
    with open(os.path.join(ROOT, 'po', 'POTFILES.in'), encoding='utf-8') as f:
        return [line.strip() for line in f
                if line.strip() and not line.startswith('#')]


def needs_translation(path):
    name = os.path.basename(path)
    if name.endswith('.desktop.in') or name.endswith('.metainfo.xml.in'):
        return True
    if name.endswith('.py'):
        pattern = PY_STRING
    elif name.endswith('.ui'):
        pattern = UI_STRING
    else:
        return False
    with open(path, encoding='utf-8') as f:
        return bool(pattern.search(f.read()))


def candidates():
    for top in ('src', 'data'):
        for dirpath, _dirs, files in os.walk(os.path.join(ROOT, top)):
            for name in files:
                path = os.path.join(dirpath, name)
                if needs_translation(path):
                    yield os.path.relpath(path, ROOT)


def test_every_translatable_file_is_listed():
    missing = sorted(set(candidates()) - set(listed()))
    assert not missing, f'add to po/POTFILES.in: {missing}'


def test_every_listed_file_exists():
    gone = [p for p in listed() if not os.path.exists(os.path.join(ROOT, p))]
    assert not gone, f'remove from po/POTFILES.in: {gone}'


def test_list_is_sorted():
    files = listed()
    assert files == sorted(files)
