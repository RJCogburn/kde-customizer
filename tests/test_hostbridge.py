"""Flatpak: host tools through flatpak-spawn stand-ins, the real XDG folders, host themes, services started with
`flatpak run`, updates left to Flatpak. A fake /.flatpak-info and a fake flatpak-spawn that runs things locally."""
import os
import subprocess
from pathlib import Path

import pytest

from kdecustomizer import hostbridge, panelkeeper, playlist, updates

FAKE_SPAWN = """#!/bin/sh
# flatpak-spawn stand-in: drop --host/--watch-bus, log, run here
[ "$1" = --host ] && shift
[ "$1" = --watch-bus ] && shift
echo "$*" >> "$SPAWN_LOG"
# the real one runs on the host, whose PATH has no stand-ins
PATH=$(echo "$PATH" | tr ':' '\\n' | grep -v kdec-host-bin | paste -sd:)
export PATH
exec "$@"
"""


@pytest.fixture
def flatpak(tmp_path, monkeypatch):
    info = tmp_path / "flatpak-info"
    info.write_text("[Application]\nname=io.github.RJCogburn.KDECustomizer\n")
    monkeypatch.setenv("KDEC_FLATPAK_INFO", str(info))
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / "run"))
    monkeypatch.delenv("KDEC_HOSTBRIDGE_DONE", raising=False)
    spawn = tmp_path / "flatpak-spawn"
    spawn.write_text(FAKE_SPAWN)
    spawn.chmod(0o755)
    monkeypatch.setenv("SPAWN_LOG", str(tmp_path / "spawn.log"))
    return str(spawn)


def test_outside_a_flatpak_nothing_changes(monkeypatch):
    monkeypatch.delenv("KDEC_FLATPAK_INFO", raising=False)
    path = os.environ["PATH"]
    assert not hostbridge.in_flatpak() and hostbridge.setup() is False and os.environ["PATH"] == path


def test_setup_bridges_host_tools_and_folders(flatpak, tmp_path):
    assert hostbridge.setup(spawn=flatpak) is True
    home = Path.home()
    assert os.environ["XDG_CONFIG_HOME"] == str(home / ".config")
    bin_ = Path(os.environ["PATH"].split(":")[0])
    assert bin_ == tmp_path / "run" / "kdec-host-bin"
    names = {p.name for p in bin_.iterdir()}
    assert {"qdbus6", "systemctl", "pkexec"} <= names               # the test guards stand in for the host's
    assert "telegram-desktop" not in names                          # not on this "host": no stand-in
    out = subprocess.run(["qdbus6", "org.kde.KWin"], capture_output=True, text=True)
    assert "qdbus6 org.kde.KWin" in (tmp_path / "spawn.log").read_text()    # went through flatpak-spawn
    assert out.returncode == 0
    assert hostbridge.setup(spawn=flatpak) is True                  # once per process


def test_services_and_updates_in_a_flatpak(flatpak):
    assert updates.kind() == "flatpak" and updates.asset_for("flatpak", "9") is None
    assert "flatpak update" in updates.how("flatpak")
    assert panelkeeper.command()[:3] == ["flatpak", "run", "--command=kdec"]
    assert playlist._command()[-2:] == ["playlist", "next"] and playlist._command()[0] == "flatpak"


def test_manifest_and_metadata():
    root = Path(__file__).resolve().parent.parent / "packaging/flatpak"
    manifest = (root / "io.github.RJCogburn.KDECustomizer.yml").read_text()
    assert "base: io.qt.PySide.BaseApp" in manifest and "--talk-name=org.freedesktop.Flatpak" in manifest
    meta = (root / "io.github.RJCogburn.KDECustomizer.metainfo.xml").read_text()
    from kdecustomizer import __version__
    assert f'<release version="{__version__}"' in meta, "add this version to the metainfo <releases>"
