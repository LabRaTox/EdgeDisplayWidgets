"""The user's own pictures behind the pages, and the tile opacity over a theme.

The backend keeps a copy of each picture and its name in the config; the
kiosk reads both back. Everything runs in the sandbox from conftest.py, so
`EDGE_WALLPAPERS_DIR` is a temporary folder.
"""

from __future__ import annotations

import importlib
import os
import pathlib
import sys
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

from backend import wallpapers
from backend.config import AppConfig
from backend.modules import heartbeat as heartbeat_module
from backend.modules.base import clear_registry, get_registry

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "shell" / "qml_kiosk"))

import theme as theme_module  # noqa: E402

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
JPG = b"\xff\xd8\xff\xe0" + b"\x00" * 32
WEBP = b"RIFF\x00\x00\x00\x00WEBPVP8 " + b"\x00" * 32


# -- the folder ---------------------------------------------------------------

def test_the_folder_follows_the_environment():
    assert wallpapers.wallpapers_dir() == Path(os.environ["EDGE_WALLPAPERS_DIR"])


@pytest.mark.parametrize(("data", "suffix"), [(PNG, "png"), (JPG, "jpg"), (WEBP, "webp")])
def test_a_picture_is_kept_under_a_name_from_its_content(data, suffix):
    name = wallpapers.save(data)
    assert name.endswith(f".{suffix}")
    assert wallpapers.SAFE_NAME.match(name)
    assert wallpapers.path(name).read_bytes() == data
    # The same picture again is the same file.
    assert wallpapers.save(data) == name


@pytest.mark.parametrize("data", [b"", b"GIF89a" + b"\x00" * 20, b"<svg></svg>"])
def test_anything_but_a_picture_is_refused(data):
    with pytest.raises(wallpapers.WallpaperError):
        wallpapers.save(data)


def test_a_name_cannot_point_outside_the_folder():
    assert wallpapers.path("../config.local.yaml") is None
    assert wallpapers.path("0123456789abcdef.gif") is None
    assert wallpapers.path(None) is None


def test_missing_pictures_are_left_out_of_the_urls():
    kept = wallpapers.save(PNG)
    urls = wallpapers.uris([kept, "0123456789abcdef.png"])
    assert urls == [wallpapers.path(kept).as_uri()]
    assert wallpapers.uris("not a list") == []


def test_the_config_takes_only_valid_names():
    assert AppConfig.model_validate({}).appearance.tile_opacity is None
    with pytest.raises(ValueError):
        AppConfig.model_validate({"appearance": {"wallpapers": ["../x.png"]}})
    with pytest.raises(ValueError):
        AppConfig.model_validate({"appearance": {"tile_opacity": 101}})


# -- the API ------------------------------------------------------------------

@pytest.fixture(autouse=True)
def _heartbeat_registered():
    clear_registry()
    importlib.reload(heartbeat_module)
    assert "heartbeat" in get_registry()
    yield


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    cfg = tmp_path / "c.yaml"
    cfg.write_text(
        """
server: { host: "127.0.0.1", port: 8765 }
default_theme: clean
modules:
  heartbeat: { enabled: true, interval: 0.05 }
pages:
  - id: main
    grid: { columns: "1fr", rows: "1fr", areas: ["hb"] }
    widgets:
      - { id: heartbeat, area: hb }
"""
    )
    monkeypatch.setenv("EDGE_CONFIG", str(tmp_path / "saved.yaml"))
    from backend import main as main_mod

    with TestClient(main_mod.create_app(cfg)) as test_client:
        test_client.saved = tmp_path / "saved.yaml"
        yield test_client


def test_adding_a_picture_saves_it_and_puts_it_on_the_pages(client):
    first = client.post("/api/wallpapers", content=PNG)
    assert first.status_code == 200, first.text
    second = client.post("/api/wallpapers", content=JPG)
    names = [first.json()["name"], second.json()["name"]]
    assert second.json()["settings"]["appearance"]["wallpapers"] == names
    saved = yaml.safe_load(client.saved.read_text())
    assert saved["appearance"]["wallpapers"] == names
    assert client.get(f"/api/wallpapers/{names[0]}").content == PNG


def test_the_same_picture_twice_is_listed_once(client):
    client.post("/api/wallpapers", content=PNG)
    again = client.post("/api/wallpapers", content=PNG)
    assert len(again.json()["settings"]["appearance"]["wallpapers"]) == 1


def test_something_else_is_refused(client):
    assert client.post("/api/wallpapers", content=b"hello").status_code == 422
    assert client.get("/api/settings").json()["appearance"]["wallpapers"] == []


def test_removing_a_picture_takes_it_off_and_deletes_the_copy(client):
    name = client.post("/api/wallpapers", content=PNG).json()["name"]
    response = client.delete(f"/api/wallpapers/{name}")
    assert response.status_code == 200
    assert response.json()["settings"]["appearance"]["wallpapers"] == []
    assert wallpapers.path(name) is None
    assert client.get(f"/api/wallpapers/{name}").status_code == 404


def test_the_opacity_is_saved_with_the_settings(client):
    response = client.post("/api/settings", json={"appearance": {"tile_opacity": 75}})
    assert response.status_code == 200
    assert response.json()["settings"]["appearance"]["tile_opacity"] == 75
    # Saving the opacity leaves the pictures alone.
    name = client.post("/api/wallpapers", content=PNG).json()["name"]
    client.post("/api/settings", json={"appearance": {"tile_opacity": None}})
    appearance = client.get("/api/settings").json()["appearance"]
    assert appearance == {"wallpapers": [name], "tile_opacity": None}


# -- the kiosk ----------------------------------------------------------------

def test_own_pictures_come_as_urls():
    name = wallpapers.save(PNG)
    assert theme_module.own_wallpapers({"wallpapers": [name]}) == [wallpapers.path(name).as_uri()]
    assert theme_module.own_wallpapers(None) == []
    assert theme_module.own_wallpapers({}) == []


@pytest.mark.parametrize(
    ("colour", "percent", "expected"),
    [
        ("#08ffffff", 80, "#cc1b1e23"),   # clean: a tint of white stays dark
        ("#cc1c0c24", 100, "#ff1a0e22"),  # mostly opaque: close to its own colour
        ("#112233", 50, "#80112233"),     # plain hex gains an alpha
        ("#abc", 100, "#ffaabbcc"),
        ("#00ffffff", 0, "#0014171c"),
        ("transparent", 50, "transparent"),  # not a colour we can read: left alone
        ("#112233", 150, "#112233"),
        ("#112233", "80", "#112233"),
        ("#112233", True, "#112233"),
    ],
)
def test_the_opacity_keeps_the_colour_one_sees(colour, percent, expected):
    assert theme_module.with_opacity(colour, percent, "#14171c") == expected


def test_no_theme_turns_bright_with_an_opacity_of_its_own():
    themes = ROOT / "frontend" / "css" / "themes"
    for path in themes.glob("*.css"):
        theme = theme_module.load(path.stem, themes)
        tile = theme_module.with_opacity(theme["card-bg"], 100, theme["bg"])
        for t, g in zip(theme_module._channels(tile)[1:], theme_module._channels(theme["bg"])[1:], strict=True):
            assert abs(t - g) < 32, path.stem
