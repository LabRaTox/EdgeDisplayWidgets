"""Updates of Edge Dash itself: finding, offering, installing, going back.

GitHub is a function here. `get.sh`, `install.sh`, `systemctl`, `curl` and
`pkexec` are stand-ins in a PATH of their own, so nothing is installed and the
running services are left alone.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend import tray, updates
from backend.main import create_app

ROOT = Path(__file__).resolve().parents[1]
NEW = "99.1.0"
OLD = "1.0.0"
PACKAGE = b"package bytes"
FOLDER_ASSET = f"edgedash-{NEW}-x86_64-linux.tar.gz"
ARCH_ASSET = f"edge-dashboard-{NEW}-1-x86_64.pkg.tar.zst"


def release(version: str, *names: str, digest: str | None = None) -> dict:
    digest = "sha256:" + hashlib.sha256(PACKAGE).hexdigest() if digest is None else digest
    return {
        "tag_name": f"v{version}", "body": "## New\n\n- Something",
        "html_url": "https://example.org", "published_at": "2026-12-08T18:29:08Z",
        "assets": [{"name": n, "browser_download_url": "https://example.org/package",
                    "digest": digest, "state": "uploaded"} for n in names],
    }


@pytest.fixture
def github(monkeypatch):
    """What GitHub answers; set `answer` to change it."""
    class GitHub:
        answer: object = None

    def fetch(url, accept, limit, sink):
        sink(PACKAGE if url.endswith("/package") else json.dumps(GitHub.answer).encode())

    monkeypatch.setattr(updates, "_fetch", fetch)
    return GitHub


@pytest.fixture
def service(tmp_path):
    made = updates.Updates(current=OLD, url="http://x", enabled=lambda: True,
                           directory=tmp_path / "update")
    made.kind = "folder"
    return made


# ------------------------------------------------------------------ offering


async def test_a_newer_release_is_offered_once(service, github):
    github.answer = release(NEW, FOLDER_ASSET)
    status = await service.check()
    assert status["available"]["version"] == NEW
    assert "Something" in status["available"]["notes"]
    assert status["job"] is None
    assert service.claim_notification() == NEW
    assert service.claim_notification() is None


@pytest.mark.parametrize("version", [OLD, "0.9.9"])
async def test_nothing_older_is_offered(service, github, version):
    github.answer = release(version, f"edgedash-{version}-x86_64-linux.tar.gz")
    assert (await service.check())["available"] is None


async def test_not_before_the_files_are_there(service, github):
    github.answer = release(NEW, ARCH_ASSET)
    assert (await service.check())["available"] is None
    service.kind = "arch"
    assert service.status()["available"] is not None


async def test_a_checkout_is_told_but_never_changed(service, github):
    service.kind = "checkout"
    github.answer = release(NEW)
    status = await service.check()
    assert status["available"] and not status["installable"]
    with pytest.raises(updates.UpdateError, match="not_installable"):
        service.install(NEW)


async def test_only_the_offered_version_installs(service, github):
    github.answer = release(NEW, FOLDER_ASSET)
    await service.check()
    with pytest.raises(updates.UpdateError, match="not_offered"):
        service.install("99.2.0")


@pytest.mark.parametrize("answer", [
    release("latest"), release("1.0.0; rm -rf ~"), release("../../x"), release(""), [],
])
async def test_unusable_answers_are_refused(service, github, answer):
    github.answer = answer
    with pytest.raises(updates.UpdateError, match="release_unreadable"):
        await service.check()


@pytest.mark.parametrize(("digest", "code"), [
    ("sha256:" + "0" * 64, "checksum_wrong"), ("", "no_checksum"),
])
async def test_a_package_without_the_right_checksum_is_refused(
        service, github, monkeypatch, digest, code):
    monkeypatch.setattr(updates, "_output", lambda *_: "")
    service.kind = "arch"
    github.answer = release(NEW, ARCH_ASSET, digest=digest)
    await service.check()
    with pytest.raises(updates.UpdateError, match=code):
        service.install(NEW)
    assert not list(service.dir.glob("*.zst*"))
    assert service.job() is None


async def test_the_installer_gets_what_it_needs(service, github, monkeypatch, tmp_path):
    started = {}
    monkeypatch.setattr(updates, "_output", lambda *c: str(os.getppid()) if "show" in c else "enabled")
    monkeypatch.setattr(updates.Updates, "_start", lambda _s, script, env, as_service: started.update(
        env, script=script, as_service=as_service))
    # `uv run` stands between systemd and the backend.
    monkeypatch.setenv("UV", "/opt/uv/bin/uv")
    github.answer = release(NEW, FOLDER_ASSET)
    await service.check()
    service.install(NEW)
    assert started["as_service"] and started["UPDATE_ENABLED"] == "1"
    assert (started["UPDATE_FROM"], started["UPDATE_TO"]) == (OLD, NEW)
    assert started["UPDATE_TARGET"] == str(ROOT)
    assert started["PATH"].startswith("/opt/uv/bin:")
    assert started["script"].is_file() and (service.dir / "get.sh").is_file()
    assert service.job()["phase"] == "running"
    with pytest.raises(updates.UpdateError, match="already_running"):
        service.install(NEW)


def test_where_the_installation_came_from(tmp_path, monkeypatch):
    monkeypatch.setattr(updates, "ROOT", tmp_path)
    monkeypatch.setattr(updates.platform, "machine", lambda: "x86_64")
    monkeypatch.setattr(updates, "_output", lambda *_: "")
    assert updates.install_kind() == "other"
    monkeypatch.setattr(updates.shutil, "which", lambda name: f"/usr/bin/{name}")
    monkeypatch.setattr(updates, "_output", lambda *_: "edge-dashboard")
    assert updates.install_kind() == "arch"
    (tmp_path / "pyproject.toml").touch()
    (tmp_path / ".venv").mkdir()
    assert updates.install_kind() == "other"
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts" / "get.sh").touch()
    assert updates.install_kind() == "folder"
    monkeypatch.setattr(updates.platform, "machine", lambda: "aarch64")
    assert updates.install_kind() == "other"
    (tmp_path / ".git").mkdir()
    assert updates.install_kind() == "checkout"


# --------------------------------------------------------------------- state


def test_the_state_of_an_installation(service):
    service.dir.mkdir()

    def job(**state):
        service.state_file.write_text(json.dumps({"from": OLD, "to": NEW, **state}))
        return service.job()

    assert job(phase="running", pid=os.getpid())["phase"] == "running"
    ended = subprocess.Popen(["true"])
    ended.wait()
    assert job(phase="running", pid=ended.pid)["error"] == "interrupted"
    assert job(phase="running", pid=0)["phase"] == "running"
    service.dismiss()
    assert service.state_file.exists(), "one under way cannot be dismissed"
    assert job(phase="done")["restart_needed"]
    assert job(phase="failed", error="<b>")["error"] == "install"
    service.current = "9.0.0"
    assert job(phase="done") is None, "another version was installed by hand since"
    assert job(phase="failed", error="install") is None
    service.current = OLD
    job(phase="done")
    service.dismiss()
    assert service.job() is None
    service.state_file.write_text("{broken")
    assert service.job() is None


def test_script_and_backend_agree():
    script = updates.SCRIPT.read_text()
    errors = set(re.findall(r"state failed (\w+)", script)) | set(re.findall(r"error=(\w+)", script))
    assert errors == updates.SCRIPT_ERRORS
    dirs = re.compile(r"^CODE_DIRS=\((.+)\)$", re.M)
    get = (ROOT / "scripts" / "get.sh").read_text()
    assert dirs.search(script)[1] == dirs.search(get)[1]


# ---------------------------------------------------------------- the script


def stub(folder: Path, name: str, text: str) -> None:
    path = folder / name
    path.write_text("#!/usr/bin/env bash\n" + text)
    path.chmod(0o755)


REPLACE = f"""rm -rf backend gui
mkdir -p backend gui; echo '__version__ = "{NEW}"' > backend/__init__.py
echo new > pyproject.toml; echo new > .venv/kept"""


@pytest.fixture
def run(tmp_path):
    """Runs the real update.sh against a stand-in of an installation."""
    target, work, bin_ = tmp_path / "app", tmp_path / "update", tmp_path / "bin"
    calls = tmp_path / "calls"

    def run_(*, get="", answers=True, kind="folder", pkexec="exit 0", service="1", enabled="1",
             reinstall="exit 0", kiosk="echo 7"):
        for folder in (*(target / d for d in ("backend", "gui/node_modules", "scripts", ".venv",
                                              "gui/src-tauri/target/release")), work, bin_):
            folder.mkdir(parents=True)
        (target / "backend/__init__.py").write_text(f'__version__ = "{OLD}"\n')
        (target / "gui/old").write_text("old")
        (target / "gui/src-tauri/target/release/edgedash").write_text("old window")
        (target / "gui/src-tauri/target/big").write_text("big")
        (target / ".venv/kept").write_text("old")
        (target / "pyproject.toml").write_text("old")
        (target / "config.local.yaml").write_text("mine")
        calls.write_text("")
        (target / "scripts/install.sh").write_text(f'echo "reinstall $*" >> "{calls}"\n{reinstall}\n')
        # Only asking for the kiosk's process changes nothing, so it is no call.
        stub(bin_, "systemctl", f'''cd "{target}" 2>/dev/null
case "$*" in *MainPID*) {kiosk} ;; *) echo "systemctl $*" >> "{calls}" ;; esac
''')
        stub(bin_, "pkexec", f'echo "pkexec $*" >> "{calls}"\n{pkexec}\n')
        # Asked for its version, the backend names the one in the folder.
        said = "$(sed -n 's/.*\"\\(.*\\)\".*/\\1/p' backend/__init__.py)" if kind == "folder" else NEW
        there = f'cd "{target}"; v={said}' if answers else f'cd "{target}"; v={said}; [ "$v" = "{OLD}" ] || exit 7'
        stub(bin_, "curl", f'{there}\necho "{{\\"ok\\":true,\\"version\\":\\"$v\\"}}"\n')
        (work / "get.sh").write_text(
            f'echo "get $* $EDGE_VERSION" >> "{calls}"\ncd "$EDGE_INSTALL_DIR"\n{get}\n')
        package = work / "package.zst"
        package.write_bytes(PACKAGE)
        subprocess.run(["bash", str(updates.SCRIPT)], check=False, capture_output=True, timeout=30, env={
            **os.environ, "PATH": f"{bin_}:{os.environ['PATH']}",
            "UPDATE_KIND": kind, "UPDATE_FROM": OLD, "UPDATE_TO": NEW, "UPDATE_DIR": str(work),
            "UPDATE_TARGET": str(target), "UPDATE_PACKAGE": str(package), "UPDATE_URL": "http://x",
            "UPDATE_SERVICE": service, "UPDATE_ENABLED": enabled, "UPDATE_WAIT": "1",
            "UPDATE_SETTLE": "0", "UPDATE_PAUSE": "0",
        })
        state = json.loads((work / "state.json").read_text())
        return (state["phase"], state["error"]), calls.read_text()

    run_.target, run_.work = target, work
    return run_


def installed(target: Path) -> str:
    return re.search(r'"(.+)"', (target / "backend/__init__.py").read_text())[1]


def test_folder_update(run):
    state, calls = run(get=REPLACE)
    assert state == ("done", "")
    assert installed(run.target) == NEW
    assert f"get  {NEW}" in calls
    assert not (run.work / "previous").exists()
    assert (run.target / "config.local.yaml").read_text() == "mine"


@pytest.mark.parametrize(("setup", "options"), [
    ({"enabled": "0"}, "--no-autostart"),
    ({"service": "0"}, "--no-start --no-autostart"),
])
def test_what_was_switched_off_stays_off(run, setup, options):
    state, calls = run(get=REPLACE, **setup)
    assert state == ("done", "")
    assert f"get {options} {NEW}" in calls and "systemctl" not in calls


def test_the_kiosk_keeps_its_pyside(run):
    (run.target / ".venv-kiosk").mkdir(parents=True)
    _, calls = run(get=REPLACE)
    assert "--kiosk-pyside=pypi" in calls


def test_failing_before_anything_was_replaced_changes_nothing(run):
    state, calls = run(get="exit 1")
    assert state == ("failed", "install")
    assert "systemctl" not in calls and "reinstall" not in calls
    assert installed(run.target) == OLD


@pytest.mark.parametrize(("get", "answers", "error"), [
    ("rm -rf backend gui; echo new > pyproject.toml; exit 1", True, "install"),
    (REPLACE, False, "start"),
])
def test_the_old_version_comes_back(run, get, answers, error):
    state, calls = run(get=get, answers=answers)
    assert state == ("failed", error)
    assert installed(run.target) == OLD
    assert (run.target / "pyproject.toml").read_text() == "old"
    assert (run.target / ".venv/kept").read_text() == "old"
    assert (run.target / "gui/src-tauri/target/release/edgedash").read_text() == "old window"
    assert not (run.target / "gui/src-tauri/target/big").exists(), "a build is not worth saving"
    assert (run.target / "config.local.yaml").read_text() == "mine"
    assert "reinstall --no-build" in calls
    assert not (run.work / "previous").exists()


def test_going_back_works_without_the_old_installer(run):
    state, calls = run(get=REPLACE, answers=False, reinstall="exit 1")
    assert state == ("failed", "start")
    assert "restart edge-dashboard.service edge-kiosk.service" in calls


def test_arch_update(run):
    state, calls = run(kind="arch")
    assert state == ("done", "")
    assert "pkexec pacman -U --noconfirm" in calls
    assert "--user restart edge-dashboard.service" in calls
    assert "try-restart edge-kiosk.service" in calls
    assert not (run.work / "package.zst").exists()


#: A kiosk that the new version starts over and over, with a new process each time.
CRASHING = f"if grep -q {NEW} backend/__init__.py; then echo $RANDOM$RANDOM; else echo 7; fi"


def test_a_display_that_stays_black_is_no_success(run):
    state, _ = run(get=REPLACE, kiosk=CRASHING)
    assert state == ("failed", "start")
    assert installed(run.target) == OLD


def test_a_kiosk_that_did_not_run_before_does_not_count(run):
    state, _ = run(get=REPLACE, kiosk="echo 0")
    assert state == ("done", "")
    assert installed(run.target) == NEW


def test_arch_says_when_the_display_stays_black(run):
    crashing = 'if [ -e ../restarted ]; then echo $RANDOM$RANDOM; else echo 7; fi'
    state, _ = run(kind="arch", kiosk=crashing, pkexec='touch "$UPDATE_DIR/../restarted"')
    assert state == ("failed", "kiosk_arch")


def test_a_cancelled_password_changes_nothing(run):
    state, calls = run(kind="arch", pkexec="exit 126")
    assert state == ("failed", "pacman")
    assert "systemctl" not in calls


# ----------------------------------------------------------------- around it


def test_the_api_and_the_window_hear_of_it(github, tmp_path, monkeypatch):
    config = tmp_path / "config.yaml"
    config.write_text("modules: {}\n")
    app = create_app(config)
    with TestClient(app) as client, client.websocket_connect("/ws") as ws:
        assert client.get("/api/settings").json()["update_check"] is True
        assert client.get("/api/update").json()["available"] is None
        github.answer = release(NEW)
        app.state.updater.kind = "checkout"
        assert client.post("/api/update/check").json()["available"]["version"] == NEW
        frame = ws.receive_json()
        while frame.get("event") != "update":
            frame = ws.receive_json()
        assert frame["update"]["available"]["version"] == NEW
        assert app.state.tray.update_version == NEW
        refused = client.post("/api/update/install", json={"version": NEW})
        assert (refused.status_code, refused.json()["detail"]) == (409, "not_installable")
        github.answer = []
        assert client.post("/api/update/check").status_code == 502


def test_the_tray_menu_offers_the_update():
    item = tray.SystemTray(url="http://x", language="de")
    assert len(item._entries()) == 3
    item.offer_update(NEW)
    assert item._entries()[0]["label"] == f"Update auf {NEW} …"
    item.offer_update("")
    assert len(item._entries()) == 3
    for language in tray.LABELS:
        assert tray.LABELS[language].keys() == tray.LABELS["en"].keys()
        assert NEW in tray.SystemTray(url="", language=language).update_texts(NEW)[0]
