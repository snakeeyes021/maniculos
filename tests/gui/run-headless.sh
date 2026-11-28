#!/bin/bash
# run-headless.sh
#
# Copyright 2026 Matthew Samson
#
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Run the GUI driver in a private, headless, silent compositor session that
# cannot touch the desktop: no window on screen, its own runtime dir and
# session bus, software rendering, no input method, no sound.
#
# Usage: tests/gui/run-headless.sh [OUTDIR]
# Needs: cage, dbus-run-session, flatpak with org.gnome.Sdk//50 (to compile
# the GResource bundle).

set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
WORK="${HOME}/.local/share/maniculos/work"
OUTDIR="${1:-${WORK}/screenshots}"
mkdir -p "${OUTDIR}" "${WORK}/gresource"

# Compile the resources with the SDK's glib-compile-resources.
flatpak run --command=glib-compile-resources \
    --filesystem="${ROOT}:ro" --filesystem="${WORK}/gresource" \
    org.gnome.Sdk//50 \
    --sourcedir="${ROOT}/src" --target="${WORK}/gresource/maniculos.gresource" \
    "${ROOT}/src/maniculos.gresource.xml"

PRIVATE="$(mktemp -d)"
chmod 700 "${PRIVATE}"
cleanup() {
    # Unmount anything a stray portal may have mounted in the private dir.
    for m in "${PRIVATE}"/doc "${PRIVATE}"/gvfs; do
        mountpoint -q "$m" 2>/dev/null && fusermount3 -u "$m" 2>/dev/null || true
    done
    rm -rf -- "${PRIVATE:?}"
}
trap cleanup EXIT
mkdir -p "${PRIVATE}/config" "${PRIVATE}/cache" "${PRIVATE}/data"

unset DISPLAY WAYLAND_DISPLAY DBUS_SESSION_BUS_ADDRESS
export XDG_RUNTIME_DIR="${PRIVATE}"
export XDG_CONFIG_HOME="${PRIVATE}/config"
export XDG_CACHE_HOME="${PRIVATE}/cache"
export XDG_DATA_HOME="${PRIVATE}/data"
export WLR_BACKENDS=headless WLR_RENDERER=pixman WLR_LIBINPUT_NO_DEVICES=1
export GSK_RENDERER=cairo LIBGL_ALWAYS_SOFTWARE=1
export GTK_IM_MODULE=gtk-im-context-simple QT_IM_MODULE=compose XMODIFIERS=
export IBUS_ADDRESS=unix:path=/nonexistent
export SDL_AUDIODRIVER=dummy PULSE_SERVER=unix:/nonexistent PIPEWIRE_REMOTE=none
export GTK_A11Y=none GDK_DEBUG=no-portals GTK_USE_PORTAL=0 NO_AT_BRIDGE=1
export GIO_USE_VFS=local GSETTINGS_BACKEND=memory ADW_DISABLE_PORTAL=1
export PYTHONDONTWRITEBYTECODE=1

DRIVER="${ROOT}/tests/gui/drive.py"
GRES="${WORK}/gresource/maniculos.gresource"
status=0
nice -n 15 ionice -c3 dbus-run-session --config-file="${ROOT}/tests/gui/session.conf" -- \
    cage -- python3 "${DRIVER}" "${GRES}" "${OUTDIR}" || status=$?
nice -n 15 ionice -c3 dbus-run-session --config-file="${ROOT}/tests/gui/session.conf" -- \
    cage -- python3 "${DRIVER}" "${GRES}" "${OUTDIR}" "${PRIVATE}/Screenshot From 2026-11-28.png" || status=$?
exit ${status}
