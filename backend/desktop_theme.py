"""The theme "desktop": the colours and fonts the desktop itself uses.

Every colour is one the desktop has stored somewhere, none is mixed here:

* KDE Plasma: the colour scheme in `kdeglobals`.
* GNOME: the user's own GTK colours if there are any, else the palette of
  libadwaita, light or dark, with the accent picked in the settings. On
  Ubuntu that is the accent of Yaru.
* Everything else: the palette of the desktop or of pywal (`desktop_wm.py`),
  the user's GTK colours, those of the GTK theme, then GNOME's palette.

This file reads and writes text and uses the standard library only, because
the kiosk imports it to find the stylesheet. Asking the desktop and watching
it is `desktop_sync.py`.
"""

from __future__ import annotations

import os
import posixpath
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

from . import gresource

#: The theme's name in the config.
NAME = "desktop"

#: How opaque a tile is, so the wallpaper shows without disturbing the text.
#: "Tile opacity" in the settings window goes over it.
TILE_ALPHA = 0.85

#: What a complete set of colours has.
KEYS = ("bg", "fg", "fg-muted", "accent", "accent-2", "ok", "warn", "bad", "card-bg", "card-border")

Colour = tuple[int, int, int, float]


@dataclass
class Look:
    colours: dict[str, Colour]
    font: str = ""
    mono: str = ""
    #: Corner of a tile in pixels, as the desktop rounds its own.
    radius: int = 12
    #: How opaque a tile is in front of a wallpaper.
    alpha: float = TILE_ALPHA


@dataclass
class Facts:
    """What the desktop answered, see `desktop_sync.ask`."""

    desktop: str = ""
    dark: bool = True
    high_contrast: bool = False
    accent: Colour | None = None
    gtk_theme: str = ""
    font: str = ""
    mono: str = ""
    #: Colours the desktop keeps itself, if it does. They go before GTK's.
    palette: dict[str, Colour] = field(default_factory=dict)


def folder() -> Path:
    """Where the stylesheet and the copy of the wallpaper lie."""
    return Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "edge-dashboard" / "desktop-theme"


def css_file() -> Path:
    return folder() / f"{NAME}.css"


def config_home() -> Path:
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")


def data_dirs() -> list[Path]:
    home = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    shared = os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share"
    return [Path(p) for p in (home, *shared.split(":")) if p]


def read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def is_dark(colour: Colour) -> bool:
    red, green, blue, _ = colour
    return 0.299 * red + 0.587 * green + 0.114 * blue < 128


def parse_hex(value: str) -> Colour:
    """`#rrggbb`, already checked."""
    return _hex(value.lstrip("#"))


def _hex(digits: str) -> Colour:
    return (int(digits[0:2], 16), int(digits[2:4], 16), int(digits[4:6], 16), 1.0)


# ------------------------------------------------------------------ KDE Plasma

#: Where a colour stands in a KDE colour scheme. "Visited" is the second
#: strong colour a scheme has besides the accent.
KDE_COLOURS = {
    "bg": ("Colors:Window", "BackgroundNormal"),
    "fg": ("Colors:Window", "ForegroundNormal"),
    "fg-muted": ("Colors:Window", "ForegroundInactive"),
    "accent": ("Colors:Window", "DecorationFocus"),
    "accent-2": ("Colors:Window", "ForegroundVisited"),
    "ok": ("Colors:Window", "ForegroundPositive"),
    "warn": ("Colors:Window", "ForegroundNeutral"),
    "bad": ("Colors:Window", "ForegroundNegative"),
    "card-bg": ("Colors:View", "BackgroundNormal"),
    "card-border": ("Colors:Button", "BackgroundNormal"),
}


def kde_files() -> list[Path]:
    """The user's settings, then those of the global theme, then the system's."""
    return [config_home() / "kdeglobals", config_home() / "kdedefaults" / "kdeglobals",
            Path("/etc/xdg/kdeglobals")]


def ini(text: str) -> dict[tuple[str, str], str]:
    values: dict[tuple[str, str], str] = {}
    section = ""
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("[") and line.endswith("]"):
            section = line[1:-1]
        elif "=" in line and not line.startswith("#"):
            key, _, value = line.partition("=")
            values[section, key.strip()] = value.strip()
    return values


def kde_colour(value: str | None) -> Colour | None:
    if not value:
        return None
    if re.fullmatch(r"#[0-9a-fA-F]{6}", value):
        return _hex(value[1:])
    parts = [p.strip() for p in value.split(",")]
    if len(parts) not in (3, 4) or not all(p.isdigit() and int(p) < 256 for p in parts):
        return None
    return (int(parts[0]), int(parts[1]), int(parts[2]), 1.0)


def kde() -> Look | None:
    """The look of Plasma, or None when no complete colour scheme is found."""
    settings: dict[tuple[str, str], str] = {}
    for path in reversed(kde_files()):
        settings.update(ini(read(path)))
    values = settings
    if ("Colors:Window", "BackgroundNormal") not in settings:
        # Plasma writes the colours only once a scheme was picked.
        name = settings.get(("General", "ColorScheme"), "BreezeLight")
        if not re.fullmatch(r"[\w .+-]+", name):
            return None
        found = (d / "color-schemes" / f"{name}.colors" for d in data_dirs())
        values = ini(next((text for text in map(read, found) if text), ""))
    colours = {key: kde_colour(values.get(place)) for key, place in KDE_COLOURS.items()}
    if not all(colours.values()):
        return None
    # Plasma works out the line around its frames while drawing. The one place
    # that has the result is what it exports for GTK, if that is up to date.
    gtk = gtk_colours(config_home() / "gtk-4.0" / "colors.css")
    if gtk.get("theme_bg_color_breeze") == colours["bg"] and "borders_breeze" in gtk:
        colours["card-border"] = gtk["borders_breeze"]
    return Look(colours, settings.get(("General", "font"), "Noto Sans").split(",")[0],
                settings.get(("General", "fixed"), "Hack").split(",")[0], radius=5)


# ------------------------------------------------------------------------- GTK

_DEFINE = re.compile(r"@define-color\s+([\w-]+)\s+([^;]+);")
_IMPORT = re.compile(r"@import\s+(?:url\()?\s*[\"']([^\"']+)[\"']")

#: Names GTK themes and libadwaita give their colours, the first one counts.
GTK_COLOURS = {
    "bg": ("window_bg_color", "theme_bg_color"),
    "fg": ("window_fg_color", "theme_fg_color"),
    "fg-muted": ("insensitive_fg_color",),
    "accent": ("accent_bg_color", "accent_color", "theme_selected_bg_color"),
    "accent-2": ("link_visited_color", "purple_2"),
    "ok": ("success_color", "success_bg_color"),
    "warn": ("warning_color", "warning_bg_color"),
    "bad": ("error_color", "error_bg_color"),
    "card-bg": ("view_bg_color", "theme_base_color"),
    "card-border": ("borders",),
}


#: How a theme names what is packed in the `gtk.gresource` beside its files.
_PACKED = "resource://"


def _gtk_text(address: str, folder: Path, depth: int = 0) -> str:
    """A stylesheet with those it imports in front of it.

    `address` is a path or, for a packed one, a `resource://`; `folder` is that
    of the last stylesheet that was a file.
    """
    if address.startswith(_PACKED):
        text = gresource.text(folder / "gtk.gresource", posixpath.normpath(address[len(_PACKED):]))
    else:
        folder = Path(address).parent
        text = read(Path(address))
    if depth >= 3:
        return text
    parts = []
    for name in _IMPORT.findall(text):
        if "://" not in name:
            name = posixpath.join(posixpath.dirname(address), name)
        elif not name.startswith(_PACKED):
            continue
        parts.append(_gtk_text(name, folder, depth + 1))
    return "\n".join([*parts, text])


def _gtk_colour(value: str, defined: Mapping[str, str], depth: int = 0) -> Colour | None:
    """A plain colour. Functions like `mix()` are left out, not imitated."""
    value = value.strip()
    if value.startswith("@"):
        return _gtk_colour(defined.get(value[1:], ""), defined, depth + 1) if depth < 8 else None
    if value.lower() in ("white", "black"):
        return (255, 255, 255, 1.0) if value.lower() == "white" else (0, 0, 0, 1.0)
    if re.fullmatch(r"#[0-9a-fA-F]{3}", value):
        return _hex("".join(c * 2 for c in value[1:]))
    if re.fullmatch(r"#[0-9a-fA-F]{6}", value):
        return _hex(value[1:])
    if re.fullmatch(r"#[0-9a-fA-F]{12}", value):
        # Four digits a channel, as GNOME and MATE once stored theirs.
        return _hex(value[1:3] + value[5:7] + value[9:11])
    match = re.fullmatch(r"rgba?\(\s*(\d+)[\s,]+(\d+)[\s,]+(\d+)\s*(?:[,/]\s*([\d.]+)(%?)\s*)?\)", value, re.I)
    if match is None or any(int(match.group(i)) > 255 for i in (1, 2, 3)):
        return None
    try:
        alpha = float(match.group(4) or 1) / (100 if match.group(5) else 1)
    except ValueError:
        return None
    return (int(match.group(1)), int(match.group(2)), int(match.group(3)), min(alpha, 1.0))


def plain_colour(value: str) -> Colour | None:
    """A colour as the settings of a GTK desktop write it."""
    return _gtk_colour(value, {})


def gtk_colours(path: Path) -> dict[str, Colour]:
    defined = dict(_DEFINE.findall(_gtk_text(str(path), path.parent)))
    found = {name: _gtk_colour(value, defined) for name, value in defined.items()}
    return {name: colour for name, colour in found.items() if colour is not None}


def gtk_files(facts: Facts) -> list[Path]:
    """Stylesheets that may name colours, the user's own first."""
    files = [config_home() / "gtk-4.0" / "gtk.css", config_home() / "gtk-3.0" / "gtk.css"]
    # GNOME's own programs do not follow the GTK theme, so neither does this.
    if facts.desktop != "gnome" and re.fullmatch(r"[\w .+-]+", facts.gtk_theme):
        names = ["gtk-dark.css", "gtk.css"] if facts.dark else ["gtk.css"]
        roots = [Path.home() / ".themes", *(d / "themes" for d in data_dirs())]
        files += [root / facts.gtk_theme / "gtk-3.0" / name for root in roots for name in names]
    return files


# ----------------------------------------------------------- GNOME's own colours

#: The accents of GNOME's settings, from libadwaita. Brown is Ubuntu's.
ACCENTS = {
    "blue": _hex("3584e4"), "teal": _hex("2190a4"), "green": _hex("3a944a"),
    "yellow": _hex("c88800"), "orange": _hex("ed5b00"), "red": _hex("e62d42"),
    "pink": _hex("d56199"), "purple": _hex("9141ac"), "slate": _hex("6f8396"),
    "brown": _hex("b39169"),
}

#: The accents of Ubuntu's theme Yaru, by the name in "Yaru-blue-dark"; plain
#: "Yaru" is the orange one. From Ubuntu's libadwaita, which goes by that name
#: as well. Bark and viridian are gone since, 24.04 has them.
YARU = {
    "": _hex("e95420"), "bark": _hex("787859"), "blue": _hex("0073e5"), "magenta": _hex("b34cb3"),
    "olive": _hex("4b8501"), "prussiangreen": _hex("308280"), "purple": _hex("7764d8"),
    "red": _hex("da3450"), "sage": _hex("657b69"), "viridian": _hex("03875b"),
    "wartybrown": _hex("b39169"), "yellow": _hex("c88800"),
}

#: Accents too close to the purple that is the second colour otherwise.
PURPLES = (ACCENTS["purple"], YARU["purple"], YARU["magenta"])

#: libadwaita's window and view colours and its palette (green_3, yellow_3,
#: red_1, purple_2 and so on). The shares of dimmed text (55 %) and borders
#: (15 %) are its `--dim-opacity` and `--border-opacity`. High contrast changes
#: these two and nothing else.
DIM, BORDER = 0.55, 0.15
DIM_HIGH_CONTRAST, BORDER_HIGH_CONTRAST = 0.9, 0.5
ADWAITA_DARK: dict[str, Colour] = {
    "bg": _hex("222226"), "fg": (255, 255, 255, 1.0), "fg-muted": (255, 255, 255, DIM),
    "accent": ACCENTS["blue"], "accent-2": _hex("c061cb"),
    "ok": _hex("33d17a"), "warn": _hex("f6d32d"), "bad": _hex("f66151"),
    "card-bg": _hex("1d1d20"), "card-border": (255, 255, 255, BORDER),
}
ADWAITA_LIGHT: dict[str, Colour] = {
    "bg": _hex("fafafb"), "fg": (0, 0, 6, 0.8), "fg-muted": (0, 0, 6, DIM),
    "accent": ACCENTS["blue"], "accent-2": _hex("9141ac"),
    "ok": _hex("26a269"), "warn": _hex("e5a50a"), "bad": _hex("c01c28"),
    "card-bg": _hex("ffffff"), "card-border": (0, 0, 6, BORDER),
}


def yaru_accent(gtk_theme: str) -> Colour | None:
    """The accent in the name of Ubuntu's theme, None for every other theme."""
    family, *rest = gtk_theme.split("-")
    if family != "Yaru":
        return None
    return YARU.get("-".join(part for part in rest if part not in ("dark", "hdpi", "xhdpi")))


def gtk(facts: Facts) -> Look:
    """The look of GNOME and of every desktop whose programs use GTK."""
    named = dict(facts.palette)
    for path in [] if named else gtk_files(facts):
        colours = gtk_colours(path)
        named = {key: colours[name] for key, names in GTK_COLOURS.items()
                 if (name := next((n for n in names if n in colours), None))}
        # Background and text belong together; one alone could be unreadable.
        if "bg" in named and "fg" in named:
            break
        named = {}
    dark = is_dark(named["bg"]) if named else facts.dark
    result = dict(ADWAITA_DARK if dark else ADWAITA_LIGHT)
    if facts.accent is not None:
        result["accent"] = facts.accent
        if facts.accent in PURPLES:
            result["accent-2"] = _hex("ff7800")     # orange_3, to tell them apart
    result.update(named)
    if "fg-muted" not in named:
        result["fg-muted"] = (*result["fg"][:3], DIM_HIGH_CONTRAST if facts.high_contrast else DIM)
    if "card-border" not in named:
        result["card-border"] = (*result["fg"][:3], BORDER_HIGH_CONTRAST if facts.high_contrast else BORDER)
    # With high contrast no wallpaper shines through behind the text.
    return Look(result, facts.font, facts.mono, alpha=1.0 if facts.high_contrast else TILE_ALPHA)


def look(facts: Facts) -> Look:
    return (kde() if facts.desktop == "kde" else None) or gtk(facts)


# -------------------------------------------------------------- the stylesheet

def _css(colour: Colour, alpha: float | None = None) -> str:
    red, green, blue, own = colour
    share = own if alpha is None else alpha
    if share >= 1:
        return f"#{red:02x}{green:02x}{blue:02x}"
    return f"rgba({red}, {green}, {blue}, {share:g})"


def _font(name: str, fallback: str) -> str:
    # The name lands in a stylesheet, so only what a font name consists of.
    name = re.sub(r"[^\w .+-]", "", name).strip()
    return f'"{name}", {fallback}' if name else fallback


def render(look: Look, wallpaper: Path | None) -> str:
    """The stylesheet, in the form every other theme has."""
    lines = [f"  --{key}: {_css(look.colours[key], look.alpha if key == 'card-bg' and wallpaper else None)};"
             for key in KEYS]
    ui = _font(look.font, '"Inter", system-ui, sans-serif')
    lines += [f"  --font-ui: {ui};", f"  --font-display: {ui};",
              f"  --font-mono: {_font(look.mono, 'ui-monospace, monospace')};", "  --gap: 12px;"]
    if wallpaper is not None:
        lines.append(f'  --wallpaper: "{wallpaper}";')
    body = "\n".join(lines)
    return f"""/* Written by Edge Dash from the desktop's colours. Changes here are lost. */
:root {{
{body}
}}

.widget {{
  background: var(--card-bg);
  border: 1px solid var(--card-border);
  border-radius: {look.radius}px;
  padding: 16px 18px;
}}

.widget h3 {{
  color: var(--fg-muted);
  font-weight: 500;
  letter-spacing: 0.05em;
}}

.clock-time {{
  font-weight: 300;
}}
"""
