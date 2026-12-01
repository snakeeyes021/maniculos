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
#        FLATPAK_BUILD_DIR=<flatpak-builder dir> tests/gui/run-headless.sh [OUTDIR]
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
trap "exit 143" TERM INT HUP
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
# GTK's test accessibility backend keeps accessible names in the process so
# the driver can check them. Like "none", it never talks to AT-SPI or D-Bus.
export GTK_A11Y=test GDK_DEBUG=no-portals GTK_USE_PORTAL=0 NO_AT_BRIDGE=1
export GIO_USE_VFS=local GSETTINGS_BACKEND=memory ADW_DISABLE_PORTAL=1
export PYTHONDONTWRITEBYTECODE=1

DRIVER="${ROOT}/tests/gui/drive.py"
GRES="${WORK}/gresource/maniculos.gresource"

# With FLATPAK_BUILD_DIR set to a flatpak-builder build directory, run the
# driver inside that build's GNOME runtime instead of with the host's GTK.
if [ -n "${FLATPAK_BUILD_DIR:-}" ]; then
    ENVS=()
    for v in GSK_RENDERER LIBGL_ALWAYS_SOFTWARE GTK_IM_MODULE QT_IM_MODULE XMODIFIERS \
             IBUS_ADDRESS SDL_AUDIODRIVER PULSE_SERVER PIPEWIRE_REMOTE GTK_A11Y \
             GDK_DEBUG GTK_USE_PORTAL NO_AT_BRIDGE GIO_USE_VFS GSETTINGS_BACKEND \
             ADW_DISABLE_PORTAL PYTHONDONTWRITEBYTECODE; do
        ENVS+=("--env=${v}=${!v}")
    done
    PYTHON=(flatpak build --socket=wayland --socket=session-bus --share=ipc
            --nofilesystem=host "${ENVS[@]}"
            --filesystem="${ROOT}:ro" --filesystem="${OUTDIR}"
            --filesystem="${WORK}/gresource:ro" --filesystem="${PRIVATE}"
            "${FLATPAK_BUILD_DIR}" python3)
else
    PYTHON=(python3)
fi

status=0
nice -n 15 ionice -c3 dbus-run-session --config-file="${ROOT}/tests/gui/session.conf" -- \
    cage -- "${PYTHON[@]}" "${DRIVER}" "${GRES}" "${OUTDIR}" || status=$?
nice -n 15 ionice -c3 dbus-run-session --config-file="${ROOT}/tests/gui/session.conf" -- \
    cage -- "${PYTHON[@]}" "${DRIVER}" "${GRES}" "${OUTDIR}" \
    "${PRIVATE}/Screenshot From 2026-11-28.png" || status=$?
exit ${status}
