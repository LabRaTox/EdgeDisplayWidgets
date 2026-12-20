"""Module ABC and registry for backend data producers."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Awaitable, Callable
from typing import Any, ClassVar, Literal, TypeAlias

from loguru import logger
from pydantic import BaseModel

# Broadcasts a payload under a module's name; the hub provides it.
EmitFn: TypeAlias = Callable[[str, dict[str, Any]], Awaitable[None]]


class SettingField(BaseModel):
    """Declarative descriptor for one editable module setting.

    A module lists these in ``settings_schema`` and the Settings UI renders a
    matching input for each, so a new module option becomes editable by
    declaring it here, with no bespoke UI code. This mirrors the registry
    pattern: adding config surface requires zero core changes.

    ``color`` holds a ``#rrggbb`` string and renders as a colour well. An empty
    value is not a colour but the absence of one, which is how a field says
    "whatever the theme uses"; the well therefore comes with a way to clear it.

    ``strip_items`` holds a list of widget ids, at most three: the widgets
    whose small view (a manifest's ``strip_item``) the heartbeat strip shows.
    The editor offers the widgets that have one.

    ``key`` is the config key relative to the module block; use dotted notation
    for nested blocks (e.g. ``"govee.api_key"``). ``label_key`` / ``help_key`` /
    ``group_key`` are i18n keys resolved by the frontend (they fall back to the
    key string itself when a locale is missing the entry).
    """

    key: str
    type: Literal["bool", "int", "float", "text", "select", "list", "color", "strip_items"]
    label_key: str
    default: Any = None
    secret: bool = False
    min: float | None = None
    max: float | None = None
    step: float | None = None
    options: list[str] | None = None
    placeholder_key: str | None = None
    help_key: str | None = None
    group_key: str | None = None

    # A `select` whose values are not readable on their own needs something to
    # show instead. Two ways, because the values come from two places: a fixed
    # list is translated by the editor from `option_label_keys`, while a list
    # discovered at runtime (the machine's sensors) arrives already named in
    # `option_labels`, since only the backend knows what is there.
    option_labels: list[str] | None = None
    option_label_keys: list[str] | None = None
    # Filled in by the server before the schema is handed out. "sensors" means
    # the readings the sensors module currently reports.
    options_source: str | None = None
    # Shown only while other fields of the same block have these values:
    # `{"display": "analog"}`, or a list of allowed values per field. A field
    # that is hidden keeps what it holds; it just does not apply.
    depends_on: dict[str, Any] | None = None


class Module(ABC):
    """Base class for all backend data-producing modules.

    Subclasses must:
      - set the class attribute ``name`` (unique, matched to the config key)
      - implement ``async def poll()`` returning a JSON-serialisable dict

    Subclasses may:
      - set ``default_interval`` (seconds between polls when config omits it)
      - set ``dedupe = False`` when every poll must reach the clients
      - call ``await self.emit(data)`` to push outside the poll interval
      - set ``settings_schema`` (editable config fields exposed in the UI)
      - override ``setup()`` / ``teardown()`` for resource lifecycle
      - override ``command()`` to take actions from its widget
    """

    name: ClassVar[str] = ""
    default_interval: ClassVar[float] = 1.0
    # When True the hub suppresses a broadcast whose data is byte-identical to
    # the previous one: the module describes *state*, and an unchanged state
    # is not news. Set False for modules whose payload is a *sample stream*:
    # widgets that append every frame to a history buffer (sparklines) need a
    # frame even when the value happens to repeat, or their graph freezes
    # instead of drawing a flat line.
    dedupe: ClassVar[bool] = True
    # Module-specific config fields (beyond the common enabled/interval) that
    # the Settings UI should render an input for. Empty ⇒ nothing extra.
    settings_schema: ClassVar[list[SettingField]] = []

    def __init__(self, config: dict[str, Any]) -> None:
        self.config = config
        interval = config.get("interval")
        self.interval: float = (
            float(interval) if interval is not None else float(self.default_interval)
        )
        self._emitter: EmitFn | None = None

    # ------------------------------------------------------------------ push
    def bind(self, emitter: EmitFn) -> None:
        """Hand the module a way to broadcast outside its poll interval.

        Called by the hub right after instantiation. A module whose source
        signals it (D-Bus property changes, unit state) can then deliver a
        payload the moment it learns about it instead of waiting out the
        interval. The poll loop keeps running as a slower correction pass.
        """
        self._emitter = emitter

    async def emit(self, data: dict[str, Any]) -> None:
        """Broadcast ``data`` now. No-op when the module runs unbound (tests)."""
        if self._emitter is None:
            return
        await self._emitter(self.name, data)

    async def setup(self) -> None:
        """One-time init; override to open files, dbus connections, etc."""
        return None

    async def teardown(self) -> None:
        """Release resources acquired in ``setup``."""
        return None

    async def command(self, action: str, args: dict[str, Any]) -> dict[str, Any]:
        """Do something the widget asked for, from a tap on the display.

        Reached through ``POST /api/modules/<name>/command/<action>`` with
        ``args`` as the JSON body. The answer goes back to the widget as it
        is; ``{"ok": False, "error": ...}`` is the way to report a failure.
        A module without commands keeps this default, and the endpoint
        answers 404.
        """
        raise NotImplementedError

    @abstractmethod
    async def poll(self) -> dict[str, Any]:
        """Return current data as a JSON-serialisable dict."""
        ...


_REGISTRY: dict[str, type[Module]] = {}


def register_module(cls: type[Module]) -> type[Module]:
    """Class decorator that adds a Module subclass to the global registry."""
    if not isinstance(cls, type) or not issubclass(cls, Module):
        raise TypeError(f"@register_module: {cls!r} must be a Module subclass")
    name = getattr(cls, "name", "")
    if not name:
        raise ValueError(f"@register_module: {cls.__name__} is missing a non-empty `name`")
    existing = _REGISTRY.get(name)
    if existing is not None and existing is not cls:
        raise ValueError(
            f"@register_module: name '{name}' already registered to {existing.__name__}"
        )
    _REGISTRY[name] = cls
    logger.debug(f"registered module: {name} -> {cls.__name__}")
    return cls


def unregister_module(name: str) -> None:
    """Drop a module from the registry.

    Only installed widgets need this: removing or updating one must take its
    class out again, or the next import of the new version would collide with
    the old one under the same name.
    """
    _REGISTRY.pop(name, None)


def get_registry() -> dict[str, type[Module]]:
    """Return a shallow copy of the registry."""
    return dict(_REGISTRY)


def clear_registry() -> None:
    """Test-only helper; do not call in production code."""
    _REGISTRY.clear()
