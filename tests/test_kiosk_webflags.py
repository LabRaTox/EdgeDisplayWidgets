"""Chromium switches for video in the kiosk (shell/qml_kiosk/webflags.py)."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "shell" / "qml_kiosk"))

from webflags import hardware_video


def test_switches_on_nvidia():
    env: dict[str, str] = {}
    hardware_video(env, nvidia=True)
    assert "VaapiVideoDecoder" in env["QTWEBENGINE_CHROMIUM_FLAGS"]
    assert "AcceleratedVideoDecoder" in env["QTWEBENGINE_CHROMIUM_FLAGS"]
    assert "VaapiIgnoreDriverChecks" in env["QTWEBENGINE_CHROMIUM_FLAGS"]
    assert env["LIBVA_DRIVER_NAME"] == "nvidia"


def test_other_cards_keep_their_libva_driver():
    env: dict[str, str] = {}
    hardware_video(env, nvidia=False)
    assert "LIBVA_DRIVER_NAME" not in env
    assert env["QTWEBENGINE_CHROMIUM_FLAGS"]


def test_service_settings_win_and_can_switch_it_off():
    env = {"QTWEBENGINE_CHROMIUM_FLAGS": "--mine", "LIBVA_DRIVER_NAME": "iHD"}
    hardware_video(env, nvidia=True)
    assert env == {"QTWEBENGINE_CHROMIUM_FLAGS": "--mine", "LIBVA_DRIVER_NAME": "iHD"}
    off = {"EDGE_KIOSK_HWDEC": "0"}
    hardware_video(off, nvidia=True)
    assert off == {"EDGE_KIOSK_HWDEC": "0"}


def _drm(tmp_path, cards):
    for name, vendor, pci in cards:
        device = tmp_path / "devices" / pci
        device.mkdir(parents=True)
        (device / "vendor").write_text(vendor + "\n")
        node = tmp_path / "drm" / name
        node.mkdir(parents=True)
        (node / "device").symlink_to(device)
    return tmp_path / "drm"


def _mesa(tmp_path):
    egl = tmp_path / "50_mesa.json"
    egl.write_text("{}")
    return str(egl)


NVIDIA = ("renderD128", "0x10de", "0000:01:00.0")
AMD = ("renderD129", "0x1002", "0000:13:00.0")


def test_with_nvidia_the_kiosk_moves_to_the_amd_unit_by_itself(tmp_path):
    from webflags import choose_gpu

    drm = _drm(tmp_path, [NVIDIA, AMD])
    env: dict[str, str] = {}
    node = choose_gpu(env, nvidia=True, drm=drm, mesa_egl=_mesa(tmp_path))
    assert node == "/dev/dri/renderD129"
    assert env["DRI_PRIME"] == "pci-0000_13_00_0"
    assert env["LIBVA_DRIVER_NAME"] == "radeonsi"
    assert env["__EGL_VENDOR_LIBRARY_FILENAMES"].endswith("50_mesa.json")
    hardware_video(env, nvidia=True, node=node)
    assert "--render-node-override=/dev/dri/renderD129" in env["QTWEBENGINE_CHROMIUM_FLAGS"]
    assert env["LIBVA_DRIVER_NAME"] == "radeonsi"


def test_stays_where_it_is(tmp_path):
    from webflags import choose_gpu

    mesa = _mesa(tmp_path)
    both = _drm(tmp_path / "both", [NVIDIA, AMD])
    only_nvidia = _drm(tmp_path / "nvidia", [NVIDIA])
    only_amd = _drm(tmp_path / "amd", [AMD])
    cases = [
        ({"EDGE_KIOSK_GPU": "nvidia"}, True, both, mesa),     # asked to stay
        ({}, True, only_nvidia, mesa),                        # nothing to move to
        ({}, False, only_amd, mesa),                          # Mesa drives it already
        ({}, True, both, str(tmp_path / "missing.json")),     # no Mesa EGL installed
    ]
    for env, nvidia, drm, egl in cases:
        before = dict(env)
        assert choose_gpu(env, nvidia=nvidia, drm=drm, mesa_egl=egl) is None
        assert env == before


def test_cinnamon_keeps_the_window_on_the_card(tmp_path):
    # Muffin cannot import frames drawn on another unit and closes the
    # connection (issue #20). Asked for by name, the unit is still used.
    from webflags import choose_gpu

    drm = _drm(tmp_path, [NVIDIA, AMD])
    mesa = _mesa(tmp_path)
    env = {"XDG_CURRENT_DESKTOP": "X-Cinnamon", "WAYLAND_DISPLAY": "wayland-0"}
    assert choose_gpu(env, nvidia=True, drm=drm, mesa_egl=mesa) is None
    assert env == {"XDG_CURRENT_DESKTOP": "X-Cinnamon", "WAYLAND_DISPLAY": "wayland-0"}
    assert choose_gpu(dict(env), nvidia=True, configured="amd", drm=drm, mesa_egl=mesa) == "/dev/dri/renderD129"
    kde = {"XDG_CURRENT_DESKTOP": "KDE", "WAYLAND_DISPLAY": "wayland-0"}
    assert choose_gpu(kde, nvidia=True, drm=drm, mesa_egl=mesa) == "/dev/dri/renderD129"


def test_cinnamon_on_x11_uses_the_other_unit(tmp_path):
    # The X server takes frames from another unit, Muffin on Wayland does not.
    from webflags import choose_gpu

    drm = _drm(tmp_path, [NVIDIA, AMD])
    mesa = _mesa(tmp_path)
    x11 = {"XDG_CURRENT_DESKTOP": "X-Cinnamon", "XDG_SESSION_TYPE": "x11", "DISPLAY": ":0"}
    assert choose_gpu(x11, nvidia=True, drm=drm, mesa_egl=mesa) == "/dev/dri/renderD129"
    # Through XWayland the window stayed black on the other unit.
    xwayland = {"XDG_CURRENT_DESKTOP": "X-Cinnamon", "XDG_SESSION_TYPE": "wayland", "QT_QPA_PLATFORM": "xcb"}
    assert choose_gpu(xwayland, nvidia=True, drm=drm, mesa_egl=mesa) is None
    # A WAYLAND_DISPLAY left over from a Wayland login does not count on X11.
    stale = {"XDG_CURRENT_DESKTOP": "X-Cinnamon", "XDG_SESSION_TYPE": "x11", "WAYLAND_DISPLAY": "wayland-0"}
    assert choose_gpu(stale, nvidia=True, drm=drm, mesa_egl=mesa) == "/dev/dri/renderD129"


def test_device_mode_keeps_the_window_on_the_edges_card(tmp_path):
    # cage on a lease from the RTX showed pixel errors with frames from the
    # AMD unit (issue #14). With the Edge on the AMD unit, it still moves.
    from webflags import choose_gpu

    drm = _drm(tmp_path, [NVIDIA, AMD])
    mesa = _mesa(tmp_path)
    for card, device in (("card1", "0000:01:00.0"), ("card0", "0000:13:00.0")):
        (drm / card).mkdir()
        (drm / card / "device").symlink_to(tmp_path / "devices" / device)
    (drm / "card1-DP-2").mkdir()
    (drm / "card0-DP-4").mkdir()

    on_rtx = {"EDGE_CONNECTOR": "DP-2"}
    assert choose_gpu(on_rtx, nvidia=True, drm=drm, mesa_egl=mesa) is None
    assert on_rtx == {"EDGE_CONNECTOR": "DP-2"}
    assert choose_gpu(dict(on_rtx), nvidia=True, configured="amd", drm=drm, mesa_egl=mesa) == "/dev/dri/renderD129"
    on_amd = {"EDGE_CONNECTOR": "DP-4"}
    assert choose_gpu(on_amd, nvidia=True, drm=drm, mesa_egl=mesa) == "/dev/dri/renderD129"
    # The same name on both cards: the one the Edge is plugged into counts.
    (drm / "card0-DP-2").mkdir()
    (drm / "card0-DP-2" / "status").write_text("disconnected\n")
    (drm / "card1-DP-2" / "status").write_text("connected\n")
    assert choose_gpu({"EDGE_CONNECTOR": "DP-2"}, nvidia=True, drm=drm, mesa_egl=mesa) is None
    # A name that is no connector, or one that is not there, changes nothing.
    for odd in ("../card1-DP-2", "*", "DP-9"):
        assert choose_gpu({"EDGE_CONNECTOR": odd}, nvidia=True, drm=drm, mesa_egl=mesa) == "/dev/dri/renderD129"


def test_a_unit_can_be_named(tmp_path):
    from webflags import choose_gpu

    drm = _drm(tmp_path, [NVIDIA, AMD])
    env = {"EDGE_KIOSK_GPU": "AMD"}
    assert choose_gpu(env, nvidia=False, drm=drm, mesa_egl=_mesa(tmp_path)) == "/dev/dri/renderD129"
    assert choose_gpu({"EDGE_KIOSK_GPU": "intel"}, nvidia=True, drm=drm, mesa_egl=_mesa(tmp_path)) is None


def test_config_chooses_and_the_service_overrides(tmp_path):
    from webflags import choose_gpu

    drm = _drm(tmp_path, [NVIDIA, AMD])
    mesa = _mesa(tmp_path)
    assert choose_gpu({}, nvidia=True, configured="nvidia", drm=drm, mesa_egl=mesa) is None
    assert choose_gpu({}, nvidia=True, configured="amd", drm=drm, mesa_egl=mesa) == "/dev/dri/renderD129"
    env = {"EDGE_KIOSK_GPU": "nvidia"}
    assert choose_gpu(env, nvidia=True, configured="amd", drm=drm, mesa_egl=mesa) is None


def test_display_block_keeps_a_known_gpu_only():
    from display import settings

    assert settings({"gpu": "amd"})["gpu"] == "amd"
    assert settings({"gpu": "voodoo"})["gpu"] == "auto"
    assert settings(None)["gpu"] == "auto"
