"""Keeps the theme "desktop" in step with the desktop.

Only while that theme is in use: every two seconds the files are looked at in
which the desktops keep their settings, by time and size and nothing more.
Only when one changed is the desktop asked and the stylesheet written, and the
kiosk notices a new stylesheet by itself. Once a minute it asks anyway, for
desktops that keep their settings elsewhere.

The wallpaper is copied at the size of the Edge. The original can be far
larger than the display's graphics can take, or in a format Qt does not read.
"""

from __future__ import annotations

import ast
import asyncio
import contextlib
import hashlib
import json
import os
import re
import tempfile
import urllib.parse
import xml.etree.ElementTree as ET
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from loguru import logger

from . import desktop_theme, desktop_wm, host
from .desktop_theme import Facts

POLL_S = 2.0
#: Polls after which the desktop is asked although no file changed.
ASK_ANYWAY = 30
#: The same while the desktop did not answer, as right after the login, and
#: where no file tells of a new wallpaper.
ASK_AGAIN = 5
CALL_TIMEOUT_S = 5.0
#: The Edge, and the size of the copy when the desktop names no other.
EDGE = (2560, 720)
#: What Qt and Pillow both read. Everything else is converted first.
PICTURES = (".jpg", ".jpeg", ".png", ".webp", ".avif", ".bmp", ".tif", ".tiff")

#: Runs in Plasma and only reads: size, picture and colour of every screen.
PLASMA_SCRIPT = """
desktops().forEach(function(d) {
    var g = screenGeometry(d.screen);
    d.currentConfigGroup = ["Wallpaper", d.wallpaperPlugin, "General"];
    print(JSON.stringify([g.width, g.height, d.wallpaperPlugin, String(d.readConfig("Image")),
                          String(d.readConfig("Color"))]) + "\\n");
});
"""
#: The colour of Plasma's "Plain Color" as long as none was picked.
PLASMA_PLAIN = (29, 153, 243, 1.0)

#: Desktop, by a word in XDG_CURRENT_DESKTOP, and where its picture stands in
#: gsettings. The first match counts; Budgie and Unity use GNOME's.
GSETTINGS_PICTURE = {
    "cinnamon": ("org.cinnamon.desktop.background", "picture-uri", "org.cinnamon.desktop.interface"),
    "mate": ("org.mate.background", "picture-filename", "org.mate.interface"),
    "gnome": ("org.gnome.desktop.background", "picture-uri", "org.gnome.desktop.interface"),
}


#: What was last logged about the wallpaper.
_told: dict[str, str] = {}


class NoAnswer(Exception):
    """The desktop did not answer; what was known before stays."""


def desktop_name() -> str:
    names = os.environ.get("XDG_CURRENT_DESKTOP", "").lower()
    if "kde" in names:
        return "kde"
    for name in ("cinnamon", "mate", "xfce", "lxqt", "hyprland", "sway", "i3"):
        if name in names:
            return name
    # "ubuntu:GNOME" is GNOME; Budgie calls itself "Budgie:GNOME" but its
    # programs follow the GTK theme.
    if "gnome" in names and "budgie" not in names:
        return "gnome"
    return names


def watched() -> list[Path]:
    """The files the desktops write their settings to. Most are not there."""
    home = desktop_theme.config_home()
    return [
        *desktop_theme.kde_files()[:2],
        home / "plasma-org.kde.plasma.desktop-appletsrc",
        home / "gtk-4.0" / "gtk.css", home / "gtk-4.0" / "colors.css",
        home / "gtk-3.0" / "gtk.css", home / "gtk-3.0" / "colors.css",
        home / "dconf" / "user",        # gsettings: GNOME, Cinnamon, MATE, Budgie
        _xfce("xsettings"), _xfce("xfce4-desktop"),
        *desktop_wm.files(),
    ]


def fingerprint() -> tuple:
    seen = []
    for path in watched():
        try:
            info = path.stat()
            seen.append((info.st_mtime_ns, info.st_size))
        except OSError:
            seen.append(None)
    return tuple(seen)


# ---------------------------------------------------------- asking the desktop

async def _call(**message: Any) -> list[Any]:
    from dbus_next import Message, MessageType
    from dbus_next.aio import MessageBus

    bus = None
    try:
        bus = await asyncio.wait_for(MessageBus().connect(), CALL_TIMEOUT_S)
        reply = await asyncio.wait_for(bus.call(Message(**message)), CALL_TIMEOUT_S)
    except Exception as exc:
        raise NoAnswer(str(exc)) from exc
    finally:
        if bus is not None:
            bus.disconnect()
    if reply is None or reply.message_type != MessageType.METHOD_RETURN:
        raise NoAnswer(str(reply.body if reply else ""))
    return reply.body


async def _portal(key: str) -> Any:
    """One value of the settings portal, which most desktops answer."""
    try:
        body = await _call(destination="org.freedesktop.portal.Desktop", path="/org/freedesktop/portal/desktop",
                           interface="org.freedesktop.portal.Settings", member="Read",
                           signature="ss", body=["org.freedesktop.appearance", key])
    except NoAnswer:
        return None
    value = body[0] if body else None
    while hasattr(value, "value"):
        value = value.value
    return value


def _gsettings(schema: str) -> dict[str, str]:
    """All texts and switches of one schema; empty where there is no such schema."""
    try:
        result = host.run(["gsettings", "list-recursively", schema], timeout=CALL_TIMEOUT_S)
    except Exception:
        return {}
    values = {}
    for line in result.stdout.splitlines() if result.returncode == 0 else []:
        parts = line.split(" ", 2)
        if len(parts) != 3 or parts[0] != schema:
            continue
        if parts[2] in ("true", "false"):
            values[parts[1]] = parts[2]
        elif parts[2][:1] in "'\"":
            with contextlib.suppress(ValueError, SyntaxError):
                values[parts[1]] = str(ast.literal_eval(parts[2]))
    return values


def _xfce(channel: str) -> Path:
    return desktop_theme.config_home() / "xfce4" / "xfconf" / "xfce-perchannel-xml" / f"{channel}.xml"


def _xfce_values(channel: str) -> list[tuple[str, str]]:
    """Every property with a value, as (path, value)."""
    found: list[tuple[str, str]] = []

    def walk(element: ET.Element, path: str) -> None:
        for child in element.findall("property"):
            here = f"{path}/{child.get('name', '')}"
            # An array, such as the parts of a colour, has its values below it.
            if value := child.get("value") or ",".join(v.get("value", "") for v in child.findall("value")):
                found.append((here, value))
            walk(child, here)

    with contextlib.suppress(ET.ParseError):
        text = desktop_theme.read(_xfce(channel))
        if text:
            walk(ET.fromstring(text), "")
    return found


def _family(font: str) -> str:
    """"Adwaita Sans 11" without its size."""
    return re.sub(r"[\s,]+[\d.]+$", "", font).strip()


async def ask() -> Facts:
    """Light or dark, accent, fonts and GTK theme. Plasma keeps its in files."""
    facts = Facts(desktop=desktop_name())
    if facts.desktop == "kde":
        return facts
    common = await asyncio.to_thread(_gsettings, "org.gnome.desktop.interface")
    own = common
    if facts.desktop in GSETTINGS_PICTURE and facts.desktop != "gnome":
        own = await asyncio.to_thread(_gsettings, GSETTINGS_PICTURE[facts.desktop][2])
    elif facts.desktop == "xfce":
        xfce = dict(_xfce_values("xsettings"))
        own = {"gtk-theme": xfce.get("/Net/ThemeName", ""), "font-name": xfce.get("/Gtk/FontName", ""),
               "monospace-font-name": xfce.get("/Gtk/MonospaceFontName", "")}
    elif facts.desktop in ("i3", "lxqt"):
        # Without a settings service GTK reads its file.
        gtk = desktop_theme.ini(desktop_theme.read(desktop_theme.config_home() / "gtk-3.0" / "settings.ini"))
        own = {"gtk-theme": gtk.get(("Settings", "gtk-theme-name"), ""),
               "font-name": gtk.get(("Settings", "gtk-font-name"), "")}
    facts.gtk_theme = own.get("gtk-theme", "")
    facts.font = _family(own.get("font-name", ""))
    facts.mono = _family(own.get("monospace-font-name") or common.get("monospace-font-name", ""))

    scheme = await _portal("color-scheme")      # 1 dark, 2 light, 0 no preference
    if scheme not in (1, 2):
        scheme = 1 if ("dark" in common.get("color-scheme", "") or "dark" in facts.gtk_theme.lower()) else 2
    facts.dark = scheme == 1

    if facts.desktop == "lxqt":
        facts.palette = desktop_wm.lxqt_palette()
    elif facts.desktop not in ("gnome", "xfce", "cinnamon", "mate") and "budgie" not in facts.desktop:
        facts.palette = desktop_wm.palette()

    if facts.desktop == "gnome":
        a11y = await asyncio.to_thread(_gsettings, "org.gnome.desktop.a11y.interface")
        facts.high_contrast = a11y.get("high-contrast") == "true"

    # Ubuntu's and GNOME's by name, since that is exact; the portal's for all others.
    facts.accent = desktop_theme.yaru_accent(facts.gtk_theme)
    if facts.accent is None and facts.desktop == "gnome":
        facts.accent = desktop_theme.ACCENTS.get(common.get("accent-color", ""))
    if facts.accent is None:
        accent = await _portal("accent-color")
        # Out of range means "none set".
        if isinstance(accent, (list, tuple)) and len(accent) == 3 and all(0 <= c <= 1 for c in accent):
            facts.accent = (round(accent[0] * 255), round(accent[1] * 255), round(accent[2] * 255), 1.0)
    return facts


# --------------------------------------------------------------- the wallpaper

@dataclass(frozen=True)
class Plain:
    """A background without a picture: one colour, or a gradient of two."""

    first: tuple[int, int, int]
    second: tuple[int, int, int]
    #: "solid", "vertical" (from top to bottom) or "horizontal".
    shading: str = "solid"


def _path(uri: str) -> Path | None:
    if uri.startswith("file://"):
        uri = urllib.parse.unquote(uri[len("file://"):])
    return Path(uri) if uri.startswith("/") else None


def _from_package(path: Path, dark: bool) -> Path | None:
    """The picture out of a Plasma wallpaper folder, one file per size."""
    for name in (("images_dark", "images") if dark else ("images",)):
        sizes = []
        for file in sorted((path / "contents" / name).glob("*.*")):
            if match := re.fullmatch(r"(\d+)x(\d+)", file.stem):
                sizes.append((int(match.group(1)), int(match.group(2)), file))
        if sizes:
            large = [s for s in sizes if s[0] >= EDGE[0]]
            return min(large)[2] if large else max(sizes)[2]
    return None


def pick_screen(screens: list[list[Any]]) -> list[Any] | None:
    """The Edge by its shape, 32:9 or upright; else the first screen."""
    def is_edge(screen: list[Any]) -> bool:
        long, short = max(screen[0], screen[1]), min(screen[0], screen[1])
        return short > 0 and abs(long / short - EDGE[0] / EDGE[1]) < 0.05

    return next((s for s in screens if is_edge(s)), screens[0] if screens else None)


async def _plasma_wallpaper() -> tuple[Path | Plain | None, tuple[int, int]]:
    body = await _call(destination="org.kde.plasmashell", path="/PlasmaShell",
                       interface="org.kde.PlasmaShell", member="evaluateScript",
                       signature="s", body=[PLASMA_SCRIPT])
    try:
        screens = [json.loads(line) for line in str(body[0]).splitlines() if line.strip()]
    except (ValueError, IndexError) as exc:
        raise NoAnswer("Plasma's answer makes no sense") from exc
    screen = pick_screen(screens)
    if screen is None:
        raise NoAnswer("Plasma has no screens yet")
    size = (screen[0], screen[1]) if screen[0] >= EDGE[0] or screen[1] >= EDGE[0] else EDGE
    if screen[2] == "org.kde.color":
        colour = desktop_theme.kde_colour(screen[4]) or PLASMA_PLAIN
        return Plain(colour[:3], colour[:3]), size
    # A moving wallpaper has no picture.
    if screen[2] not in ("org.kde.image", "org.kde.slideshow"):
        return None, size
    path = _path(screen[3])
    if path is not None and path.is_dir():
        look = desktop_theme.kde()
        path = _from_package(path, look is not None and desktop_theme.is_dark(look.colours["bg"]))
    return path, size


def _plain(values: dict[str, str]) -> Plain | None:
    first = desktop_theme.plain_colour(values.get("primary-color", ""))
    second = desktop_theme.plain_colour(values.get("secondary-color", ""))
    if first is None:
        return None
    # MATE says "vertical-gradient", the others "vertical".
    shading = values.get("color-shading-type", "").removesuffix("-gradient")
    if second is None or shading not in ("vertical", "horizontal"):
        return Plain(first[:3], first[:3])
    return Plain(first[:3], second[:3], shading)


def _gsettings_wallpaper(desktop: str, dark: bool) -> Path | Plain | None:
    schema, key, _ = GSETTINGS_PICTURE.get(desktop, GSETTINGS_PICTURE["gnome"])
    values = _gsettings(schema)
    if values.get("picture-options") == "none":
        return _plain(values)
    if dark and values.get(f"{key}-dark"):
        key = f"{key}-dark"
    return _path(values.get(key, "")) or _plain(values)


def _xfce_colour(value: str) -> tuple[int, int, int] | None:
    """"0.1,0.2,0.3,1.0" as XFCE stores it."""
    try:
        red, green, blue, *_ = (round(min(max(float(part), 0.0), 1.0) * 255) for part in value.split(","))
    except ValueError:
        return None
    return red, green, blue


def _xfce_wallpaper() -> Path | Plain | None:
    # One group of settings per monitor and workspace.
    groups: dict[str, dict[str, str]] = {}
    for name, value in _xfce_values("xfce4-desktop"):
        group, _, key = name.rpartition("/")
        groups.setdefault(group, {})[key] = value
    groups = {group: values for group, values in groups.items() if "last-image" in values or "rgba1" in values}
    output = desktop_wm.edge_output()
    own = [values for group, values in groups.items() if output and f"/monitor{output}/" in f"{group}/"]
    values = next(iter(own or groups.values()), {})
    # Style 0 is "none"; the picture picked before stays in the settings.
    if values.get("image-style") != "0" and (path := _path(values.get("last-image", ""))):
        return path
    shading = {"0": "solid", "1": "horizontal", "2": "vertical"}.get(values.get("color-style", ""))
    first = _xfce_colour(values.get("rgba1", ""))
    if shading is None or first is None:
        return None
    second = _xfce_colour(values.get("rgba2", "")) if shading != "solid" else first
    return Plain(first, second, shading) if second else Plain(first, first)


async def find_wallpaper(facts: Facts) -> tuple[Path | Plain | None, tuple[int, int]]:
    """The desktop's picture or colours, and the size to copy or paint them at."""
    if facts.desktop == "kde":
        return await _plasma_wallpaper()
    if facts.desktop == "xfce":
        return await asyncio.to_thread(_xfce_wallpaper), EDGE
    if facts.desktop in GSETTINGS_PICTURE or "budgie" in facts.desktop or "unity" in facts.desktop:
        return await asyncio.to_thread(_gsettings_wallpaper, facts.desktop, facts.dark), EDGE
    # GNOME's setting may exist there too, but would name a picture nobody sees.
    return await asyncio.to_thread(desktop_wm.wallpaper, facts.desktop), EDGE


def paint(plain: Plain, size: tuple[int, int]) -> Path:
    """A picture of the desktop's colours, as PNG so they stay exact."""
    from PIL import Image

    name = "-".join([plain.shading, *(bytes(c).hex() for c in (plain.first, plain.second)), *map(str, size)])
    target = desktop_theme.folder() / f"{name}.png"
    if target.is_file():
        return target
    if plain.shading == "solid":
        image = Image.new("RGB", size, plain.first)
    else:
        # From 0 at the top to 255 at the bottom, or from left to right.
        share = Image.linear_gradient("L")
        if plain.shading == "horizontal":
            share = share.transpose(Image.Transpose.TRANSPOSE)
        image = Image.composite(Image.new("RGB", size, plain.second), Image.new("RGB", size, plain.first),
                                share.resize(size))
    target.parent.mkdir(parents=True, exist_ok=True)
    fresh = target.with_suffix(".new")
    image.save(fresh, "PNG")
    fresh.replace(target)
    return target


def copy_wallpaper(source: Path, size: tuple[int, int]) -> Path | None:
    """A copy that just covers `size`, named by what it was made from."""
    from PIL import Image, ImageOps

    folder = desktop_theme.folder()
    try:
        info = source.stat()
        key = f"{source}\0{info.st_mtime_ns}\0{info.st_size}\0{size}"
        target = folder / f"{hashlib.sha256(key.encode('utf-8', 'surrogateescape')).hexdigest()[:16]}.jpg"
        if target.is_file():
            return target
        folder.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=folder) as work:
            if source.suffix.lower() not in PICTURES:
                # JPEG XL and SVG, by the program GNOME itself uses.
                converted = Path(work) / "converted.png"
                host.run(["glycin-thumbnailer", "--input", source.as_uri(), "--output", str(converted),
                          "--size", str(max(size) * 2)], timeout=30)
                source = converted
            with Image.open(source) as picture:
                # Lets a JPEG be decoded smaller from the start.
                picture.draft("RGB", size)
                image = ImageOps.exif_transpose(picture).convert("RGB")
            scale = max(size[0] / image.width, size[1] / image.height)
            if scale < 1:
                image = image.resize((round(image.width * scale), round(image.height * scale)),
                                     Image.Resampling.LANCZOS)
            done = Path(work) / "done.jpg"
            image.save(done, quality=92)
            done.replace(target)
        return target
    except Exception as exc:        # Pillow raises a good many kinds
        # Asked again every minute, so the same reason is given once.
        if (reason := f"desktop theme: the wallpaper cannot be used: {exc}") != _told.get("wallpaper"):
            _told["wallpaper"] = reason
            logger.warning(reason)
        return None


# ------------------------------------------------------------- keeping it going

class DesktopSync:
    """Writes the stylesheet, once or for as long as the theme is in use."""

    def __init__(self) -> None:
        self._lock = asyncio.Lock()
        self._task: asyncio.Task | None = None
        #: Whether the desktop answered the last time.
        self.answered = True
        #: Whether a changed wallpaper changes a file. swww and swaybg leave none.
        self.leaves_files = desktop_name() in ("kde", "gnome", "cinnamon", "mate", "xfce", "lxqt")

    async def refresh(self) -> None:
        """Ask the desktop and write what it says, if that is anything new."""
        async with self._lock:
            facts = await ask()
            try:
                source, size = await find_wallpaper(facts)
                make = paint if isinstance(source, Plain) else copy_wallpaper
                wallpaper = await asyncio.to_thread(make, source, size) if source else None
                self.answered = True
            except NoAnswer as exc:
                if self.answered:
                    logger.info(f"desktop theme: no answer about the wallpaper: {exc}")
                self.answered = False
                wallpaper = self._current_wallpaper()
            await asyncio.to_thread(self._write, desktop_theme.render(desktop_theme.look(facts), wallpaper),
                                    wallpaper)

    @staticmethod
    def _current_wallpaper() -> Path | None:
        match = re.search(r'--wallpaper: "([^"]+)"', desktop_theme.read(desktop_theme.css_file()))
        return Path(match.group(1)) if match and Path(match.group(1)).is_file() else None

    @staticmethod
    def _write(text: str, wallpaper: Path | None) -> None:
        target = desktop_theme.css_file()
        if desktop_theme.read(target) == text:
            return
        target.parent.mkdir(parents=True, exist_ok=True)
        # In one step, so the kiosk never reads half a file.
        fresh = target.with_suffix(".new")
        fresh.write_text(text, encoding="utf-8")
        fresh.replace(target)
        for old in target.parent.iterdir():
            if old.suffix in (".jpg", ".png") and old != wallpaper:
                old.unlink(missing_ok=True)

    async def safe_refresh(self) -> None:
        """For callers that go on whatever happens; the old file stays."""
        try:
            await self.refresh()
        except Exception as exc:
            logger.warning(f"desktop theme: {exc}")

    def start(self, is_used: Callable[[], bool]) -> None:
        self._task = asyncio.create_task(self._follow(is_used))

    async def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task
            self._task = None

    async def _follow(self, is_used: Callable[[], bool]) -> None:
        seen: tuple | None = None
        polls = 0
        while True:
            if is_used():
                now = fingerprint()
                polls += 1
                if (now != seen or polls >= (ASK_ANYWAY if self.answered and self.leaves_files else ASK_AGAIN)
                        or not desktop_theme.css_file().is_file()):
                    seen, polls = now, 0
                    await self.safe_refresh()
            else:
                seen = None
            await asyncio.sleep(POLL_S)
