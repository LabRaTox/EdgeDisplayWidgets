"""Which output the kiosk belongs on.

Shared by the kiosk window and the video player, so both land on the same
display. Kept free of a QApplication of its own: it takes the screens it is
given, which keeps it testable without a display.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Protocol

#: What the model or maker name of the display contains, as the EDID gives it.
#: Matched when the resolution says nothing, e.g. at a scale other than 100 %.
KNOWN_MODELS = ("XENEON EDGE", "XENEON")
#: How the outputs of panels built into a laptop or tablet are named.
INTERNAL_PREFIXES = ("eDP", "LVDS", "DSI")


class ScreenLike(Protocol):
    def name(self) -> str: ...
    def model(self) -> str: ...
    def manufacturer(self) -> str: ...
    def geometry(self): ...
    def devicePixelRatio(self) -> float: ...


def physical_size(screen: ScreenLike) -> tuple[int, int]:
    """The output's size in device pixels.

    `geometry()` is in logical pixels: at 125 % scaling a 2560x720 panel
    reports 2048x576, and a match on the resolution alone would miss it.
    """
    geometry = screen.geometry()
    ratio = screen.devicePixelRatio() or 1.0
    return round(geometry.width() * ratio), round(geometry.height() * ratio)


def pick_screen(screens: Iterable[ScreenLike], name: str, width: int, height: int):
    """The output to display on, or None when it is not (yet) connected.

    In this order: the output name given verbatim; the resolution in device
    pixels, either way round, so a panel mounted on its side is found too;
    the model name the display reports.
    """
    screens = list(screens)
    if name:
        return next((s for s in screens if s.name() == name), None)
    for screen in screens:
        if physical_size(screen) in ((width, height), (height, width)):
            return screen
    for screen in screens:
        label = f"{screen.manufacturer()} {screen.model()}".upper()
        if any(model in label for model in KNOWN_MODELS):
            return screen
    return None


def is_internal(screen: ScreenLike) -> bool:
    """A panel built into the machine, such as a laptop's own screen."""
    return screen.name().startswith(INTERNAL_PREFIXES)


def only_screen(screens: Iterable[ScreenLike], name: str):
    """The screen to use when pick_screen() found none, or None.

    A machine that drives only one display, with no output name given: that
    display is the Edge, even if it reports neither its size nor its model.
    Not a laptop's own panel, though: a laptop started without the Edge has
    only that one, and the kiosk would cover it.
    """
    screens = list(screens)
    if name or len(screens) != 1 or is_internal(screens[0]):
        return None
    return screens[0]


def moved_off(current: ScreenLike | None, target: str, screens: Iterable[ScreenLike]):
    """The screen to put the kiosk back on when the desktop moved it away from
    its output by itself, or None.

    None too when the kiosk has no output yet, or when its output is gone,
    which unplugging handles.
    """
    if not target or current is None or current.name() == target:
        return None
    return next((s for s in screens if s.name() == target), None)
