"""scripts/window-rule.sh on KDE Plasma: the user's other rules stay.

KWin 6.8 deletes every rule that is missing from General/rules, if it finds
that key. The programs the script calls are stand-ins, so nothing asks or
changes the desktop these tests run on.
"""

from __future__ import annotations

import configparser
import os
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "window-rule.sh"
KIOSK = "edge-dashboard-kiosk"

#: kwriteconfig6 and kreadconfig6 in one, for the arguments the script uses.
KCONFIG = """#!{python}
import argparse, configparser, os, pathlib, sys
p = argparse.ArgumentParser()
p.add_argument("--file"); p.add_argument("--group"); p.add_argument("--key")
p.add_argument("--type"); p.add_argument("--delete", action="store_true")
p.add_argument("value", nargs="?")
a = p.parse_args()
path = pathlib.Path(os.environ["XDG_CONFIG_HOME"]) / a.file
c = configparser.RawConfigParser(); c.optionxform = str
c.read(path)
if "read" in sys.argv[0]:
    print(c.get(a.group, a.key, fallback=""))
    sys.exit()
if a.delete:
    if c.has_section(a.group): c.remove_option(a.group, a.key)
else:
    if not c.has_section(a.group): c.add_section(a.group)
    c.set(a.group, a.key, a.value)
with path.open("w") as f: c.write(f, space_around_delimiters=False)
"""


@pytest.fixture
def run(tmp_path):
    tools, config = tmp_path / "bin", tmp_path / "config"
    tools.mkdir()
    config.mkdir()

    def tool(name: str, text: str) -> None:
        (tools / name).write_text(text, encoding="utf-8")
        (tools / name).chmod(0o755)

    for name in ("kwriteconfig6", "kreadconfig6"):
        tool(name, KCONFIG.format(python=sys.executable))
    for name in ("busctl", "kscreen-doctor"):
        tool(name, "#!/bin/sh\nexit 1\n")

    def go(version: str, general: str) -> configparser.RawConfigParser:
        tool("kwin_wayland", f"#!/bin/sh\necho 'kwin {version}'\n")
        rules = config / "kwinrulesrc"
        rules.write_text(f"[General]\n{general}\n[mine]\nabove=true\n", encoding="utf-8")
        env = {
            "PATH": f"{tools}:{os.environ['PATH']}", "HOME": str(tmp_path),
            "XDG_CONFIG_HOME": str(config), "XDG_CURRENT_DESKTOP": "KDE",
            "XDG_SESSION_TYPE": "wayland", "EDGE_KIOSK_KEEP_SCALE": "1",
        }
        for _ in range(2):      # a second run changes nothing
            subprocess.run(["bash", str(SCRIPT)], env=env, check=True, capture_output=True)
        written = configparser.RawConfigParser()
        written.optionxform = str
        written.read(rules)
        assert written.get("mine", "above") == "true"
        assert written.get(KIOSK, "wmclass") == "edge-dashboard"
        return written

    return go


@pytest.mark.parametrize("general", ["Order=mine\n", "Order=mine\nrules=mine\ncount=1\n", ""])
def test_kwin_6_8_gets_no_list_that_leaves_rules_out(run, general):
    written = run("6.8.4", general)
    assert not written.has_option("General", "rules")
    assert not written.has_option("General", "count")


@pytest.mark.parametrize("version", ["5.27.11", "6.7.5", "6.8.0"])
def test_a_list_in_use_gets_the_kiosk_added(run, version):
    written = run(version, "count=1\nrules=mine\n")
    assert written.get("General", "rules") == f"mine,{KIOSK}"
    assert written.get("General", "count") == "2"


def test_older_kwin_without_a_list_gets_one(run):
    assert run("6.7.5", "").get("General", "rules") == KIOSK
