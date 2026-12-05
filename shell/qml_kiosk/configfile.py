"""Where the kiosk finds the config, without Qt.

The bridge reads the whole file; the start in main.py needs one value
(`display.gpu`) before the window exists, which is before the bridge.
"""

from __future__ import annotations

import os
import pathlib

import yaml

ROOT = pathlib.Path(__file__).resolve().parents[2]


def path() -> pathlib.Path:
    """The same file the backend writes.

    $EDGE_CONFIG first, as in the backend; next to the code in a checkout; in
    the user's config directory when installed as a package; the shipped
    defaults when none of those exists.
    """
    if os.environ.get("EDGE_CONFIG"):
        found = pathlib.Path(os.environ["EDGE_CONFIG"])
    elif (ROOT / "pyproject.toml").is_file():
        found = ROOT / "config.local.yaml"
    else:
        config_home = os.environ.get("XDG_CONFIG_HOME") or str(pathlib.Path.home() / ".config")
        found = pathlib.Path(config_home) / "edge-dashboard" / "config.yaml"
    return found if found.is_file() else ROOT / "config.yaml"


def read() -> dict:
    """The parsed config; empty when it is missing or broken."""
    try:
        data = yaml.safe_load(path().read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError):
        return {}
    return data if isinstance(data, dict) else {}
