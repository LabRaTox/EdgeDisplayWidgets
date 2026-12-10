"""Items for the heartbeat strip: the small view a widget offers through its
manifest's `strip_item`, for built-in and installed widgets alike."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "shell" / "qml_kiosk"))

from views import VIEWS_DIR, strip_item_path  # noqa: E402

from backend import plugin_layout  # noqa: E402


def install(plugins_dir: Path, plugin_id: str, **manifest: object) -> Path:
    """A store widget in the plugins folder, with a Widget.qml and an Item.qml."""
    folder = plugins_dir / plugin_id
    folder.mkdir(parents=True)
    data = {"app": "edgedash", "id": plugin_id, "type": "widget", "version": "1.0.0"}
    data.update(manifest)
    (folder / "manifest.json").write_text(json.dumps(data))
    (folder / "Widget.qml").write_text("import QtQuick\nItem {}\n")
    (folder / "Item.qml").write_text("import QtQuick\nItem {}\n")
    return folder


def test_a_builtin_widget_names_its_item_in_its_manifest():
    assert strip_item_path("weather") == VIEWS_DIR / "WeatherStripItem.qml"


def test_a_widget_without_one_has_none():
    assert strip_item_path("clock") is None
    assert strip_item_path("no-such-widget") is None


@pytest.mark.parametrize("wid", ["", "../../etc/passwd", "Weather", "weather/../x"])
def test_an_id_cannot_become_a_path(wid: str):
    assert strip_item_path(wid) is None


def test_an_installed_widget_names_its_item(plugins_dir: Path):
    folder = install(plugins_dir, "claude-status", strip_item="Item.qml")
    assert strip_item_path("claude-status") == (folder / "Item.qml").resolve()


@pytest.mark.parametrize("name", ["../Item.qml", "/etc/passwd", "Missing.qml", 3])
def test_an_item_must_be_a_file_in_its_own_folder(plugins_dir: Path, name: object):
    install(plugins_dir, "claude-status", strip_item=name)
    assert strip_item_path("claude-status") is None


def test_only_a_widget_offers_one(plugins_dir: Path):
    install(plugins_dir, "dark-theme", type="theme", strip_item="Item.qml")
    plugin = plugin_layout.load("dark-theme")
    assert plugin is not None and plugin.strip_item_file is None


def test_the_catalog_says_which_widgets_offer_one(tmp_path: Path, plugins_dir: Path):
    install(plugins_dir, "claude-status", strip_item="Item.qml")
    install(plugins_dir, "plain-widget")
    cfg = tmp_path / "c.yaml"
    cfg.write_text("server: { host: '127.0.0.1', port: 8765 }\nmodules: {}\npages: []\n")
    from backend import main as main_mod

    with TestClient(main_mod.create_app(cfg)) as client:
        meta = client.get("/api/widgets").json()["meta"]
    assert meta["weather"]["strip_item"] is True
    assert meta["clock"]["strip_item"] is False
    assert meta["claude-status"]["strip_item"] is True
    assert meta["plain-widget"]["strip_item"] is False


def test_the_strip_picks_them_through_a_field_the_editor_knows(tmp_path: Path):
    from backend.main import _manifest_options

    fields = _manifest_options(ROOT / "widgets" / "heartbeat.json",
                               json.loads((ROOT / "widgets" / "heartbeat.json").read_text()))
    items = next(f for f in fields if f["key"] == "items")
    assert items["type"] == "strip_items"
    assert items["default"] == []
