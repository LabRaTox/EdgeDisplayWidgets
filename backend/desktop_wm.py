"""Wallpapers and palettes where the desktop has no setting for them.

Hyprland, Sway and i3 leave the wallpaper to a program of the user's choice,
and LXQt to its file manager. Asked are the common ones: swww (now awww),
hyprpaper, swaybg, feh and nitrogen. Palettes come from Omarchy's current
theme and from pywal.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import tomllib
from itertools import pairwise
from pathlib import Path

from . import desktop_theme, host
from .desktop_theme import Colour

DRM = Path("/sys/class/drm")
PROC = Path("/proc")

#: Which of the sixteen terminal colours stands for what.
TERMINAL = {"accent-2": "color5", "ok": "color2", "warn": "color3", "bad": "color1",
            "fg-muted": "color7", "card-border": "color8"}


def omarchy() -> Path:
    return desktop_theme.config_home() / "omarchy" / "current"


def pywal() -> Path:
    return Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "wal" / "colors.json"


def files() -> list[Path]:
    """What changes with the wallpaper or the palette, for the watch."""
    home = desktop_theme.config_home()
    return [omarchy() / "background", omarchy() / "theme" / "colors.toml", pywal(),
            home / "hypr" / "hyprpaper.conf", Path.home() / ".fehbg", home / "nitrogen" / "bg-saved.cfg",
            home / "pcmanfm-qt" / "lxqt" / "settings.ini", home / "lxqt" / "lxqt.conf",
            home / "gtk-3.0" / "settings.ini"]


def edge_output() -> str:
    """The connector the Edge is on, such as "DP-4", from the kernel."""
    for status in sorted(DRM.glob("card*-*/status")):
        if desktop_theme.read(status).strip() == "connected" \
                and desktop_theme.read(status.parent / "modes").split("\n")[0] in ("2560x720", "720x2560"):
            return status.parent.name.partition("-")[2]
    return ""


# ------------------------------------------------------------------- palettes

def _terminal(colours: dict[str, object], accent: str) -> dict[str, Colour]:
    """The theme's colours out of a terminal palette; empty if incomplete."""
    names = {"bg": "background", "card-bg": "background", "fg": "foreground", "accent": accent, **TERMINAL}
    found = {}
    for key, name in names.items():
        value = colours.get(name)
        if not isinstance(value, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", value):
            return {}
        found[key] = desktop_theme.parse_hex(value)
    return found


def palette() -> dict[str, Colour]:
    try:
        found = _terminal(tomllib.loads(desktop_theme.read(omarchy() / "theme" / "colors.toml")), "accent")
    except tomllib.TOMLDecodeError:
        found = {}
    if found:
        return found
    try:
        wal = json.loads(desktop_theme.read(pywal()))
        return _terminal({**wal["special"], **wal["colors"]}, "color4")
    except (ValueError, KeyError, TypeError):
        return {}


#: LXQt's own palette, `[Palette]` in lxqt.conf.
LXQT_COLOURS = {"bg": "window_color", "fg": "window_text_color", "card-bg": "base_color",
                "accent": "highlight_color", "accent-2": "link_visited_color"}


def lxqt_palette() -> dict[str, Colour]:
    values = desktop_theme.ini(desktop_theme.read(desktop_theme.config_home() / "lxqt" / "lxqt.conf"))
    found = {}
    for key, name in LXQT_COLOURS.items():
        value = values.get(("Palette", name), "").strip('"')
        if re.fullmatch(r"#[0-9a-fA-F]{6}", value):
            found[key] = desktop_theme.parse_hex(value)
    return found if "bg" in found and "fg" in found else {}


# ----------------------------------------------------------------- wallpapers

def _file(name: str) -> Path | None:
    path = Path(os.path.expandvars(os.path.expanduser(name.strip().strip("\"'"))))
    return path if path.is_absolute() and path.is_file() else None


def _choose(pictures: dict[str, str], output: str) -> Path | None:
    """That of the Edge, else the one meant for all, else any."""
    for name in (output, "*", "", *pictures):
        if name in pictures and (path := _file(pictures[name])):
            return path
    return None


def _run(*command: str) -> str:
    try:
        result = host.run(command, timeout=3.0)
    except Exception:
        return ""
    return result.stdout if result.returncode == 0 else ""


def _swww(program: str) -> dict[str, str]:
    """Lines like "DP-4: 2560x720, scale: 1, currently displaying: image: /a.png"."""
    return {match.group(1): match.group(2) for match in
            re.finditer(r"^(?:.*?:\s)?([\w-]+): \d+x\d+,.*image: (.+)$", _run(program, "query"), re.M)}


def _hyprpaper() -> dict[str, str]:
    active = dict(re.findall(r"^([\w-]*) ?= ?(/.+)$", _run("hyprctl", "hyprpaper", "listactive"), re.M))
    if active:
        return active
    text = desktop_theme.read(desktop_theme.config_home() / "hypr" / "hyprpaper.conf")
    text = re.sub(r"(?m)(^|\s)#.*$", "", text)
    pictures = {}
    for name, path in re.findall(r"^\s*wallpaper\s*=\s*([^,\n]*),(.+)$", text, re.M):
        pictures[name.strip()] = re.sub(r"^\s*(contain|tile|cover|fill):", "", path)
    # Since 0.8 a block per monitor.
    for block in re.findall(r"wallpaper\s*\{([^}]*)\}", text):
        values = dict(re.findall(r"^\s*(\w+)\s*=\s*(.*?)\s*$", block, re.M))
        if "path" in values:
            pictures[values.get("monitor", "")] = values["path"]
    return pictures


def _swaybg() -> dict[str, str]:
    """From its command line; Sway starts it for `output ... bg`."""
    pictures: dict[str, str] = {}
    for comm in PROC.glob("[0-9]*/comm"):
        if desktop_theme.read(comm).strip() != "swaybg":
            continue
        words = desktop_theme.read(comm.parent / "cmdline").split("\0")
        output = "*"
        for flag, value in pairwise(words):
            if flag in ("-o", "--output"):
                output = value
            elif flag in ("-i", "--image"):
                pictures[output] = value
    return pictures


def _feh() -> dict[str, str]:
    """The last line of ~/.fehbg: feh with its options, then the pictures."""
    for line in reversed(desktop_theme.read(Path.home() / ".fehbg").splitlines()):
        if line.startswith("feh "):
            try:
                words = shlex.split(line)
            except ValueError:
                return {}
            return {f"#{i}": word for i, word in enumerate(w for w in words[1:] if w.startswith(("/", "~")))}
    return {}


def _nitrogen() -> dict[str, str]:
    values = desktop_theme.ini(desktop_theme.read(desktop_theme.config_home() / "nitrogen" / "bg-saved.cfg"))
    return {section: value for (section, key), value in values.items() if key == "file"}


def _is_running(name: str) -> bool:
    return any(desktop_theme.read(comm).strip() == name for comm in PROC.glob("[0-9]*/comm"))


def wallpaper(desktop: str) -> Path | None:
    output = edge_output()
    if desktop == "lxqt":
        values = desktop_theme.ini(desktop_theme.read(
            desktop_theme.config_home() / "pcmanfm-qt" / "lxqt" / "settings.ini"))
        if values.get(("Desktop", "WallpaperMode")) in ("none", "color"):
            return None
        return _file(values.get(("Desktop", "Wallpaper"), ""))
    # A program that runs shows its picture; a file may be left over.
    for program in ("swww", "awww"):
        if _is_running(f"{program}-daemon") and (found := _choose(_swww(program), output)):
            return found
    if _is_running("hyprpaper") and (found := _choose(_hyprpaper(), output)):
        return found
    if found := _choose(_swaybg(), output):
        return found
    if desktop == "i3":
        return _choose(_feh(), output) or _choose(_nitrogen(), output)
    return None
