"""Closing the page shortcuts' portal session must not start the portal."""

from __future__ import annotations

import asyncio

from dbus_next import MessageFlag

from backend.shortcuts import PageShortcuts


class FakeBus:
    def __init__(self) -> None:
        self.sent = []
        self.disconnected = False

    async def call(self, message):
        self.sent.append(message)

    def disconnect(self) -> None:
        self.disconnected = True


async def nothing(_action: str) -> None:
    return None


def test_close_does_not_autostart_the_portal():
    shortcuts = PageShortcuts(on_action=nothing)
    bus = FakeBus()
    shortcuts.bus = bus
    shortcuts.session = "/org/freedesktop/portal/desktop/session/1_1/edge"
    asyncio.run(shortcuts._close())
    (close,) = bus.sent
    assert close.member == "Close"
    assert close.flags & MessageFlag.NO_AUTOSTART
    assert bus.disconnected
    assert shortcuts.bus is None
