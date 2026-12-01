# Maniculos

<p align="center">
  <strong>Quick, easy markup for screenshots on GNOME.</strong>
</p>

<p align="center">
  <a href="https://gitlab.gnome.org/GNOME/libadwaita"><img src="https://img.shields.io/badge/GTK%204-Libadwaita-3584e4.svg" alt="GTK 4 / Libadwaita" /></a>
  <a href="https://www.gnu.org/licenses/gpl-3.0"><img src="https://img.shields.io/badge/License-GPL%203.0-blue.svg" alt="License: GPLv3" /></a>
  <a href="https://github.com/snakeeyes021/maniculos"><img src="https://img.shields.io/badge/Packaging-Flatpak-orange.svg" alt="Flatpak" /></a>
  <a href="https://github.com/snakeeyes021/maniculos/releases/latest"><img src="https://img.shields.io/github/v/release/snakeeyes021/maniculos?label=Release" alt="Latest release" /></a>
</p>

---

![Maniculos marking up a screenshot of a GNOME desktop: photos in Files circled, items in a packing list highlighted and circled, an email blurred, notes and an arrow added, and the pen partway through another circle](docs/screenshots/marked-up.png)

**Maniculos** is screenshot markup for GNOME, from RedFox Labs (`tech.redfoxlabs.Maniculos`). It is made for [RedFoxOS](https://github.com/snakeeyes021/redfox-os), where a **Mark Up** button on GNOME's screenshot notification opens the new screenshot in Maniculos, and it runs on any GNOME desktop as a Flatpak.

Open a screenshot from the clipboard, a file, or the command line, mark it
up, and copy it straight back out. Its tools:

1. Open from the clipboard, a file, or a path on the command line
2. Crop and rotate
3. Pen and highlighter, with colour and size
4. Arrow and rectangle
5. Text box
6. Blur or pixelate (to redact)
7. Undo and redo
8. Copy to the clipboard and save as PNG

The name comes from the *manicule* (☞), the pointing hand medieval readers
drew in the margins to mark what mattered.

## Building and running

Open the folder in GNOME Builder and press Run. Builder uses the Flatpak
manifest `tech.redfoxlabs.Maniculos.json` (GNOME 50 runtime).

The Flatpak asks only for a display (Wayland, X11 fallback, IPC, GPU). It has
no access to the home folder or the network: files are opened and saved
through the file chooser portal.

Each release on the [Releases](https://github.com/snakeeyes021/maniculos/releases)
page has a Flatpak bundle, `tech.redfoxlabs.Maniculos.flatpak`, which installs
with `flatpak install --user tech.redfoxlabs.Maniculos.flatpak`.

From a terminal:

```sh
flatpak run tech.redfoxlabs.Maniculos                       # empty window
flatpak run --file-forwarding tech.redfoxlabs.Maniculos @@ shot.png @@
```

## Keyboard

| Keys | Action |
| --- | --- |
| Ctrl+V | Paste an image |
| Ctrl+O | Open an image |
| Ctrl+C | Copy the result to the clipboard |
| Ctrl+S | Save as PNG |
| Ctrl+Z | Undo |
| Ctrl+Shift+Z, Ctrl+Y | Redo |
| Enter, Shift+Enter | Finish a text box, new line in it |
| Enter, Escape | Apply or cancel a crop |
| Ctrl+? | Keyboard shortcuts |
| Ctrl+Q | Quit |

## Tests

```sh
python3 -m pytest              # model tests, no display needed
tests/gui/run-headless.sh      # drives the real window in a private headless session
tests/gui/run-ime.sh           # types through real input methods (needs IBus)
meson setup _build && meson test -C _build   # validates the desktop, metainfo and schema files
```

The model tests need pytest and PyGObject with pycairo. The GUI run needs
`cage`, `dbus-run-session` and the `org.gnome.Sdk//50` Flatpak (to compile
the resource bundle); it writes screenshots to
`~/.local/share/maniculos/work/screenshots/`.

## Translating

Maniculos uses gettext. To start a new language:

```sh
meson setup _build
meson compile -C _build maniculos-pot     # refresh po/maniculos.pot
meson compile -C _build maniculos-update-po
```

Copy `po/maniculos.pot` to `po/<code>.po` (for example `po/de.po`), translate
it, and add the code to `po/LINGUAS`. Any new source file with translatable
strings goes in `po/POTFILES.in`; the tests check that list.

## Licence

GPL-3.0-or-later. See `COPYING`.
