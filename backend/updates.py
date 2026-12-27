"""New versions of Edge Dash: find them, and install one when asked to.

The newest release on GitHub is looked up twice a day. How it is installed
depends on where the app came from:

``folder``
    Set up by the one-liner ``scripts/get.sh``. The same script updates it.
``arch``
    The package. The release's package file goes to pacman, and polkit asks
    for the password.
``checkout``
    A git checkout. Someone's own work may be in it, so there is only a note
    and never an installation.
``other``
    Unknown, also only a note.

Installing restarts the backend, so the installer must not be its child. It
runs from ``update.sh`` as a systemd unit of its own and keeps its state in
``state.json``, where the new backend finds it.

Errors are codes (``no_checksum``); the settings window has the words for
them in its own language, under ``update.error.<code>``.
"""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import threading
import time
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

import httpx
from loguru import logger

from . import host
from .plugins import newer

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = Path(__file__).resolve().parent / "update.sh"

RELEASE_URL = "https://api.github.com/repos/LabRaTox/EdgeDisplayWidgets/releases/latest"

FIRST_CHECK_S = 60
CHECK_INTERVAL_S = 12 * 3600
#: The settings window for a release is built after it is published.
NOT_READY_INTERVAL_S = 15 * 60
TIMEOUT_S = 20.0
MAX_ANSWER_BYTES = 4 * 1024 * 1024
MAX_PACKAGE_BYTES = 200 * 1024 * 1024
#: How long the installer may take to report for the first time.
START_GRACE_S = 20

PACKAGE = "edge-dashboard"
UNIT = "edge-dashboard-update"
SERVICE = "edge-dashboard.service"

#: Only numbers like this get further: they end up in file names and commands.
VERSION_PATTERN = re.compile(r"\d+\.\d+(?:\.\d+)?")

#: What ``update.sh`` can report as failed.
SCRIPT_ERRORS = frozenset(
    {"backup", "install", "interrupted", "kiosk_arch", "pacman", "rollback", "start", "start_arch"}
)

#: What the unit needs from our environment: the screen for the password
#: dialog and the kiosk, the folders, and the network.
PASSED_ENV = (
    "DISPLAY", "WAYLAND_DISPLAY", "XAUTHORITY", "XDG_CURRENT_DESKTOP", "XDG_SESSION_TYPE",
    "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME", "XDG_BIN_HOME", "EDGE_REPOSITORY",
    "http_proxy", "https_proxy", "HTTP_PROXY", "HTTPS_PROXY", "no_proxy", "NO_PROXY",
)


class UpdateError(RuntimeError):
    """Looking or installing did not work. The message is one of the codes."""


# --------------------------------------------------------------- where from


def _output(*command: str) -> str:
    try:
        result = host.run(command, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return ""
    return result.stdout.strip() if result.returncode == 0 else ""


def install_kind() -> str:
    if (ROOT / ".git").exists():
        return "checkout"
    # Releases carry finished files for this architecture only.
    if platform.machine() != "x86_64":
        return "other"
    if (ROOT / "pyproject.toml").is_file():
        complete = (ROOT / "scripts" / "get.sh").is_file() and (ROOT / ".venv").is_dir()
        return "folder" if complete and os.access(ROOT, os.W_OK) else "other"
    if (
        shutil.which("pacman")
        and shutil.which("pkexec")
        and _output("pacman", "-Qoq", str(ROOT)) == PACKAGE
    ):
        return "arch"
    return "other"


def runs_as_service() -> bool:
    """Whether systemd would start this backend again.

    In a checkout or a folder the unit runs `uv run`, so its main process is
    our parent; the package starts Python itself.
    """
    main = _output("systemctl", "--user", "show", "-p", "MainPID", "--value", SERVICE)
    return main in {str(os.getpid()), str(os.getppid())}


def _asset_pattern(kind: str, version: str) -> re.Pattern[str]:
    number = re.escape(version)
    if kind == "arch":
        return re.compile(rf"edge-dashboard-{number}-\d+-x86_64\.pkg\.tar\.zst")
    return re.compile(rf"edgedash-{number}-x86_64-linux\.tar\.gz")


def update_dir() -> Path:
    data = os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share"
    return Path(data) / "edge-dashboard" / "update"


# ------------------------------------------------------------------- GitHub


def _fetch(url: str, accept: str, limit: int, sink: Callable[[bytes], object]) -> None:
    with (
        # GitHub answers with a redirect to where the file lies.
        httpx.Client(timeout=TIMEOUT_S, follow_redirects=True) as client,
        client.stream("GET", url, headers={"Accept": accept, "User-Agent": "EdgeDash"}) as response,
    ):
        response.raise_for_status()
        size = 0
        for chunk in response.iter_bytes():
            size += len(chunk)
            if size > limit:
                raise ValueError("the answer is larger than expected")
            sink(chunk)


def fetch_release() -> dict[str, Any]:
    """The newest release. GitHub leaves drafts and pre-releases out here."""
    body = bytearray()
    try:
        _fetch(RELEASE_URL, "application/vnd.github+json", MAX_ANSWER_BYTES, body.extend)
        data = json.loads(body)
    except (httpx.HTTPError, OSError, ValueError) as exc:
        logger.info(f"looking for a new version failed: {exc}")
        raise UpdateError("check_failed") from exc

    version = str(data.get("tag_name") or "").removeprefix("v") if isinstance(data, dict) else ""
    if not VERSION_PATTERN.fullmatch(version):
        raise UpdateError("release_unreadable")
    return {
        "version": version,
        "notes": str(data.get("body") or ""),
        "url": str(data.get("html_url") or ""),
        "published_at": data.get("published_at"),
        "assets": [
            {
                "name": str(asset.get("name") or ""),
                "url": str(asset.get("browser_download_url") or ""),
                "digest": str(asset.get("digest") or ""),
            }
            for asset in data.get("assets") or []
            if asset.get("state", "uploaded") == "uploaded"
        ],
    }


def _download_package(asset: dict[str, str], target: Path) -> None:
    """Fetch the package file. Only one with the right checksum is kept."""
    algorithm, _, expected = asset["digest"].partition(":")
    if algorithm != "sha256" or not expected:
        raise UpdateError("no_checksum")
    partial = target.with_name(target.name + ".part")
    digest = hashlib.sha256()
    try:
        with partial.open("wb") as out:
            def keep(chunk: bytes) -> None:
                digest.update(chunk)
                out.write(chunk)

            _fetch(asset["url"], "application/octet-stream", MAX_PACKAGE_BYTES, keep)
        if digest.hexdigest() != expected.lower():
            raise UpdateError("checksum_wrong")
        partial.replace(target)
    except (httpx.HTTPError, OSError, ValueError) as exc:
        logger.warning(f"the package could not be downloaded: {exc}")
        raise UpdateError("download_failed") from exc
    finally:
        partial.unlink(missing_ok=True)


# ------------------------------------------------------------------ service


class Updates:
    def __init__(
        self,
        *,
        current: str,
        url: str,
        enabled: Callable[[], bool],
        on_status: Callable[[dict[str, Any]], Awaitable[None]] | None = None,
        on_offer: Callable[[str], None] | None = None,
        directory: Path | None = None,
    ) -> None:
        self.current = current
        self.url = url
        self._enabled = enabled
        self._on_status = on_status
        self._on_offer = on_offer
        self.dir = directory or update_dir()
        self.state_file = self.dir / "state.json"
        self.log_file = self.dir / "update.log"
        self.kind = install_kind()
        self.release: dict[str, Any] | None = None
        self.checked_at: float | None = None
        self._installing = threading.Lock()
        self._task: asyncio.Task | None = None

    def start(self) -> None:
        self._task = asyncio.create_task(self._run(), name="updates")

    async def stop(self) -> None:
        task, self._task = self._task, None
        if task is not None:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task

    async def _run(self) -> None:
        """Looks shortly after the start and then twice a day."""
        await asyncio.sleep(FIRST_CHECK_S)
        while True:
            pause = CHECK_INTERVAL_S
            if self._enabled():
                try:
                    await self.check()
                    version = self.claim_notification()
                    if version and self._on_offer is not None:
                        self._on_offer(version)
                except UpdateError:
                    # No network is nothing anyone needs to see. It is logged.
                    pass
                except Exception as exc:
                    logger.warning(f"looking for a new version failed: {exc!r}")
                if self._newer() and not self._ready():
                    pause = NOT_READY_INTERVAL_S
            await asyncio.sleep(pause)

    async def check(self) -> dict[str, Any]:
        self.release = await asyncio.to_thread(fetch_release)
        self.checked_at = time.time()
        status = self.status()
        if status["available"]:
            logger.info(f"version {status['available']['version']} is available")
        if self._on_status is not None:
            await self._on_status(status)
        return status

    # -- state -------------------------------------------------------------

    def _newer(self) -> bool:
        return self.release is not None and newer(self.release["version"], self.current)

    @property
    def installable(self) -> bool:
        return self.kind in ("folder", "arch")

    def _asset(self) -> dict[str, str] | None:
        if self.release is None:
            return None
        pattern = _asset_pattern(self.kind, self.release["version"])
        return next((a for a in self.release["assets"] if pattern.fullmatch(a["name"])), None)

    def _ready(self) -> bool:
        """Whether the files this installation needs are there already."""
        return not self.installable or self._asset() is not None

    def available(self) -> dict[str, Any] | None:
        if self.release is None or not self._newer() or not self._ready():
            return None
        return {key: self.release[key] for key in ("version", "notes", "url", "published_at")}

    def status(self) -> dict[str, Any]:
        return {
            "current": self.current,
            "kind": self.kind,
            "installable": self.installable,
            "available": self.available(),
            "checked_at": self.checked_at,
            "job": self.job(),
        }

    def job(self) -> dict[str, Any] | None:
        """The installation under way or the last one, ``None`` without one."""
        try:
            state = json.loads(self.state_file.read_text(encoding="utf-8"))
            changed = self.state_file.stat().st_mtime
        except (OSError, ValueError):
            return None
        if not isinstance(state, dict):
            return None
        phase, error = str(state.get("phase")), str(state.get("error") or "")
        if phase == "running" and not self._alive(state.get("pid"), changed):
            phase, error = "failed", "interrupted"
        # Installed by hand since then, with get.sh or pacman: the result of
        # the last update says nothing about this version.
        if phase != "running" and self.current not in (state.get("from"), state.get("to")):
            return None
        return {
            "phase": phase,
            "from": str(state.get("from") or ""),
            "to": str(state.get("to") or ""),
            "error": (error if error in SCRIPT_ERRORS else "install") if phase == "failed" else "",
            "log": str(self.log_file),
            # A backend that is not a service is started again by nobody.
            "restart_needed": phase == "done" and state.get("to") != self.current,
        }

    @staticmethod
    def _alive(pid: Any, changed: float) -> bool:
        if isinstance(pid, int) and pid > 0:
            return Path(f"/proc/{pid}").exists()
        return time.time() - changed < START_GRACE_S

    def dismiss(self) -> None:
        """Clear away the result of the last installation."""
        job = self.job()
        if job is not None and job["phase"] != "running":
            self.state_file.unlink(missing_ok=True)

    # -- installing --------------------------------------------------------

    def install(self, version: str) -> None:
        """Start installing the version on offer, and return.

        Blocks while the Arch package downloads, so not from the event loop.
        """
        if not self._installing.acquire(blocking=False):
            raise UpdateError("already_running")
        try:
            job = self.job()
            if job is not None and job["phase"] == "running":
                raise UpdateError("already_running")
            offered = self.available()
            if offered is None or offered["version"] != version:
                raise UpdateError("not_offered")
            if not self.installable:
                raise UpdateError("not_installable")
            self._launch(version)
        finally:
            self._installing.release()

    def _launch(self, version: str) -> None:
        as_service = runs_as_service()
        enabled = _output("systemctl", "--user", "is-enabled", SERVICE) == "enabled"
        env = {
            "PATH": self._path(),
            "UPDATE_KIND": self.kind,
            "UPDATE_FROM": self.current,
            "UPDATE_TO": version,
            "UPDATE_DIR": str(self.dir),
            "UPDATE_URL": self.url,
            "UPDATE_SERVICE": "1" if as_service else "0",
            "UPDATE_ENABLED": "1" if enabled else "0",
        }
        try:
            self.dir.mkdir(parents=True, exist_ok=True)
            script = self.dir / "update.sh"
            shutil.copyfile(SCRIPT, script)
            if self.kind == "folder":
                shutil.copyfile(ROOT / "scripts" / "get.sh", self.dir / "get.sh")
                env["UPDATE_TARGET"] = str(ROOT)
            else:
                asset = self._asset()
                assert asset is not None  # `available` has seen it
                package = self.dir / asset["name"]
                _download_package(asset, package)
                env["UPDATE_PACKAGE"] = str(package)
            self.state_file.write_text(
                json.dumps({"phase": "running", "from": self.current, "to": version, "pid": 0}),
                encoding="utf-8",
            )
            self._start(script, env, as_service)
        except (OSError, subprocess.SubprocessError) as exc:
            self.state_file.unlink(missing_ok=True)
            logger.warning(f"the update could not be started: {exc}")
            raise UpdateError("start_failed") from exc
        logger.info(f"installing version {version}, log in {self.log_file}")

    @staticmethod
    def _path() -> str:
        """Our PATH, with the folder of the `uv` that runs us in front.

        A service often has no ~/.local/bin in its PATH, and get.sh would
        then install uv a second time.
        """
        path = os.environ.get("PATH", os.defpath)
        uv = os.environ.get("UV")
        return f"{Path(uv).parent}:{path}" if uv else path

    def _start(self, script: Path, env: dict[str, str], as_service: bool) -> None:
        if not as_service:
            with self.log_file.open("wb") as out:
                subprocess.Popen(
                    ["bash", str(script)], env={**os.environ, **env}, cwd=self.dir,
                    stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT,
                    start_new_session=True,
                )
            return
        passed = {name: os.environ[name] for name in PASSED_ENV if os.environ.get(name)}
        self.log_file.write_bytes(b"")
        result = host.run(
            [
                "systemd-run", "--user", "--collect", "--quiet", f"--unit={UNIT}",
                "--description=Edge Dash update",
                f"--property=StandardOutput=append:{self.log_file}",
                f"--property=StandardError=append:{self.log_file}",
                *(f"--setenv={name}={value}" for name, value in {**passed, **env}.items()),
                "bash", str(script),
            ],
            timeout=15,
        )
        if result.returncode != 0:
            raise OSError(result.stderr.strip() or "systemd-run failed")

    # -- notification ------------------------------------------------------

    def claim_notification(self) -> str | None:
        """The version nobody was told about yet, exactly once."""
        offered = self.available()
        if offered is None:
            return None
        marker = self.dir / "notified"
        with contextlib.suppress(OSError):
            if marker.read_text(encoding="utf-8") == offered["version"]:
                return None
        try:
            self.dir.mkdir(parents=True, exist_ok=True)
            marker.write_text(offered["version"], encoding="utf-8")
        except OSError as exc:
            # Without the note it would come again with every start.
            logger.warning(f"cannot remember the update notification: {exc}")
            return None
        return offered["version"]
