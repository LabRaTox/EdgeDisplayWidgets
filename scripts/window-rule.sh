#!/usr/bin/env bash
#
# Keep the kiosk window out of the task manager, the pager and Alt+Tab.
#
# Why this needs a script at all: under Wayland an application cannot ask for
# it. xdg-shell has no window types, so Qt's `Qt::Tool` reaches a Wayland
# compositor as an ordinary toplevel. The kiosk does set it, and on X11 that
# is enough: there it becomes _NET_WM_WINDOW_TYPE_UTILITY. Only the
# compositor can mark the window, and every compositor has its own way of
# being told.
#
# Handled here:
#   KDE Plasma (KWin)   a window rule in kwinrulesrc
#   Hyprland            a windowrule snippet, sourced from hyprland.conf, or
#                       with a Lua config (hyprland.lua, 0.55 on) a Lua module
#                       for it to require
#   Sway / i3           a for_window line in a config.d snippet
#   GNOME               nothing it offers; a warning
#   Cinnamon            nothing it offers under Wayland; a warning
#   any X11 session     nothing to do, the window already asks for itself
#   everything else     a warning, the window will show up in the task list
#
# On KDE Plasma and GNOME it also binds the Edge's touchscreen to the Edge
# and sets the Edge to 100 %, see map_touch_* and scale_* below.
#
# Idempotent: the rule has a fixed id and is rewritten on every run. Other
# rules are left alone.
#
# Takes effect for windows opened afterwards:
#   systemctl --user restart edge-kiosk

set -euo pipefail

RULE_ID="edge-dashboard-kiosk"
# Matches the Wayland app id, which Qt takes from `setDesktopFileName()` in
# shell/qml_kiosk/main.py. Change one, change the other.
APP_ID="edge-dashboard"
CONFIG_HOME="${XDG_CONFIG_HOME:-$HOME/.config}"

log() { printf '\033[1;36m==>\033[0m %s\n' "$*"; }
warn() { printf '\033[1;33m!! \033[0m %s\n' "$*" >&2; }

# EDGE_KIOSK_NO_FOCUS=1 additionally makes the window refuse the keyboard
# focus, so a tap on the dashboard does not pull the keyboard away from the
# main monitor. Off by default, and that is a deliberate trade: Wayland offers
# no way to take pointer input while refusing the keyboard, so refusing it
# turns every text field on the kiosk into a read-only one.
NO_FOCUS="${EDGE_KIOSK_NO_FOCUS:-0}"

# The dashboard is laid out for the Edge's 2560x720 at scale 1, and where the
# script can, it sets the Edge to that. EDGE_KIOSK_KEEP_SCALE=1 leaves the
# Edge's scale alone.
KEEP_SCALE="${EDGE_KIOSK_KEEP_SCALE:-0}"

# --------------------------------------------------------------- KDE Plasma

# Whether KWin is 6.8 or newer, which keeps its rules in another way, see
# register_kwin_rule.
kwin_reads_all_groups() {
    local version major minor
    version=$( { kwin_wayland --version 2>/dev/null || true; } |
        sed -n 's/^kwin \([0-9]\{1,\}\.[0-9]\{1,\}\).*/\1/p')
    [ -n "$version" ] || return 1
    major=${version%%.*} minor=${version#*.}
    [ "$major" -gt 6 ] || { [ "$major" -eq 6 ] && [ "$minor" -ge 8 ]; }
}

# Makes KWin read the kiosk's rule and keeps every other rule.
#
# Up to 6.7 KWin reads only the groups listed under General/rules. From 6.8
# on it reads every group in the file and keeps the sequence in
# General/Order. If it still finds General/rules there, it takes the file for
# an old one and deletes every group that list leaves out. So the list is
# written only where it is in use: next to Order, or on a KWin that no longer
# needs it, it would cost the user all other rules.
register_kwin_rule() {
    local kwrite="$1" kread="$2" file="$3"
    local current order part rules="" count
    local -a parts
    current=$("$kread" --file "$file" --group General --key rules 2>/dev/null || true)
    order=$("$kread" --file "$file" --group General --key Order 2>/dev/null || true)
    if [ -n "$order" ]; then
        "$kwrite" --file "$file" --group General --key rules --delete 2>/dev/null || true
        "$kwrite" --file "$file" --group General --key count --delete 2>/dev/null || true
        return 0
    fi
    if [ -z "$current" ] && kwin_reads_all_groups; then
        return 0
    fi
    IFS=',' read -ra parts <<< "$current"
    for part in "${parts[@]}" "$RULE_ID"; do
        [ -n "$part" ] || continue
        case ",$rules," in *",$part,"*) continue ;; esac
        rules="${rules:+$rules,}$part"
    done
    count=$(awk -F',' '{print NF}' <<< "$rules")
    "$kwrite" --file "$file" --group General --key rules "$rules"
    "$kwrite" --file "$file" --group General --key count "$count"
}

apply_kwin() {
    # Plasma 5 (Kubuntu 22.04 and 24.04, Debian 12) has only the 5 tools; the
    # keys in kwinrulesrc are the same.
    local kwrite kread
    kwrite=$(command -v kwriteconfig6 || command -v kwriteconfig5 || true)
    kread=$(command -v kreadconfig6 || command -v kreadconfig5 || true)
    if [ -z "$kwrite" ] || [ -z "$kread" ]; then
        warn "KDE session, but kwriteconfig/kreadconfig are missing, skipping the window rule."
        return 1
    fi
    local file="kwinrulesrc"

    # Clear out what the deprecated Chromium kiosk wrote under this same id:
    # its rule also pinned output, position, size and fullscreen. Those keys
    # have to go explicitly, because `--delete-group` leaves them in the
    # file. Left behind, they would apply to the Qt window, which places
    # itself.
    local key
    for key in fullscreen fullscreenrule output outputrule position positionrule \
               size sizerule types; do
        "$kwrite" --file "$file" --group "$RULE_ID" --key "$key" --delete 2>/dev/null || true
    done

    "$kwrite" --file "$file" --group "$RULE_ID" --key Description \
        "Edge Dashboard kiosk (managed by scripts/window-rule.sh)"
    "$kwrite" --file "$file" --group "$RULE_ID" --key wmclass "$APP_ID"
    "$kwrite" --file "$file" --group "$RULE_ID" --key wmclasscomplete --type bool false
    # 1 = exact match on the class.
    "$kwrite" --file "$file" --group "$RULE_ID" --key wmclassmatch 1
    # Rule type 2 = Force: the window cannot turn these back on, and unlike
    # "Apply initially" (4) the setting survives the compositor reconsidering.
    for key in skiptaskbar skipswitcher skippager; do
        "$kwrite" --file "$file" --group "$RULE_ID" --key "$key" --type bool true
        "$kwrite" --file "$file" --group "$RULE_ID" --key "${key}rule" 2
    done

    if [ "$NO_FOCUS" = "1" ]; then
        "$kwrite" --file "$file" --group "$RULE_ID" --key acceptfocus --type bool false
        "$kwrite" --file "$file" --group "$RULE_ID" --key acceptfocusrule 2
        log "kiosk refuses the keyboard focus; text input on it will not work"
    else
        "$kwrite" --file "$file" --group "$RULE_ID" --key acceptfocus --delete 2>/dev/null || true
        "$kwrite" --file "$file" --group "$RULE_ID" --key acceptfocusrule --delete 2>/dev/null || true
    fi

    register_kwin_rule "$kwrite" "$kread" "$file"

    log "KWin rule written for app id '${APP_ID}'"
    # busctl comes with systemd; qdbus6 is qdbus-qt6 on Fedora and often
    # missing on Debian and Ubuntu.
    if busctl --user call org.kde.KWin /KWin org.kde.KWin reconfigure >/dev/null 2>&1; then
        log "KWin reloaded"
    else
        warn "KWin did not reload, log out and back in"
    fi
}

# ----------------------------------------------------------------- Hyprland

apply_hyprland() {
    local dir="${CONFIG_HOME}/hypr"
    local snippet="${dir}/edge-dashboard.conf"
    [ -d "$dir" ] || mkdir -p "$dir"

    # Hyprland 0.55 brought a Lua config. With hyprland.lua it neither reads
    # hyprland.conf nor takes the windowrule lines, so the rule is a Lua
    # module there, which hyprland.lua loads with require.
    if [ -f "${dir}/hyprland.lua" ]; then
        apply_hyprland_lua "$dir"
        return
    fi

    # Hyprland 0.53 replaced `windowrulev2 = effect, class:...` with
    # `windowrule = effect on, match:class ...` and refuses the old form.
    # Older releases do not know the new one, so the version decides.
    local version modern=1
    version=$(hyprctl version 2>/dev/null | sed -n 's/.*[Tt]ag: v\{0,1\}\([0-9]\{1,\}\.[0-9]\{1,\}\).*/\1/p' | head -1)
    if [ -n "$version" ]; then
        local major=${version%%.*} minor=${version#*.}
        if [ "$major" -eq 0 ] && [ "$minor" -lt 53 ]; then modern=0; fi
    fi

    rule() {
        if [ "$modern" = "1" ]; then
            echo "windowrule = $1 on, match:class ^(${APP_ID})\$"
        else
            echo "windowrulev2 = ${1//_/}, class:^(${APP_ID})\$"
        fi
    }

    {
        echo "# Written by scripts/window-rule.sh. Source it from hyprland.conf:"
        echo "#     source = ~/.config/hypr/edge-dashboard.conf"
        # Without no_focus the window behaves normally and only stays from
        # taking the focus when it appears.
        [ "$NO_FOCUS" = "1" ] && rule no_focus
        rule no_initial_focus
    } > "$snippet"
    log "Hyprland snippet written: ${snippet}"

    if grep -qs "edge-dashboard.conf" "${dir}/hyprland.conf"; then
        command -v hyprctl >/dev/null && hyprctl reload >/dev/null 2>&1 &&
            log "Hyprland reloaded"
    else
        warn "add this line to ${dir}/hyprland.conf, it is not sourced yet:"
        warn "    source = ${snippet}"
    fi
}

apply_hyprland_lua() {
    local dir="$1"
    local module="${dir}/edge-dashboard.lua"
    local scale_line=""
    [ "$KEEP_SCALE" = "1" ] ||
        scale_line='    hl.monitor({ output = monitor.name, mode = "preferred", position = "auto", scale = 1 })
'
    {
        echo "-- Written by scripts/window-rule.sh. Loaded from hyprland.lua with:"
        echo "--     require(\"edge-dashboard\")"
        echo "hl.window_rule({"
        echo "    name = \"${RULE_ID}\","
        echo "    match = { class = \"^(${APP_ID})\$\" },"
        # Without no_focus the window behaves normally and only stays from
        # taking the focus when it appears.
        [ "$NO_FOCUS" = "1" ] && echo "    no_focus = true,"
        echo "    no_initial_focus = true,"
        echo "})"
        # The Edge's touchscreen names no output, so Hyprland maps it to the
        # focused monitor and a tap on the Edge lands on the main screen. It
        # is bound to the monitor whose description names the Edge; the
        # description ends in the serial number, so only the model is
        # matched. Hyprland keeps the binding across replugs, and binding in
        # monitor.added pulls the pointer and the focus to the Edge while the
        # kiosk runs (Omarchy, Hyprland 0.57), so it is bound again only when
        # the Edge turns up on another connector. The Edge has two input
        # nodes with the same name, and Hyprland adds "-1" to the second.
        # Which of them is the touch node depends on the order they come up
        # in: the second on Omarchy, while on another machine the touch node
        # has the lower event number. So both are bound; the other one takes
        # no touch input. The Edge is also set to scale 1: the dashboard is
        # laid out for its 2560x720, and Hyprland's "auto" scale picked 1.6
        # for it (CachyOS). An omitted mode or position means "preferred" and
        # "auto" to Hyprland, not "as before", so a setup that places the
        # Edge itself keeps this line out with EDGE_KIOSK_KEEP_SCALE=1.
        cat <<LUA

local edge_dashboard_bound
local function edge_dashboard_edge(monitor)
    if not monitor or not monitor.name then
        return
    end
    if not (monitor.description or ""):find("XENEON EDGE", 1, true) then
        return
    end
    if edge_dashboard_bound == monitor.name then
        return
    end
    edge_dashboard_bound = monitor.name
${scale_line}    for _, touch in ipairs({ "wch.cn-touchscreen", "wch.cn-touchscreen-1" }) do
        hl.device({ name = touch, output = monitor.name })
    end
end
if hl.get_monitors then
    for _, monitor in ipairs(hl.get_monitors()) do
        edge_dashboard_edge(monitor)
    end
end
if hl.on then
    hl.on("monitor.added", edge_dashboard_edge)
end
LUA
    } > "$module"
    if [ "$KEEP_SCALE" = "1" ]; then
        log "Hyprland Lua rule written: ${module} (the Edge's touchscreen bound to it, its scale left alone)"
    else
        log "Hyprland Lua rule written: ${module} (the Edge at scale 1, its touchscreen bound to it)"
    fi

    if grep -qsE "require[ (]*[\"']edge-dashboard[\"']" "${dir}/hyprland.lua"; then
        if command -v hyprctl >/dev/null && hyprctl reload >/dev/null 2>&1; then
            log "Hyprland reloaded"
        fi
    else
        warn "add this line to ${dir}/hyprland.lua, it is not loaded yet:"
        warn "    require(\"edge-dashboard\")"
    fi
}

# --------------------------------------------------------------- Sway / i3

apply_sway() {
    local dir="${CONFIG_HOME}/sway/config.d"
    [ -d "${CONFIG_HOME}/sway" ] || { warn "no sway config directory found"; return 1; }
    mkdir -p "$dir"
    local snippet="${dir}/50-edge-dashboard.conf"
    echo "# Written by scripts/window-rule.sh" > "$snippet"
    # Sway has no skip-taskbar as such; bars read the window list from the
    # tree, and a scratchpad window is not in it. Keeping it simple: mark the
    # window so a bar's config can filter it, and note that in the log.
    echo "for_window [app_id=\"${APP_ID}\"] mark edge-dashboard" >> "$snippet"
    log "Sway snippet written: ${snippet}"
    warn "sway has no skip-taskbar flag; filter the mark 'edge-dashboard' in your bar if it lists windows"
    command -v swaymsg >/dev/null && swaymsg reload >/dev/null 2>&1 && log "sway reloaded"
}

# -------------------------------------------------------------- touchscreen
#
# The Edge's touchscreen names no output, so the desktop picks one for it,
# usually the main monitor or a laptop's own panel, and a tap on the Edge
# lands there. KWin and Mutter are told that it belongs to the Edge. A
# mapping that is already set, by the user or by an earlier run, is left
# alone. Both functions only warn when something is missing: the window rule
# matters more than this.

# The Edge's touch controller, and the model name in the Edge's EDID.
TOUCH_VENDOR="27c0"
TOUCH_PRODUCT="0859"
EDGE_MODEL="XENEON EDGE"

# The connector the Edge is plugged into, such as DP-2: the one whose EDID
# carries the model name, which it does as plain text.
edge_connector() {
    local edid name
    for edid in /sys/class/drm/card*-*/edid; do
        if grep -qaF "$EDGE_MODEL" "$edid" 2>/dev/null; then
            name="${edid%/edid}"
            name="${name##*/}"
            echo "${name#card*-}"
            return 0
        fi
    done
    return 1
}

kwin_device_prop() {
    { busctl --user get-property org.kde.KWin "$1" org.kde.KWin.InputDevice "$2" 2>/dev/null |
        cut -d' ' -f2-; } || true
}

# After a login KWin binds the touchscreen from what kcminputrc keeps for it,
# the output's UUID, while outputName reads empty. This prints the connector
# that kept binding names, found among the UUIDs kscreen-doctor lists, or
# nothing: no binding kept, no kscreen-doctor, or a screen not connected.
kwin_saved_output() {
    local kread name uuid
    kread=$(command -v kreadconfig6 || command -v kreadconfig5 || true)
    if [ -z "$kread" ] || ! command -v kscreen-doctor >/dev/null; then
        return 0
    fi
    name=$(kwin_device_prop "$1" name)
    name="${name#\"}"
    name="${name%\"}"
    [ -n "$name" ] || return 0
    uuid=$("$kread" --file kcminputrc --group Libinput --group "$((16#$TOUCH_VENDOR))" \
        --group "$((16#$TOUCH_PRODUCT))" --group "$name" --key OutputUuid 2>/dev/null || true)
    [ -n "$uuid" ] || return 0
    { kscreen-doctor -o 2>/dev/null | sed 's/\x1b\[[0-9;]*m//g' |
        awk -v uuid="$uuid" '$1 == "Output:" && $4 == uuid { print $3; exit }'; } || true
}

# The touchscreen's target display as KWin has it, without the quotes.
kwin_output_name() {
    local name
    name=$(kwin_device_prop "$1" outputName)
    name="${name#\"}"
    echo "${name%\"}"
}

# Whether Plasma has the connector as one of its screens. An Edge taken out of
# the desktop as a device (non-desktop, leased) is not one, and KWin takes a
# binding to it all the same but keeps an empty one, over the one it had.
# Without kscreen-doctor there is no telling, so it counts as shown.
kwin_shows_output() {
    command -v kscreen-doctor >/dev/null || return 0
    kscreen-doctor -o 2>/dev/null | sed 's/\x1b\[[0-9;]*m//g' |
        awk -v connector="$1" '$1 == "Output:" && $3 == connector { found = 1 } END { exit !found }'
}

# KWin: the touchscreen's target display, the setting System Settings shows
# under Touchscreen. It is set over KWin's D-Bus interface, as that page does
# it, so it applies at once and KWin keeps it in kcminputrc.
map_touch_kwin() {
    local connector
    if ! connector=$(edge_connector); then
        log "touchscreen: the Edge is not connected, so it was not bound; run this script again with it connected"
        return 0
    fi
    if ! kwin_shows_output "$connector"; then
        log "touchscreen: Plasma does not show the Edge as a screen, so it was not bound; run this script again with the Edge as a monitor"
        return 0
    fi
    local base="/org/kde/KWin/InputDevice" names dev path current saved found=0
    if ! names=$(busctl --user get-property org.kde.KWin "$base" \
            org.kde.KWin.InputDeviceManager devicesSysNames 2>/dev/null); then
        warn "touchscreen: KWin's input devices could not be read; bind it in System Settings, Touchscreen"
        return 0
    fi
    for dev in $(grep -o 'event[0-9]*' <<< "$names" || true); do
        path="${base}/${dev}"
        [ "$(kwin_device_prop "$path" touch)" = "true" ] || continue
        [ "$(kwin_device_prop "$path" vendor)" = "$((16#$TOUCH_VENDOR))" ] || continue
        [ "$(kwin_device_prop "$path" product)" = "$((16#$TOUCH_PRODUCT))" ] || continue
        found=1
        current=$(kwin_output_name "$path")
        saved=""
        [ -n "$current" ] || saved=$(kwin_saved_output "$path")
        if [ "$current" = "$connector" ]; then
            log "touchscreen: already bound to the Edge (${connector})"
        elif [ -n "$current" ] || { [ -n "$saved" ] && [ "$saved" != "$connector" ]; }; then
            log "touchscreen: bound to ${current:-$saved} already, so it was left alone"
        elif busctl --user set-property org.kde.KWin "$path" org.kde.KWin.InputDevice \
                outputName s "$connector" 2>/dev/null &&
                [ "$(kwin_output_name "$path")" = "$connector" ]; then
            # Set again when kcminputrc already names the Edge, which
            # changes nothing there and fills in outputName.
            if [ "$saved" = "$connector" ]; then
                log "touchscreen: already bound to the Edge (${connector})"
            else
                log "touchscreen bound to the Edge (${connector})"
            fi
        else
            warn "touchscreen: KWin did not take the binding; set it in System Settings, Touchscreen"
        fi
    done
    [ "$found" = "1" ] || log "touchscreen: KWin lists no touchscreen of the Edge, nothing to bind"
}

# Prints the Edge's entry in Mutter's monitor list as GSettings takes it,
# ['vendor', 'product', 'serial'], from GetCurrentState as busctl's JSON.
IFS= read -r -d '' MUTTER_EDGE_SPEC <<'PY' || true
import json, sys

def quoted(text):
    return "'" + text.replace("\\", "\\\\").replace("'", "\\'") + "'"

model = sys.argv[1]
for monitor in json.load(sys.stdin)["data"][1]:
    connector, vendor, product, serial = monitor[0]
    if model in product:
        print("[" + ", ".join(quoted(t) for t in (vendor, product, serial)) + "]")
        sys.exit(0)
sys.exit(1)
PY

# Mutter: org.gnome.desktop.peripherals.touchscreen names the monitor by
# vendor, product and serial number, and a connector name does not work
# there. Mutter reports the three in the form it matches against, so they are
# taken from it as they are. The serial number goes into the user's own
# settings and nowhere else: it is not printed, as install output ends up in
# bug reports.
map_touch_gnome() {
    local schema="org.gnome.desktop.peripherals.touchscreen:/org/gnome/desktop/peripherals/touchscreens/${TOUCH_VENDOR}:${TOUCH_PRODUCT}/"
    local spec current
    if ! command -v gsettings >/dev/null || ! command -v python3 >/dev/null; then
        warn "touchscreen: gsettings or python3 is missing, so it was not bound to the Edge"
        return 0
    fi
    spec=$( { busctl --user --json=short call org.gnome.Mutter.DisplayConfig \
                /org/gnome/Mutter/DisplayConfig org.gnome.Mutter.DisplayConfig \
                GetCurrentState 2>/dev/null |
            python3 -I -c "$MUTTER_EDGE_SPEC" "$EDGE_MODEL" 2>/dev/null; } || true)
    if [ -z "$spec" ]; then
        log "touchscreen: the Edge is not among GNOME's monitors, so it was not bound; run this script again with it connected"
        return 0
    fi
    if ! current=$(gsettings get "$schema" output 2>/dev/null); then
        warn "touchscreen: GNOME has no touchscreen settings here, so it was not bound to the Edge"
        return 0
    fi
    if [ "$current" = "$spec" ]; then
        log "touchscreen: already bound to the Edge"
    elif [[ "${current#@as }" =~ [[:alnum:]] ]]; then
        log "touchscreen: bound to another monitor already, so it was left alone"
    elif gsettings set "$schema" output "$spec" 2>/dev/null; then
        log "touchscreen bound to the Edge"
    else
        warn "touchscreen: GNOME did not take the binding"
    fi
}

# -------------------------------------------------------------------- scale
#
# The dashboard is laid out for the Edge's 2560x720 at 100 %. GNOME picks
# 125 % for it by itself (Ubuntu, Fedora), which makes it 2048x576 with
# everything a quarter larger. The Edge is set to 100 % here, on every run:
# EDGE_KIOSK_KEEP_SCALE=1 (KEEP_SCALE, set at the top) leaves its scale alone.

# Prints the scale of the output named in argv[1] from kscreen-doctor's JSON,
# or "100" when it is at 100 % already.
IFS= read -r -d '' KSCREEN_SCALE <<'PY' || true
import json, sys

for output in json.load(sys.stdin).get("outputs", []):
    if output.get("name") == sys.argv[1] and output.get("enabled"):
        scale = float(output.get("scale", 1))
        print("100" if abs(scale - 1) < 0.001 else f"{round(scale * 100, 1):g}")
        break
PY

scale_kwin() {
    [ "$KEEP_SCALE" = "1" ] && return 0
    local connector scale
    connector=$(edge_connector) || return 0
    if ! command -v kscreen-doctor >/dev/null || ! command -v python3 >/dev/null; then
        warn "scale: kscreen-doctor or python3 is missing; set the Edge to 100 % in System Settings, Display"
        return 0
    fi
    scale=$( { kscreen-doctor -j 2>/dev/null |
        python3 -I -c "$KSCREEN_SCALE" "$connector" 2>/dev/null; } || true)
    if [ -z "$scale" ]; then
        log "scale: Plasma does not show the Edge as a screen, so its scale was left alone"
    elif [ "$scale" = "100" ]; then
        log "scale: the Edge is at 100 % already"
    elif kscreen-doctor "output.${connector}.scale.1" >/dev/null 2>&1; then
        log "scale: the Edge set from ${scale} to 100 %"
    else
        warn "scale: Plasma did not take 100 % for the Edge; set it in System Settings, Display"
    fi
}

# Sets the Edge's logical monitor to scale 1 through Mutter's DisplayConfig,
# the way GNOME Settings does, and prints what happened as one word: "set
# <old percentage>", "100", "absent", "mirrored" or "refused". In the logical
# layout mode the Edge grows by the change, so monitors right of it or below
# it move along by as much; Mutter checks the result before taking it.
IFS= read -r -d '' MUTTER_SCALE <<'PY' || true
import sys
from gi.repository import Gio, GLib

DEST = "org.gnome.Mutter.DisplayConfig"
SIDEWAYS = (1, 3, 5, 7)
bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)


def call(method, args=None, signature=None):
    params = GLib.Variant(signature, args) if signature else None
    return bus.call_sync(DEST, "/org/gnome/Mutter/DisplayConfig", DEST, method,
                         params, None, Gio.DBusCallFlags.NONE, 10000, None).unpack()


serial, monitors, logical, props = call("GetCurrentState")
current, edge, for_lease = {}, None, []
for spec, modes, monitor_props in monitors:
    for mode in modes:
        if mode[6].get("is-current"):
            current[spec[0]] = mode
    if sys.argv[1] in spec[2]:
        edge = spec[0]
    if monitor_props.get("is-for-lease"):
        for_lease.append(tuple(spec))

target = next((i for i, lm in enumerate(logical)
               if any(spec[0] == edge for spec in lm[5])), None)
if edge is None or target is None or edge not in current:
    print("absent")
    sys.exit(0)
x, y, scale, transform, _primary, specs, _ = logical[target]
if abs(scale - 1) < 0.001:
    print("100")
    sys.exit(0)
if len(specs) > 1:
    print("mirrored")
    sys.exit(0)

width, height = current[edge][1], current[edge][2]
if transform in SIDEWAYS:
    width, height = height, width
mode_logical = props.get("layout-mode", 1) == 1
old_width, old_height = (round(width / scale), round(height / scale)) if mode_logical else (width, height)
grow_x, grow_y = width - old_width, height - old_height

layout = []
for i, (lx, ly, lscale, ltransform, lprimary, lspecs, _) in enumerate(logical):
    if i == target:
        lscale = 1.0
    else:
        if lx >= x + old_width:
            lx += grow_x
        if ly >= y + old_height:
            ly += grow_y
    layout.append((lx, ly, lscale, ltransform, lprimary,
                   [(spec[0], current[spec[0]][0], {}) for spec in lspecs]))

apply_props = {}
if for_lease:
    apply_props["monitors-for-lease"] = GLib.Variant("a(ssss)", for_lease)
if props.get("supports-changing-layout-mode") and "layout-mode" in props:
    apply_props["layout-mode"] = GLib.Variant("u", props["layout-mode"])
try:
    for method in (0, 2):   # verify, then persistent
        call("ApplyMonitorsConfig", (serial, method, layout, apply_props),
             "(uua(iiduba(ssa{sv}))a{sv})")
except GLib.Error:
    print("refused")
    sys.exit(0)
print(f"set {round(scale * 100, 1):g}")
PY

scale_gnome() {
    [ "$KEEP_SCALE" = "1" ] && return 0
    local result
    if ! command -v python3 >/dev/null || ! python3 -I -c "import gi" 2>/dev/null; then
        warn "scale: python3 with PyGObject is missing; set the Edge to 100 % in Settings, Displays"
        return 0
    fi
    result=$(python3 -I -c "$MUTTER_SCALE" "$EDGE_MODEL" 2>/dev/null || true)
    case "$result" in
        "set "*)
            log "scale: the Edge set from ${result#set } to 100 %"
            log "GNOME asks whether to keep the display settings: choose Keep Changes, or it goes back"
            ;;
        100)      log "scale: the Edge is at 100 % already" ;;
        absent)   log "scale: the Edge is not among GNOME's screens, so its scale was left alone" ;;
        mirrored) log "scale: the Edge mirrors another screen, so its scale was left alone" ;;
        *)        warn "scale: GNOME did not take 100 % for the Edge; set it in Settings, Displays" ;;
    esac
}

# ------------------------------------------------------------------ dispatch

desktop="${XDG_CURRENT_DESKTOP:-}"
session="${XDG_SESSION_TYPE:-}"

if [ "$session" = "x11" ]; then
    # `Qt.Tool` on the kiosk window already sets _NET_WM_WINDOW_TYPE_UTILITY,
    # which is what a window manager reads to keep a window out of its lists.
    log "X11 session: the window asks for this itself, nothing to configure"
    exit 0
fi

status=0
case "${desktop,,}" in
    *kde*|*plasma*)  apply_kwin || status=$?; map_touch_kwin; scale_kwin ;;
    *hyprland*)      apply_hyprland ;;
    *sway*|*i3*)     apply_sway ;;
    *cinnamon*)
        # Muffin has no window rules under Wayland, and Qt.Tool only works
        # on X11. A Cinnamon session on X11 has left above already.
        warn "Cinnamon under Wayland offers no way to keep a window out of the panel's window list."
        warn "The kiosk window will appear there; in a Cinnamon session on X11 it would not."
        ;;
    *gnome*)
        warn "GNOME under Wayland offers no way to keep a window out of the overview."
        warn "The kiosk window will appear there; on X11 it would not."
        map_touch_gnome
        scale_gnome
        ;;
    "")
        warn "no XDG_CURRENT_DESKTOP set, cannot tell which compositor this is."
        warn "The kiosk window may appear in the task list."
        ;;
    *)
        warn "no window rule known for '${desktop}' under Wayland."
        warn "The kiosk window may appear in the task list; on X11 it would not."
        ;;
esac
[ "$status" = "0" ] || exit "$status"

log "restart the kiosk for the rule to apply: systemctl --user restart edge-kiosk"
