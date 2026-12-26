"""Tests for watching the stylesheet of the theme in use. Skipped without PySide6."""

from __future__ import annotations

import json
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "shell" / "qml_kiosk"))

# The kiosk runs on the system's PySide6, which the project's environment lacks.
pytest.importorskip("PySide6")

from PySide6.QtCore import QCoreApplication, QEventLoop, QTimer  # noqa: E402
from themewatch import ThemeWatch  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QCoreApplication.instance() or QCoreApplication([])


def _is_noticed(watch: ThemeWatch, act) -> bool:
    """Whether `changed` follows on `act`; then watches again, as the bridge does."""
    loop, seen = QEventLoop(), []
    connection = watch.changed.connect(lambda: (seen.append(True), loop.quit()))
    QTimer.singleShot(3000, loop, loop.quit)
    act()
    loop.exec()
    watch.disconnect(connection)
    watch.follow(watch._name)
    return bool(seen)


def _check(watch: ThemeWatch, name: str, css: pathlib.Path) -> None:
    watch.follow(name)
    assert _is_noticed(watch, lambda: css.write_text(":root{--bg:#111111;}"))
    # Gone for longer than the pause, so the theme is read without its file.
    assert _is_noticed(watch, css.unlink)
    assert _is_noticed(watch, lambda: css.write_text(":root{--bg:#222222;}"))
    assert _is_noticed(watch, lambda: css.write_text(":root{--bg:#333333;}"))
    # Only the file again, not everything in its folder.
    assert watch._watcher.files() == [str(css)]
    assert watch._watcher.directories() == []


def test_a_built_in_theme_is_followed_after_it_was_missing(app, tmp_path):
    css = tmp_path / "mine.css"
    css.write_text(":root{}")
    _check(ThemeWatch(tmp_path), "mine", css)


def test_a_store_theme_is_followed_after_it_was_missing(app, tmp_path, plugins_dir):
    css = plugins_dir / "mine" / "css" / "look.css"
    css.parent.mkdir(parents=True)
    css.write_text(":root{}")
    (plugins_dir / "mine" / "manifest.json").write_text(json.dumps(
        {"id": "mine", "app": "edgedash", "type": "theme", "css": "css/look.css"}))
    _check(ThemeWatch(tmp_path), "mine", css)
