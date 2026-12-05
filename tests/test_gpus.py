"""The graphics units the settings window offers, and the kiosk restart on a change."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend import gpus


def _drm(tmp_path: Path, cards: list[tuple[str, str]]) -> Path:
    for i, (name, vendor) in enumerate(cards):
        device = tmp_path / "devices" / f"0000:0{i}:00.0"
        device.mkdir(parents=True)
        (device / "vendor").write_text(vendor + "\n")
        node = tmp_path / "drm" / name
        node.mkdir(parents=True)
        (node / "device").symlink_to(device)
    return tmp_path / "drm"


def test_units_and_auto(tmp_path):
    drm = _drm(tmp_path, [("renderD128", "0x10de"), ("renderD129", "0x1002")])
    assert gpus.units(drm) == ["nvidia", "amd"]
    assert gpus.auto_choice(["nvidia", "amd"]) == "amd"
    assert gpus.auto_choice(["nvidia", "intel"]) == "intel"
    assert gpus.auto_choice(["nvidia"]) is None
    assert gpus.auto_choice(["amd"]) is None


@pytest.fixture
def client(tmp_path, monkeypatch):
    config = tmp_path / "config.yaml"
    config.write_text("server: {port: 8799}\n")
    monkeypatch.setenv("EDGE_CONFIG", str(config))
    from backend import main

    monkeypatch.setattr(main, "LOCAL_CONFIG", config)
    restarts: list[int] = []
    monkeypatch.setattr(gpus, "restart_kiosk", lambda: restarts.append(1))
    with TestClient(main.create_app()) as test_client:
        yield test_client, restarts


def test_changing_the_unit_restarts_the_kiosk_once(client):
    test_client, restarts = client
    assert test_client.get("/api/settings").json()["display"]["gpu"] == "auto"
    test_client.post("/api/settings", json={"display": {"gpu": "nvidia"}}).raise_for_status()
    assert restarts == [1]
    # Saving something else leaves the window alone.
    test_client.post("/api/settings", json={"display": {"pixel_shift": False}}).raise_for_status()
    assert restarts == [1]
    assert test_client.post("/api/settings", json={"display": {"gpu": "voodoo"}}).status_code == 400


def test_endpoint_lists_units(client, monkeypatch):
    test_client, _ = client
    monkeypatch.setattr(gpus, "units", lambda: ["nvidia", "amd"])
    assert test_client.get("/api/system/gpus").json() == {"units": ["nvidia", "amd"], "auto": "amd"}
