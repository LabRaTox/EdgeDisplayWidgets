#!/usr/bin/env python3
"""Vendor Tabler Icons for the kiosk and the settings window's icon picker.

Downloads a *pinned* Tabler release and writes two self-hosted assets into
``frontend/vendor/tabler/``, so neither window depends on a CDN at run time
(the emoji picker is self-hosted for the same reason):

    tabler-sprite.svg   the full outline sprite, one <symbol> per icon with
                        the id `tabler-NAME`. The kiosk reads single symbols
                        out of it; the settings window puts it into its page
                        and draws icons with <use href="#tabler-NAME">.
    icons-index.json    the search index for the picker: a `version` and a
                        list `icons`, one entry per icon with its name `n`
                        and `k`, the lowercased words of its name, its tags
                        and its category joined by spaces.

Re-run after bumping ``TABLER_VERSION`` to update the vendored copy.

    python scripts/fetch_tabler_icons.py
"""

from __future__ import annotations

import json
import sys
import urllib.request
from pathlib import Path

TABLER_VERSION = "3.34.0"

SPRITE_URL = (
    f"https://cdn.jsdelivr.net/npm/@tabler/icons-sprite@{TABLER_VERSION}"
    "/dist/tabler-sprite.svg"
)
META_URL = f"https://cdn.jsdelivr.net/npm/@tabler/icons@{TABLER_VERSION}/icons.json"

OUT_DIR = Path(__file__).resolve().parent.parent / "frontend" / "vendor" / "tabler"


def _fetch(url: str) -> bytes:
    print(f"  GET {url}")
    req = urllib.request.Request(url, headers={"User-Agent": "edge-dashboard-fetch"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read()


def _build_index(meta_raw: bytes) -> dict:
    meta = json.loads(meta_raw)
    icons = []
    for name, info in meta.items():
        styles = info.get("styles", {})
        # The sprite ships only outline symbols; skip anything without one.
        if "outline" not in styles:
            continue
        tags = info.get("tags", []) or []
        category = info.get("category", "") or ""
        # The search words: the name with dashes as spaces, the tags and the
        # category, lowercased and each word only once.
        words = []
        for chunk in [name.replace("-", " "), *tags, category]:
            for w in str(chunk).lower().split():
                if w and w not in words:
                    words.append(w)
        icons.append({"n": name, "k": " ".join(words)})
    icons.sort(key=lambda x: x["n"])
    return {"version": TABLER_VERSION, "icons": icons}


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    print(f"Fetching Tabler Icons v{TABLER_VERSION} -> {OUT_DIR}")

    sprite = _fetch(SPRITE_URL)
    (OUT_DIR / "tabler-sprite.svg").write_bytes(sprite)
    print(f"  wrote tabler-sprite.svg ({len(sprite) / 1024:.0f} KiB)")

    index = _build_index(_fetch(META_URL))
    index_path = OUT_DIR / "icons-index.json"
    index_path.write_text(json.dumps(index, separators=(",", ":")), encoding="utf-8")
    print(f"  wrote icons-index.json ({len(index['icons'])} icons)")

    return 0


if __name__ == "__main__":
    sys.exit(main())
