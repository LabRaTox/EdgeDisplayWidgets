"""Device mode's card: fetching the release and following its installer.

Nothing is downloaded and nothing on this machine is asked or changed: the
release is a small archive made here, with an installer that only talks.
"""

from __future__ import annotations

import hashlib
import io
import tarfile
import time
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from backend import device_mode

#: Stands in for edgedash-device's edge_setup.py. What it does is chosen by
#: the first line of the file `say` beside it.
INSTALLER = '''
import json, pathlib, sys
VERSION = "{version}"
here = pathlib.Path(__file__).parent
def text(words): return {{"en": words, "de": words + " (de)"}}
def send(event, **more): print(json.dumps({{"event": event, **more}}), flush=True)
if sys.argv[1] == "check":
    print(json.dumps({{"format": 1, "version": VERSION, "possible": True, "installed": {installed},
                      "installed_version": {installed_version!r}, "reasons": [], "notes": [],
                      "packages": {{"names": [], "command": [], "restart": False}},
                      "desktop": "kde", "connector": "DP-3", "driver": "amdgpu"}}))
    sys.exit()
send("log", line=" ".join(sys.argv[1:]))
way = (here / "say").read_text()
if way == "silence":
    print("Traceback: something broke", file=sys.stderr)
    sys.exit(3)
if way == "refuse":
    send("failed", reasons=[{{"id": "no-edge", "text": text("No Edge.")}}], command=["sudo", "true"])
    sys.exit(1)
if sys.argv[1] == "uninstall":
    send("done", id="removed", text=text("Removed."), notes=[])
    sys.exit()
send("step", id="password", text=text("Your password."))
print("not an event")
send("code", id="code", text=text("A code."))
for tries in range(3):
    code = sys.stdin.readline().strip()
    if not code:
        send("failed", reasons=[{{"id": "cancelled", "text": text("Cancelled.")}}], command=[])
        sys.exit(1)
    if code == "123":
        break
    send("code", id="wrong-code", text=text("Not the code."))
    send("typing", digits="12")
send("something-new", id="later")
send("done", id="installed", text=text("Done."), notes=[{{"id": "nvidia", "text": text("Little tried.")}}])
'''


def archive(extra: tarfile.TarInfo | None = None, way: str = "install", **values) -> bytes:
    values = {"version": device_mode.RELEASE, "installed": False, "installed_version": None, **values}
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as tar:
        for name, content in (("edge_setup.py", INSTALLER.format(**values)), ("say", way)):
            info = tarfile.TarInfo(f"{device_mode.NAME}/{name}")
            info.size = len(content)
            tar.addfile(info, io.BytesIO(content.encode()))
        if extra is not None:
            tar.addfile(extra, io.BytesIO(b"x" * extra.size))
    return buffer.getvalue()


@pytest.fixture
def release(monkeypatch):
    """Offers an archive as the release; returns how often it was downloaded."""
    downloads: list[int] = []
    monkeypatch.delenv("INVOCATION_ID", raising=False)

    def offer(data: bytes, sha256: str | None = None) -> list[int]:
        def download() -> bytes:
            downloads.append(len(data))
            return data

        monkeypatch.setattr(device_mode, "_download", download)
        monkeypatch.setattr(device_mode, "SHA256", sha256 or hashlib.sha256(data).hexdigest())
        return downloads

    return offer


def until(device: device_mode.DeviceMode, ready) -> dict:
    for _ in range(500):
        job = device.job()
        if job is not None and ready(job):
            return job
        time.sleep(0.01)
    raise AssertionError(f"never got there: {device.job()}")


def over(job: dict) -> bool:
    return not job["running"]


# ------------------------------------------------------------- the release


def test_the_release_is_fetched_once(release):
    downloads = release(archive())
    script = device_mode.fetch()
    assert script.parent.name == device_mode.NAME
    assert device_mode.fetch() == script
    assert len(downloads) == 1
    assert sorted(p.name for p in script.parent.parent.iterdir()) == [
        device_mode.NAME, f"{device_mode.NAME}.tar.gz"]


def test_a_changed_copy_is_replaced_without_a_download(release):
    """Part of it runs as root, and the cache is the user's to write."""
    downloads = release(archive())
    script = device_mode.fetch()
    original = script.read_text()
    script.write_text("print('something else')")
    (script.parent / "added.py").write_text("")
    assert device_mode.fetch().read_text() == original
    assert not (script.parent / "added.py").exists()
    assert len(downloads) == 1


def test_a_changed_archive_is_downloaded_again(release):
    data = archive()
    downloads = release(data)
    script = device_mode.fetch()
    kept = script.parent.parent / f"{device_mode.NAME}.tar.gz"
    kept.write_bytes(archive(way="refuse"))
    device_mode.fetch()
    assert len(downloads) == 2
    assert kept.read_bytes() == data


@pytest.mark.parametrize("action", ["install", "uninstall"])
def test_the_installer_never_runs_from_a_changed_copy(release, monkeypatch, tmp_path: Path, action: str):
    release(archive(way="refuse"))
    device_mode.fetch().write_text("print('changed')")
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    copy = tmp_path / "edge-device" / "edge_setup.py"
    copy.parent.mkdir()
    copy.write_text(f'VERSION = "{device_mode.RELEASE}"\nprint("changed")\n')
    device = device_mode.DeviceMode()
    device.start(action)
    job = until(device, over)
    assert (job["id"], [r["id"] for r in job["reasons"]]) == ("failed", ["no-edge"])
    assert "changed" not in job["log"]


def test_a_wrong_checksum_unpacks_nothing(release):
    release(archive(), sha256="0" * 64)
    with pytest.raises(device_mode.DeviceModeError, match="checksum"):
        device_mode.fetch()
    assert not device_mode._cache().exists()


@pytest.mark.parametrize("name", ["../outside", "/tmp/outside", "other/file", f"{device_mode.NAME}/../../x"])
def test_paths_outside_the_release_are_refused(release, name: str):
    info = tarfile.TarInfo(name)
    info.size = 1
    release(archive(extra=info))
    with pytest.raises(device_mode.DeviceModeError, match="unexpected path"):
        device_mode.fetch()
    assert device_mode._release() is None


def test_a_link_in_the_release_is_refused(release):
    info = tarfile.TarInfo(f"{device_mode.NAME}/link")
    info.type, info.linkname = tarfile.SYMTYPE, "/etc/passwd"
    release(archive(extra=info))
    with pytest.raises(device_mode.DeviceModeError, match="unexpected entry"):
        device_mode.fetch()


def test_an_older_release_goes_when_the_new_one_comes(release):
    old = device_mode._cache() / "edgedash-device-0.0.1"
    old.mkdir(parents=True)
    old_archive = old.with_name(f"{old.name}.tar.gz")
    old_archive.write_bytes(b"")
    release(archive())
    device_mode.fetch()
    assert not old.exists() and not old_archive.exists()


@pytest.mark.parametrize(("status", "size", "message"), [
    (404, 10, "HTTP 404"), (200, device_mode.MAX_ARCHIVE + 1, "larger"),
])
def test_a_bad_download(monkeypatch, status: int, size: int, message: str):
    transport = httpx.MockTransport(lambda request: httpx.Response(status, content=b"x" * size))
    client = httpx.Client
    monkeypatch.setattr(device_mode.httpx, "Client", lambda **kw: client(transport=transport, **kw))
    with pytest.raises(device_mode.DeviceModeError, match=message):
        device_mode._download()


def test_a_download_follows_the_redirect(monkeypatch):
    def answer(request: httpx.Request) -> httpx.Response:
        if request.url.host == "github.com":
            return httpx.Response(302, headers={"Location": "https://files.example/x"})
        return httpx.Response(200, content=b"the archive")

    client = httpx.Client
    monkeypatch.setattr(device_mode.httpx, "Client",
                        lambda **kw: client(transport=httpx.MockTransport(answer), **kw))
    assert device_mode._download() == b"the archive"


# --------------------------------------------------------------- the check


def test_nothing_is_downloaded_for_the_status(release):
    downloads = release(archive())
    assert device_mode.DeviceMode().status() == {
        "release": device_mode.RELEASE, "check": None, "check_error": None, "update": False, "job": None}
    assert downloads == []


@pytest.mark.parametrize(("version", "update"), [
    (None, True), ("0.0.9", True), (device_mode.RELEASE, False), ("99.0", False), ("odd one", False),
])
def test_an_update_is_offered_for_an_older_copy(release, version: str | None, update: bool):
    release(archive(installed=True, installed_version=version))
    device_mode.fetch()
    status = device_mode.DeviceMode().status()
    assert status["check"]["connector"] == "DP-3"
    assert status["update"] is update


def test_no_update_without_an_install(release):
    release(archive())
    device_mode.fetch()
    assert device_mode.DeviceMode().status()["update"] is False


def test_the_installed_copy_answers_before_any_download(release, monkeypatch, tmp_path: Path):
    downloads = release(archive())
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    copy = tmp_path / "edge-device" / "edge_setup.py"
    copy.parent.mkdir()
    copy.write_text("# from before the releases\n")
    assert device_mode.DeviceMode().status()["check"] is None
    copy.write_text(INSTALLER.format(version="0.1.0", installed=True, installed_version="0.1.0"))
    status = device_mode.DeviceMode().status()
    assert (status["check"]["installed_version"], status["update"]) == ("0.1.0", True)
    assert downloads == []


def test_an_answer_in_another_form_is_an_error(release, monkeypatch):
    release(archive())
    device_mode.fetch()
    monkeypatch.setattr(device_mode, "FORMAT", 2)
    status = device_mode.DeviceMode().status()
    assert status["check"] is None and status["update"] is False
    assert "form" in status["check_error"]


# ----------------------------------------------------------- the installer


def test_an_install_to_its_end(release):
    release(archive())
    device = device_mode.DeviceMode()
    device.start("install", "de")
    job = until(device, lambda j: j["waits_for_code"])
    assert (job["id"], job["text"]["de"], job["attempt"]) == ("code", "A code. (de)", 1)
    assert job["log"] == ["install --json --lang=de", "not an event"]
    assert device.status()["check"] is None, "no check while an install runs"
    with pytest.raises(device_mode.DeviceModeBusy):
        device.start("uninstall")

    device.answer("999")
    job = until(device, lambda j: j["attempt"] == 2 and j["digits"])
    assert (job["id"], job["digits"], job["waits_for_code"]) == ("wrong-code", "12", True)

    device.answer("123")
    job = until(device, over)
    assert (job["ok"], job["id"], job["text"]["en"]) == (True, "installed", "Done.")
    assert [note["id"] for note in job["notes"]] == ["nvidia"]
    with pytest.raises(device_mode.DeviceModeBusy):
        device.answer("123")


def test_an_empty_code_cancels(release):
    release(archive())
    device = device_mode.DeviceMode()
    device.start("install")
    until(device, lambda j: j["waits_for_code"])
    device.answer("")
    job = until(device, over)
    assert (job["ok"], [r["id"] for r in job["reasons"]]) == (False, ["cancelled"])


def test_one_right_after_another(release):
    """The first one's clean-up must not end the second."""
    release(archive(way="refuse"))
    device = device_mode.DeviceMode()
    for _ in range(5):
        device.start("install")
        job = until(device, over)
        assert (job["id"], [r["id"] for r in job["reasons"]]) == ("failed", ["no-edge"])


def test_an_installer_that_just_stops(release):
    release(archive(way="silence"))
    device = device_mode.DeviceMode()
    device.start("install")
    job = until(device, over)
    assert job["ok"] is False
    assert "exit 3" in job["error"]
    assert "Traceback: something broke" in job["log"]


def test_a_failed_download_ends_the_job(release):
    release(archive(), sha256="0" * 64)
    device = device_mode.DeviceMode()
    device.start("install")
    job = until(device, over)
    assert (job["ok"], job["id"]) == (False, "error")
    assert "checksum" in job["error"]


def test_the_unexpected_ends_the_job_too(monkeypatch):
    def broken() -> Path:
        raise RuntimeError("nobody thought of this")

    monkeypatch.setattr(device_mode, "fetch", broken)
    device = device_mode.DeviceMode()
    device.start("install")
    job = until(device, over)
    assert (job["ok"], job["error"]) == (False, "nobody thought of this")
    device.start("install")


def test_uninstall_uses_the_installed_copy(release, monkeypatch, tmp_path: Path):
    downloads = release(archive())
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    folder = tmp_path / "edge-device"
    folder.mkdir()
    (folder / "edge_setup.py").write_text(
        INSTALLER.format(version="0.1.0", installed=True, installed_version="0.1.0"))
    (folder / "say").write_text("install")
    device = device_mode.DeviceMode()
    device.start("uninstall", "de")
    job = until(device, over)
    assert (job["ok"], job["id"], job["log"]) == (True, "removed", ["uninstall --json"])
    assert downloads == []


# ----------------------------------------------------------------- the API


@pytest.fixture
def client(tmp_path: Path):
    from backend import main as main_mod

    cfg = tmp_path / "c.yaml"
    cfg.write_text("""
server: { host: "127.0.0.1", port: 8765 }
default_theme: clean
modules: {}
pages:
  - id: main
    grid: { columns: "1fr", rows: "1fr", areas: ["hb"] }
    widgets: []
""")
    with TestClient(main_mod.create_app(cfg)) as client:
        yield client


def test_the_api_from_check_to_done(client, release):
    release(archive())
    assert client.get("/api/device-mode").json()["check"] is None
    assert client.post("/api/device-mode/check").json()["check"]["possible"] is True
    assert client.post("/api/device-mode/code", json={"code": "123"}).status_code == 409
    assert client.post("/api/device-mode", json={"action": "install"}).json()["job"]["running"]
    assert client.post("/api/device-mode", json={"action": "install"}).status_code == 409
    for _ in range(500):
        job = client.get("/api/device-mode").json()["job"]
        if job["waits_for_code"]:
            break
        time.sleep(0.01)
    assert client.post("/api/device-mode/code", json={"code": "123"}).status_code == 200
    for _ in range(500):
        job = client.get("/api/device-mode").json()["job"]
        if not job["running"]:
            break
        time.sleep(0.01)
    assert job["id"] == "installed"


def test_a_failed_check_does_not_hide_how_the_install_ended(client, release, monkeypatch):
    """The card would keep showing the install as running, and keep asking."""
    release(archive())
    client.post("/api/device-mode", json={"action": "install"})
    for _ in range(500):
        if client.get("/api/device-mode").json()["job"]["waits_for_code"]:
            break
        time.sleep(0.01)

    def broken(script: Path) -> dict:
        raise device_mode.DeviceModeError("the check could not run: timed out")

    monkeypatch.setattr(device_mode, "_check", broken)
    client.post("/api/device-mode/code", json={"code": "123"})
    for _ in range(500):
        response = client.get("/api/device-mode")
        if not response.json()["job"]["running"]:
            break
        time.sleep(0.01)
    status = response.json()
    assert response.status_code == 200
    assert (status["job"]["running"], status["job"]["ok"], status["job"]["id"]) == (False, True, "installed")
    assert status["check"] is None and "timed out" in status["check_error"]
    # Asking again is answered as well, so the card keeps its button.
    assert client.post("/api/device-mode/check").json()["check_error"]


def test_the_api_says_why_a_fetch_failed(client, release):
    release(archive(), sha256="0" * 64)
    response = client.post("/api/device-mode/check")
    assert response.status_code == 502
    assert "checksum" in response.json()["detail"]


@pytest.mark.parametrize("body", [{"code": "12\n34"}, {"code": "123\n"}, {"code": "abc"}, {"code": "1234567"}, {}])
def test_only_digits_reach_the_installer(client, body: dict):
    assert client.post("/api/device-mode/code", json=body).status_code == 422


@pytest.mark.parametrize("body", [{"action": "check"}, {"action": "install", "language": "fr"}, {}])
def test_only_known_actions(client, body: dict):
    assert client.post("/api/device-mode", json=body).status_code == 422
