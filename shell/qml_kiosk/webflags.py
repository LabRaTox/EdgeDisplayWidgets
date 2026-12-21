"""Graphics card and Chromium switches for the kiosk window.

Without the switches Chromium decodes video in software: a Twitch stream in
a tile cost about 14 % of a core in the renderer alone, with the graphics
card's decoder idle. VA-API hands the decoding to the card. On AMD and Intel
that works; on NVIDIA nvidia-vaapi-driver does not serve Chromium, so the
decoder stays idle there (measured 2026-12-05).

So on a machine with NVIDIA and an AMD or Intel graphics unit next to it
(most Ryzen from 7000 on, most Intel desktop chips) the kiosk renders on the
latter by default. Qt and Chromium share one GL context, so the whole window
moves, not just the video. Measured with a Twitch stream in a tile: about
30 % of a core on NVIDIA, 10 % on the AMD unit, and less load on the NVIDIA
card too. Not under Cinnamon, which cannot show frames from a second
unit (SAME_CARD_DESKTOPS), and not in device mode with the Edge on the
NVIDIA card (edge_on_nvidia). `display.gpu` in the config (System, Display in
the settings window) changes the choice: `nvidia` stays on the card, `amd` or `intel`
picks that unit. EDGE_KIOSK_GPU in the kiosk service overrides the config.

Only fills in what is not set already: QTWEBENGINE_CHROMIUM_FLAGS or
LIBVA_DRIVER_NAME in the service win. EDGE_KIOSK_HWDEC=0 leaves the
switches out.
"""

from __future__ import annotations

import os
import re
from collections.abc import MutableMapping
from pathlib import Path

FEATURES = (
    # Qt WebEngine switches this off on its own; named here, it stays on.
    "AcceleratedVideoDecoder",
    "VaapiVideoDecoder",
    "VaapiVideoDecodeLinuxGL",
    # nvidia-vaapi-driver is not on Chromium's list of known drivers.
    "VaapiIgnoreDriverChecks",
)
SWITCHES = (
    f"--enable-features={','.join(FEATURES)}",
    "--ignore-gpu-blocklist",
)

#: EDGE_KIOSK_GPU value -> PCI vendor id and libva driver.
GPUS = {
    "amd": ("0x1002", "radeonsi"),
    "intel": ("0x8086", "iHD"),
}
MESA_EGL = "/usr/share/glvnd/egl_vendor.d/50_mesa.json"
#: Desktops whose compositor cannot show frames drawn on another graphics
#: unit. Cinnamon's compositor Muffin, in its Wayland session, closes the
#: window's connection with "failed to import supplied dmabufs", so `auto`
#: leaves the window on the card there (issue #20, seen on Linux Mint). On
#: X11 the X server takes the frames, and the other unit works there.
SAME_CARD_DESKTOPS = ("cinnamon",)


def on_wayland(environ: MutableMapping[str, str]) -> bool:
    """Whether the session is a Wayland one, XWayland included.

    Through XWayland the frames reach Muffin the same way, and the window
    stayed black on the other unit in issue #20. XDG_SESSION_TYPE decides
    when it is set: the user manager can outlive a Wayland login and still
    carry its WAYLAND_DISPLAY into an X11 session.
    """
    session = environ.get("XDG_SESSION_TYPE", "").lower()
    if session:
        return session == "wayland"
    return bool(environ.get("WAYLAND_DISPLAY"))


def same_card_only(environ: MutableMapping[str, str]) -> bool:
    """Whether the desktop needs the window on the card it draws with."""
    desktop = environ.get("XDG_CURRENT_DESKTOP", "").lower()
    return on_wayland(environ) and any(name in desktop for name in SAME_CARD_DESKTOPS)


#: PCI vendor id of NVIDIA, as /sys/class/drm/cardN/device/vendor has it.
NVIDIA_VENDOR = "0x10de"
#: A connector name such as DP-2 or HDMI-A-1.
CONNECTOR_NAME = re.compile(r"[A-Za-z]+(-[A-Za-z]+)*-[0-9]+")


def edge_on_nvidia(environ: MutableMapping[str, str], drm: Path = Path("/sys/class/drm")) -> bool:
    """Whether device mode shows the Edge through an NVIDIA card.

    edgedash-device (issue #14) runs the kiosk in cage on a DRM lease and
    sets EDGE_CONNECTOR in the kiosk service. cage shows the frames on the
    card the Edge is plugged into. With the Edge on an RTX and the kiosk on
    the AMD unit, frames from the other unit showed pixel errors whenever
    the whole window changed, as when the page menu opens its overview. So
    `auto` keeps the kiosk on the NVIDIA card there.
    """
    connector = environ.get("EDGE_CONNECTOR", "").strip()
    if not CONNECTOR_NAME.fullmatch(connector):
        return False
    def unplugged(entry: Path) -> bool:
        try:
            return (entry / "status").read_text().strip() != "connected"
        except OSError:
            return True

    # Two cards can each have a connector of that name: the one with the
    # Edge plugged in first.
    for entry in sorted(drm.glob(f"card*-{connector}"), key=lambda e: (unplugged(e), e.name)):
        card = entry.name.split("-", 1)[0]
        try:
            return (drm / card / "device" / "vendor").read_text().strip() == NVIDIA_VENDOR
        except OSError:
            return False
    return False


def stays_on_card(environ: MutableMapping[str, str], drm: Path = Path("/sys/class/drm")) -> str | None:
    """Why `auto` leaves the window on the NVIDIA card, or None."""
    if same_card_only(environ):
        return "this desktop cannot show frames from another unit"
    if edge_on_nvidia(environ, drm):
        return "device mode shows the Edge through it"
    return None


def has_nvidia() -> bool:
    return os.path.isdir("/proc/driver/nvidia")


def render_node(vendor: str, drm: Path = Path("/sys/class/drm")) -> tuple[str, str] | None:
    """The render node of the first card from `vendor`, and its PCI tag for DRI_PRIME."""
    for node in sorted(drm.glob("renderD*")):
        try:
            if (node / "device" / "vendor").read_text().strip() != vendor:
                continue
            pci = (node / "device").resolve().name           # 0000:13:00.0
        except OSError:
            continue
        return f"/dev/dri/{node.name}", "pci-" + pci.replace(":", "_").replace(".", "_")
    return None


def choose_gpu(
    environ: MutableMapping[str, str],
    nvidia: bool,
    configured: str = "auto",
    drm: Path = Path("/sys/class/drm"),
    mesa_egl: str = MESA_EGL,
) -> str | None:
    """Move the window off an NVIDIA card onto an AMD or Intel unit, if there is one.

    `configured` is `display.gpu` from the config; EDGE_KIOSK_GPU in the
    service overrides it. Returns the render node the window moved to, or
    None when it stays.
    """
    choice = (environ.get("EDGE_KIOSK_GPU") or configured or "auto").strip().lower()
    if choice == "auto":
        # Only NVIDIA needs it: elsewhere Mesa drives the window already. And
        # not where the frames cannot go to another unit (stays_on_card).
        candidates = list(GPUS) if nvidia and stays_on_card(environ, drm) is None else []
    else:
        candidates = [choice] if choice in GPUS else []
    # Without Mesa's EGL the window could not start on the other unit.
    if not candidates or not Path(mesa_egl).is_file():
        return None
    for name in candidates:
        vendor, driver = GPUS[name]
        found = render_node(vendor, drm)
        if found is not None:
            break
    else:
        return None
    node, prime = found
    # Mesa's EGL instead of NVIDIA's, on that card.
    environ.setdefault("__EGL_VENDOR_LIBRARY_FILENAMES", mesa_egl)
    environ.setdefault("__GLX_VENDOR_LIBRARY_NAME", "mesa")
    environ.setdefault("DRI_PRIME", prime)
    environ.setdefault("LIBVA_DRIVER_NAME", driver)
    return node


def hardware_video(environ: MutableMapping[str, str], nvidia: bool, node: str | None = None) -> None:
    """Ask Chromium to decode video on the graphics card (on `node` when given)."""
    if environ.get("EDGE_KIOSK_HWDEC", "1") == "0":
        return
    if not environ.get("QTWEBENGINE_CHROMIUM_FLAGS"):
        switches = [*SWITCHES, *([f"--render-node-override={node}"] if node else [])]
        environ["QTWEBENGINE_CHROMIUM_FLAGS"] = " ".join(switches)
    # libva picks the Mesa driver by default; on NVIDIA it has to be told.
    if nvidia and node is None and not environ.get("LIBVA_DRIVER_NAME"):
        environ["LIBVA_DRIVER_NAME"] = "nvidia"
