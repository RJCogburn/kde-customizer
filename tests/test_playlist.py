"""Theme playlist: list, schedule -> systemd timer, next theme (built + installed without login/boot), CLI, GUI;
and the AppImage entrypoint knowing every CLI command."""
import re
from pathlib import Path

import pytest

from conftest import pyside6
from kdecustomizer import playlist, spec


def _themes(tmp_path, n=3):
    out = []
    for i in range(n):
        p = tmp_path / f"t{i}" / "theme.toml"
        p.parent.mkdir()
        spec.save(spec.Theme(name=f"Turn {i}"), p)
        out.append(str(p))
    return out


def test_order_skips_missing_and_wraps(tmp_path):
    paths = _themes(tmp_path)
    playlist.add(paths)
    Path(paths[1]).unlink()
    assert [playlist.next_theme() for _ in range(4)] == [paths[0], paths[2], paths[0], paths[2]]
    assert "(missing)" in playlist.status()


def test_schedule_and_units(tmp_path):
    playlist.add(_themes(tmp_path, 2))
    for every, at, cal in (("hour", "07:30", "hourly"), ("6h", "07:30", "*-*-* 00/6:30:00"),
                           ("day", "07:30", "*-*-* 07:30:00"), ("week", "21:05", "Mon *-*-* 21:05:00")):
        assert playlist.on_calendar({"every": every, "at": at}) == cal
    with pytest.raises(ValueError):
        playlist.save({**playlist.load(), "at": "25:00"})
    assert "two themes" not in playlist.enable()             # systemctl is a test guard (succeeds)
    timer = (playlist.unit_dir() / "kdec-playlist.timer").read_text()
    assert "OnCalendar=*-*-* 07:00:00" in timer and "Persistent=true" in timer
    assert "playlist next" in (playlist.unit_dir() / "kdec-playlist.service").read_text()
    playlist.disable()
    assert not (playlist.unit_dir() / "kdec-playlist.timer").exists()


def test_needs_two_themes(tmp_path):
    playlist.add(_themes(tmp_path, 1))
    with pytest.raises(RuntimeError, match="two themes"):
        playlist.enable()


def test_apply_next_builds_and_skips_password_parts(tmp_path):
    playlist.add(_themes(tmp_path, 2))
    calls = []
    path, code = playlist.apply_next(tmp_path / "b", run=lambda cmd: calls.append(cmd) or type("R", (), {"returncode": 0})())
    assert path.endswith("t0/theme.toml") and code == 0
    assert calls[0][1].endswith("install.sh") and "--no-login" in calls[0] and "--no-boot" in calls[0]
    assert "--layout" not in calls[0]


def test_cli(tmp_path, capsys):
    from kdecustomizer import cli
    paths = _themes(tmp_path, 2)
    assert cli.main(["playlist", "add", *paths]) == 0
    assert cli.main(["playlist", "every", "week", "--at", "08:15"]) == 0
    out = capsys.readouterr().out
    assert "every week at 08:15" in out and "Turn" not in out and "t1/theme.toml" in out
    assert cli.main(["playlist", "remove", "9"]) == 1


def test_appimage_entrypoint_knows_every_command():
    from kdecustomizer import cli
    import argparse
    seen = {}
    orig = argparse.ArgumentParser.parse_args
    argparse.ArgumentParser.parse_args = lambda self, *a, **k: seen.setdefault("p", self) and (_ for _ in ()).throw(SystemExit(0))
    try:
        cli.main(["--help"])
    except SystemExit:
        pass
    finally:
        argparse.ArgumentParser.parse_args = orig
    sub = next(a for a in seen["p"]._actions if isinstance(a, argparse._SubParsersAction))
    entry = (Path(__file__).resolve().parent.parent / "packaging/appimage/entrypoint.sh").read_text()
    routed = set(re.search(r"\n\s*(new\|[^)]*)\)", entry).group(1).split("|"))
    assert set(sub.choices) <= routed, set(sub.choices) - routed


@pytest.mark.skipif(not pyside6(), reason="needs PySide6")
def test_window(qapp, tmp_path):
    from kdecustomizer.gui.playlist_dialog import PlaylistDialog
    paths = _themes(tmp_path, 2)
    d = PlaylistDialog(None, paths[0])
    d._add_current()
    d._add_paths([paths[1]])
    assert d.list.count() == 2 and d.list.item(1).text() == "Turn 1"
    d.every.setCurrentIndex(d.every.findData("hour"))
    d.on.setChecked(True)
    d._save()
    assert playlist.load()["every"] == "hour" and (playlist.unit_dir() / "kdec-playlist.timer").is_file()
