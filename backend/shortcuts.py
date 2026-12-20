"""Global shortcuts that turn the Edge's pages, through the desktop portal.

The XDG desktop portal's GlobalShortcuts interface lets a program ask for
system-wide keys without grabbing the keyboard: the desktop asks the user
once which keys to use, shows them in its own shortcut settings, and sends
`Activated` when one is pressed, whichever window has the focus. KDE Plasma
6, GNOME 48 and Hyprland implement it.

The backend runs outside a sandbox, so the portal does not know which
program it is talking to. `org.freedesktop.host.portal.Registry.Register`
tells it: the id is the name of the .desktop file (`edge-dashboard`), under
which the keys appear in the desktop's settings.

Without a portal, or with one that lacks GlobalShortcuts, nothing happens;
`edge-dashboard page next` bound to a key by hand does the same job.
"""

from __future__ import annotations

import asyncio
import contextlib
import os
import secrets
from collections.abc import Awaitable, Callable
from typing import Any

from dbus_next import BusType, Message, MessageFlag, MessageType, Variant
from dbus_next.aio import MessageBus
from loguru import logger

PORTAL = "org.freedesktop.portal.Desktop"
PORTAL_PATH = "/org/freedesktop/portal/desktop"
SHORTCUTS = "org.freedesktop.portal.GlobalShortcuts"
REQUEST = "org.freedesktop.portal.Request"
SESSION = "org.freedesktop.portal.Session"
REGISTRY = "org.freedesktop.host.portal.Registry"
APP_ID = "edge-dashboard"

#: Shortcut id, the page action it sends, the keys suggested on first use.
#: Ctrl+Alt with the page keys: free on a default Plasma, where Meta+Alt
#: with the arrows already switches windows.
BINDINGS = (
    ("next-page", "next", "CTRL+ALT+Page_Down"),
    ("previous-page", "previous", "CTRL+ALT+Page_Up"),
    ("first-page", "first", "CTRL+ALT+Home"),
)

DESCRIPTIONS = {
    "de": {
        "next-page": "Edge Dash: nächste Seite",
        "previous-page": "Edge Dash: vorige Seite",
        "first-page": "Edge Dash: erste Seite",
    },
    "en": {
        "next-page": "Edge Dash: next page",
        "previous-page": "Edge Dash: previous page",
        "first-page": "Edge Dash: first page",
    },
}


def resolve_language(language: str) -> str:
    """`auto` follows the session's locale, as the tray does."""
    if language in DESCRIPTIONS:
        return language
    if language == "auto":
        for variable in ("LC_ALL", "LC_MESSAGES", "LANG"):
            value = os.environ.get(variable, "")[:2].lower()
            if value:
                return value if value in DESCRIPTIONS else "en"
    return "en"


def request_path(unique_name: str, token: str) -> str:
    """Where the portal puts the Request object for a call with this token.

    Known before the call, so the answer cannot arrive before we listen.
    """
    sender = unique_name.lstrip(":").replace(".", "_")
    return f"{PORTAL_PATH}/request/{sender}/{token}"


def shortcut_list(language: str) -> list[list[Any]]:
    texts = DESCRIPTIONS[resolve_language(language)]
    return [
        [shortcut_id, {"description": Variant("s", texts[shortcut_id]),
                       "preferred_trigger": Variant("s", trigger)}]
        for shortcut_id, _action, trigger in BINDINGS
    ]


ACTIONS = {shortcut_id: action for shortcut_id, action, _trigger in BINDINGS}


class PageShortcuts:
    """Registers the page keys and calls `on_action("next")` and so on."""

    def __init__(self, on_action: Callable[[str], Awaitable[None]], language: str = "en") -> None:
        self.on_action = on_action
        self.language = language
        self.bus: MessageBus | None = None
        self.session = ""
        #: The future waiting for each Request object's Response signal, by request path.
        self._waiting: dict[str, asyncio.Future] = {}
        self._task: asyncio.Task | None = None
        self._pending: set[asyncio.Task] = set()
        #: The keys the desktop settled on, for the log and the API.
        self.triggers: dict[str, str] = {}

    async def start(self) -> None:
        """Begin in the background: binding may wait for the user's answer."""
        if not os.environ.get("DBUS_SESSION_BUS_ADDRESS"):
            logger.info("no session bus, page shortcuts skipped")
            return
        self._task = asyncio.get_running_loop().create_task(self._run())

    async def _run(self) -> None:
        try:
            await self._bind()
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.info(f"page shortcuts unavailable: {exc}")
            await self._close()

    async def _call(self, interface: str, member: str, signature: str, body: list[Any],
                    path: str = PORTAL_PATH, destination: str = PORTAL) -> list[Any]:
        assert self.bus is not None
        reply = await self.bus.call(Message(destination=destination, path=path, interface=interface,
                                            member=member, signature=signature, body=body))
        if reply.message_type == MessageType.ERROR:
            raise RuntimeError(f"{member}: {reply.error_name} {reply.body}")
        return reply.body

    async def _request(self, member: str, signature: str, body: list[Any],
                       options: dict[str, Variant]) -> dict[str, Any]:
        """Call a portal method that answers later through a Request object."""
        assert self.bus is not None and self.bus.unique_name
        token = f"edgedash_{secrets.token_hex(6)}"
        path = request_path(self.bus.unique_name, token)
        future: asyncio.Future = asyncio.get_running_loop().create_future()
        self._waiting[path] = future
        try:
            await self._call("org.freedesktop.DBus", "AddMatch", "s",
                             [f"type='signal',interface='{REQUEST}',member='Response',path='{path}'"],
                             path="/org/freedesktop/DBus", destination="org.freedesktop.DBus")
            options = {**options, "handle_token": Variant("s", token)}
            # Every request method ends in an options dict.
            await self._call(SHORTCUTS, member, signature + "a{sv}", [*body, options])
            code, results = await future
        finally:
            self._waiting.pop(path, None)
        if code != 0:
            raise RuntimeError(f"{member} was {'cancelled' if code == 1 else 'refused'}")
        return {k: getattr(v, "value", v) for k, v in results.items()}

    async def _bind(self) -> None:
        self.bus = await MessageBus(bus_type=BusType.SESSION).connect()
        self.bus.add_message_handler(self._on_message)
        # Has to come before any other portal call on this connection. Older
        # portals (before 1.19) lack it and guess the id, which mostly works.
        with contextlib.suppress(Exception):
            await self._call(REGISTRY, "Register", "sa{sv}", [APP_ID, {}])

        created = await self._request(
            "CreateSession", "", [],
            {"session_handle_token": Variant("s", f"edgedash_{secrets.token_hex(6)}")})
        self.session = str(created["session_handle"])
        await self._call("org.freedesktop.DBus", "AddMatch", "s",
                         [f"type='signal',interface='{SHORTCUTS}',member='Activated'"],
                         path="/org/freedesktop/DBus", destination="org.freedesktop.DBus")

        # The first time, the desktop asks which keys to use. Later starts
        # find the keys already in its settings and return at once.
        bound = await self._request("BindShortcuts", "oa(sa{sv})s",
                                    [self.session, shortcut_list(self.language), ""], {})
        for shortcut_id, props in bound.get("shortcuts", []):
            value = props.get("trigger_description")
            self.triggers[shortcut_id] = str(getattr(value, "value", value) or "")
        keys = ", ".join(f"{k} = {v or '-'}" for k, v in self.triggers.items())
        logger.info(f"page shortcuts registered: {keys}")
        if self.triggers and not any(self.triggers.values()):
            # The question was dismissed once; the desktop does not ask again.
            logger.info("page shortcuts have no keys yet: set them under 'Edge Dashboard' "
                        "in the desktop's shortcut settings")

    def _on_message(self, message: Message) -> None:
        if message.message_type != MessageType.SIGNAL:
            return
        if message.interface == REQUEST and message.member == "Response":
            future = self._waiting.get(message.path or "")
            if future is not None and not future.done() and len(message.body) >= 2:
                future.set_result((message.body[0], message.body[1]))
            return
        if (message.interface == SHORTCUTS and message.member == "Activated"
                and message.body and message.body[0] == self.session and len(message.body) > 1):
            action = ACTIONS.get(str(message.body[1]))
            if action:
                task = asyncio.get_running_loop().create_task(self._fire(action))
                self._pending.add(task)
                task.add_done_callback(self._pending.discard)

    async def _fire(self, action: str) -> None:
        try:
            await self.on_action(action)
        except Exception as exc:
            logger.warning(f"page shortcut '{action}' failed: {exc}")

    async def _close(self) -> None:
        bus, self.bus = self.bus, None
        if bus is None:
            return
        if self.session:
            # Not autostarted: at logout the portal has often quit already,
            # and starting it again then stalls GNOME's end of the session
            # (gnome-session's D-Bus restart refuses while a start is queued),
            # so the next session's apps time out on the portal. Its sessions
            # are gone with it anyway.
            with contextlib.suppress(Exception):
                await bus.call(Message(destination=PORTAL, path=self.session,
                                       interface=SESSION, member="Close",
                                       flags=MessageFlag.NO_AUTOSTART))
        self.session = ""
        with contextlib.suppress(Exception):
            bus.disconnect()

    async def stop(self) -> None:
        task, self._task = self._task, None
        if task is not None:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await task
        await self._close()
