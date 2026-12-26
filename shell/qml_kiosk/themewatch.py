"""Notices when the stylesheet of the theme in use changes.

A theme's file can change on its own, written by a program that follows the
desktop's colours, or by someone working on a theme.
"""

from __future__ import annotations

import pathlib

import theme as theme_module
from PySide6.QtCore import QFileSystemWatcher, QObject, QTimer, Signal
from views import plugin_layout

from backend import desktop_theme

#: How long the file has to be left alone before it is read again.
SETTLE_MS = 200


class ThemeWatch(QObject):
    """Watches one stylesheet, or its folder while the file is missing."""

    changed = Signal()

    def __init__(self, themes_dir: pathlib.Path, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._themes_dir = themes_dir
        self._name = ""
        #: Where the stylesheet was last seen; a store theme may keep it in a subfolder.
        self._folder: pathlib.Path | None = None
        self._watcher = QFileSystemWatcher(self)
        self._settle = QTimer(self)
        self._settle.setSingleShot(True)
        self._settle.setInterval(SETTLE_MS)
        self._settle.timeout.connect(self.changed)
        self._watcher.fileChanged.connect(lambda _: self._settle.start())
        self._watcher.directoryChanged.connect(lambda _: self._settle.start())

    def follow(self, name: str) -> None:
        """Watch the stylesheet of this theme, and only that one.

        Always taken off and put on again: most programs replace a file
        rather than write into it, and the watch stays with the old one,
        while Qt still lists the path and would ignore adding it.
        """
        watched = self._watcher.files() + self._watcher.directories()
        if watched:
            self._watcher.removePaths(watched)
        if name != self._name:
            self._name, self._folder = name, None
        if self._watch_file():
            return
        # Deleted, or between deleting and writing anew. A missing file cannot
        # be watched, so the folders it can appear in are, until it is back.
        for folder in self._folders():
            if folder.is_dir():
                self._watcher.addPath(str(folder))
        # It may have come back before the folders were watched.
        if theme_module.theme_file(name, self._themes_dir) is not None:
            self._settle.start()

    def _watch_file(self) -> bool:
        path = theme_module.theme_file(self._name, self._themes_dir)
        if path is None or not self._watcher.addPath(str(path)):
            return False
        self._folder = path.parent
        return True

    def _folders(self) -> set[pathlib.Path]:
        if self._name == desktop_theme.NAME:
            return {desktop_theme.folder()}
        folders = {self._themes_dir}
        if theme_module.SAFE_NAME.match(self._name or ""):
            folders.add(plugin_layout.plugins_dir() / self._name)
        if self._folder is not None:
            folders.add(self._folder)
        return folders
