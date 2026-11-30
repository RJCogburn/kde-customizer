"""Themes on every computer: a chosen (synced) themes folder, and git sync between two "computers" through a local
bare repository."""
import shutil
import subprocess

import pytest

from kdecustomizer import spec, system, themesync

pytestmark = pytest.mark.skipif(not shutil.which("git"), reason="needs git")


def _save(name):
    p = system.themes_dir() / name / "theme.toml"
    p.parent.mkdir(parents=True, exist_ok=True)
    spec.save(spec.Theme(name=name), p)
    return p


def test_synced_folder_moves_the_themes(tmp_path):
    _save("Alpha")
    new = themesync.set_folder(tmp_path / "Nextcloud" / "KDE Themes")
    assert system.themes_dir() == new and (new / "Alpha" / "theme.toml").is_file()
    assert "chosen here" in themesync.status()


def test_git_between_two_computers(tmp_path, monkeypatch):
    remote = tmp_path / "remote.git"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(remote)], check=True)
    one, two = tmp_path / "one", tmp_path / "two"
    # computer one
    themesync.set_folder(one, move=False)
    _save("Alpha")
    (one / "Alpha" / "build").mkdir()
    (one / "Alpha" / "build" / "big.bin").write_bytes(b"x")
    assert "synced" in themesync.setup(str(remote))
    # computer two: its own themes, then the same repository
    themesync.set_folder(two, move=False)
    _save("Beta")
    themesync.setup(str(remote))
    assert (two / "Alpha" / "theme.toml").is_file() and not (two / "Alpha" / "build").exists()
    # back on one: gets Beta
    themesync.set_folder(one, move=False)
    assert "synced" in themesync.sync()
    assert (one / "Beta" / "theme.toml").is_file()


def test_not_set_up():
    with pytest.raises(themesync.SyncError, match="not set up"):
        themesync.sync()


def test_cli(tmp_path, capsys):
    from kdecustomizer import cli
    assert cli.main(["sync", "folder", str(tmp_path / "Sync")]) == 0
    assert cli.main(["sync"]) == 1                     # not set up
    assert cli.main(["sync", "status"]) == 0 and str(tmp_path / "Sync") in capsys.readouterr().out
