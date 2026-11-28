# Maniculos backlog

- [ ] **"Mark up" notification button:** lives in the layout helper GNOME Shell extension, not here. It should launch Maniculos with the saved screenshot through the desktop file (`Gio.DesktopAppInfo.launch` with the file), so Flatpak forwards the file through the document portal. Check this end to end once the extension side exists, including the D-Bus activation path.
- [ ] **Real input-method check for text boxes:** the box is a real `Gtk.TextView`, and Enter is ignored while an input method is composing, but this has only been tested with typed text set programmatically, not with IBus composing in a live session.
- [ ] **Moving or deleting a single annotation:** not in the feature list; only undo removes one. Text boxes can be reopened and edited by clicking them with the text tool.
- [ ] **Text after crop or rotate:** crop and rotate flatten annotations, so text from before a crop can no longer be reopened for editing (undo still brings it back).
- [ ] **Large images:** every edit copies the full-resolution composite once. Fine for screenshots; untested above 8K.
- [ ] **Final app icon:** the current icon is a placeholder.
