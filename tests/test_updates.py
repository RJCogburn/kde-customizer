"""Updating this copy: download from the release, check SHA256SUMS, replace (AppImage / tarball / packages), and the
CLI + GUI around it. A local fake GitHub serves the release; pkexec is a test guard (refuses)."""
import hashlib
import http.server
import io
import json
import os
import tarfile
import threading
from pathlib import Path

import pytest

from conftest import pyside6
from kdecustomizer import __version__, updates

NEW = "9.9.9"


@pytest.fixture
def github(monkeypatch):
    files: dict[str, bytes] = {}
    state = {"bad": set()}

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            base = f"http://127.0.0.1:{srv.server_port}"
            if self.path == "/latest":
                body = json.dumps({"tag_name": f"v{NEW}", "html_url": f"{base}/page", "assets": [
                    {"name": n, "browser_download_url": f"{base}/f/{n}"} for n in [*files, "SHA256SUMS"]]}).encode()
            elif self.path == "/f/SHA256SUMS":
                body = "".join(f"{hashlib.sha256(b'x' if n in state['bad'] else d).hexdigest()}  {n}\n"
                               for n, d in files.items()).encode()
            else:
                body = files[self.path.removeprefix("/f/")]
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass
    srv = http.server.HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    monkeypatch.setattr(updates, "API", f"http://127.0.0.1:{srv.server_port}/latest")
    yield files, state
    srv.shutdown()


def test_appimage_is_replaced_in_place(tmp_path, monkeypatch, github):
    files, state = github
    files[f"KDE_Customizer-{NEW}-x86_64.AppImage"] = b"new appimage"
    app = tmp_path / "Apps" / "KDE_Customizer-0.1.0-x86_64.AppImage"
    app.parent.mkdir()
    app.write_bytes(b"old")
    monkeypatch.setenv("APPIMAGE", str(app))
    seen = []
    assert updates.update(progress=lambda d, t: seen.append((d, t))) == str(app)
    assert app.read_bytes() == b"new appimage" and os.access(app, os.X_OK)
    assert seen[-1] == (12, 12) and list(app.parent.iterdir()) == [app]       # no leftovers


def test_a_bad_download_changes_nothing(tmp_path, monkeypatch, github):
    files, state = github
    name = f"KDE_Customizer-{NEW}-x86_64.AppImage"
    files[name] = b"tampered"
    state["bad"].add(name)
    app = tmp_path / "Apps" / "K.AppImage"
    app.parent.mkdir()
    app.write_bytes(b"old")
    monkeypatch.setenv("APPIMAGE", str(app))
    with pytest.raises(updates.UpdateError, match="checksum"):
        updates.update()
    assert app.read_bytes() == b"old" and list(app.parent.iterdir()) == [app]


def test_tarball_runs_the_new_install_script(tmp_path, monkeypatch, github):
    files, _ = github
    monkeypatch.delenv("APPIMAGE", raising=False)
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tf:
        script = f'echo "installed {NEW} $*" > "$HOME/marker"\n'.encode()
        info = tarfile.TarInfo(f"kde-customizer-{NEW}-x86_64/install.sh")
        info.size, info.mode = len(script), 0o755
        tf.addfile(info, io.BytesIO(script))
    files[f"kde-customizer-{NEW}-x86_64.tar.gz"] = buf.getvalue()
    appdir = Path.home() / ".local/opt/kde-customizer"
    (appdir / "python").mkdir(parents=True)
    (appdir / "update-check").touch()
    assert updates.kind(appdir / "python") == "tarball"
    new = updates.update(prefix=appdir / "python")
    assert (Path.home() / "marker").read_text().strip() == f"installed {NEW}"     # user install: no --system
    assert new == str(appdir / "bin/kdec-gui")


def test_packages_go_through_the_package_manager(tmp_path, monkeypatch, github):
    files, _ = github
    files[f"kde-customizer_{NEW}-1_amd64.deb"] = b"deb"
    files[f"kde-customizer-{NEW}-1-any.pkg.tar.zst"] = b"pkg"
    assert updates._package_command("arch", Path("/p.zst"))[:3] == ["pkexec", "pacman", "-U"]
    assert updates._package_command("deb", Path("/p.deb"))[0] == "pkexec"
    with pytest.raises(updates.UpdateError, match="failed"):                    # the guard pkexec refuses
        updates.update(k="arch")


def test_source_checkouts_are_told_what_to_do(github):
    assert updates.kind(here="/home/me/src/kde-customizer/src/kdecustomizer/updates.py") == "source"
    assert updates.kind(here="/tmp/nowhere/site-packages/kdecustomizer/updates.py") == "pip"
    with pytest.raises(updates.UpdateError, match="git pull"):
        updates.update(k="source")


def test_cli_update(github, capsys, monkeypatch):
    from kdecustomizer import cli
    monkeypatch.delenv("APPIMAGE", raising=False)
    assert cli.main(["update", "--check"]) == 0
    assert f"{NEW} is available (you have {__version__}" in capsys.readouterr().out
    monkeypatch.setattr(updates, "newer", lambda v, c=__version__: False)
    assert cli.main(["update"]) == 0 and "latest version" in capsys.readouterr().out


@pytest.mark.skipif(not pyside6(), reason="needs PySide6")
def test_update_dialog(qapp, tmp_path, monkeypatch, github):
    import time
    from PySide6.QtCore import QCoreApplication
    from kdecustomizer.gui.update_dialog import UpdateDialog
    files, _ = github
    files[f"KDE_Customizer-{NEW}-x86_64.AppImage"] = b"new"
    app = tmp_path / "K.AppImage"
    app.write_bytes(b"old")
    monkeypatch.setenv("APPIMAGE", str(app))

    def wait(cond):
        for _ in range(250):
            QCoreApplication.processEvents()
            if cond():
                return
            time.sleep(0.02)
        raise AssertionError(d.text.text())
    d = UpdateDialog(None)
    try:
        wait(lambda: d.go.isVisibleTo(d))
        assert f"{NEW} is available" in d.text.text()
        got = []
        d.restart.connect(got.append)
        d.go.click()
        wait(lambda: d.again.isVisibleTo(d))
        assert app.read_bytes() == b"new"
        d.again.click()
        assert got == [str(app)]
    finally:
        d.done(0)


def test_versioned_appimage_name_follows_and_launchers_are_repointed(tmp_path, monkeypatch, github):
    files, _ = github
    files[f"KDE_Customizer-{NEW}-x86_64.AppImage"] = b"new"
    app = tmp_path / "Apps" / f"KDE_Customizer-{__version__}-x86_64.AppImage"
    app.parent.mkdir()
    app.write_bytes(b"old")
    monkeypatch.setenv("APPIMAGE", str(app))
    menu = Path(os.environ["XDG_DATA_HOME"]) / "applications" / "appimagekit-kde.desktop"
    menu.parent.mkdir(parents=True)
    menu.write_text(f"[Desktop Entry]\nExec={app} %F\n")
    unit = Path(os.environ["XDG_CONFIG_HOME"]) / "systemd/user/kdec-panel-keeper.service"
    unit.parent.mkdir(parents=True)
    unit.write_text(f"[Service]\nExecStart={app} panel-keeper run\n")
    new = Path(updates.update())
    assert new.name == f"KDE_Customizer-{NEW}-x86_64.AppImage" and new.read_bytes() == b"new"
    assert list(app.parent.iterdir()) == [new]
    assert str(new) in menu.read_text() and str(new) in unit.read_text() and str(app) not in unit.read_text()


def test_release_notes_since_a_version(monkeypatch):
    rels = [{"tag_name": v, "body": f"notes {v}"} for v in ("v0.1.40", "v0.1.35", "v0.1.33", "v0.1.30")]
    rels.append({"tag_name": "v0.1.36", "body": "draft", "draft": True})

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            body = json.dumps(rels).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass
    srv = http.server.HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        notes = updates.notes_since("0.1.31", "0.1.35", url=f"http://127.0.0.1:{srv.server_port}/releases")
    finally:
        srv.shutdown()
    assert notes == [("0.1.35", "notes v0.1.35"), ("0.1.33", "notes v0.1.33")]


@pytest.mark.skipif(not pyside6(), reason="needs PySide6")
def test_whats_new_shows_once_after_an_update(qapp, monkeypatch):
    from PySide6.QtCore import QSettings
    from kdecustomizer.gui import whats_new
    s = QSettings("kdecustomizer", "kdec-gui")
    s.remove(whats_new.KEY)
    assert whats_new.pending() is None                      # first run: nothing to show
    s.setValue(whats_new.KEY, "0.0.1")
    assert whats_new.pending() == "0.0.1"                   # updated since: show it…
    assert whats_new.pending() is None                      # …once
    monkeypatch.setattr(updates, "notes_since", lambda old: [("9.9.9", "- **Big** thing")])
    d = whats_new.WhatsNewDialog("0.0.1")
    import time
    from PySide6.QtCore import QCoreApplication
    for _ in range(100):
        QCoreApplication.processEvents()
        if "Big" in d.text.toPlainText():
            break
        time.sleep(0.02)
    assert "Big thing" in d.text.toPlainText()
    d.done(0)
