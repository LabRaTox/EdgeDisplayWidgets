"""A desktop notification that can be clicked.

Through ``org.freedesktop.Notifications``, which every desktop offers.
Without it nothing happens: whatever is said here, the settings window says
as well.
"""

from __future__ import annotations

import asyncio
import contextlib
import os
from collections.abc import Callable

from dbus_next import BusType, Message, MessageType
from dbus_next.aio import MessageBus
from loguru import logger

NAME = "org.freedesktop.Notifications"
PATH = "/org/freedesktop/Notifications"

#: How long a click is waited for. After that the notification is at most in
#: the history, and a click there does nothing.
WAIT_S = 600


async def notify(title: str, body: str, action: str, on_click: Callable[[], None]) -> bool:
    """Show the notification and wait until it is clicked or gone."""
    if not os.environ.get("DBUS_SESSION_BUS_ADDRESS"):
        return False
    try:
        bus = await MessageBus(bus_type=BusType.SESSION).connect()
    except Exception as exc:
        logger.info(f"no session bus for notifications: {exc}")
        return False

    done = asyncio.Event()
    shown: list[int] = []

    def on_message(message: Message) -> None:
        if message.message_type is not MessageType.SIGNAL or message.interface != NAME:
            return
        if not shown or not message.body or message.body[0] != shown[0]:
            return
        if message.member == "ActionInvoked":
            on_click()
        if message.member in ("ActionInvoked", "NotificationClosed"):
            done.set()

    try:
        bus.add_message_handler(on_message)
        await bus.call(Message(
            destination="org.freedesktop.DBus", path="/org/freedesktop/DBus",
            interface="org.freedesktop.DBus", member="AddMatch", signature="s",
            body=[f"type='signal',interface='{NAME}',path='{PATH}'"],
        ))
        reply = await bus.call(Message(
            destination=NAME, path=PATH, interface=NAME, member="Notify",
            signature="susssasa{sv}i",
            # The action named "default" is a click on the notification itself.
            body=["Edge Dash", 0, "edgedash", title, body,
                  ["default", action, "open", action], {}, -1],
        ))
        if reply is None or reply.message_type is MessageType.ERROR:
            logger.info(f"notification refused: {reply.body if reply else 'no answer'}")
            return False
        shown.append(reply.body[0])
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(done.wait(), WAIT_S)
        return True
    finally:
        bus.disconnect()
