"""Device mode: the Edge as a device of its own instead of a monitor.

The work is done by edgedash-device, a project of its own
(https://github.com/rtylerdavis/edgedash-device). This module fetches one
fixed release of it, compares its checksum, and runs its installer for the
card in the settings window. What the installer finds and says comes as JSON
with an English and a German text for everything, so nothing about devices,
kernels or desktops is decided here.

Nothing is downloaded until someone asks for the check or the install.

The installer runs in a scope of its own and is read by a plain thread: once
it has the code it finishes what it began, also when the backend stops in
between. An asyncio subprocess would be killed with the event loop.
"""

from __future__ import annotations

import contextlib
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import tarfile
import tempfile
import threading
from pathlib import Path, PurePosixPath
from typing import Any

import httpx
from loguru import logger
from packaging.version import InvalidVersion, Version

from . import host

#: The release the card installs. Both change together: the checksum is the
#: one of this archive, and an archive that does not match is not unpacked.
RELEASE = "0.2.0"
SHA256 = "25de607c3a978e223e4a3baff4fe04ca401787c2262d2b883c8a9c3cd94eee57"
NAME = f"edgedash-device-{RELEASE}"
URL = f"https://github.com/rtylerdavis/edgedash-device/releases/download/v{RELEASE}/{NAME}.tar.gz"

#: One at a time in the cache folder: it is unpacked anew on every fetch.
_CACHE_LOCK = threading.Lock()

#: The archive is well under 1 MB. Whatever is much larger is not the release.
MAX_ARCHIVE = 5 * 1024 * 1024
DOWNLOAD_TIMEOUT_S = 30.0
CHECK_TIMEOUT_S = 20.0
#: How long the installer may take to exit after its last word.
END_TIMEOUT_S = 10.0
#: The system's Python: on GNOME the installer needs its PyGObject.
PYTHON = "/usr/bin/python3"
#: The shape of the installer's JSON this module knows.
FORMAT = 1
#: How much of the installer's own output is kept for the details view.
LOG_LINES = 200


class DeviceModeError(RuntimeError):
    """The release could not be fetched, or its installer not be used."""


class DeviceModeBusy(RuntimeError):
    """Asked for something that does not fit what is under way."""


# --------------------------------------------------------------- the release


def _cache() -> Path:
    return Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "edge-dashboard" / "device-mode"


def _release() -> Path | None:
    """The unpacked release's installer, if it is there already."""
    script = _cache() / NAME / "edge_setup.py"
    return script if script.is_file() else None


def _installed_copy() -> Path | None:
    """The installer that an install leaves behind. Without a version it is
    from before the releases and knows no JSON."""
    data = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
    script = data / "edge-device" / "edge_setup.py"
    try:
        text = script.read_text(encoding="utf-8")
    except OSError:
        return None
    return script if re.search(r'^VERSION = "', text, re.MULTILINE) else None


def _download() -> bytes:
    data = bytearray()
    try:
        with (
            # GitHub answers with a redirect to where the file lies.
            httpx.Client(timeout=DOWNLOAD_TIMEOUT_S, follow_redirects=True) as client,
            client.stream("GET", URL, headers={"User-Agent": "EdgeDash"}) as response,
        ):
            if response.status_code != 200:
                raise DeviceModeError(f"the download answered HTTP {response.status_code}")
            for chunk in response.iter_bytes():
                data += chunk
                if len(data) > MAX_ARCHIVE:
                    raise DeviceModeError("the download is larger than the release")
    except httpx.HTTPError as exc:
        raise DeviceModeError(f"the release could not be downloaded: {exc}") from exc
    return bytes(data)


def _unpack(data: bytes, into: Path) -> None:
    """Folders and plain files below the release's own folder, nothing else.

    By hand, since `extractall(filter="data")` is missing in Python 3.11.2,
    which Debian 12 has.
    """
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as archive:
        for member in archive:
            path = PurePosixPath(member.name)
            if path.is_absolute() or ".." in path.parts or path.parts[:1] != (NAME,):
                raise DeviceModeError(f"unexpected path in the release: {member.name}")
            target = into / path
            if member.isdir():
                target.mkdir(parents=True, exist_ok=True)
            elif member.isfile():
                target.parent.mkdir(parents=True, exist_ok=True)
                source = archive.extractfile(member)
                assert source is not None
                target.write_bytes(source.read())
                target.chmod(0o755 if member.mode & 0o100 else 0o644)
            else:
                raise DeviceModeError(f"unexpected entry in the release: {member.name}")


def _kept_archive() -> bytes | None:
    """The archive from an earlier download, if it still is the release."""
    try:
        data = (_cache() / f"{NAME}.tar.gz").read_bytes()
    except OSError:
        return None
    return data if hashlib.sha256(data).hexdigest() == SHA256 else None


def fetch() -> Path:
    """The release's installer, fresh from an archive that matches the checksum.

    Unpacked anew every time: part of it runs as root, and the copy unpacked
    earlier lies in the user's cache, where any program of theirs could have
    changed it since. The archive is kept, so this downloads only once.
    """
    with _CACHE_LOCK:
        data = _kept_archive()
        if data is None:
            data = _download()
            actual = hashlib.sha256(data).hexdigest()
            if actual != SHA256:
                raise DeviceModeError(
                    f"the download does not match its checksum: got {actual}, expected {SHA256}")
        return _place(data)


def _place(data: bytes) -> Path:
    """Keep the compared archive and unpack it over whatever is there."""
    cache = _cache()
    archive = cache / f"{NAME}.tar.gz"
    try:
        cache.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=cache, prefix="unpack-") as folder:
            _unpack(data, Path(folder))
            # Moved into place whole, so a half unpacked one is never used.
            shutil.rmtree(cache / NAME, ignore_errors=True)
            (Path(folder) / NAME).rename(cache / NAME)
            kept = Path(folder) / archive.name
            kept.write_bytes(data)
            kept.replace(archive)
    except (OSError, tarfile.TarError) as exc:
        raise DeviceModeError(f"the release could not be unpacked: {exc}") from exc
    for old in cache.glob("edgedash-device-*"):
        if old.name in (NAME, archive.name):
            continue
        if old.is_dir():
            shutil.rmtree(old, ignore_errors=True)
        else:
            old.unlink(missing_ok=True)
    script = _release()
    if script is None:
        raise DeviceModeError("the release has no installer")
    logger.info(f"device mode {RELEASE} unpacked: {script.parent}")
    return script


def _remover() -> Path:
    """The installer that takes device mode back, without a download if it can.

    The compared release when the installed copy is of the same version and
    the archive is here. Otherwise the installed copy: an older one knows best
    what it set up, and it works offline.
    """
    copy = _installed_copy()
    if copy is None:
        return fetch()
    same = f'VERSION = "{RELEASE}"' in copy.read_text(encoding="utf-8").splitlines()
    return fetch() if same and _kept_archive() is not None else copy


# ----------------------------------------------------------------- the check


def _older(version: str | None) -> bool:
    """Whether an installed copy is older than the release. One without a
    version is from before the releases."""
    if version is None:
        return True
    try:
        return Version(version) < Version(RELEASE)
    except InvalidVersion:
        return False


def _check(script: Path) -> dict[str, Any]:
    """What the installer says about this computer. It only reads."""
    try:
        result = host.run([PYTHON, "-I", str(script), "check", "--json"], timeout=CHECK_TIMEOUT_S)
        found = json.loads(result.stdout)
    except (OSError, subprocess.SubprocessError) as exc:
        raise DeviceModeError(f"the check could not run: {exc}") from exc
    except ValueError as exc:
        raise DeviceModeError(f"the check gave no answer: {result.stderr.strip()[-300:]}") from exc
    if not isinstance(found, dict) or found.get("format") != FORMAT:
        raise DeviceModeError("the check answered in a form this version does not know")
    return found


# --------------------------------------------------------------- the installer


class DeviceMode:
    """One install or uninstall at a time, and how the last one ended."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._job: dict[str, Any] | None = None
        self._process: subprocess.Popen[str] | None = None

    # -- what the card shows

    def status(self) -> dict[str, Any]:
        """The state without downloading anything. `check` is None until the
        release or an installed copy is there to ask, and while an install
        runs, which the answer would only race. A check that fails is told in
        `check_error`: it must not hide how an install ended."""
        job = self.job()
        check = None
        check_error = None
        if job is None or not job["running"]:
            script = _release() or _installed_copy()
            if script is not None:
                try:
                    check = _check(script)
                except DeviceModeError as exc:
                    logger.warning(f"device mode: {exc}")
                    check_error = str(exc)
        return {
            "release": RELEASE,
            "check": check,
            "check_error": check_error,
            "update": bool(check and check["installed"] and _older(check["installed_version"])),
            "job": job,
        }

    def job(self) -> dict[str, Any] | None:
        with self._lock:
            return None if self._job is None else {**self._job, "log": list(self._job["log"])}

    # -- what the card does

    def start(self, action: str, language: str = "en") -> None:
        """Begin `install` or `uninstall`. How it goes is in job()."""
        with self._lock:
            if self._job is not None and self._job["running"]:
                raise DeviceModeBusy("an install or uninstall is running already")
            self._job = {
                "action": action, "running": True, "ok": None,
                # Nothing from the installer yet: the card has its own words.
                "id": "starting", "text": None, "waits_for_code": False, "attempt": 0,
                "digits": "", "notes": [], "reasons": [], "error": None, "log": [],
            }
        threading.Thread(target=self._run, args=(action, language), daemon=True,
                         name="device-mode").start()

    def answer(self, code: str) -> None:
        """The code someone read off the Edge, or an empty one to cancel."""
        with self._lock:
            process = self._process
            if self._job is None or process is None or not self._job["waits_for_code"]:
                raise DeviceModeBusy("the installer is not waiting for a code")
            self._job["waits_for_code"] = False
        assert process.stdin is not None
        # Gone in between: its ending says so.
        with contextlib.suppress(OSError):
            process.stdin.write(f"{code}\n")
            process.stdin.flush()

    # -- behind it

    def _run(self, action: str, language: str) -> None:
        try:
            script = _remover() if action == "uninstall" else fetch()
            command = [PYTHON, "-I", str(script), action, "--json"]
            if action == "install" and language == "de":
                command.append("--lang=de")
            process = subprocess.Popen(
                host.outside_service(command), start_new_session=True, text=True, encoding="utf-8",
                errors="replace", stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            )
            with self._lock:
                self._process = process
            assert process.stdout is not None
            for line in process.stdout:
                if self._take(line):
                    break
            self._end(process)
        except Exception as exc:
            # Whatever it was: the card waits for an ending, and nothing
            # else could start before one.
            logger.warning(f"device mode, {action}: {exc!r}")
            self._update(running=False, ok=False, waits_for_code=False, id="error", text=None, error=str(exc))
        finally:
            with self._lock:
                self._process = None

    def _update(self, **changes: Any) -> None:
        with self._lock:
            assert self._job is not None
            self._job.update(changes)

    def _take(self, line: str) -> bool:
        """One line of the installer: an event, or something a program under
        it printed. True for the one that says how it ended."""
        try:
            event = json.loads(line)
            kind = event["event"]
        except (ValueError, TypeError, KeyError):
            event, kind = {"line": line.rstrip("\n")}, "log"
        with self._lock:
            job = self._job
            assert job is not None
            if kind == "log":
                job["log"] = [*job["log"], str(event.get("line", ""))][-LOG_LINES:]
            elif kind == "typing":
                job["digits"] = str(event.get("digits", ""))
            elif kind in ("step", "code", "done"):
                job.update(id=event.get("id"), text=event.get("text"), digits="",
                           waits_for_code=kind == "code",
                           attempt=job["attempt"] + (kind == "code"))
                if kind == "done":
                    job.update(ok=True, notes=event.get("notes") or [])
            elif kind == "failed":
                job.update(ok=False, id="failed", text=None, waits_for_code=False,
                           reasons=event.get("reasons") or [])
            # Anything else is from a later version and may be left out.
        return kind in ("done", "failed")

    def _end(self, process: subprocess.Popen[str]) -> None:
        """Only once the installer is gone may the next one start. It
        normally says how it ended first."""
        try:
            code: int | None = process.wait(timeout=END_TIMEOUT_S)
        except subprocess.TimeoutExpired:
            code = None
        with self._lock:
            job = self._job
            assert job is not None
            if job["ok"] is None:
                job.update(ok=False, waits_for_code=False, id="error", text=None,
                           error=f"the installer stopped without an answer (exit {code})")
            job["running"] = False


__all__ = ["RELEASE", "DeviceMode", "DeviceModeBusy", "DeviceModeError", "fetch"]
