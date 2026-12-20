"""Burn-in protection in the kiosk: the night window and the pixel shift."""

from __future__ import annotations

import itertools
import sys
from datetime import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "shell" / "qml_kiosk"))

from display import DEFAULTS, night_active, settings, shift_offsets  # noqa: E402

from backend.config import AppConfig  # noqa: E402


@pytest.mark.parametrize(
    ("now", "expected"),
    [
        (time(22, 59), False),
        (time(23, 0), True),
        (time(0, 0), True),
        (time(6, 59), True),
        (time(7, 0), False),
        (time(12, 0), False),
    ],
)
def test_night_over_midnight(now, expected):
    assert night_active(now, "23:00", "07:00") is expected


def test_night_within_one_day_and_empty_window():
    assert night_active(time(13, 30), "13:00", "14:00")
    assert not night_active(time(14, 0), "13:00", "14:00")
    # Start equal to end is no window at all rather than the whole day.
    assert not night_active(time(3, 0), "22:00", "22:00")


def test_shift_visits_every_offset_once_and_steps_one_pixel():
    walk = shift_offsets(2)
    assert walk[0] == (0, 0)
    assert len(walk) == 25
    assert set(walk) == {(x, y) for x in range(-2, 3) for y in range(-2, 3)}
    # Within a lap every move is to a neighbouring pixel, so nothing jumps
    # visibly; only the step from the last back to the first is longer.
    lap = walk[walk.index((-2, -2)):] + walk[: walk.index((-2, -2))]
    for (x1, y1), (x2, y2) in itertools.pairwise(lap):
        assert abs(x1 - x2) + abs(y1 - y2) == 1


def test_settings_fill_defaults_and_survive_typos():
    assert settings(None) == DEFAULTS
    got = settings({
        "pixel_shift": False,
        "pixel_shift_range": 99,
        "pixel_shift_minutes": "soon",
        "night": {"enabled": True, "start": "25:00", "end": "06:30", "brightness": -5},
    })
    assert got["pixel_shift"] is False
    assert got["pixel_shift_range"] == 8
    assert got["pixel_shift_minutes"] == DEFAULTS["pixel_shift_minutes"]
    assert got["night"] == {
        "enabled": True,
        "start": "23:00",
        "end": "06:30",
        "brightness": 0,
        "wake_minutes": 2,
    }


def test_backend_and_kiosk_agree_on_the_defaults():
    # The kiosk reads the YAML without the backend's models, so both keep
    # their own defaults. They have to be the same.
    assert AppConfig().display.model_dump() == DEFAULTS


def test_backend_rejects_a_time_that_is_not_one():
    with pytest.raises(ValueError):
        AppConfig.model_validate({"display": {"night": {"start": "7 Uhr"}}})


def test_units_take_only_known_values():
    assert settings({"units": "imperial"})["units"] == "imperial"
    assert settings({"units": "kelvin"})["units"] == "metric"


def test_system_units_follow_unless_set_apart():
    assert DEFAULTS["system_units"] == "same"
    assert settings(None)["system_units"] == "same"
    assert settings({"system_units": "metric"})["system_units"] == "metric"
    assert settings({"system_units": "imperial"})["system_units"] == "imperial"
    assert settings({"system_units": "kelvin"})["system_units"] == "same"
    assert AppConfig.model_validate({}).display.system_units == "same"
    with pytest.raises(ValueError):
        AppConfig.model_validate({"display": {"system_units": "kelvin"}})


def test_units_set_on_the_weather_module_still_count():
    # Before the switch under System, the weather module had its own `units`.
    assert settings(None, {"units": "imperial"})["units"] == "imperial"
    assert settings({"units": "metric"}, {"units": "imperial"})["units"] == "metric"
    cfg = AppConfig.model_validate({"modules": {"weather": {"units": "imperial", "name": "Dover"}}})
    assert cfg.display.units == "imperial"
    assert "units" not in cfg.modules["weather"].model_dump()
    assert cfg.modules["weather"].model_dump()["name"] == "Dover"
    kept = AppConfig.model_validate({
        "display": {"units": "metric"},
        "modules": {"weather": {"units": "imperial"}},
    })
    assert kept.display.units == "metric"
