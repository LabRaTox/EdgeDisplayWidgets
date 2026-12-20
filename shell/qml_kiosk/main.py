"""The kiosk window, in QML.

    /usr/bin/python3 -m qml_kiosk [--windowed]

Runs on the system Python with the distribution's PySide6, or on the
Python in `.venv-kiosk` with PySide6 from PyPI where the system has none
that fits. It reads the same config as the backend. `--windowed` puts it in
a normal window for development. Without it the window goes fullscreen and
without decoration on the Edge, which screens.pick_screen() finds by output
name, by its 2560x720 resolution or by its model name.
"""

from __future__ import annotations

import argparse
import os
import pathlib
import sys
import time

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QFontDatabase, QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine

HERE = pathlib.Path(__file__).resolve().parent
#: Fonts a theme may ask for that the system does not ship.
FONTS_DIR = HERE.parents[1] / "frontend" / "vendor" / "fonts"
sys.path.insert(0, str(HERE))

import configfile  # noqa: E402
from bridge import Bridge  # noqa: E402
from display import settings as display_settings  # noqa: E402
from screens import moved_off, only_screen, pick_screen  # noqa: E402
from webflags import choose_gpu, hardware_video, has_nvidia, same_card_only  # noqa: E402

DEFAULT_WIDTH = 2560
DEFAULT_HEIGHT = 720


#: On Hyprland, how long after its first frame the window is moved to its
#: screen; moved at once, it stays tiled (see place()).
HYPRLAND_MOVE_MS = 100


def log(message: str) -> None:
    print(f"kiosk: {message}", file=sys.stderr, flush=True)


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="qml-kiosk")
    parser.add_argument("--url", default=os.environ.get("EDGE_WS_URL", ""),
                        help="WebSocket of the backend (default: from the config)")
    parser.add_argument("--output", default=os.environ.get("EDGE_OUTPUT", ""),
                        help="output name to use verbatim, e.g. DP-4")
    parser.add_argument("--width", type=int, default=int(os.environ.get("EDGE_WIDTH", DEFAULT_WIDTH)))
    parser.add_argument("--height", type=int, default=int(os.environ.get("EDGE_HEIGHT", DEFAULT_HEIGHT)))
    parser.add_argument("--windowed", action="store_true",
                        help="normal window on the primary screen, for development")
    parser.add_argument("--show-cursor", action="store_true")
    return parser.parse_args(argv)


def load_fonts() -> None:
    """Register the vendored fonts, so a theme asking for one gets it.

    Three themes (industrial, nightclub, toxic) name "Share Tech Mono", which
    is not installed anywhere on this system, so without this those themes are
    silently drawn in whatever monospace font Qt falls back to.

    Missing files are not fatal. A font that cannot be loaded costs a theme
    its typeface, not the display.
    """
    if not FONTS_DIR.is_dir():
        return
    for path in sorted(FONTS_DIR.glob("*.woff2")) + sorted(FONTS_DIR.glob("*.ttf")):
        if QFontDatabase.addApplicationFont(str(path)) < 0:
            log(f"could not load font {path.name}")


def prepare_web_view(node: str | None) -> bool:
    """Make a web view possible in the window, without opening one.

    A widget may show a page in its tile (the Twitch widget plays a stream
    that way). Qt wants this set up before the application exists; no
    Chromium process starts until a view is actually created, and a view is
    only created while such a tile plays. EDGE_KIOSK_WEB=0 leaves it out.
    """
    if os.environ.get("EDGE_KIOSK_WEB", "1") == "0":
        return False
    try:
        from PySide6.QtWebEngineQuick import QtWebEngineQuick
    except ImportError:
        return False
    # Before initialize(): Chromium reads its switches once, at start.
    hardware_video(os.environ, has_nvidia(), node)
    QtWebEngineQuick.initialize()
    return True


def main(argv: list[str] | None = None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)

    # The card comes first: EGL is loaded with the application.
    configured = display_settings(configfile.read().get("display"))["gpu"]
    node = choose_gpu(os.environ, has_nvidia(), configured)
    if node:
        log(f"rendering on {node} (display.gpu: {configured})")
    elif has_nvidia() and configured == "auto" and same_card_only(os.environ):
        log("staying on the NVIDIA card: this desktop cannot show frames from another unit")
    web_view = prepare_web_view(node)
    app = QGuiApplication(sys.argv)
    app.setApplicationName("edge-dashboard")
    # QSettings needs both names, or the pomodoro state lands in a file called "Unknown".
    app.setOrganizationName("edge-dashboard")
    app.setApplicationDisplayName("Edge Dashboard")
    app.setDesktopFileName("edge-dashboard")
    load_fonts()

    bridge = Bridge(args.url or None, web_view=web_view)
    engine = QQmlApplicationEngine()
    engine.addImportPath(str(HERE / "qml"))
    engine.rootContext().setContextProperty("bridge", bridge)
    engine.load(QUrl.fromLocalFile(str(HERE / "qml" / "Main.qml")))
    if not engine.rootObjects():
        log("QML could not be loaded")
        return 1

    window = engine.rootObjects()[0]
    if not args.show_cursor and not args.windowed:
        from PySide6.QtGui import QCursor
        app.setOverrideCursor(QCursor(Qt.CursorShape.BlankCursor))

    if args.windowed:
        window.setWidth(args.width // 2)
        window.setHeight(args.height // 2)
        window.show()
    else:
        # Hyprland sets the signature for the programs it starts, but the
        # kiosk runs as a user service and sees only what was imported into
        # the user manager: all of it with uwsm (Omarchy), otherwise what
        # the exec-once line from the installer imports, which includes
        # XDG_CURRENT_DESKTOP.
        hyprland = (bool(os.environ.get("HYPRLAND_INSTANCE_SIGNATURE"))
                    or "hyprland" in os.environ.get("XDG_CURRENT_DESKTOP", "").lower())
        # Set while place() waits to move the window on Hyprland, where it is
        # on another screen on purpose meanwhile.
        moving: list[bool] = []

        def place(screen) -> None:
            several = len(app.screens()) > 1
            if several and hyprland and not window.isVisible():
                # Hyprland with the window rule (no_initial_focus) leaves a
                # window that asks for full screen before it is mapped tiled,
                # and moves the pointer and the focus to it. Mapped first, as
                # an ordinary window where Hyprland puts it, then moved once
                # its first frame is up, it goes full screen on the Edge and
                # leaves the focus where it was (Omarchy, Hyprland 0.57).
                def move() -> None:
                    moving.clear()
                    if screen in app.screens():     # not unplugged meanwhile
                        place(screen)

                seen: list[bool] = []

                def first_frame() -> None:
                    # Queued from the render thread, so it runs here, and can
                    # arrive more than once before the disconnect takes.
                    if seen:
                        return
                    seen.append(True)
                    window.frameSwapped.disconnect(first_frame)
                    QTimer.singleShot(HYPRLAND_MOVE_MS, move)

                moving[:] = [True]
                window.frameSwapped.connect(first_frame, Qt.ConnectionType.QueuedConnection)
                window.show()
                return
            window.setScreen(screen)
            window.setGeometry(screen.geometry())
            # Elsewhere with several screens, full screen is asked for before
            # the window is mapped: Mutter places a mapped window on the main
            # screen and does not move it to the one asked for afterwards.
            # With one screen there is nowhere else to go, and the window is
            # mapped first, because a window asking for full screen before
            # its first commit aborts cage 0.2 (wlroots 0.19, Ubuntu 26.04:
            # "wlr_xdg_surface_schedule_configure: Assertion
            # `surface->initialized' failed"). cage always has one output.
            if not several and not window.isVisible():
                window.show()
            window.showFullScreen()
            bridge.set_output(screen.name())
            size = screen.geometry()
            log(f"placed on {screen.name()} {size.width()}x{size.height()}")

        def wait_windowed() -> None:
            """No matching display. With several connected, the primary one is
            somebody's main monitor, and a fullscreen kiosk would cover it."""
            wanted = args.output or f"{args.width}x{args.height}"
            log(f"no output matching '{wanted}' yet; waiting in a window. "
                "Set EDGE_OUTPUT to the output name to choose one.")
            window.showNormal()
            window.setWidth(args.width // 2)
            window.setHeight(args.height // 2)

        screen = (pick_screen(app.screens(), args.output, args.width, args.height)
                  or only_screen(app.screens(), args.output))
        if screen is not None:
            place(screen)
        else:
            wait_windowed()

        def on_screen_added(added) -> None:
            """The Xeneon often initialises after we do on a cold boot."""
            wanted = pick_screen(app.screens(), args.output, args.width, args.height)
            if wanted is added:
                log(f"target display appeared: {added.name()}")
                place(added)

        def on_screen_removed(removed) -> None:
            """Unplugged: Qt would move the fullscreen window to whatever is
            left, which is the main monitor."""
            if removed.name() == bridge.output():
                log(f"target display gone: {removed.name()}, hiding until it is back")
                window.hide()

        app.screenAdded.connect(on_screen_added)
        app.screenRemoved.connect(on_screen_removed)

        moves: list[float] = []

        def put_back() -> None:
            """A desktop that moves the window off its output by itself (GNOME
            across a suspend) leaves Qt's list of screens as it was, so
            neither handler above runs."""
            target = moved_off(window.screen(), bridge.output(), app.screens())
            if target is None or not window.isVisible() or moving:
                return
            now = time.monotonic()
            moves[:] = [t for t in moves if now - t < 60] + [now]
            if len(moves) > 3:
                if len(moves) == 4:
                    log("the desktop keeps moving the window; leaving it where it is")
                return
            log(f"the desktop moved the window to {window.screen().name()}; "
                f"placing it on {target.name()} again")
            # Hidden first: Mutter does not move a window that is shown (place()).
            window.hide()
            place(target)

        # Later, once the move is done; a move back on its own needs nothing.
        window.screenChanged.connect(lambda _screen: QTimer.singleShot(0, put_back))

    log(f"running: {bridge.summary()}")
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
