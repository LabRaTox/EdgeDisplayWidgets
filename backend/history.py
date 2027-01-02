"""The recent past of every number the modules report, for the history widget.

The hub hands each module payload to `History.record`, which picks out the
readings worth a graph (`extract`) and keeps them in two tiers:

- recent: every sample, at most one per `RECENT_STEP` seconds, for
  `RECENT_SPAN` seconds. Short windows are drawn from this.
- minutes: one average per minute for `MINUTE_SPAN` seconds (24 hours).
  Long windows are drawn from this.

Nothing is written to disk: a restarted backend starts with an empty graph.
That keeps the store a few hundred kilobytes in memory and free of any file
to clean up, at the price of a graph that fills again from scratch.
"""

from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass, field
from typing import Any

from .modules.sensors import label_in

RECENT_STEP = 2.0
RECENT_SPAN = 15 * 60
MINUTE = 60.0
MINUTE_SPAN = 24 * 60 * 60
#: A window is drawn with at most this many points, however long it is.
MAX_POINTS = 300


@dataclass
class Metric:
    """What a reading is: how to label it, and in which unit.

    The label is a text key, `history.metric.<kind>` in the locale files,
    with `{name}` standing for `name`: the card or the sensor it belongs to.
    Both windows translate it, so a reading reads "CPU-Last" on a German
    display and "CPU load" on an English one.
    """

    id: str
    kind: str
    unit: str
    #: Where its scale ends when it has a natural one, such as 100 for a
    #: percentage. None lets the widget scale to the data.
    max: float | None = None
    name: str = ""
    #: The sensor on that chip, translated on its own where it is a word.
    sensor: str = ""

    @property
    def label_key(self) -> str:
        return f"history.metric.{self.kind}"

    def label(self, strings: dict[str, str]) -> str:
        text = strings.get(self.label_key) or ("{name}" if self.name or self.sensor else self.kind)
        name = f"{self.name} {label_in(strings, self.sensor)}".strip() if self.sensor else self.name
        return text.replace("{name}", name)


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    number = float(value)
    return number if math.isfinite(number) else None


def extract(module: str, data: Any) -> list[tuple[Metric, float]]:
    """The readings in one module payload that make sense as a graph.

    Only the built-in monitoring modules are read, each by what it is known to
    report. A generic walk over every number would offer sequence counters,
    timestamps and byte totals as "sensors", which nobody wants to plot.
    """
    if not isinstance(data, dict):
        return []
    out: list[tuple[Metric, float]] = []

    def add(metric: Metric, value: Any) -> None:
        number = _number(value)
        if number is not None:
            out.append((metric, number))

    if module == "system":
        cpu = data.get("cpu") or {}
        ram = data.get("ram") or {}
        swap = data.get("swap") or {}
        net = data.get("network") or {}
        add(Metric("system:cpu", "cpu", "%", 100), cpu.get("percent"))
        add(Metric("system:cpu_freq", "cpu_freq", "MHz"), cpu.get("freq_mhz"))
        add(Metric("system:ram", "ram", "%", 100), ram.get("percent"))
        add(Metric("system:swap", "swap", "%", 100), swap.get("percent"))
        add(Metric("system:net_rx", "net_rx", "B/s"), net.get("rx_bytes_per_s"))
        add(Metric("system:net_tx", "net_tx", "B/s"), net.get("tx_bytes_per_s"))
    elif module == "gpu":
        for card in data.get("cards") or []:
            if not isinstance(card, dict) or not card.get("id"):
                continue
            key, name = f"gpu:{card['id']}", str(card.get("name") or card["id"])
            vram = card.get("vram") or {}
            clocks = card.get("clocks") or {}
            add(Metric(f"{key}:load", "gpu_load", "%", 100, name), card.get("gpu_percent"))
            add(Metric(f"{key}:temp", "gpu_temp", "°C", None, name), card.get("temp_c"))
            add(Metric(f"{key}:power", "gpu_power", "W", None, name), card.get("power_w"))
            add(Metric(f"{key}:fan", "gpu_fan", "%", 100, name), card.get("fan_percent"))
            add(Metric(f"{key}:vram", "gpu_vram", "%", 100, name), vram.get("percent"))
            add(Metric(f"{key}:clock", "gpu_clock", "MHz", None, name), clocks.get("graphics_mhz"))
    elif module == "sensors":
        for reading in data.get("readings") or []:
            if not isinstance(reading, dict) or not reading.get("id"):
                continue
            chip, sensor = str(reading.get("display_chip") or ""), str(reading.get("display_label") or "")
            name = chip if chip or sensor else str(reading["id"])
            add(Metric(f"sensors:{reading['id']}", "sensor", "°C", None, name, sensor), reading.get("temp_c"))
    elif module == "weather":
        current = data.get("current") or {}
        add(Metric("weather:temperature", "outside_temp", "°C"), current.get("temperature"))
        add(Metric("weather:humidity", "outside_humidity", "%", 100), current.get("humidity"))
    return out


@dataclass
class _Series:
    metric: Metric
    recent: deque[tuple[float, float]] = field(default_factory=lambda: deque(maxlen=int(RECENT_SPAN / RECENT_STEP) + 2))
    minutes: deque[tuple[float, float]] = field(default_factory=lambda: deque(maxlen=int(MINUTE_SPAN / MINUTE) + 2))
    #: The minute being collected: its start, the sum and count so far.
    bucket: float = 0.0
    total: float = 0.0
    count: int = 0

    def add(self, ts: float, value: float) -> None:
        if not self.recent or ts - self.recent[-1][0] >= RECENT_STEP:
            self.recent.append((ts, value))
        start = ts - ts % MINUTE
        if self.count and start != self.bucket:
            self.minutes.append((self.bucket + MINUTE / 2, self.total / self.count))
            self.total, self.count = 0.0, 0
        self.bucket = start
        self.total += value
        self.count += 1

    def window(self, now: float, seconds: float) -> list[tuple[float, float]]:
        since = now - seconds
        if seconds <= RECENT_SPAN:
            points = [p for p in self.recent if p[0] >= since]
        else:
            points = [p for p in self.minutes if p[0] >= since]
            if self.count:
                points.append((self.bucket + MINUTE / 2, self.total / self.count))
        return _thin(points, MAX_POINTS)


def _thin(points: list[tuple[float, float]], limit: int) -> list[tuple[float, float]]:
    """At most `limit` points, each the average of its share of the input."""
    if len(points) <= limit:
        return points
    out = []
    size = len(points) / limit
    for i in range(limit):
        chunk = points[int(i * size): int((i + 1) * size)] or [points[min(len(points) - 1, int(i * size))]]
        out.append((
            sum(p[0] for p in chunk) / len(chunk),
            sum(p[1] for p in chunk) / len(chunk),
        ))
    return out


class History:
    """Every graphable reading, kept for a day. One per hub."""

    def __init__(self) -> None:
        self._series: dict[str, _Series] = {}

    def record(self, module: str, data: Any, ts: float) -> None:
        for metric, value in extract(module, data):
            series = self._series.get(metric.id)
            if series is None:
                series = self._series[metric.id] = _Series(metric)
            else:
                # A card can be renamed by a driver update; keep the newest.
                series.metric = metric
            series.add(ts, value)

    def metrics(self) -> list[Metric]:
        """Every reading seen so far, in a stable order."""
        return [s.metric for s in sorted(self._series.values(), key=lambda s: s.metric.id)]

    def query(
        self, metric_id: str, seconds: float, now: float, strings: dict[str, str] | None = None
    ) -> dict[str, Any] | None:
        series = self._series.get(metric_id)
        if series is None:
            return None
        seconds = max(60.0, min(float(MINUTE_SPAN), float(seconds)))
        points = series.window(now, seconds)
        m = series.metric
        return {
            "id": m.id,
            "label": m.label(strings or {}),
            "unit": m.unit,
            "max": m.max,
            "window": seconds,
            "now": now,
            "points": [[round(t, 1), round(v, 3)] for t, v in points],
        }
