"""Protection against image retention: pixel shift and the night window.

Pure functions, no Qt, so the tests run them directly. The bridge reads the
`display` block of the config through `settings()` and asks `night_active()`
and `shift_offsets()` what to show; the window only applies the answers.

The panel keeps its backlight as it is: the Xeneon Edge does not answer
DDC/CI. Dimming is black laid over the content, and "off" is black with the
pages no longer drawn.
"""

from __future__ import annotations

import re
from datetime import time

_CLOCK = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")

DEFAULTS: dict = {
    "pixel_shift": True,
    "pixel_shift_range": 3,
    "pixel_shift_minutes": 5,
    "night": {
        "enabled": False,
        "start": "23:00",
        "end": "07:00",
        "brightness": 0,
        "wake_minutes": 2,
    },
    "gpu": "auto",
    "units": "metric",
    "system_units": "same",
}
#: Values of `gpu`; see webflags.choose_gpu.
GPUS = ("auto", "nvidia", "amd", "intel")
#: Values of `units`; Fahrenheit is `imperial`.
UNITS = ("metric", "imperial")
#: Values of `system_units`: `same` follows `units`.
SYSTEM_UNITS = ("same", "metric", "imperial")


def _clock(value: object, fallback: str) -> str:
    text = str(value or "")
    return text if _CLOCK.match(text) else fallback


def _int(value: object, fallback: int, low: int, high: int) -> int:
    try:
        number = int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return fallback
    return max(low, min(high, number))


def settings(raw: object, weather: object = None) -> dict:
    """The `display` block with defaults filled in and values kept in range.

    The kiosk reads the YAML itself, without the backend's validation, so a
    hand-edited file with a typo falls back to the default for that one value
    instead of stopping the window.

    `weather` is the weather module's block. Its `units` came before the one
    in the display block and still counts while the display block names none,
    as the backend does until its next save moves it over.
    """
    block = raw if isinstance(raw, dict) else {}
    if "units" not in block and isinstance(weather, dict) and weather.get("units") == "imperial":
        block = {**block, "units": "imperial"}
    night = block.get("night") if isinstance(block.get("night"), dict) else {}
    d = DEFAULTS
    n = d["night"]
    return {
        "pixel_shift": bool(block.get("pixel_shift", d["pixel_shift"])),
        "pixel_shift_range": _int(block.get("pixel_shift_range"), d["pixel_shift_range"], 1, 8),
        "pixel_shift_minutes": _int(block.get("pixel_shift_minutes"), d["pixel_shift_minutes"], 1, 120),
        "night": {
            "enabled": bool(night.get("enabled", n["enabled"])),
            "start": _clock(night.get("start"), n["start"]),
            "end": _clock(night.get("end"), n["end"]),
            "brightness": _int(night.get("brightness"), n["brightness"], 0, 100),
            "wake_minutes": _int(night.get("wake_minutes"), n["wake_minutes"], 1, 60),
        },
        "gpu": block.get("gpu") if block.get("gpu") in GPUS else d["gpu"],
        "units": block.get("units") if block.get("units") in UNITS else d["units"],
        "system_units": (block.get("system_units") if block.get("system_units") in SYSTEM_UNITS
                         else d["system_units"]),
    }


def _parse(clock: str) -> time:
    hours, minutes = clock.split(":")
    return time(int(hours), int(minutes))


def night_active(now: time, start: str, end: str) -> bool:
    """Whether `now` falls in the window from `start` to `end`.

    The start minute counts, the end minute does not. A start after the end
    runs over midnight. Start equal to end is an empty window, not a whole
    day: a window that never ends is better switched off.
    """
    begin, finish = _parse(start), _parse(end)
    if begin == finish:
        return False
    if begin < finish:
        return begin <= now < finish
    return now >= begin or now < finish


def shift_offsets(reach: int) -> list[tuple[int, int]]:
    """Every position the content takes in turn, starting at home.

    A square of side `2 * reach + 1` walked row by row, the direction turning
    on every row, so a step moves one pixel apart from the jump at the end
    of a lap. Each position is held for the same time, so every pixel spends
    the same share of the day at every offset.
    """
    reach = max(0, int(reach))
    span = range(-reach, reach + 1)
    walk: list[tuple[int, int]] = []
    for i, y in enumerate(span):
        xs = list(span) if i % 2 == 0 else list(reversed(span))
        walk.extend((x, y) for x in xs)
    # Start the lap at the home position.
    home = walk.index((0, 0))
    return walk[home:] + walk[:home]
