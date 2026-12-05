"""Module hub: discovery, polling, WebSocket broadcast, last-value cache."""

from __future__ import annotations

import asyncio
import contextlib
import importlib
import json
import pkgutil
import time
from typing import TYPE_CHECKING, Any, Protocol

from loguru import logger

from . import modules as modules_pkg
from . import plugins
from .history import History
from .modules.base import Module, get_registry

if TYPE_CHECKING:
    from .config import AppConfig


class WSLike(Protocol):
    """Minimal interface the Hub needs from a WebSocket-shaped object.

    Decoupled from FastAPI so unit tests can pass plain stubs.
    """

    async def send_text(self, data: str) -> None: ...
    async def close(self, code: int = 1000) -> None: ...


class Hub:
    """Central coordinator for module polling and WS broadcast."""

    def __init__(self, config: AppConfig) -> None:
        self.config = config
        self.modules: dict[str, Module] = {}
        self._tasks: list[asyncio.Task[None]] = []
        self._last: dict[str, dict[str, Any]] = {}
        #: The last day of every graphable reading, for the history widget.
        #: It outlives a reload: saving a setting should not empty the graphs.
        self.history = History()
        self._clients: set[WSLike] = set()
        self._lock = asyncio.Lock()
        # Separate from `_lock`, which guards the client set: a reload awaits
        # module setup, and broadcasts must not wait for that.
        self._reload_lock = asyncio.Lock()
        self._running = False

    # ----------------------------------------------------------------- discovery
    @staticmethod
    def discover() -> None:
        """Import every backend.modules.<x> so @register_module decorators run.

        Then the modules of installed widgets. Built-ins go first, so a
        widget that tries to register a built-in name fails instead of
        replacing it.
        """
        for info in pkgutil.iter_modules(modules_pkg.__path__):
            if info.name.startswith("_") or info.name == "base":
                continue
            full = f"{modules_pkg.__name__}.{info.name}"
            try:
                importlib.import_module(full)
            except Exception as exc:
                logger.exception(f"failed to import module '{full}': {exc}")
        plugins.load_all()

    def _instantiate(self) -> None:
        registry = get_registry()
        cfg_modules = self.config.modules

        for name, mod_cfg in cfg_modules.items():
            if not mod_cfg.enabled:
                logger.info(f"module '{name}' disabled in config")
                continue
            cls = registry.get(name)
            if cls is None:
                logger.warning(f"module '{name}' enabled in config but no producer found")
                continue
            cfg = mod_cfg.model_dump()
            # The per-tile options of the widget named like the module, so a
            # module can serve each tile its own (YouTube: a list per tile).
            tiles = [
                dict(w.options)
                for page in self.config.pages
                for w in page.widgets
                if w.id == name and w.options
            ]
            if tiles:
                cfg["tile_options"] = tiles
            try:
                module = cls(cfg)
            except Exception as exc:
                logger.exception(f"failed to instantiate module '{name}': {exc}")
                continue
            module.bind(self.push)
            self.modules[name] = module

        for name in registry:
            if name not in cfg_modules:
                logger.debug(f"module '{name}' available but not in config (skipped)")

    # ----------------------------------------------------------------- lifecycle
    async def start(self) -> None:
        if self._running:
            return
        self.discover()
        self._instantiate()
        for module in self.modules.values():
            try:
                await module.setup()
            except Exception as exc:
                logger.exception(f"setup failed for '{module.name}': {exc}")
                continue
            self._tasks.append(
                asyncio.create_task(self._run(module), name=f"poll:{module.name}")
            )
        self._running = True
        logger.info(
            f"hub started with {len(self.modules)} module(s): {sorted(self.modules.keys())}"
        )

    async def stop(self) -> None:
        if not self._running:
            return
        self._running = False
        for task in self._tasks:
            task.cancel()
        if self._tasks:
            await asyncio.gather(*self._tasks, return_exceptions=True)
        self._tasks.clear()
        for module in self.modules.values():
            try:
                await module.teardown()
            except Exception as exc:
                logger.exception(f"teardown failed for '{module.name}': {exc}")
        async with self._lock:
            clients = list(self._clients)
            self._clients.clear()
        for ws in clients:
            with contextlib.suppress(Exception):
                await ws.close()
        logger.info("hub stopped")

    # ----------------------------------------------------------------- polling
    async def _run(self, module: Module) -> None:
        """Poll one module on its interval and broadcast each *new* result.

        Modules with ``dedupe = True`` (the default) only reach the clients
        when their data actually changed; the cached value is refreshed either
        way so a joining client still gets a current snapshot.
        """
        interval = max(0.05, module.interval)  # safety floor
        while True:
            started = time.monotonic()
            try:
                data = await module.poll()
                payload: dict[str, Any] = {
                    "module": module.name,
                    "data": data,
                    "ts": time.time(),
                }
                previous = self._last.get(module.name)
                unchanged = previous is not None and previous["data"] == data
                self._last[module.name] = payload
                self._remember(module.name, data, payload["ts"])
                if not (module.dedupe and unchanged):
                    await self._broadcast(payload)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.exception(f"poll failed for '{module.name}': {exc}")
            elapsed = time.monotonic() - started
            await asyncio.sleep(max(0.0, interval - elapsed))

    # -------------------------------------------------------------------- push
    async def push(self, module_name: str, data: dict[str, Any]) -> None:
        """Broadcast a module payload that was produced by an event, not a poll.

        Modules whose source signals them (MPRIS property changes, D-Bus unit
        state) call this from their own callbacks. Same envelope and same
        last-value cache as the polled path, so clients cannot tell the
        difference — and a module may mix both.
        """
        payload: dict[str, Any] = {
            "module": module_name,
            "data": data,
            "ts": time.time(),
        }
        previous = self._last.get(module_name)
        self._last[module_name] = payload
        self._remember(module_name, data, payload["ts"])
        module = self.modules.get(module_name)
        unchanged = previous is not None and previous["data"] == data
        if unchanged and module is not None and module.dedupe:
            return
        await self._broadcast(payload)

    def _remember(self, module_name: str, data: Any, ts: float) -> None:
        """Hand a payload to the history. A fault there never stops a poll."""
        try:
            self.history.record(module_name, data, ts)
        except Exception as exc:
            logger.warning(f"history: could not record '{module_name}': {exc}")

    async def publish(self, event: str, **fields: Any) -> None:
        """Broadcast a non-module control frame, e.g. ``event="settings"``.

        Module frames carry a ``module`` key, control frames carry ``event``.
        Clients dispatch on whichever is present, so the two never collide.
        """
        await self._broadcast({"event": event, "ts": time.time(), **fields})

    # ----------------------------------------------------------------- websocket
    async def connect(self, ws: WSLike) -> None:
        """Register a new client and replay last-known values per module."""
        async with self._lock:
            self._clients.add(ws)
        snapshot = list(self._last.values())
        for payload in snapshot:
            try:
                await ws.send_text(json.dumps(payload))
            except Exception as exc:
                logger.warning(f"failed to replay snapshot to new client: {exc}")
                async with self._lock:
                    self._clients.discard(ws)
                return

    async def disconnect(self, ws: WSLike) -> None:
        async with self._lock:
            self._clients.discard(ws)

    async def _broadcast(self, payload: dict[str, Any]) -> None:
        async with self._lock:
            if not self._clients:
                return
            clients = list(self._clients)
        message = json.dumps(payload)
        dead: list[WSLike] = []
        for ws in clients:
            try:
                await ws.send_text(message)
            except Exception:
                dead.append(ws)
        if dead:
            async with self._lock:
                for ws in dead:
                    self._clients.discard(ws)

    # ------------------------------------------------------------------ reload
    async def reload(self, new_config: AppConfig) -> None:
        """Replace the running module set according to ``new_config``.

        Polling tasks are cancelled and modules torn down, then re-instantiated
        from the registry with the new config. WebSocket clients stay connected;
        they just don't receive frames during the transition. The cached
        last-values are cleared so a stale snapshot doesn't get replayed.
        """
        # A second reload while the first is between teardown and setup would
        # tear modules down twice and orphan the ones already set up.
        async with self._reload_lock:
            await self._reload(new_config)

    async def _reload(self, new_config: AppConfig) -> None:
        if not self._running:
            self.config = new_config
            return

        # Cancel polling tasks
        for task in self._tasks:
            task.cancel()
        if self._tasks:
            await asyncio.gather(*self._tasks, return_exceptions=True)
        self._tasks.clear()

        # Teardown old modules
        for module in list(self.modules.values()):
            try:
                await module.teardown()
            except Exception as exc:
                logger.exception(f"teardown failed for '{module.name}': {exc}")
        self.modules.clear()
        self._last.clear()

        # Apply new config + re-instantiate from registry (no re-discovery — the
        # module classes are already imported and live in `_REGISTRY`).
        self.config = new_config
        self._instantiate()

        for module in self.modules.values():
            try:
                await module.setup()
            except Exception as exc:
                logger.exception(f"setup failed for '{module.name}': {exc}")
                continue
            self._tasks.append(
                asyncio.create_task(self._run(module), name=f"poll:{module.name}")
            )
        logger.info(
            f"hub reloaded with {len(self.modules)} module(s): "
            f"{sorted(self.modules.keys())}"
        )

    # ----------------------------------------------------------------- introspection
    def snapshot(self) -> dict[str, dict[str, Any]]:
        """Last-known payload for every module (for REST debugging / new clients)."""
        return dict(self._last)

    @property
    def client_count(self) -> int:
        return len(self._clients)
