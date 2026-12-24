"""Turning the Edge's pages from outside: API, command line, shortcuts, kiosk."""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "shell" / "qml_kiosk"))

from navigation import start_page, target  # noqa: E402

from backend import shortcuts  # noqa: E402


@pytest.mark.parametrize(
    ("action", "current", "count", "index", "expected"),
    [
        ("next", 0, 3, None, 1),
        ("next", 2, 3, None, 0),          # wraps around
        ("previous", 0, 3, None, 2),
        ("first", 2, 3, None, 0),
        ("show", 0, 3, 2, 2),
        ("show", 0, 3, 3, None),          # no such page
        ("show", 0, 3, None, None),
        ("show", 0, 3, True, None),       # a bool is not a page number
        ("next", 5, 3, None, 0),          # a stale index after pages were removed
        ("next", 0, 0, None, None),
        ("jump", 0, 3, None, None),
    ],
)
def test_target(action, current, count, index, expected):
    assert target(action, current, count, index) == expected


def test_start_page_follows_the_id():
    pages = [{"id": "home"}, {"id": "media"}, {"id": ""}]
    assert start_page(pages, "media") == 1
    assert start_page(pages[::-1], "media") == 1
    assert start_page([pages[1], pages[0]], "media") == 0   # moved to the front
    assert start_page(pages, "deleted") == 0
    assert start_page(pages, None) == 0
    assert start_page(pages, "") == 0
    assert start_page([], "home") == 0


@pytest.fixture
def app(tmp_path: Path):
    config = tmp_path / "config.yaml"
    config.write_text("default_language: en\nmodules: {}\npages: []\n", encoding="utf-8")
    from backend.main import create_app

    return create_app(str(config))


def _page_frame(ws) -> dict:
    for _ in range(20):
        frame = ws.receive_json()
        if frame.get("event") == "page":
            return frame
    raise AssertionError("no page frame")


def test_api_sends_a_page_frame_to_the_kiosk(app):
    with TestClient(app) as client, client.websocket_connect("/ws") as ws:
        assert client.post("/api/kiosk/page", json={"action": "next"}).json() == {"ok": True}
        frame = _page_frame(ws)
        assert frame["action"] == "next" and frame["index"] is None

        assert client.post("/api/kiosk/page", json={"action": "show", "index": 2}).status_code == 200
        assert _page_frame(ws)["index"] == 2


def test_api_refuses_unknown_actions_and_missing_index(app):
    with TestClient(app) as client:
        assert client.post("/api/kiosk/page", json={"action": "jump"}).status_code == 422
        assert client.post("/api/kiosk/page", json={"action": "show"}).status_code == 422
        assert client.post("/api/kiosk/page", json={"action": "show", "index": -1}).status_code == 422


def test_page_command_counts_pages_from_one(monkeypatch):
    import httpx

    from backend.main import page_command

    sent = []

    def post(url, json, timeout):
        sent.append((url, json))
        return httpx.Response(200, json={"ok": True})

    monkeypatch.setattr(httpx, "post", post)
    assert page_command(["next"], 8765) == 0
    assert page_command(["3"], 8765) == 0
    assert sent == [
        ("http://127.0.0.1:8765/api/kiosk/page", {"action": "next"}),
        ("http://127.0.0.1:8765/api/kiosk/page", {"action": "show", "index": 2}),
    ]
    assert page_command(["0"], 8765) == 2
    assert page_command([], 8765) == 2
    assert len(sent) == 2


def test_shortcut_request_path_and_list():
    assert shortcuts.request_path(":1.234", "tok") == "/org/freedesktop/portal/desktop/request/1_234/tok"
    listed = shortcuts.shortcut_list("de")
    assert [entry[0] for entry in listed] == ["next-page", "previous-page", "first-page"]
    assert listed[0][1]["description"].value == "Edge Dash: nächste Seite"
    assert listed[0][1]["preferred_trigger"].value == "CTRL+ALT+Page_Down"
    assert shortcuts.resolve_language("fr") == "en"


def test_activated_signal_turns_the_page_for_our_session_only():
    from dbus_next import Message, MessageType

    fired = []

    async def on_action(action):
        fired.append(action)

    async def go():
        keys = shortcuts.PageShortcuts(on_action)
        keys.session = "/org/freedesktop/portal/desktop/session/1_2/s"

        def activated(session, shortcut_id):
            return Message(message_type=MessageType.SIGNAL, path=shortcuts.PORTAL_PATH,
                           interface=shortcuts.SHORTCUTS, member="Activated",
                           signature="osta{sv}", body=[session, shortcut_id, 0, {}])

        keys._on_message(activated(keys.session, "previous-page"))
        keys._on_message(activated("/org/freedesktop/portal/desktop/session/other", "next-page"))
        keys._on_message(activated(keys.session, "unknown"))
        await asyncio.sleep(0)
        await asyncio.sleep(0)

    asyncio.run(go())
    assert fired == ["previous"]
