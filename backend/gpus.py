"""The graphics units in this PC, for the choice in the settings window.

The kiosk picks its unit at start (shell/qml_kiosk/webflags.py) from
`display.gpu`. This module only answers which units exist and what `auto`
would take, so the settings window offers the units that are there, and
restarts the kiosk when the choice changes: a running window cannot move to
another unit.

The vendor table and the rule for `auto` repeat the ones in webflags.py. The
kiosk runs on the system Python without the backend's packages, so the two
cannot share an import.
"""

from __future__ import annotations

import os
from pathlib import Path

from loguru import logger

from . import host

#: Maps a PCI vendor id to the name `display.gpu` uses for that maker.
VENDORS = {"0x10de": "nvidia", "0x1002": "amd", "0x8086": "intel"}
KIOSK_UNIT = "edge-kiosk.service"


def units(drm: Path = Path("/sys/class/drm")) -> list[str]:
    """The kinds of graphics unit with a render node, in node order."""
    found: list[str] = []
    for node in sorted(drm.glob("renderD*")):
        try:
            name = VENDORS.get((node / "device" / "vendor").read_text().strip())
        except OSError:
            continue
        if name and name not in found:
            found.append(name)
    return found


def auto_choice(present: list[str]) -> str | None:
    """What `auto` takes: off NVIDIA onto AMD or Intel when both are there."""
    if "nvidia" not in present:
        return None
    return next((name for name in ("amd", "intel") if name in present), None)


def restart_kiosk() -> None:
    """Restart the kiosk if it runs; it picks its unit only at start.

    `try-restart` leaves a stopped kiosk stopped. EDGE_KIOSK_RESTART=0 skips
    it, which tests and hand-started backends use so they never touch the
    window on the display.
    """
    if os.environ.get("EDGE_KIOSK_RESTART", "1") == "0":
        return
    try:
        result = host.run(["systemctl", "--user", "try-restart", KIOSK_UNIT], timeout=10.0)
    except Exception as exc:
        logger.warning(f"kiosk restart for the new graphics unit failed: {exc}")
        return
    if result.returncode != 0:
        logger.warning(f"kiosk restart for the new graphics unit: {result.stderr.strip()}")
