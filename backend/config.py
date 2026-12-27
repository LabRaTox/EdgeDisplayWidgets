"""YAML configuration loader and Pydantic v2 schema."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from . import wallpapers

LogLevel = Literal["TRACE", "DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]


class ServerConfig(BaseModel):
    host: str = "127.0.0.1"
    port: int = Field(default=8765, ge=1, le=65535)


class LoggingConfig(BaseModel):
    """Logging settings.

    The YAML key ``json`` is preserved as an alias for the Python attribute
    ``as_json`` to avoid shadowing ``BaseModel.json``.
    """

    model_config = ConfigDict(populate_by_name=True)

    level: LogLevel = "INFO"
    as_json: bool = Field(default=False, alias="json")


#: A time of day as `HH:MM`, 24-hour clock.
CLOCK_TIME = r"^([01]\d|2[0-3]):[0-5]\d$"


class NightConfig(BaseModel):
    """A daily window in which the display is dimmed or dark.

    `start` after `end` runs over midnight: 23:00 to 07:00 is the night. A
    tap during the window brings the display back for `wake_minutes`.
    """

    enabled: bool = False
    start: str = Field(default="23:00", pattern=CLOCK_TIME)
    end: str = Field(default="07:00", pattern=CLOCK_TIME)
    #: Percent of normal brightness. 0 is black, and the kiosk then stops
    #: drawing the pages altogether.
    brightness: int = Field(default=0, ge=0, le=100)
    wake_minutes: int = Field(default=2, ge=1, le=60)


class DisplayConfig(BaseModel):
    """Protection against image retention on a panel that is always on.

    The Xeneon Edge does not answer DDC/CI, so its backlight cannot be set
    from the PC. Everything here happens in the kiosk window: the content is
    moved a few pixels now and then, and the night window lays black over it.
    """

    pixel_shift: bool = True
    #: Largest offset from the home position, in pixels, either way.
    pixel_shift_range: int = Field(default=3, ge=1, le=8)
    pixel_shift_minutes: int = Field(default=5, ge=1, le=120)
    night: NightConfig = Field(default_factory=NightConfig)
    #: The graphics unit the kiosk window renders on. `auto` moves it off an
    #: NVIDIA card onto an AMD or Intel unit next to it, where Chromium can
    #: decode video in hardware. Read when the kiosk starts.
    gpu: Literal["auto", "nvidia", "amd", "intel"] = "auto"
    #: How temperatures are shown everywhere on the display: `metric` in
    #: Celsius, `imperial` in Fahrenheit. Modules report Celsius regardless;
    #: the kiosk converts.
    units: Literal["metric", "imperial"] = "metric"
    #: Processor, graphics card, memory and sensors: `same` follows `units`,
    #: the others fix them in Celsius or Fahrenheit. Hardware limits are
    #: given in Celsius, so someone reading the weather in Fahrenheit may
    #: still want these in Celsius.
    system_units: Literal["same", "metric", "imperial"] = "same"


class AppearanceConfig(BaseModel):
    """The user's own choices that apply over whatever theme is picked."""

    #: Pictures behind the pages, one per page in turn, as names in the
    #: wallpapers folder (see `backend/wallpapers.py`). Empty: the theme's own.
    wallpapers: list[str] = Field(default_factory=list)
    #: How opaque a tile is, in percent. `None` keeps what the theme says.
    #: Only the alpha of the theme's `--card-bg` changes, not its colour.
    tile_opacity: int | None = Field(default=None, ge=0, le=100)

    @field_validator("wallpapers")
    @classmethod
    def _known_names(cls, value: list[str]) -> list[str]:
        bad = [name for name in value if not wallpapers.SAFE_NAME.match(name)]
        if bad:
            raise ValueError(f"not a wallpaper name: {bad[0]!r}")
        return value


class ModuleConfig(BaseModel):
    """Per-module config block.

    Modules may declare arbitrary additional keys (forwarded as-is via
    ``extra = "allow"``). The Hub passes the dumped dict to the Module
    constructor so each module can pick out what it needs.
    """

    model_config = ConfigDict(extra="allow")

    enabled: bool = True
    interval: float | None = Field(default=None, gt=0)


class WidgetPlacement(BaseModel):
    """One widget instance on a page.

    Two equivalent placement formats are supported:
      • ``area``: a name referencing ``grid.areas`` (legacy CSS-Grid template).
      • ``col`` + ``row`` (+ ``colspan`` + ``rowspan``): direct grid coords,
        1-indexed.

    When ``area`` is set, the page's validator derives col/row/spans from the
    grid template, so consumers can always rely on the numeric fields.
    """

    model_config = ConfigDict(extra="allow")

    id: str
    area: str | None = None
    col: int = Field(default=1, ge=1)
    row: int = Field(default=1, ge=1)
    colspan: int = Field(default=1, ge=1)
    rowspan: int = Field(default=1, ge=1)
    variant: str | None = None
    options: dict[str, Any] = Field(default_factory=dict)


class GridDef(BaseModel):
    columns: str = "1fr"
    rows: str = "1fr"
    areas: list[str] = Field(default_factory=list)


def _compute_area_rects(areas: list[str]) -> dict[str, dict[str, int]]:
    """Return the bounding rectangle (1-indexed) for every named area.

    The format comes from CSS-Grid, where a named area has to form a rectangle.
    That is not enforced again here: a layout that breaks the rule places its
    widgets by the bounding box, which is odd but not fatal, and the layout
    editor writes coordinates rather than areas anyway.
    """
    positions: dict[str, dict[str, int]] = {}
    for r, row_str in enumerate(areas):
        for c, name in enumerate(row_str.split()):
            if not name or name == ".":
                continue
            if name not in positions:
                positions[name] = {"min_r": r, "max_r": r, "min_c": c, "max_c": c}
            else:
                p = positions[name]
                p["min_r"] = min(p["min_r"], r)
                p["max_r"] = max(p["max_r"], r)
                p["min_c"] = min(p["min_c"], c)
                p["max_c"] = max(p["max_c"], c)
    return {
        name: {
            "col": p["min_c"] + 1,
            "row": p["min_r"] + 1,
            "colspan": p["max_c"] - p["min_c"] + 1,
            "rowspan": p["max_r"] - p["min_r"] + 1,
        }
        for name, p in positions.items()
    }


class PageConfig(BaseModel):
    id: str
    title: str = ""
    grid: GridDef
    widgets: list[WidgetPlacement] = Field(default_factory=list)

    @model_validator(mode="after")
    def _resolve_widget_placements(self) -> PageConfig:
        # If a grid.areas template is provided, derive col/row from named
        # areas for any widget that uses the legacy ``area`` field. Once
        # this runs every widget has well-defined numeric placements.
        if self.grid.areas:
            rects = _compute_area_rects(self.grid.areas)
            for w in self.widgets:
                if w.area:
                    if w.area not in rects:
                        raise ValueError(
                            f"page '{self.id}': widget '{w.id}' references "
                            f"undefined area '{w.area}' (known: {sorted(rects)})"
                        )
                    rect = rects[w.area]
                    w.col = rect["col"]
                    w.row = rect["row"]
                    w.colspan = rect["colspan"]
                    w.rowspan = rect["rowspan"]
        return self


class AppConfig(BaseModel):
    server: ServerConfig = Field(default_factory=ServerConfig)
    logging: LoggingConfig = Field(default_factory=LoggingConfig)
    default_theme: str = "cyberpunk"
    # Interface language of the kiosk. "auto" takes it from `LANG`. It lives in
    # the config rather than in the kiosk's own storage because the settings
    # window is a separate application: it cannot write anything the kiosk
    # keeps to itself, so what the window may change has to be server-side.
    default_language: str = "auto"
    #: Ask GitHub twice a day for a new version. It is only offered; nothing
    #: is installed without a click.
    update_check: bool = True
    display: DisplayConfig = Field(default_factory=DisplayConfig)
    appearance: AppearanceConfig = Field(default_factory=AppearanceConfig)
    modules: dict[str, ModuleConfig] = Field(default_factory=dict)
    pages: list[PageConfig] = Field(default_factory=list)

    @model_validator(mode="before")
    @classmethod
    def _rename_nvidia_to_gpu(cls, data: Any) -> Any:
        """`nvidia` became `gpu`, which reads AMD cards as well.

        A config written before keeps working: its `nvidia` block is taken
        over as `gpu`, and the next save writes it under the new name. When
        both are there, `gpu` wins and the old block is dropped.
        """
        if isinstance(data, dict) and isinstance(data.get("modules"), dict):
            modules = dict(data["modules"])
            old = modules.pop("nvidia", None)
            if old is not None and "gpu" not in modules:
                block = dict(old) if isinstance(old, dict) else {}
                # `device_index` counted NVML devices; the tile now picks a
                # card by its PCI address instead.
                block.pop("device_index", None)
                modules["gpu"] = block
            data = {**data, "modules": modules}
        return data

    @model_validator(mode="before")
    @classmethod
    def _units_from_weather(cls, data: Any) -> Any:
        """The weather module had its own `units`; the display has them now.

        A config that set Fahrenheit there keeps it: when the display block
        names no unit, the weather module's choice is taken over. The old
        key is dropped either way, so it does not linger in the file.
        """
        if not isinstance(data, dict) or not isinstance(data.get("modules"), dict):
            return data
        weather = data["modules"].get("weather")
        if not isinstance(weather, dict) or "units" not in weather:
            return data
        weather = dict(weather)
        old = str(weather.pop("units") or "").lower()
        display = dict(data.get("display") or {}) if isinstance(data.get("display") or {}, dict) else {}
        if "units" not in display and old == "imperial":
            display["units"] = "imperial"
        return {**data, "display": display, "modules": {**data["modules"], "weather": weather}}

    @model_validator(mode="after")
    def _check_unique_page_ids(self) -> AppConfig:
        ids = [p.id for p in self.pages]
        if len(ids) != len(set(ids)):
            raise ValueError("page ids must be unique")
        return self


def load_config(path: str | Path) -> AppConfig:
    """Load and validate the YAML config file."""
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(f"config file not found: {path}")
    with path.open("r", encoding="utf-8") as fh:
        raw = yaml.safe_load(fh) or {}
    if not isinstance(raw, dict):
        raise ValueError(f"config root must be a mapping, got {type(raw).__name__}")
    return AppConfig.model_validate(raw)
