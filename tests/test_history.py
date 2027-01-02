"""The reading history behind the sensor history widget."""

from __future__ import annotations

from fastapi.testclient import TestClient

from backend.history import MAX_POINTS, MINUTE, History, extract

SYSTEM = {
    "cpu": {"percent": 12.5, "freq_mhz": 3600.0, "count": 32},
    "ram": {"percent": 40.0, "used": 1, "total": 2},
    "swap": {"percent": 1.0},
    "network": {"rx_bytes_per_s": 1000.0, "tx_bytes_per_s": 50.0, "rx_total": 99},
}


def test_extract_picks_readings_and_skips_counters():
    ids = {m.id for m, _ in extract("system", SYSTEM)}
    assert ids == {
        "system:cpu", "system:cpu_freq", "system:ram", "system:swap",
        "system:net_rx", "system:net_tx",
    }
    gpu = {"cards": [{"id": "0000:01:00.0", "name": "RTX", "gpu_percent": 5, "temp_c": 50,
                      "power_w": None, "vram": {"percent": 10}, "clocks": {}}]}
    got = {m.id: (v, m.name) for m, v in extract("gpu", gpu)}
    assert got["gpu:0000:01:00.0:temp"] == (50.0, "RTX")
    # Missing or empty values are left out rather than plotted as zero.
    assert "gpu:0000:01:00.0:power" not in got
    assert extract("heartbeat", {"seq": 4, "uptime": 10}) == []
    assert extract("system", None) == []


def test_labels_come_from_the_locale_with_the_name_filled_in():
    (metric, _), *_ = extract("gpu", {"cards": [{"id": "x", "name": "RTX", "temp_c": 50}]})
    assert metric.label({"history.metric.gpu_temp": "{name}: Temperatur"}) == "RTX: Temperatur"
    # Without a translation the name still says what it is.
    assert metric.label({}) == "RTX"


def test_sensor_names_follow_the_language():
    reading = {"id": "corsairpsu@1:2", "display_chip": "PSU", "display_label": "Case", "temp_c": 46.0}
    metric = extract("sensors", {"available": True, "readings": [reading]})[0][0]
    assert metric.label({"history.metric.sensor": "{name}", "sensor.label.case": "Gehäuse"}) == "PSU Gehäuse"
    assert metric.label({}) == "PSU Case"


def test_short_window_keeps_samples_long_window_averages_minutes():
    history = History()
    start = 1_000_000 * MINUTE
    for second in range(0, 3 * 60 * 60, 1):
        history.record("system", {"cpu": {"percent": second % 60}}, start + second)
    now = start + 3 * 60 * 60

    short = history.query("system:cpu", 300, now)
    # One sample per two seconds, the first second of each pair.
    assert 140 <= len(short["points"]) <= 151
    assert short["unit"] == "%" and short["max"] == 100

    long = history.query("system:cpu", 6 * 60 * 60, now)
    values = [v for _, v in long["points"]]
    # Each minute averages 0..59, so every point sits at 29.5.
    assert len(values) <= MAX_POINTS
    assert all(abs(v - 29.5) < 1e-6 for v in values)


def test_unknown_reading_and_clamped_window():
    history = History()
    assert history.query("nope", 60, 0) is None
    history.record("system", SYSTEM, 100.0)
    assert history.query("system:cpu", 10, 100.0)["window"] == 60
    assert history.query("system:cpu", 10**9, 100.0)["window"] == 24 * 60 * 60


def test_api_serves_history_and_offers_it_as_widget_choices(tmp_path, monkeypatch):
    config = tmp_path / "config.yaml"
    config.write_text("default_language: en\nmodules: {}\npages: []\n", encoding="utf-8")
    monkeypatch.setenv("EDGE_CONFIG", str(config))
    from backend.main import create_app

    app = create_app(str(config))
    with TestClient(app) as client:
        app.state.hub.history.record("system", SYSTEM, 1000.0)

        missing = client.get("/api/history", params={"id": "system:nope"})
        assert missing.status_code == 404
        got = client.get("/api/history", params={"id": "system:cpu", "window": 300})
        assert got.status_code == 200
        assert got.json()["label"] == "CPU load"

        options = client.get("/api/widgets").json()["options"]["sensor_history"]
        metric = next(f for f in options if f["key"] == "metric")
        assert "system:cpu" in metric["options"]
        assert "CPU load (%)" in metric["option_labels"]
