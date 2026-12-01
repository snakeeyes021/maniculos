# AGENTS.md: Maniculos engineering guide

Maniculos (`tech.redfoxlabs.Maniculos`) is RedFox Labs' screenshot markup
app: Python 3, GTK 4, libadwaita, Meson, Flatpak on the GNOME 50 runtime.
Same layout and release path as Pianola.

**Tool list:** the eight features in `README.md` are the starting tool list.
It isn't closed, but new tools are added only on request. A good candidate is
markup people already know from common screenshot and photo tools, not an
extra like frames, backgrounds or stickers.

**Backlog:** known rough edges and planned work are in `docs/BACKLOG.md`.

## Layout

| File | What it holds |
| --- | --- |
| `src/document.py` | `Document`: base image, annotations, undo history, export |
| `src/annotations.py` | Immutable annotation values: `Stroke`, `Arrow`, `Rectangle`, `Text`, `Redaction` |
| `src/redact.py` | Pixelate and blur, both built on a box-averaged downscale |
| `src/geometry.py` | Rect maths, crop handles, rotation maps |
| `src/imageio.py` | Cairo surface ⇄ `Gdk.Texture`, clipboard, file loading |
| `src/canvas.py` | `Canvas` (a `Gtk.Overlay`): drawing, pointer input, crop UI, text box |
| `src/window.py`, `src/window.ui` | Main window, actions, tool row |
| `src/main.py` | `Adw.Application`, accelerators, About, shortcuts |
| `tests/` | pytest model tests (no display) |
| `tests/gui/` | Headless GUI driver and its launcher |

## Model rules

- Every edit pushes a new immutable `State(image, annotations)`. Undo and
  redo move an index. Never mutate a state or its image.
- Annotations are in image pixels and render at full resolution.
- Crop and rotate keep annotations as objects, moved into the new image's
  coordinates (`moved`, `rotated`); text stays upright over the same spot,
  and marks wholly outside a crop are dropped. Everything up to and
  including the last redaction is flattened into the new base image first,
  so redacted pixels never return and the stacking order is unchanged.
- Redactions apply to everything beneath them, in order. The exported PNG is
  flat, so redacted pixels are gone from it; keep both filters built on a
  downscale so they stay irreversible.
- Composite images are cached per state serial (never by `id()`).

## Text input

The text box is a real `Gtk.TextView` overlaid on the canvas, so input
methods, dead keys and accented letters work. Enter and Escape go to the
input method first (`im_context_filter_keypress`): while it is composing it
uses Enter to commit and Escape to cancel. If it does not use the key, Enter
finishes the box. The box is sized for the committed text plus the preedit.
Window actions (copy, paste, undo) check `canvas.is_editing_text()` and act
on the text instead.

## Testing

- `python3 -m pytest` for the model.
- `tests/gui/run-headless.sh` for the real window: cage on the headless
  backend with pixman, its own runtime dir and XDG dirs, a private D-Bus with
  no service activation (no portals or gvfs can start), no input method, no
  sound, under `nice`/`ionice`. Never run GUI tests any other way, and never
  open a window on the desktop. It also fails if a control has no accessible
  name or can't be reached with Tab; it sets `GTK_A11Y=test`, which keeps
  accessible labels inside the process and never talks to AT-SPI.
- `tests/gui/run-ime.sh` types through real input methods (GTK dead keys,
  then IBus m17n, dead keys and libpinyin) in the same kind of session, with
  its own IBus daemon on a socket in the private runtime dir. Keys come from
  a Wayland virtual keyboard inside cage (`tests/gui/vkbd.py`), never from a
  system-wide tool like ydotool. It refuses to type if the IBus address is
  not the private one, and exits 77 when IBus is not installed.
- Big build output goes under `~/.local/share/maniculos/work/`, not `/tmp`.
