"""Tests for the theme that takes its colours from the desktop.

Every desktop is a folder of written-out settings here; nothing asks the
desktop the tests run on.
"""

from __future__ import annotations

import asyncio
import json
import os
import pathlib
import struct
import sys
import zlib

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from backend import desktop_sync, desktop_theme, desktop_wm, gresource
from backend.desktop_theme import Facts

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "shell" / "qml_kiosk"))

import theme as theme_module  # noqa: E402

THEMES = ROOT / "frontend" / "css" / "themes"

SCHEME = """
[Colors:Button]
BackgroundNormal=41,44,48
[Colors:View]
BackgroundNormal=20,22,24
[Colors:Window]
BackgroundNormal=32,35,38
DecorationFocus=61,174,233
ForegroundInactive=161,169,177
ForegroundNegative=218,68,83
ForegroundNeutral=246,116,0
ForegroundNormal=252,252,252
ForegroundPositive=39,174,96
ForegroundVisited=155,89,182
[Colors:Window][Inactive]
BackgroundNormal=1,2,3
"""


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    """No themes or colour schemes of this machine either."""
    monkeypatch.setenv("XDG_DATA_DIRS", str(tmp_path / "share"))
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(desktop_wm, "PROC", tmp_path / "proc")
    monkeypatch.setattr(desktop_wm, "DRM", tmp_path / "drm")
    monkeypatch.setattr(desktop_wm, "_run", lambda *command: "")
    monkeypatch.setattr(desktop_theme, "kde_files", lambda: [desktop_theme.config_home() / "kdeglobals"])
    desktop_theme.config_home().mkdir(parents=True, exist_ok=True)
    return desktop_theme.config_home()


def _write(path: pathlib.Path, text: str) -> pathlib.Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _picture(path: pathlib.Path, size=(3000, 1000)) -> pathlib.Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", size, "red").save(path)
    return path


# -- colours

def test_plasma_colours_are_taken_as_they_are(home):
    _write(home / "kdeglobals", SCHEME + "[General]\nfont=Fira Sans,10,-1,5\n")
    look = desktop_theme.look(Facts(desktop="kde"))
    assert look.colours["bg"] == (32, 35, 38, 1.0)
    assert look.colours["accent-2"] == (155, 89, 182, 1.0)
    assert look.colours["card-border"] == (41, 44, 48, 1.0)
    assert look.font == "Fira Sans"


def test_plasma_border_comes_from_its_gtk_export_only_when_that_is_current(home):
    _write(home / "kdeglobals", SCHEME)
    css = home / "gtk-4.0" / "colors.css"
    _write(css, "@define-color theme_bg_color_breeze #202326;\n@define-color borders_breeze #4c4e51;\n")
    assert desktop_theme.kde().colours["card-border"] == (76, 78, 81, 1.0)
    _write(css, "@define-color theme_bg_color_breeze #ffffff;\n@define-color borders_breeze #4c4e51;\n")
    assert desktop_theme.kde().colours["card-border"] == (41, 44, 48, 1.0)


def test_plasma_scheme_that_is_only_named(home, tmp_path):
    _write(home / "kdeglobals", "[General]\nColorScheme=Mine\n")
    _write(tmp_path / "share" / "color-schemes" / "Mine.colors", SCHEME)
    assert desktop_theme.kde().colours["bg"] == (32, 35, 38, 1.0)
    _write(home / "kdeglobals", "[General]\nColorScheme=../../etc/x\n")
    assert desktop_theme.kde() is None


def test_plasma_without_colours_still_gives_a_theme(home):
    assert set(desktop_theme.look(Facts(desktop="kde")).colours) == set(desktop_theme.KEYS)


def test_gnome_light_dark_and_accent():
    pink = desktop_theme.ACCENTS["pink"]
    dark = desktop_theme.look(Facts(desktop="gnome", dark=True, accent=pink)).colours
    light = desktop_theme.look(Facts(desktop="gnome", dark=False)).colours
    assert dark["bg"] == (34, 34, 38, 1.0) and dark["accent"] == pink
    assert light["bg"] == (250, 250, 251, 1.0)


@pytest.mark.parametrize("name, accent", [
    ("Yaru", "e95420"), ("Yaru-dark", "e95420"), ("Yaru-blue", "0073e5"), ("Yaru-prussiangreen-dark", "308280"),
    ("Yaru-dark-hdpi", "e95420"), ("Yaru-unheard-of", None), ("Adwaita", None), ("", None)])
def test_accent_in_the_name_of_ubuntus_theme(name, accent):
    assert desktop_theme.yaru_accent(name) == (accent and desktop_theme.parse_hex(accent))


def test_a_purple_accent_gets_another_second_colour():
    for accent in desktop_theme.PURPLES:
        assert desktop_theme.gtk(Facts(accent=accent)).colours["accent-2"] == (255, 120, 0, 1.0)


def test_high_contrast(tmp_path):
    look = desktop_theme.look(Facts(desktop="gnome", dark=False, high_contrast=True))
    assert look.colours["fg-muted"] == (0, 0, 6, 0.9)
    assert look.colours["card-border"] == (0, 0, 6, 0.5)
    assert "--card-bg: #ffffff;" in desktop_theme.render(look, tmp_path / "wall.jpg")


def test_own_gtk_colours_go_first_and_follow_imports(home):
    _write(home / "gtk-4.0" / "gtk.css", '@import "colors.css";\n@define-color accent_bg_color @mine;\n')
    _write(home / "gtk-4.0" / "colors.css",
           "@define-color mine #abcdef;\n@define-color window_bg_color rgb(250, 240, 230);\n"
           "@define-color window_fg_color #111;\n@define-color error_color mix(@mine, white, 0.5);\n")
    colours = desktop_theme.look(Facts(desktop="gnome", dark=True)).colours
    assert colours["bg"] == (250, 240, 230, 1.0)
    assert colours["fg"] == (17, 17, 17, 1.0)
    assert colours["accent"] == (171, 205, 239, 1.0)
    # Not worked out here; the light palette fills in, as the background is light.
    assert colours["bad"] == desktop_theme.ADWAITA_LIGHT["bad"]


def test_a_gtk_theme_counts_except_on_gnome(tmp_path):
    _write(tmp_path / "share" / "themes" / "Mint-Y" / "gtk-3.0" / "gtk.css",
           "@define-color theme_bg_color #303036;\n@define-color theme_fg_color #dadada;\n"
           "@define-color theme_selected_bg_color #35a854;\n")
    facts = Facts(desktop="cinnamon", gtk_theme="Mint-Y")
    assert desktop_theme.look(facts).colours["accent"] == (53, 168, 84, 1.0)
    facts.desktop = "gnome"
    assert desktop_theme.look(facts).colours["bg"] == desktop_theme.ADWAITA_DARK["bg"]


def _pack(files: dict[str, bytes]) -> bytes:
    """A small .gresource: one entry for the folder, one per file."""
    folder, entries, blob = b"/org/theme/", [], b""
    start = 24 + 8 + 4 + 24 * (len(files) + 1)
    blob += folder
    entries.append(struct.pack("<IIIHcxII", 0, 0xFFFFFFFF, start, len(folder), b"L", 0, 0))
    for index, (name, content) in enumerate(files.items()):
        flags = index % 2       # every other one compressed
        value = struct.pack("<II", len(content), flags) + (zlib.compress(content) if flags else content + b"\0")
        value += b"\0(uuay)"
        key = start + len(blob)
        blob += name.encode()
        blob += b"\0" * (-(start + len(blob)) % 8)
        at = start + len(blob)
        blob += value
        entries.append(struct.pack("<IIIHcxII", 0, 0, key, len(name), b"v", at, at + len(value)))
    table = struct.pack("<III", 0, 1, 0) + b"".join(entries)
    return b"GVariant" + struct.pack("<IIII", 0, 0, 24, 24 + len(table)) + table + blob


def test_a_gtk_theme_packed_in_one_file(tmp_path):
    folder = tmp_path / "share" / "themes" / "Arc-Dark" / "gtk-3.0"
    _write(folder / "gtk.css", '@import url("resource:///org/theme/sub/../main.css");\n')
    (folder / "gtk.gresource").write_bytes(_pack({
        "main.css": b'@import "colours.css";\n@define-color theme_fg_color #d3dae3;\n',
        "colours.css": b"@define-color theme_bg_color #383c4a;\n@define-color theme_selected_bg_color #5294e2;\n"}))
    look = desktop_theme.look(Facts(desktop="xfce", gtk_theme="Arc-Dark")).colours
    assert look["bg"] == (0x38, 0x3C, 0x4A, 1.0)
    assert look["fg"] == (0xD3, 0xDA, 0xE3, 1.0)
    assert look["accent"] == (0x52, 0x94, 0xE2, 1.0)


def test_a_broken_packed_theme_is_no_theme(tmp_path):
    file = tmp_path / "gtk.gresource"
    whole = _pack({"main.css": b"a", "colours.css": b"b" * 500})
    assert gresource.text(file, "/org/theme/main.css") == ""
    file.write_bytes(whole)
    assert gresource.text(file, "/org/theme/main.css") == "a"
    assert gresource.text(file, "/org/theme/none.css") == ""
    for length in range(0, len(whole), 7):
        file.write_bytes(whole[:length])
        gresource.text(file, "/org/theme/colours.css")
    # An entry that is its own parent.
    file.write_bytes(whole[:36 + 4] + bytes(4) + whole[36 + 8:])
    assert gresource.text(file, "/org/theme/main.css") == ""


def test_references_in_a_circle_end():
    assert desktop_theme._gtk_colour("@a", {"a": "@b", "b": "@a"}) is None


def test_font_name_cannot_leave_its_line():
    look = desktop_theme.gtk(Facts(font='X"; } body { --bg: red'))
    assert '"X  body  --bg red"' in desktop_theme.render(look, None)


def test_kiosk_reads_what_is_written(tmp_path):
    assert theme_module.theme_file("desktop", THEMES) is None
    picture = _picture(tmp_path / "wall.jpg")
    desktop_sync.DesktopSync._write(desktop_theme.render(desktop_theme.gtk(Facts()), picture), picture)
    colours = theme_module.load("desktop", THEMES)
    assert colours["bg"] == "#222226"
    assert colours["card-bg"] == "#d91d1d20"
    assert theme_module.wallpapers("desktop", THEMES) == [picture.as_uri()]
    assert theme_module.metrics("desktop", THEMES)["tile_radius"] == 12
    assert "desktop" in theme_module.available(THEMES)


# -- what the desktop answers

def _gsettings(monkeypatch, schemas):
    monkeypatch.setattr(desktop_sync, "_gsettings", lambda schema: schemas.get(schema, {}))

    async def no_portal(key):
        return None

    monkeypatch.setattr(desktop_sync, "_portal", no_portal)


def test_gnome_settings(monkeypatch):
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "ubuntu:GNOME")
    _gsettings(monkeypatch, {
        "org.gnome.desktop.interface": {"accent-color": "teal", "color-scheme": "prefer-dark",
                                        "font-name": "Adwaita Sans 11"},
        "org.gnome.desktop.background": {"picture-uri": "file:///l.jpg", "picture-uri-dark": "file:///d%20k.jpg"}})
    facts = asyncio.run(desktop_sync.ask())
    assert (facts.desktop, facts.dark, facts.font) == ("gnome", True, "Adwaita Sans")
    assert facts.accent == desktop_theme.ACCENTS["teal"]
    assert asyncio.run(desktop_sync.find_wallpaper(facts))[0] == pathlib.Path("/d k.jpg")
    facts.dark = False
    assert asyncio.run(desktop_sync.find_wallpaper(facts))[0] == pathlib.Path("/l.jpg")


def test_ubuntu_settings(monkeypatch):
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "ubuntu:GNOME")
    interface = {"gtk-theme": "Yaru-olive-dark", "color-scheme": "prefer-dark", "accent-color": "blue"}
    _gsettings(monkeypatch, {"org.gnome.desktop.interface": interface,
                             "org.gnome.desktop.a11y.interface": {"high-contrast": "true"}})
    facts = asyncio.run(desktop_sync.ask())
    assert facts.accent == desktop_theme.YARU["olive"] and facts.dark and facts.high_contrast
    interface["gtk-theme"] = "HighContrast"
    assert asyncio.run(desktop_sync.ask()).accent == desktop_theme.ACCENTS["blue"]


def test_gsettings_output(monkeypatch):
    class Result:
        returncode = 0
        stdout = ("a.b high-contrast true\na.b name 'x y'\na.b size 11\nWarning: something else\n")

    monkeypatch.setattr(desktop_sync.host, "run", lambda *a, **k: Result)
    assert desktop_sync._gsettings("a.b") == {"high-contrast": "true", "name": "x y"}


@pytest.mark.parametrize("desktop, values, expected", [
    ("gnome", {"picture-options": "none", "picture-uri": "file:///l.jpg", "primary-color": "#023c88",
               "secondary-color": "#5789ca", "color-shading-type": "solid"},
     desktop_sync.Plain((2, 60, 136), (2, 60, 136))),
    ("gnome", {"picture-options": "zoom", "picture-uri": "", "primary-color": "#02023c3c8888",
               "secondary-color": "#5789ca", "color-shading-type": "horizontal"},
     desktop_sync.Plain((2, 60, 136), (87, 137, 202), "horizontal")),
    ("mate", {"picture-filename": "", "primary-color": "rgb(88,145,188)", "secondary-color": "rgb(60,143,37)",
              "color-shading-type": "vertical-gradient"},
     desktop_sync.Plain((88, 145, 188), (60, 143, 37), "vertical")),
    ("gnome", {"picture-options": "none", "primary-color": "nonsense"}, None)])
def test_background_without_a_picture(monkeypatch, desktop, values, expected):
    _gsettings(monkeypatch, {desktop_sync.GSETTINGS_PICTURE[desktop][0]: values})
    assert desktop_sync._gsettings_wallpaper(desktop, dark=True) == expected


def test_cinnamon_uses_its_own_settings(monkeypatch):
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "X-Cinnamon")
    _gsettings(monkeypatch, {
        "org.gnome.desktop.interface": {"gtk-theme": "Adwaita"},
        "org.cinnamon.desktop.interface": {"gtk-theme": "Mint-Y-Dark"},
        "org.cinnamon.desktop.background": {"picture-uri": "file:///mint.jpg"}})
    facts = asyncio.run(desktop_sync.ask())
    assert (facts.gtk_theme, facts.dark) == ("Mint-Y-Dark", True)
    assert asyncio.run(desktop_sync.find_wallpaper(facts))[0] == pathlib.Path("/mint.jpg")


def test_xfce_uses_its_files(monkeypatch):
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "XFCE")
    _gsettings(monkeypatch, {})
    _write(desktop_sync._xfce("xsettings"), """<channel name="xsettings"><property name="Net" type="empty">
        <property name="ThemeName" type="string" value="Greybird"/></property></channel>""")
    _write(desktop_sync._xfce("xfce4-desktop"), """<channel name="xfce4-desktop"><property name="backdrop">
        <property name="screen0"><property name="last-image" type="string" value="/x.png"/></property>
        </property></channel>""")
    facts = asyncio.run(desktop_sync.ask())
    assert facts.gtk_theme == "Greybird"
    assert asyncio.run(desktop_sync.find_wallpaper(facts))[0] == pathlib.Path("/x.png")


def test_unknown_desktop_gets_no_picture_nobody_sees(monkeypatch):
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "Hyprland")
    _gsettings(monkeypatch, {"org.gnome.desktop.background": {"picture-uri": "file:///l.jpg"}})
    facts = asyncio.run(desktop_sync.ask())
    assert asyncio.run(desktop_sync.find_wallpaper(facts))[0] is None


def test_the_edge_is_found_by_its_shape():
    screens = [[1920, 1080, "p", "a"], [2560, 720, "p", "b"]]
    assert desktop_sync.pick_screen(screens)[3] == "b"
    assert desktop_sync.pick_screen([[1920, 1080, "p", "a"], [720, 2560, "p", "c"]])[3] == "c"
    assert desktop_sync.pick_screen(screens[:1])[3] == "a"
    assert desktop_sync.pick_screen([]) is None


# -- the wallpaper

def test_wallpaper_is_copied_at_the_size_of_the_edge(tmp_path):
    source = _picture(tmp_path / 'a "b".png', (6000, 2000))
    copy = desktop_sync.copy_wallpaper(source, (2560, 720))
    assert Image.open(copy).size == (2560, 853)
    assert desktop_sync.copy_wallpaper(source, (2560, 720)) == copy
    # Another picture under the same name is another copy.
    _picture(source, (3000, 1000))
    os.utime(source, (1, 1))
    assert desktop_sync.copy_wallpaper(source, (2560, 720)) != copy


def test_wallpaper_that_is_none(tmp_path):
    assert desktop_sync.copy_wallpaper(tmp_path / "gone.jpg", (2560, 720)) is None
    assert desktop_sync.copy_wallpaper(_write(tmp_path / "text.jpg", "no picture"), (2560, 720)) is None


def test_colours_are_painted():
    red, blue = (200, 0, 10), (0, 0, 250)
    solid = Image.open(desktop_sync.paint(desktop_sync.Plain(red, red), (64, 18)))
    assert solid.size == (64, 18) and solid.getcolors() == [(64 * 18, red)]
    down = Image.open(desktop_sync.paint(desktop_sync.Plain(red, blue, "vertical"), (2560, 720)))
    assert (down.getpixel((9, 0)), down.getpixel((9, 719))) == (red, blue)
    across = Image.open(desktop_sync.paint(desktop_sync.Plain(red, blue, "horizontal"), (2560, 720)))
    assert (across.getpixel((0, 9)), across.getpixel((2559, 9))) == (red, blue)


def test_painted_colours_reach_the_kiosk_and_old_ones_go(monkeypatch):
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "GNOME")
    background = {"picture-options": "none", "primary-color": "#112233"}
    _gsettings(monkeypatch, {"org.gnome.desktop.background": background})
    sync = desktop_sync.DesktopSync()
    asyncio.run(sync.refresh())
    background["primary-color"] = "#445566"
    asyncio.run(sync.refresh())
    pictures = list(desktop_theme.folder().glob("*.png"))
    assert len(pictures) == 1
    assert theme_module.wallpapers("desktop", THEMES) == [pictures[0].as_uri()]


@pytest.mark.parametrize("plugin, colour, expected", [
    ("org.kde.color", "10,20,30", desktop_sync.Plain((10, 20, 30), (10, 20, 30))),
    ("org.kde.color", "#0a141e", desktop_sync.Plain((10, 20, 30), (10, 20, 30))),
    ("org.kde.color", "undefined", desktop_sync.Plain((29, 153, 243), (29, 153, 243))),
    ("moving.wallpaper", "10,20,30", None)])
def test_plasma_background_without_a_picture(monkeypatch, plugin, colour, expected):
    async def answer(**message):
        return [json.dumps([2560, 720, plugin, "file:///old.jpg", colour]) + "\n"]

    monkeypatch.setattr(desktop_sync, "_call", answer)
    assert asyncio.run(desktop_sync._plasma_wallpaper()) == (expected, (2560, 720))


def _xfce_background(**values):
    def entry(name, value):
        if name.startswith("rgba"):
            parts = "".join(f'<value type="double" value="{part}"/>' for part in value)
            return f'<property name="{name}" type="array">{parts}</property>'
        return f'<property name="{name.replace("_", "-")}" type="int" value="{value}"/>'

    _write(desktop_sync._xfce("xfce4-desktop"), '<channel><property name="backdrop"><property name="screen0">'
           '<property name="monitorDP-4"><property name="workspace0">'
           + "".join(entry(*item) for item in values.items()) + "</property></property></property></property></channel>")
    return desktop_sync._xfce_wallpaper()


def test_xfce_background_without_a_picture():
    red, blue = (1.0, 0.0, 0.0, 1.0), (0.0, 0.0, 1.0, 1.0)
    plain = desktop_sync.Plain
    assert _xfce_background(image_style=0, last_image="/old.png", color_style=0, rgba1=red) \
        == plain((255, 0, 0), (255, 0, 0))
    assert _xfce_background(image_style=0, color_style=1, rgba1=red, rgba2=blue) \
        == plain((255, 0, 0), (0, 0, 255), "horizontal")
    assert _xfce_background(color_style=2, rgba1=red, rgba2=blue) == plain((255, 0, 0), (0, 0, 255), "vertical")
    assert _xfce_background(image_style=5, last_image="/new.png", color_style=0, rgba1=red) \
        == pathlib.Path("/new.png")
    # 3 is transparent.
    assert _xfce_background(image_style=0, last_image="/old.png", color_style=3, rgba1=red) is None


def test_plasma_wallpaper_folder(tmp_path):
    for name in ("images/1920x1080.png", "images/3840x2160.png", "images_dark/5120x2880.png"):
        _write(tmp_path / "Next" / "contents" / name, "")
    assert desktop_sync._from_package(tmp_path / "Next", dark=False).stem == "3840x2160"
    assert desktop_sync._from_package(tmp_path / "Next", dark=True).stem == "5120x2880"


# -- keeping it going

def test_no_answer_keeps_the_picture(monkeypatch, tmp_path, home):
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "KDE")
    _write(home / "kdeglobals", SCHEME)
    answers = [_picture(tmp_path / "one.png"), None, _picture(tmp_path / "two.png", (2560, 720))]

    async def plasma():
        answer = answers.pop(0)
        if answer is None:
            raise desktop_sync.NoAnswer("gone")
        return answer, (2560, 720)

    monkeypatch.setattr(desktop_sync, "_plasma_wallpaper", plasma)
    sync = desktop_sync.DesktopSync()

    def shown():
        asyncio.run(sync.refresh())
        return theme_module.wallpapers("desktop", THEMES)

    first = shown()
    assert len(first) == 1 and shown() == first and not sync.answered
    assert shown() != first and sync.answered
    # The copy no longer in use is gone.
    assert len(list(desktop_theme.folder().glob("*.jpg"))) == 1


def test_a_changed_file_is_noticed_only_while_in_use(monkeypatch, home):
    # A desktop that leaves files; the others are asked more often.
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "GNOME")
    monkeypatch.setattr(desktop_sync, "POLL_S", 0.01)
    used, calls = [False], []

    async def run():
        sync = desktop_sync.DesktopSync()

        async def refresh():
            calls.append(True)
            _write(desktop_theme.css_file(), ":root{}")

        monkeypatch.setattr(sync, "safe_refresh", refresh)
        monkeypatch.setattr(desktop_sync, "ASK_ANYWAY", 10**6)
        sync.start(lambda: used[0])
        await asyncio.sleep(0.1)
        assert not calls
        used[0] = True
        await asyncio.sleep(0.1)
        assert len(calls) == 1
        _write(home / "kdeglobals", SCHEME)
        await asyncio.sleep(0.1)
        assert len(calls) == 2
        await sync.stop()

    asyncio.run(run())


def test_backend_offers_the_theme_and_writes_it_when_picked(tmp_path, monkeypatch):
    from backend.main import create_app

    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "GNOME")
    _gsettings(monkeypatch, {"org.gnome.desktop.interface": {"color-scheme": "prefer-dark"}})
    config = _write(tmp_path / "config.yaml", "default_theme: clean\n")
    monkeypatch.setenv("EDGE_CONFIG", str(config))
    with TestClient(create_app(config)) as client:
        assert "desktop" in client.get("/api/themes").json()["themes"]
        assert not desktop_theme.css_file().exists()
        assert client.post("/api/settings", json={"default_theme": "desktop"}).status_code == 200
        assert "--bg: #222226" in desktop_theme.css_file().read_text()
        assert "--bg: #222226" in client.get("/css/themes/desktop.css").text


# -- LXQt and the window managers

def _edge_on(tmp_path, name):
    _write(tmp_path / "drm" / "card1-DP-1" / "status", "connected\n")
    _write(tmp_path / "drm" / "card1-DP-1" / "modes", "1920x1080\n")
    _write(tmp_path / "drm" / f"card1-{name}" / "status", "connected\n")
    _write(tmp_path / "drm" / f"card1-{name}" / "modes", "2560x720\n1920x1080\n")


def _runs(tmp_path, name, *words):
    _write(tmp_path / "proc" / "42" / "comm", name + "\n")
    _write(tmp_path / "proc" / "42" / "cmdline", "\0".join([name, *words, ""]))


@pytest.fixture
def pictures(tmp_path):
    return _picture(tmp_path / "a.png"), _picture(tmp_path / "edge.png")


@pytest.mark.parametrize("answer", [
    "DP-1: 1920x1080, scale: 1, currently displaying: image: {0}\n"
    "DP-4: 2560x720, scale: 1, currently displaying: image: {1}\n",
    ": DP-1: 1920x1080, scale: 1, currently displaying: image: {0}\n"
    ": DP-4: 2560x720, scale: 1, currently displaying: image: {1}\n"])
def test_swww(tmp_path, monkeypatch, pictures, answer):
    _edge_on(tmp_path, "DP-4")
    _runs(tmp_path, "swww-daemon")
    monkeypatch.setattr(desktop_wm, "_run", lambda *command: answer.format(*pictures))
    assert desktop_wm.wallpaper("hyprland") == pictures[1]


@pytest.mark.parametrize("config", [
    "# wallpaper = DP-4,/old.png\nwallpaper = DP-1,{0}\nwallpaper = DP-4, cover:{1}\n",
    "wallpaper {{\n  monitor = DP-1\n  path = {0}\n}}\nwallpaper {{\n  monitor = DP-4\n  path = {1}\n}}\n"])
def test_hyprpaper_config(tmp_path, home, pictures, config):
    _edge_on(tmp_path, "DP-4")
    _write(home / "hypr" / "hyprpaper.conf", config.format(*pictures))
    assert desktop_wm.wallpaper("hyprland") is None     # not running
    _runs(tmp_path, "hyprpaper")
    assert desktop_wm.wallpaper("hyprland") == pictures[1]


def test_swaybg_with_one_picture_for_all_and_one_for_the_edge(tmp_path, pictures):
    _runs(tmp_path, "swaybg", "-o", "*", "-i", str(pictures[0]), "-m", "fill",
          "-o", "HDMI-A-1", "-i", str(pictures[1]))
    assert desktop_wm.wallpaper("sway") == pictures[0]
    _edge_on(tmp_path, "HDMI-A-1")
    assert desktop_wm.wallpaper("sway") == pictures[1]


def test_i3_with_feh_or_nitrogen(tmp_path, home, pictures):
    _write(home / "nitrogen" / "bg-saved.cfg", f"[xin_-1]\nfile={pictures[1]}\nmode=5\n")
    assert desktop_wm.wallpaper("i3") == pictures[1]
    _write(tmp_path / ".fehbg", f"#!/bin/sh\nfeh --no-fehbg --bg-fill '{pictures[0]}' \n")
    assert desktop_wm.wallpaper("i3") == pictures[0]


def test_lxqt(monkeypatch, home, pictures):
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "LXQt")
    _gsettings(monkeypatch, {})
    settings = home / "pcmanfm-qt" / "lxqt" / "settings.ini"
    _write(settings, f"[Desktop]\nWallpaper={pictures[0]}\nWallpaperMode=zoom\n")
    _write(home / "lxqt" / "lxqt.conf", "[Palette]\nwindow_color=#101112\nwindow_text_color=#fefefe\n"
                                        "highlight_color=#336699\n")
    facts = asyncio.run(desktop_sync.ask())
    assert desktop_theme.look(facts).colours["accent"] == (0x33, 0x66, 0x99, 1.0)
    assert desktop_wm.wallpaper("lxqt") == pictures[0]
    _write(settings, f"[Desktop]\nWallpaper={pictures[0]}\nWallpaperMode=none\n")
    assert desktop_wm.wallpaper("lxqt") is None


def test_omarchy_goes_before_pywal(monkeypatch, home):
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "Hyprland")
    _gsettings(monkeypatch, {})
    colours = {f"color{i}": f"#0000{i:02x}" for i in range(16)}
    wal = {"special": {"background": "#010101", "foreground": "#eeeeee"}, "colors": colours}
    _write(desktop_wm.pywal(), json.dumps(wal))
    look = desktop_theme.look(asyncio.run(desktop_sync.ask())).colours
    assert look["bg"] == (1, 1, 1, 1.0) and look["accent"] == (0, 0, 4, 1.0)
    lines = "".join(f'{k} = "{v}"\n' for k, v in
                    {**colours, "background": "#1a1b26", "foreground": "#a9b1d6", "accent": "#7aa2f7"}.items())
    _write(home / "omarchy" / "current" / "theme" / "colors.toml", lines)
    look = desktop_theme.look(asyncio.run(desktop_sync.ask())).colours
    assert look["accent"] == (0x7A, 0xA2, 0xF7, 1.0)


def test_i3_reads_the_gtk_file(monkeypatch, home):
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "i3")
    _gsettings(monkeypatch, {})
    _write(home / "gtk-3.0" / "settings.ini", "[Settings]\ngtk-theme-name=Arc-Dark\ngtk-font-name=Sans 10\n")
    facts = asyncio.run(desktop_sync.ask())
    assert (facts.gtk_theme, facts.dark, facts.font) == ("Arc-Dark", True, "Sans")


def test_xfce_prefers_the_picture_of_the_edge(tmp_path):
    _edge_on(tmp_path, "DP-4")
    _write(desktop_sync._xfce("xfce4-desktop"), "<channel><property name=\"backdrop\">" + "".join(
        f'<property name="monitor{m}"><property name="last-image" value="/{m}.png"/></property>'
        for m in ("DP-1", "DP-4")) + "</property></channel>")
    assert desktop_sync._xfce_wallpaper() == pathlib.Path("/DP-4.png")
