"""Everything QML needs from the outside: config, theme and live data.

The kiosk stays a display. It reads the same `config.local.yaml` the rest of
the system writes, subscribes to the backend's WebSocket, and hands both to
QML. It never writes the config; widgets that save something do so through
the backend's REST API (see `api`). The one thing it keeps itself is the page
in view, in QSettings, so a restart opens the same page again.
"""

from __future__ import annotations

import json
import os
import pathlib
import re
import sys
import time
from datetime import datetime

import configfile
import display as display_module
import grid
import navigation
import theme as theme_module
import yaml
from PySide6.QtCore import (
    Property,
    QFileSystemWatcher,
    QObject,
    QProcess,
    QProcessEnvironment,
    QSettings,
    QTimer,
    QUrl,
    Signal,
    Slot,
)
from PySide6.QtGui import QFontDatabase
from PySide6.QtNetwork import QAbstractSocket
from PySide6.QtWebSockets import QWebSocket
from views import plugin_layout, strip_item_path, strip_item_version, view_path, view_version

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SPRITE = ROOT / "frontend" / "vendor" / "tabler" / "tabler-sprite.svg"
ICON_CACHE = pathlib.Path(
    os.environ.get("XDG_CACHE_HOME", pathlib.Path.home() / ".cache")
) / "edge-dashboard" / "icons"
#: Tabler names are lowercase kebab-case. Anything else is
#: not looked up, so a crafted name from the config cannot reach the disk.
SAFE_ICON = re.compile(r"^[a-z0-9-]+$")
SAFE_APP_ICON = re.compile(r"^[A-Za-z0-9._+-]+$")
THEMES_DIR = ROOT / "frontend" / "css" / "themes"
LOCALES_DIR = ROOT / "frontend" / "locales"


#: For `receivers()`, which wants the signal by its signature.
SIGNAL_DATA_ARRIVED = "2dataArrived(QString,QVariant)"

#: Where QSettings keeps the id of the page in view.
PAGE_KEY = "kiosk/page"
#: How long a page has to stay in view before it is remembered.
PAGE_SAVE_MS = 1000
#: How long the theme's file has to be left alone before it is read again.
THEME_SETTLE_MS = 200


class Bridge(QObject):
    pagesChanged = Signal()
    themeChanged = Signal()
    onlineChanged = Signal()
    #: The module name and its payload. Kept for widgets that listen to it directly.
    dataArrived = Signal(str, "QVariant")
    #: Only the module name. A payload in a signal is converted to a JS
    #: object for every handler, before the handler can even look at the
    #: name; with fifteen tiles that was fifteen conversions per frame. The
    #: tiles fetch it with `cached()` once they know they want it.
    moduleUpdated = Signal(str)
    #: The video window has closed; whatever was paused for it may resume.
    videoClosed = Signal()
    #: The `display` block of the config changed.
    displayChanged = Signal()
    #: The night window opened or closed, or the content moved.
    protectionChanged = Signal()
    #: The page in view changed (see notePage).
    currentPageChanged = Signal()
    #: Something asked for another page: a shortcut, a widget, the API.
    #: Main.qml turns the view to this index.
    pageRequested = Signal(int)

    def __init__(self, url: str | None = None, web_view: bool = False) -> None:
        super().__init__()
        self._web_view = web_view
        self._pages: list[dict] = []
        #: The page in view, as Main.qml last reported it.
        self._page = 0
        self._pin: dict | None = None
        #: Last payload per module, so a widget mounting later is not blank.
        self._cache: dict = {}
        self._strings: dict = {}
        #: Font files of installed themes already handed to Qt.
        self._fonts: set[str] = set()
        self._theme: dict = {}
        self._wallpapers: list = []
        self._video = ""
        self._online = False
        self._retry_ms = 500
        #: The video player, while one is running, and the output it uses.
        self._player: QProcess | None = None
        self._output = ""
        self._sprite: str | None = None
        self._display: dict = display_module.settings(None)
        #: Burn-in protection: whether the night window is open, where the
        #: content sits now, and when it moves next (monotonic seconds).
        self._night = False
        self._shift_step = 0
        self._shift_due = 0.0
        # A theme's file can change on its own, written by a program that
        # follows the desktop's colours, or by someone working on a theme.
        self._theme_watch = QFileSystemWatcher(self)
        self._theme_settle = QTimer(self)
        self._theme_settle.setSingleShot(True)
        self._theme_settle.setInterval(THEME_SETTLE_MS)
        self._theme_settle.timeout.connect(self.reload)
        self._theme_watch.fileChanged.connect(lambda _: self._theme_settle.start())
        self._load_config()
        # Looked up by id, so it survives pages being added or moved.
        self._start_page = navigation.start_page(self._pages, QSettings().value(PAGE_KEY))
        self._page = self._start_page
        # Not saved at once: while the pages are built or torn down, the view
        # passes through page 0. At exit the timer no longer fires, so the
        # teardown cannot overwrite the page.
        self._page_save = QTimer(self)
        self._page_save.setSingleShot(True)
        self._page_save.setInterval(PAGE_SAVE_MS)
        self._page_save.timeout.connect(self._save_page)
        self._url = url or f"ws://127.0.0.1:{self._port}/ws"

        # A coarse clock: the night window is minute-exact at best, and the
        # content moves every few minutes. Nothing here runs per frame.
        self._clock = QTimer(self)
        self._clock.setInterval(15_000)
        self._clock.timeout.connect(self._protect)
        self._clock.start()
        self._protect()

        self._socket = QWebSocket()
        self._socket.textMessageReceived.connect(self._on_message)
        self._socket.connected.connect(self._on_connected)
        self._socket.disconnected.connect(self._on_disconnected)
        self._socket.errorOccurred.connect(lambda _: self._on_disconnected())
        # One timer for every retry. A refused connection reports itself twice,
        # as an error and as a disconnect, and a timer per report doubled the
        # attempts and left one behind that reopened a live connection.
        self._retry = QTimer(self)
        self._retry.setSingleShot(True)
        self._retry.timeout.connect(self._connect)
        self._connected_once = False
        self._connect()

    def set_output(self, name: str) -> None:
        """Which display the window ended up on; the video uses the same one."""
        self._output = name

    def output(self) -> str:
        return self._output

    # -- configuration -----------------------------------------------------

    def _load_locale(self, language: str) -> None:
        """The display's texts, from the same files the settings window reads.

        Widget labels are translated from `frontend/locales/<code>.json`,
        the one place they live for both this window and the settings window,
        so a wording fixed there is fixed everywhere.
        """
        if language in ("", "auto"):
            language = (os.environ.get("LANG", "en") or "en")[:2].lower()
        path = LOCALES_DIR / f"{language}.json"
        if not path.is_file():
            path = LOCALES_DIR / "en.json"
        try:
            self._strings = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self._strings = {}
        # Installed widgets add their own keys underneath; they cannot
        # reword the dashboard's (see `plugin_layout.Plugin.locale`).
        self._strings = {**plugin_layout.locale(path.stem), **self._strings}

    def _register_fonts(self, theme_name: str) -> None:
        """Hand an installed theme's fonts to Qt, once each.

        The vendored fonts are registered at startup in `main.py`. An
        installed theme can arrive while the window runs, so its fonts are
        added when the theme is chosen, before its colours are read.
        """
        for path in theme_module.font_files(theme_name):
            if str(path) in self._fonts:
                continue
            self._fonts.add(str(path))
            if QFontDatabase.addApplicationFont(str(path)) < 0:
                print(f"edge-kiosk: could not load font {path.name}", file=sys.stderr)

    @Slot(str, result=str)
    @Slot(str, str, result=str)
    def tr(self, key: str, fallback: str = "") -> str:
        """One translated string; the key itself if it is missing."""
        return self._strings.get(key, fallback or key)

    def _load_config(self) -> None:
        # The same file the backend writes (see configfile.path).
        cfg = yaml.safe_load(configfile.path().read_text(encoding="utf-8")) or {}
        self._port = (cfg.get("server") or {}).get("port", 8765)
        name = cfg.get("default_theme", "clean")
        self._register_fonts(name)
        self._watch_theme(name)
        self._theme = theme_module.load(name, THEMES_DIR)
        self._metrics = theme_module.metrics(name, THEMES_DIR)
        self._effects = theme_module.effects(name, THEMES_DIR, self._theme)
        # The user's own choices go over the theme: their pictures instead of
        # the theme's, and their opacity on the theme's tile colour.
        appearance = cfg.get("appearance") or {}
        self._wallpapers = (theme_module.own_wallpapers(appearance)
                            or theme_module.wallpapers(name, THEMES_DIR))
        self._video = "" if self._wallpapers else theme_module.video(name, THEMES_DIR)
        if isinstance(appearance, dict) and appearance.get("tile_opacity") is not None:
            self._theme["card-bg"] = theme_module.with_opacity(
                self._theme["card-bg"], appearance["tile_opacity"], self._theme["bg"])
        self._load_locale(cfg.get("default_language", "auto"))
        self._display = display_module.settings(
            cfg.get("display"), (cfg.get("modules") or {}).get("weather"))

        pages = []
        for page in cfg.get("pages", []):
            layout = page.get("grid") or {}
            pages.append({
                "id": page.get("id", ""),
                "title": page.get("title", page.get("id", "")),
                "columns": grid.tracks(layout.get("columns", "1fr")),
                "rows": grid.tracks(layout.get("rows", "1fr")),
                "widgets": [
                    {
                        "id": w.get("id", ""),
                        "col": int(w.get("col", 1) or 1),
                        "row": int(w.get("row", 1) or 1),
                        "colspan": int(w.get("colspan", 1) or 1),
                        "rowspan": int(w.get("rowspan", 1) or 1),
                        "variant": w.get("variant") or "",
                        "options": w.get("options") or {},
                        "pinned": w.get("pinned") is True,
                    }
                    for w in page.get("widgets", [])
                ],
            })
        # A pinned strip stays put while the pages swipe; they share the rest.
        self._pages, self._pin = grid.split_pin(pages)

    def _watch_theme(self, name: str) -> None:
        """Watch the stylesheet of the theme in use, and only that one.

        Always taken off and put on again: most programs replace a file
        rather than write into it, and the watch stays with the old one,
        while Qt still lists the path and would ignore adding it.
        """
        if self._theme_watch.files():
            self._theme_watch.removePaths(self._theme_watch.files())
        path = theme_module.theme_file(name, THEMES_DIR)
        if path is not None:
            self._theme_watch.addPath(str(path))

    def _look(self) -> tuple:
        return (self._theme, self._metrics, self._effects, self._wallpapers, self._video)

    def _layout(self) -> tuple:
        # The view versions belong to it: an updated store widget has to be
        # rebuilt even when the layout itself stayed the same.
        # So are the texts: `tr()` is read when a tile is built, so a new
        # language only reaches the display through a rebuild.
        ids = {w["id"] for page in self._pages for w in page["widgets"]}
        if self._pin:
            ids.add(self._pin["widget"]["id"])
        return (self._pages, self._pin, [(i, view_version(i)) for i in sorted(ids)], self._strings)

    def reload(self) -> None:
        """Re-read the config and the theme after one of them changed.

        Only what changed is announced. A new page layout rebuilds every tile,
        which drops running countdowns and unsaved note edits, and most saves
        (a module option, a quick action) do not touch the layout at all.
        """
        look, layout, shown = self._look(), self._layout(), self._display
        self._load_config()
        if self._look() != look:
            self.themeChanged.emit()
        if self._layout() != layout:
            self.pagesChanged.emit()
            # The same index can be another page now.
            self._page_save.start()
        if self._display != shown:
            self.displayChanged.emit()
            # A new range or a switched-off shift applies now, not at the
            # next move, and a changed night window opens or closes now.
            self._shift_due = 0.0
            self._protect()

    # -- burn-in protection ------------------------------------------------

    def _protect(self) -> None:
        """Open or close the night window, and move the content when due."""
        changed = False
        night = self._display["night"]
        active = night["enabled"] and display_module.night_active(
            datetime.now().time(), night["start"], night["end"]
        )
        if active != self._night:
            self._night = active
            changed = True

        now = time.monotonic()
        if not self._display["pixel_shift"]:
            if self._shift_step:
                self._shift_step = 0
                changed = True
        elif now >= self._shift_due:
            if self._shift_due:
                self._shift_step += 1
                changed = True
            self._shift_due = now + self._display["pixel_shift_minutes"] * 60
        if changed:
            self.protectionChanged.emit()

    @Property("QVariant", notify=displayChanged)
    def display(self):
        """The `display` block, defaults filled in. See display.settings."""
        return self._display

    @Property(bool, notify=protectionChanged)
    def night(self) -> bool:
        """Whether the night window is open right now."""
        return self._night

    @Property("QVariant", notify=protectionChanged)
    def shift(self):
        """Where the content sits, as [x, y] pixels from its home position."""
        if not self._display["pixel_shift"]:
            return [0, 0]
        walk = display_module.shift_offsets(self._display["pixel_shift_range"])
        x, y = walk[self._shift_step % len(walk)]
        return [x, y]

    @Property("QVariant", notify=pagesChanged)
    def pages(self):
        return self._pages

    @Property("QVariant", notify=pagesChanged)
    def pin(self):
        """The pinned strip: its placement and its edge, or None.

        See grid.split_pin. The window draws it once, outside the pages.
        """
        if not self._pin:
            return None
        return {"widget": self._pin["widget"], "edge": self._pin["edge"]}

    @Slot(float, float, result=float)
    def pinThickness(self, total: float, gap: float) -> float:
        """The pinned strip's width (left, right) or height (top, bottom) in pixels.

        `total` is the whole page along that axis, as its own page had it.
        """
        return grid.pin_thickness(self._pin, total, gap) if self._pin else 0.0

    # ------------------------------------------------------------ navigation
    @Property(int, notify=currentPageChanged)
    def currentPage(self) -> int:
        return self._page

    @Slot(int)
    def notePage(self, index: int) -> None:
        """Main.qml reports the page in view, after a swipe as well."""
        if index != self._page:
            self._page = index
            self.currentPageChanged.emit()
            self._page_save.start()

    @Property(int, constant=True)
    def startPage(self) -> int:
        """The page to open at start: the one last in view, else the first."""
        return self._start_page

    def _save_page(self) -> None:
        if not 0 <= self._page < len(self._pages):
            return
        page_id = self._pages[self._page]["id"]
        store = QSettings()
        if page_id and store.value(PAGE_KEY) != page_id:
            store.setValue(PAGE_KEY, page_id)

    def navigate(self, action: str, index: object = None) -> None:
        page = navigation.target(action, self._page, len(self._pages), index)
        if page is not None:
            self.pageRequested.emit(page)

    @Slot()
    def nextPage(self) -> None:
        self.navigate("next")

    @Slot()
    def previousPage(self) -> None:
        self.navigate("previous")

    @Slot()
    def firstPage(self) -> None:
        self.navigate("first")

    @Slot(int)
    def showPage(self, index: int) -> None:
        self.navigate("show", index)

    @Slot(int, str, float, float, result="QVariant")
    def trackSpans(self, page: int, axis: str, total: float, gap: float):
        """Start and size of each column or row of one page, in pixels.

        `axis` is "columns" or "rows". See grid.spans for how the space is
        shared; the window calls this again whenever its size changes.
        """
        if not 0 <= page < len(self._pages) or axis not in ("columns", "rows"):
            return []
        return grid.spans(self._pages[page][axis], total, gap)

    @Property("QVariant", notify=themeChanged)
    def theme(self):
        return self._theme

    @Property("QVariant", notify=themeChanged)
    def wallpapers(self):
        """Pictures behind the pages, one per page in turn. Empty for most themes."""
        return self._wallpapers

    @Property(str, notify=themeChanged)
    def video(self):
        """The film behind the pages, or "". The user's own pictures replace it."""
        return self._video

    @Property("QVariant", notify=themeChanged)
    def metrics(self):
        """Sizes a theme sets outside its variables: inset, corner, type.

        A theme file is more than a palette. Clean gives every tile a
        different inset and a smaller, lighter figure; industrial squares the
        corners. Reading those few rules keeps a theme looking like itself.
        """
        return self._metrics

    @Property("QVariant", notify=themeChanged)
    def effects(self):
        """The decoration a theme puts on top of the layout.

        Glow around a tile, the scanline overlay, the cut corner in toxic.
        Kept apart from `metrics` because none of it moves anything: a widget
        looks the same with all of it switched off.
        """
        return self._effects

    @Slot(str, result=str)
    def viewUrl(self, widget_id: str) -> str:
        """The QML file that draws one widget, or "" when there is none.

        Found by name rather than by a table: `disk_usage` is `DiskUsage.qml`.
        A new widget therefore needs no entry anywhere in the window, the same
        way a new module needs no entry in the backend.

        Returning "" for a widget with no file of its own is deliberate. The
        window then shows its placeholder, which says whether the id is
        unknown or the tile has none at all, and that is more use than a
        loader failing with a missing file.
        """
        path = view_path(widget_id)
        if not path:
            return ""
        url = QUrl.fromLocalFile(str(path))
        version = view_version(widget_id)
        if version:
            url.setQuery(f"v={version}")
        return url.toString()

    @Slot(str, result=str)
    def stripItemUrl(self, widget_id: str) -> str:
        """The small view a widget offers the heartbeat strip, or "" for none.

        Named by the widget's manifest (`strip_item`), see views.py. Versioned
        like viewUrl(), so an updated store widget's item is reloaded.
        """
        path = strip_item_path(widget_id)
        if not path:
            return ""
        url = QUrl.fromLocalFile(str(path))
        version = strip_item_version(widget_id)
        if version:
            url.setQuery(f"v={version}")
        return url.toString()

    @Slot(str, str, result=str)
    def iconUrl(self, icon: str, colour: str) -> str:
        """A drawable file for one icon string, or "" for text and emoji.

        The settings window points an `<svg><use>` at a fragment of the sprite
        and lets CSS colour it. QML draws whole files, so the symbol is cut
        out of the sprite once, with the colour written in, and kept in the
        cache directory. `app:` icons are served by the backend's icon route.
        """
        if not icon:
            return ""
        if icon.startswith("app:"):
            name = icon[4:]
            return f"{self.api}/api/apps/icon/{name}" if SAFE_APP_ICON.match(name) else ""
        if not icon.startswith("ti:"):
            return ""                              # emoji or plain text
        name = icon[3:]
        if not SAFE_ICON.match(name) or not SPRITE.is_file():
            return ""

        tint = colour or "#e0e0e0"
        target = ICON_CACHE / f"{name}-{tint.lstrip('#')}.svg"
        if not target.is_file():
            symbol = self._symbol(name)
            if symbol is None:
                return ""
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(symbol.replace("currentColor", tint), encoding="utf-8")
        return QUrl.fromLocalFile(str(target)).toString()

    def _symbol(self, name: str) -> str | None:
        """One `<symbol>` from the sprite, as a standalone SVG document."""
        if self._sprite is None:
            self._sprite = SPRITE.read_text(encoding="utf-8", errors="replace")
        start = self._sprite.find(f'<symbol id="tabler-{name}"')
        if start < 0:
            return None
        end = self._sprite.find("</symbol>", start)
        if end < 0:
            return None
        body = self._sprite[start:end]
        attributes, _, inner = body.partition(">")
        attributes = attributes.replace("<symbol", "<svg", 1)
        attributes = re.sub(r'\s*id="[^"]*"', "", attributes, count=1)
        return f'{attributes} xmlns="http://www.w3.org/2000/svg">{inner}</svg>'

    @Slot(str)
    def openVideo(self, url: str) -> None:
        """Play one video in a separate window, in a process of its own.

        A web view in the kiosk window is only created for a widget that
        plays inside its tile. Every other video gets the player started
        here, which ends when its window is closed, so nothing of it stays
        behind.
        """
        if self._player is not None and self._player.state() != QProcess.NotRunning:
            return
        process = QProcess(self)
        process.finished.connect(self._on_player_finished)
        process.setProgram(sys.executable)
        process.setArguments([
            "-m", "qml_kiosk.player", "--url", url,
            *(["--output", self._output] if self._output else []),
        ])
        # The whole environment, not just our addition: an empty one has no
        # WAYLAND_DISPLAY in it and the player would find no display to open on.
        environment = QProcessEnvironment.systemEnvironment()
        existing = environment.value("PYTHONPATH", "")
        environment.insert("PYTHONPATH",
                           os.pathsep.join(filter(None, [str(ROOT / "shell"), existing])))
        process.setProcessEnvironment(environment)
        # Its errors belong in our log, not in the void.
        process.setProcessChannelMode(QProcess.ForwardedChannels)
        process.start()
        self._player = process

    def _on_player_finished(self, *_args) -> None:
        self._player = None
        self.videoClosed.emit()

    @Property(bool, constant=True)
    def webView(self):
        """Whether a widget may put a web page into its tile (QtWebEngine)."""
        return self._web_view

    @Property(str, constant=True)
    def api(self):
        """Base address of the backend's REST endpoints.

        Notes, quick actions and the lights read and write over HTTP, the same
        routes the settings window calls. The WebSocket only carries the live
        module data.
        """
        return f"http://127.0.0.1:{self._port}"

    @Property(bool, notify=onlineChanged)
    def online(self):
        return self._online

    # -- live data ---------------------------------------------------------

    def _connect(self) -> None:
        if self._socket.state() != QAbstractSocket.SocketState.UnconnectedState:
            return
        self._socket.open(QUrl(self._url))

    def _on_connected(self) -> None:
        self._retry.stop()
        self._retry_ms = 500
        self._online = True
        self.onlineChanged.emit()
        # Back after an outage: the config may have changed while the backend
        # was away (an update, a restart), and no settings frame says so.
        if self._connected_once:
            self.reload()
        self._connected_once = True

    def _on_disconnected(self) -> None:
        if self._online:
            self._online = False
            self.onlineChanged.emit()
        if self._retry.isActive():
            return
        self._retry.start(self._retry_ms)
        self._retry_ms = min(self._retry_ms * 2, 5000)

    @Slot(str, result="QVariant")
    def cached(self, module: str):
        """Last payload of one module, for a widget that mounts later."""
        return self._cache.get(module)

    def _on_message(self, text: str) -> None:
        try:
            frame = json.loads(text)
        except ValueError:
            return
        if frame.get("event") == "settings":
            # The settings window saved; follow along without a restart.
            self.reload()
            return
        if frame.get("event") == "page":
            self.navigate(str(frame.get("action", "")), frame.get("index"))
            return
        module = frame.get("module")
        if module:
            data = frame.get("data")
            self._cache[module] = data
            self.moduleUpdated.emit(module)
            if self.receivers(SIGNAL_DATA_ARRIVED) > 0:
                self.dataArrived.emit(module, data)

    @Slot(result=str)
    def summary(self) -> str:
        widgets = sum(len(p["widgets"]) for p in self._pages) + (1 if self._pin else 0)
        return f"{len(self._pages)} Seiten, {widgets} Widgets"
