"""Keeps every test away from this machine's config, installed widgets, wallpapers, store login and notes.

The plugins folder and the token file default to places under the home
directory. A test that installs or signs in would otherwise write there, and
one that lists widgets would see whatever is installed on the developer's
machine.
"""

from __future__ import annotations

from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def _sandbox_plugins_and_token(tmp_path_factory: pytest.TempPathFactory,
                               monkeypatch: pytest.MonkeyPatch) -> None:
    base = tmp_path_factory.mktemp("edge-home")
    monkeypatch.setenv("EDGE_PLUGINS_DIR", str(base / "plugins"))
    monkeypatch.setenv("EDGE_WALLPAPERS_DIR", str(base / "wallpapers"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(base / "config"))
    # The notes file lives under the data directory.
    monkeypatch.setenv("XDG_DATA_HOME", str(base / "data"))
    # Device mode unpacks its release here.
    monkeypatch.setenv("XDG_CACHE_HOME", str(base / "cache"))
    # The test client calls itself "testserver"; the host check would
    # otherwise refuse it like a rebinding page.
    monkeypatch.setenv("EDGE_ALLOWED_HOSTS", "testserver")
    # A settings test that changes display.gpu must not restart the kiosk
    # on this machine's display.
    monkeypatch.setenv("EDGE_KIOSK_RESTART", "0")
    # The settings API saves to $EDGE_CONFIG when it is set, else to
    # config.local.yaml. A test picks its own file; neither the shell's
    # EDGE_CONFIG nor the user's config.local.yaml may be read or written.
    monkeypatch.delenv("EDGE_CONFIG", raising=False)
    from backend import main as main_mod

    monkeypatch.setattr(main_mod, "LOCAL_CONFIG", base / "config.local.yaml")


@pytest.fixture
def plugins_dir() -> Path:
    import os

    return Path(os.environ["EDGE_PLUGINS_DIR"])
