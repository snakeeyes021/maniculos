# Maniculos backlog

- [ ] **"Mark Up" notification button with the Flatpak:** RedFox's layout helper GNOME Shell extension adds a Mark Up button to the screenshot notification. It launches Maniculos through its desktop file with the saved screenshot, and has been tested with Maniculos installed in `/usr`. Check it with the Flatpak, where the file arrives through the document portal.
- [ ] **Input methods through the compositor:** `tests/gui/run-ime.sh` checks IBus through GTK's `ibus` module. On GNOME, GTK talks to IBus through the compositor instead (the Wayland text-input protocol), which cage cannot provide; check composing, Enter and Escape there by hand.
- [ ] **Moving or deleting a single annotation:** not in the feature list; only undo removes one. Text boxes can be reopened and edited by clicking them with the text tool.
- [ ] **Text before a redaction, after crop or rotate:** everything up to the last blur or pixelate is flattened by a crop or rotate, so text typed before it can't be reopened afterwards (redactions must stay irreversible).
- [ ] **Large images:** every edit copies the full-resolution composite once. Fine for screenshots; untested above 8K.
