"""Reads single files out of a `.gresource`, in which GTK themes pack theirs.

The program `gresource` can do that as well, but is in a package for
developers on many systems. The format is GLib's GVDB: a header, a hash table
whose entries each hold a piece of the path and point to the piece before it,
and the files as GVariants of the type `(uuay)`: size, flags, bytes.
"""

from __future__ import annotations

import struct
import zlib
from pathlib import Path

_COMPRESSED = 1
_ENTRY = struct.Struct("<IIIHcxII")
#: What stands behind the bytes of a file: the type of the GVariant.
_TYPE = b"\0(uuay)"


def _name(data: bytes, items: int, index: int) -> bytes:
    pieces = []
    # A path has few pieces; a broken file could lead in a circle.
    for _ in range(64):
        _, parent, start, size, _, _, _ = _ENTRY.unpack_from(data, items + index * _ENTRY.size)
        pieces.append(data[start:start + size])
        if parent == 0xFFFFFFFF:
            break
        index = parent
    return b"".join(reversed(pieces))


def _find(data: bytes, name: bytes) -> bytes | None:
    if data[:8] != b"GVariant":
        return None
    root, end = struct.unpack_from("<II", data, 16)
    bloom, buckets = struct.unpack_from("<II", data, root)
    # The upper five bits of the first number are a shift, not a count.
    items = root + 8 + 4 * ((bloom & 0x07FFFFFF) + buckets)
    for index in range((end - items) // _ENTRY.size):
        *_, kind, start, stop = _ENTRY.unpack_from(data, items + index * _ENTRY.size)
        if kind != b"v" or _name(data, items, index) != name:
            continue
        value = data[start:stop]
        if not value.endswith(_TYPE):
            return None
        size, flags = struct.unpack_from("<II", value)
        content = value[8:-len(_TYPE)]
        return zlib.decompress(content) if flags & _COMPRESSED else content[:size]
    return None


def text(file: Path, name: str) -> str:
    """The text called `name` in `file`, empty when there is none."""
    try:
        found = _find(file.read_bytes(), name.encode())
    except (OSError, struct.error, zlib.error):
        return ""
    return (found or b"").decode("utf-8", "replace")
