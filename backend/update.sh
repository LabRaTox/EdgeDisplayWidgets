#!/usr/bin/env bash
#
# Installs a new version while the backend is running. Started by
# backend/updates.py as a unit of its own: installing restarts the backend,
# and everything that belongs to its service would be stopped along with it.
#
# The caller copies this file and get.sh out of the program folder first,
# because the update replaces that folder. Everything comes in through the
# environment:
#
#   UPDATE_KIND      folder (installed by get.sh) or arch (pacman package)
#   UPDATE_FROM      version that is running
#   UPDATE_TO        version to install
#   UPDATE_DIR       working folder, holds state.json and the copies
#   UPDATE_TARGET    program folder, folder only
#   UPDATE_PACKAGE   package file, arch only
#   UPDATE_URL       address of the running backend
#   UPDATE_SERVICE   1 if the backend runs as the systemd user service
#   UPDATE_ENABLED   1 if that service starts at login

set -uo pipefail

#: What get.sh replaces, see CODE_DIRS there.
CODE_DIRS=(backend docs examples frontend gui packaging scripts shell systemd widgets)
BACKEND=edge-dashboard.service
KIOSK=edge-kiosk.service
#: The settings window inside the program folder.
WINDOW=gui/src-tauri/target/release/edgedash

# Only fixed words and version numbers end up in here, nothing to escape.
state() {
    printf '{"phase": "%s", "from": "%s", "to": "%s", "pid": %s, "error": "%s"}\n' \
        "$1" "$UPDATE_FROM" "$UPDATE_TO" "$$" "${2:-}" > "${UPDATE_DIR}/state.json.new"
    mv -f "${UPDATE_DIR}/state.json.new" "${UPDATE_DIR}/state.json"
}

installed_version() {
    sed -n 's/^__version__ = "\(.*\)"$/\1/p' "${UPDATE_TARGET}/backend/__init__.py" 2>/dev/null
}

# A running service does not mean that the version in it works, so the
# backend itself is asked which one it is.
answers() {
    local tries answer
    for ((tries = 0; tries < ${UPDATE_WAIT:-60}; tries++)); do
        answer=$(curl -fs --max-time 2 "${UPDATE_URL}/api/health" 2>/dev/null)
        [[ "$answer" != *"\"version\":\"$1\""* ]] || return 0
        sleep 1
    done
    return 1
}

# Whether the kiosk is up and stays up. systemd starts a kiosk that dies again
# every few seconds, so being active for a moment says nothing: the process
# has to be the same one after a while.
kiosk_runs() {
    local pid
    pid=$(systemctl --user show -p MainPID --value "$KIOSK" 2>/dev/null)
    [ "${pid:-0}" != 0 ] || return 1
    sleep "${UPDATE_SETTLE:-8}"
    [ "$(systemctl --user show -p MainPID --value "$KIOSK" 2>/dev/null)" = "$pid" ]
}

# The backend can be fine while the display stays black, for example when the
# new version needs a library the system does not have. Only asked when the
# kiosk ran before: one that was off or broken is not the update's doing.
kiosk_came_back() {
    [ "$KIOSK_RAN" = 1 ] || return 0
    local tries
    for ((tries = 0; tries < 3; tries++)); do
        ! kiosk_runs || return 0
        sleep "${UPDATE_PAUSE:-3}"
    done
    echo "the kiosk does not stay up, see: journalctl --user -u ${KIOSK}"
    return 1
}

# The code, the virtualenv and the files beside them (pyproject.toml, uv.lock).
# Without what a build leaves in gui/, which can be gigabytes, except for the
# window itself. The settings are left out: the update does not touch them,
# and a rollback must not either.
backup() {
    local previous="${UPDATE_DIR}/previous" name list=()
    rm -rf "$previous"
    mkdir -p "$previous" || return 1
    for name in "${CODE_DIRS[@]}" .venv; do
        [ ! -e "${UPDATE_TARGET}/${name}" ] || list+=("./${name}")
    done
    while IFS= read -r -d '' name; do
        list+=("./${name}")
    done < <(find "$UPDATE_TARGET" -maxdepth 1 -type f ! -name 'config.local.yaml*' -printf '%f\0')
    tar -C "$UPDATE_TARGET" --exclude=./gui/node_modules --exclude=./gui/src-tauri/target \
        -cf - "${list[@]}" | tar -C "$previous" -xf - || return 1
    if [ -f "${UPDATE_TARGET}/${WINDOW}" ]; then
        mkdir -p "$(dirname "${previous}/${WINDOW}")" &&
            cp -a "${UPDATE_TARGET}/${WINDOW}" "${previous}/${WINDOW}"
    fi
}

rollback() {
    echo "restoring version ${UPDATE_FROM}"
    local name
    for name in "${CODE_DIRS[@]}" .venv; do
        [ -d "${UPDATE_DIR}/previous/${name}" ] || continue
        rm -rf "${UPDATE_TARGET:?}/${name}"
    done
    cp -a "${UPDATE_DIR}/previous/." "${UPDATE_TARGET}/" || return 1
    # The old installer puts back its units and the kiosk's Python. It may
    # need the network for that, so its failing is not the end: the code and
    # the virtualenv are back either way.
    if ! bash "${UPDATE_TARGET}/scripts/install.sh" --no-build "$@" </dev/null; then
        [ "$UPDATE_SERVICE" = 0 ] || systemctl --user restart "$BACKEND" "$KIOSK"
    fi
    [ "$UPDATE_SERVICE" = 0 ] || answers "$UPDATE_FROM"
}

update_folder() {
    if ! backup; then
        rm -rf "${UPDATE_DIR}/previous"
        state failed backup
        return
    fi

    local options=()
    if [ "$UPDATE_SERVICE" = 0 ]; then
        options+=(--no-start --no-autostart)
    elif [ "$UPDATE_ENABLED" = 0 ]; then
        options+=(--no-autostart)
    fi
    # Someone may have chosen PySide6 from PyPI. Nobody can be asked again
    # here, and without an answer the installer would stop.
    [ ! -d "${UPDATE_TARGET}/.venv-kiosk" ] || options+=(--kiosk-pyside=pypi)

    local error=""
    if ! EDGE_INSTALL_DIR="$UPDATE_TARGET" EDGE_VERSION="$UPDATE_TO" \
         bash "${UPDATE_DIR}/get.sh" "${options[@]}"; then
        error=install
    elif [ "$UPDATE_SERVICE" = 1 ] && ! { answers "$UPDATE_TO" && kiosk_came_back; }; then
        error=start
    fi

    if [ -z "$error" ]; then
        rm -rf "${UPDATE_DIR}/previous"
        state "done"
    elif [ "$(installed_version)" = "$UPDATE_FROM" ]; then
        # Stopped before anything was replaced: the old version still runs.
        rm -rf "${UPDATE_DIR}/previous"
        state failed "$error"
    elif rollback "${options[@]}"; then
        rm -rf "${UPDATE_DIR}/previous"
        state failed "$error"
    else
        # The copy stays, it may be the only old version left.
        state failed rollback
    fi
}

update_arch() {
    if ! pkexec pacman -U --noconfirm "$UPDATE_PACKAGE"; then
        rm -f "$UPDATE_PACKAGE"
        state failed pacman
        return
    fi
    rm -f "$UPDATE_PACKAGE"
    if [ "$UPDATE_SERVICE" = 1 ]; then
        systemctl --user daemon-reload
        systemctl --user restart "$BACKEND"
        # A display that was switched off stays off.
        systemctl --user try-restart "$KIOSK"
        if ! answers "$UPDATE_TO"; then
            state failed start_arch
            return
        fi
        if ! kiosk_came_back; then
            state failed kiosk_arch
            return
        fi
    fi
    state "done"
}

main() {
    echo "== ${UPDATE_FROM} -> ${UPDATE_TO} (${UPDATE_KIND}), $(date '+%F %T')"
    state running
    trap 'state failed interrupted; exit 1' TERM INT HUP
    # The program folder is about to be replaced, do not stand in it.
    cd "$UPDATE_DIR" || exit 1
    KIOSK_RAN=0
    if [ "$UPDATE_SERVICE" = 1 ] && kiosk_runs; then
        KIOSK_RAN=1
    fi
    case "$UPDATE_KIND" in
        folder) update_folder ;;
        arch) update_arch ;;
        *) state failed install ;;
    esac
    cat "${UPDATE_DIR}/state.json"
}

main
exit
