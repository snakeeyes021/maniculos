#!/bin/bash
# run-ime.sh
#
# Copyright 2026 Matthew Samson
#
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Type into the text box through real input methods: a private IBus daemon
# (m17n, IBus dead keys, libpinyin) and GTK's own dead-key handling, each
# in a private, headless, silent compositor session like run-headless.sh.
# The IBus daemon listens on a socket inside the private runtime dir and
# the script refuses to send keys if the address it ends up with is not
# that one, so the desktop's input method is never reached.
#
# Opt-in: exits with 77 (skipped) when IBus or its GTK 4 module is missing.
# Usage: tests/gui/run-ime.sh [OUTDIR]
# Needs: cage, dbus-run-session, ibus, the IBus GTK 4 module, and
# flatpak with org.gnome.Sdk//50 (to compile the GResource bundle).

set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
DRIVER="${ROOT}/tests/gui/ime_drive.py"
WORK="${HOME}/.local/share/maniculos/work"
GRES="${WORK}/gresource/maniculos.gresource"

# -- inside the private session bus ------------------------------------------
if [ "${1:-}" = "--inner" ]; then
    OUTDIR="$2"
    IMAGE="${XDG_RUNTIME_DIR}/blank.png"
    status=0

    echo "== GTK's own input method (dead keys, no IBus)"
    GTK_IM_MODULE=gtk-im-context-simple nice -n 15 ionice -c3 \
        cage -- python3 "${DRIVER}" "${GRES}" "${OUTDIR}" "${IMAGE}" simple || status=$?

    echo "== private IBus daemon"
    mkdir -p "${XDG_RUNTIME_DIR}/ibus"
    nice -n 15 ionice -c3 ibus-daemon --panel=disable --emoji-extension=disable \
        --config=/usr/libexec/ibus-dconf --address="${IBUS_ADDRESS}" &
    daemon=$!
    trap 'kill ${daemon} 2>/dev/null || true; wait ${daemon} 2>/dev/null || true' EXIT
    for _ in $(seq 100); do
        [ -S "${IBUS_SOCKET}" ] && ibus address >/dev/null 2>&1 && break
        sleep 0.1
    done
    # The address the daemon published, read back from its private config.
    got="$(sed -n 's/^IBUS_ADDRESS=//p' "${XDG_CONFIG_HOME}"/ibus/bus/* 2>/dev/null | head -n1)"
    echo "IBus daemon pid ${daemon}, address ${got:-<none>}"
    if [ "${got%%,*}" != "${IBUS_ADDRESS}" ] || ! ibus list-engine >/dev/null 2>&1; then
        echo "ABORT: the private IBus daemon is not serving ${IBUS_ADDRESS}"; exit 1
    fi
    case "${got}" in
        "unix:path=${XDG_RUNTIME_DIR}/"*) ;;
        *) echo "ABORT: IBus address ${got:-<none>} is not inside ${XDG_RUNTIME_DIR}"; exit 1 ;;
    esac
    for f in "${REAL_IBUS_BUS_DIR}"/*; do
        [ -f "$f" ] || continue
        if grep -qF "${got%%,*}" "$f"; then
            echo "ABORT: ${got} is the desktop's IBus address"; exit 1
        fi
    done
    GTK_IM_MODULE=ibus nice -n 15 ionice -c3 \
        cage -- python3 "${DRIVER}" "${GRES}" "${OUTDIR}" "${IMAGE}" ibus || status=$?
    ibus exit >/dev/null 2>&1 || true
    exit ${status}
fi

# -- outside: checks and the private environment -----------------------------
OUTDIR="${1:-${WORK}/screenshots}"
module=""
for dir in /usr/lib64 /usr/lib /usr/lib/x86_64-linux-gnu /usr/lib/aarch64-linux-gnu; do
    [ -f "${dir}/gtk-4.0/4.0.0/immodules/libim-ibus.so" ] && module=yes
done
if ! command -v ibus-daemon >/dev/null || ! command -v ibus >/dev/null || [ -z "${module}" ]; then
    echo "SKIP: IBus or its GTK 4 input method module is not installed"
    exit 77
fi
mkdir -p "${OUTDIR}" "${WORK}/gresource"

flatpak run --command=glib-compile-resources \
    --filesystem="${ROOT}:ro" --filesystem="${WORK}/gresource" \
    org.gnome.Sdk//50 \
    --sourcedir="${ROOT}/src" --target="${GRES}" \
    "${ROOT}/src/maniculos.gresource.xml"

PRIVATE="$(mktemp -d)"
chmod 700 "${PRIVATE}"
cleanup() {
    for m in "${PRIVATE}"/doc "${PRIVATE}"/gvfs; do
        mountpoint -q "$m" 2>/dev/null && fusermount3 -u "$m" 2>/dev/null || true
    done
    pkill -f -- "--address=unix:path=${PRIVATE}/" 2>/dev/null || true
    rm -rf -- "${PRIVATE:?}"
}
trap cleanup EXIT
trap "exit 143" TERM INT HUP
mkdir -p "${PRIVATE}/config" "${PRIVATE}/cache" "${PRIVATE}/data"

export REAL_IBUS_BUS_DIR="${XDG_CONFIG_HOME:-${HOME}/.config}/ibus/bus"
unset DISPLAY WAYLAND_DISPLAY DBUS_SESSION_BUS_ADDRESS
export XDG_RUNTIME_DIR="${PRIVATE}"
export XDG_CONFIG_HOME="${PRIVATE}/config"
export XDG_CACHE_HOME="${PRIVATE}/cache"
export XDG_DATA_HOME="${PRIVATE}/data"
export IBUS_SOCKET="${PRIVATE}/ibus/socket"
export IBUS_ADDRESS="unix:path=${IBUS_SOCKET}"
export WLR_BACKENDS=headless WLR_RENDERER=pixman WLR_LIBINPUT_NO_DEVICES=1
export GSK_RENDERER=cairo LIBGL_ALWAYS_SOFTWARE=1
export QT_IM_MODULE=compose XMODIFIERS=
export SDL_AUDIODRIVER=dummy PULSE_SERVER=unix:/nonexistent PIPEWIRE_REMOTE=none
export GTK_A11Y=none GDK_DEBUG=no-portals GTK_USE_PORTAL=0 NO_AT_BRIDGE=1
export GIO_USE_VFS=local GSETTINGS_BACKEND=memory ADW_DISABLE_PORTAL=1
export PYTHONDONTWRITEBYTECODE=1

nice -n 15 ionice -c3 dbus-run-session --config-file="${ROOT}/tests/gui/session.conf" -- \
    "$0" --inner "${OUTDIR}"
