"""Pictures of the user's own, laid behind the pages over any theme.

The settings window sends a picture, and a copy is kept here, so the display
keeps working when the original is moved or deleted:

    ~/.local/share/edge-dashboard/wallpapers/<hash>.<jpg|png|webp>

The file is named by its content. The same picture sent twice is one file,
and a name from the config can be checked against a strict pattern before
it becomes part of a path.

Standard library only: the kiosk imports this as well, to turn the names in
the config into file URLs.
"""

from __future__ import annotations

import hashlib
import os
import re
from pathlib import Path

#: Large enough for a 2560 by 720 photo at any sensible quality.
MAX_BYTES = 20 * 1024 * 1024

#: A name as this module hands them out.
SAFE_NAME = re.compile(r"^[0-9a-f]{16}\.(jpg|png|webp)$")


class WallpaperError(ValueError):
    """The picture was refused, with a reason fit to show."""


def wallpapers_dir() -> Path:
    """The folder with the copies.

    Read on every call, so a test or a second backend can point
    `EDGE_WALLPAPERS_DIR` somewhere else.
    """
    explicit = os.environ.get("EDGE_WALLPAPERS_DIR")
    if explicit:
        return Path(explicit)
    data_home = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    return Path(data_home) / "edge-dashboard" / "wallpapers"


def _kind(data: bytes) -> str | None:
    """The file type by its first bytes. The name the user gave proves nothing."""
    if data.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return None


def save(data: bytes) -> str:
    """Keep a copy of a picture and return its name."""
    if not data:
        raise WallpaperError("no picture in the request")
    if len(data) > MAX_BYTES:
        raise WallpaperError("the picture is larger than 20 MB")
    kind = _kind(data)
    if kind is None:
        raise WallpaperError("not a JPEG, PNG or WebP picture")
    name = f"{hashlib.sha256(data).hexdigest()[:16]}.{kind}"
    folder = wallpapers_dir()
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / name
    if not target.is_file():
        partial = target.with_suffix(target.suffix + ".part")
        partial.write_bytes(data)
        partial.replace(target)
    return name


def path(name: object) -> Path | None:
    """The file behind a name from the config, if the name is valid and the file is there."""
    if not isinstance(name, str) or not SAFE_NAME.match(name):
        return None
    candidate = wallpapers_dir() / name
    return candidate if candidate.is_file() else None


def delete(name: str) -> None:
    """Remove a copy. A name that is not there is not an error."""
    found = path(name)
    if found is not None:
        found.unlink(missing_ok=True)


def uris(names: object) -> list[str]:
    """The pictures from the config as file URLs, in order. Missing ones are left out."""
    if not isinstance(names, list):
        return []
    found = (path(name) for name in names)
    return [p.as_uri() for p in found if p is not None]
