"""Tests for picking the kiosk's output."""

from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "shell" / "qml_kiosk"))

from screens import moved_off, only_screen, pick_screen  # noqa: E402


@dataclass
class Size:
    w: int
    h: int

    def width(self) -> int:
        return self.w

    def height(self) -> int:
        return self.h


@dataclass
class FakeScreen:
    out: str
    w: int
    h: int
    ratio: float = 1.0
    maker: str = ""
    label: str = ""

    def name(self) -> str:
        return self.out

    def model(self) -> str:
        return self.label

    def manufacturer(self) -> str:
        return self.maker

    def geometry(self) -> Size:
        return Size(self.w, self.h)

    def devicePixelRatio(self) -> float:
        return self.ratio


MAIN = FakeScreen("DP-3", 1920, 1080)


def test_by_resolution():
    edge = FakeScreen("DP-4", 2560, 720)
    assert pick_screen([MAIN, edge], "", 2560, 720) is edge


def test_scaled_output_is_found_in_device_pixels():
    edge = FakeScreen("DP-4", 2048, 576, ratio=1.25)
    assert pick_screen([MAIN, edge], "", 2560, 720) is edge


def test_panel_on_its_side_is_found():
    edge = FakeScreen("DP-4", 720, 2560)
    assert pick_screen([MAIN, edge], "", 2560, 720) is edge


def test_by_model_name_when_the_size_says_nothing():
    edge = FakeScreen("DP-4", 1700, 478, ratio=1.33, maker="Corsair", label="XENEON EDGE")
    assert pick_screen([MAIN, edge], "", 2560, 720) is edge


def test_name_given_is_used_verbatim():
    edge = FakeScreen("DP-4", 2560, 720)
    assert pick_screen([MAIN, edge], "DP-3", 2560, 720) is MAIN
    assert pick_screen([MAIN, edge], "HDMI-1", 2560, 720) is None


def test_nothing_matches():
    assert pick_screen([MAIN], "", 2560, 720) is None


def test_the_only_screen_is_the_edge():
    # A mini PC that drives only the Edge, at a mode that says nothing.
    edge = FakeScreen("HDMI-A-1", 1920, 1080)
    assert only_screen([edge], "") is edge


def test_not_a_laptops_own_panel():
    # A laptop started without the Edge: covering its screen would hide the desktop.
    for name in ("eDP-1", "LVDS-1", "DSI-1"):
        assert only_screen([FakeScreen(name, 1920, 1200)], "") is None


def test_only_with_one_screen_and_no_name():
    edge = FakeScreen("DP-4", 1920, 1080)
    assert only_screen([MAIN, edge], "") is None
    assert only_screen([edge], "DP-4") is None


def test_moved_off_its_output():
    edge = FakeScreen("DP-2", 2560, 720)
    laptop = FakeScreen("eDP-1", 1920, 1200)
    # GNOME across a suspend: the window on the laptop's screen, the Edge still there.
    assert moved_off(laptop, "DP-2", [laptop, edge]) is edge
    assert moved_off(edge, "DP-2", [laptop, edge]) is None
    # No output yet (waiting in a window), or the Edge unplugged: nothing to put back.
    assert moved_off(laptop, "", [laptop, edge]) is None
    assert moved_off(laptop, "DP-2", [laptop]) is None
    assert moved_off(None, "DP-2", [laptop, edge]) is None
