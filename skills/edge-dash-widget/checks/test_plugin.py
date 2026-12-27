"""Checks an Edge Dash store widget should pass before it is submitted.

Run from the root of an Edge Dash checkout, with the widget's folder in PLUGIN:

    PLUGIN=path/to/my-widget uv run pytest skills/edge-dash-widget/checks/test_plugin.py

The folder is packed and installed the way the store ships it, into a
temporary plugins folder. The widgets installed on this machine and its
config are never touched. These are the hard rules only; the design rules in
SKILL.md are recommendations and are not checked here.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import re
from pathlib import Path
from typing import Any

import pytest

from backend import plugins, store
from backend.modules.base import get_registry
from backend.plugin_layout import SAFE_ID

CATEGORIES = {"system", "monitoring", "media", "time", "productivity",
              "smarthome", "weather", "video", "other"}
VERSION = re.compile(r"^\d+\.\d+\.\d+$")


@pytest.fixture(autouse=True)
def _sandbox(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("EDGE_PLUGINS_DIR", str(tmp_path / "plugins"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))


@pytest.fixture
def folder() -> Path:
    value = os.environ.get("PLUGIN")
    if not value:
        pytest.skip("set PLUGIN to the widget's folder")
    return Path(value).resolve()


def _manifest(folder: Path) -> dict[str, Any]:
    return json.loads((folder / "manifest.json").read_text(encoding="utf-8"))


def _app_version() -> str:
    from backend.main import app_version

    return app_version()


def test_manifest(folder: Path):
    meta = _manifest(folder)
    assert meta.get("app") == "edgedash"
    assert meta.get("type") == "widget"
    assert SAFE_ID.match(str(meta.get("id", ""))), "id: 3 to 40 of a-z, 0-9 and -, starting with a letter"
    assert VERSION.match(str(meta.get("version", ""))), "version: MAJOR.MINOR.PATCH"
    assert VERSION.match(str(meta.get("min_app_version", ""))), "min_app_version: MAJOR.MINOR.PATCH"
    for field in ("name", "summary"):
        value = meta.get(field)
        assert isinstance(value, dict) and value.get("de") and value.get("en"), f"{field} in de and en"
    assert meta.get("category", "other") in CATEGORIES
    assert (folder / meta.get("view", "Widget.qml")).is_file()
    if "module" in meta:
        assert (folder / meta["module"]).is_file()
        assert meta.get("modules"), "a module needs its names under `modules`"
    shots = [*meta.get("screenshots", []),
             *(s for own in meta.get("screenshots_i18n", {}).values() for s in own)]
    for shot in shots:
        assert (folder / shot).is_file(), shot
    if "icon" in meta:
        assert (folder / meta["icon"]).is_file()
    if "strip_item" in meta:
        item = folder / meta["strip_item"]
        assert item.is_file(), "strip_item names a file in the widget's folder"
        assert re.search(r"^import EdgeDash\s*$", item.read_text(encoding="utf-8"), re.M), \
            "a store strip item imports EdgeDash"


def test_view_imports_edgedash_and_subscribes_to_its_modules(folder: Path):
    meta = _manifest(folder)
    view = (folder / meta.get("view", "Widget.qml")).read_text(encoding="utf-8")
    assert re.search(r"^import EdgeDash\s*$", view, re.M), "a store view imports EdgeDash"
    assert 'import ".."' not in view
    found = re.search(r"moduleNames:\s*\[([^\]]*)\]", view)
    declared = re.findall(r'"([^"]+)"', found.group(1)) if found else []
    assert sorted(declared) == sorted(meta.get("modules", [])), "moduleNames and manifest `modules` differ"


def test_texts_complete_and_in_own_space(folder: Path):
    meta = _manifest(folder)
    plugin_id = meta["id"]
    de = json.loads((folder / "locales" / "de.json").read_text(encoding="utf-8"))
    en = json.loads((folder / "locales" / "en.json").read_text(encoding="utf-8"))
    assert set(de) == set(en), sorted(set(de) ^ set(en))
    prefixes = (f"widget.{plugin_id}.", f"settings.widget.{plugin_id}.",
                *(f"settings.mod.{m}." for m in meta.get("modules", [])))
    outside = [k for k in de if not k.startswith(prefixes)]
    assert outside == [], f"dropped on install, outside the widget's own space: {outside}"

    for option in meta.get("options", []):
        for key in (option.get("label_key"), option.get("help_key"), *option.get("option_label_keys", [])):
            if key:
                assert key in de, key
    if "module" in meta:
        source = (folder / meta["module"]).read_text(encoding="utf-8")
        for key in re.findall(r'"(settings\.mod\.[a-z0-9._-]+)"', source):
            assert key in de, key
    view = (folder / meta.get("view", "Widget.qml")).read_text(encoding="utf-8")
    for key in re.findall(r'''bridge\.tr\(\s*"([a-z0-9_.-]+)"''', view):
        if not key.endswith("."):          # a prefix, completed at run time
            assert key in de, key
    for key in re.findall(r'''(?<![\w.])tr\(\s*"([a-z_.]+)"''', view):
        if not key.endswith("."):
            assert f"widget.{plugin_id}.{key}" in de, key


def test_installs_loads_and_answers(folder: Path):
    meta = _manifest(folder)
    data = store.pack(folder)
    plugin = plugins.install_archive(data, sha256=hashlib.sha256(data).hexdigest(),
                                     expected_id=meta["id"], app_version=_app_version())
    names = plugins.load_module(plugin)
    try:
        expected = sorted(meta.get("modules", [])) if "module" in meta else []
        assert sorted(names) == expected

        async def answer(name: str) -> Any:
            module = get_registry()[name]({})
            try:
                await asyncio.wait_for(module.setup(), 15)
                return await asyncio.wait_for(module.poll(), 15)
            finally:
                await module.teardown()

        for name in names:
            out = asyncio.run(answer(name))
            assert isinstance(out, dict), f"{name}: poll() returns a dict"
            json.dumps(out)                # what the hub sends has to be JSON
    finally:
        plugins.unload_module(meta["id"])
