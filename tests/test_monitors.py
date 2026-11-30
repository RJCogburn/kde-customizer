"""Panels on other monitors and other monitors' own wallpapers: spec, build bundle, install.sh steps, restore,
snapshot."""
import os
import subprocess
import tomllib

import pytest

from kdecustomizer import build, spec
from kdecustomizer.generators import restore


def _theme(tmp_path) -> spec.Theme:
    for n in ("main.png", "dell.png"):
        (tmp_path / n).write_bytes(b"\x89PNG fake " + n.encode())
    t = spec.Theme(name="Two Screens", wallpaper=str(tmp_path / "main.png"))
    t.panels = [spec.Panel(), spec.Panel(location="top", monitor=2, widgets=["org.kde.plasma.icontasks"])]
    t.screens.wallpaper_2 = str(tmp_path / "dell.png")
    return t


def test_spec_round_trip_and_validation(tmp_path):
    t = _theme(tmp_path)
    spec.save(t, tmp_path / "theme.toml")
    text = (tmp_path / "theme.toml").read_text()
    assert "[screens]" in text and 'wallpaper_2 = "dell.png"' in text and "monitor = 2" in text
    back = spec.load(tmp_path / "theme.toml")
    assert back.screens.wallpaper_2 == str(tmp_path / "dell.png") and back.panels[1].monitor == 2
    with pytest.raises(ValueError, match="monitor must be 1..4"):
        spec.from_dict(tomllib.loads(text.replace("monitor = 2", "monitor = 9")))


def test_build_bundles_and_installs_per_monitor(tmp_path):
    t = _theme(tmp_path)
    out = build.build(t, tmp_path / "out")
    assert (out / "wallpapers/screen-2-dell.png").is_file()
    shared = spec.load(out / "theme.toml")
    assert shared.screens.wallpaper_2 == str((out / "wallpapers/screen-2-dell.png").resolve())   # portable
    sh = (out / "install.sh").read_text()
    assert "==> other monitors' wallpapers" in sh and "d.screen == 1" in sh
    assert "==> panels on their monitors" in sh and "WANT=(0 1)" in sh
    assert sh.index("==> panels on their monitors") > sh.index("other monitors' wallpapers")   # restart last
    subprocess.run(["bash", "-n", str(out / "install.sh")], check=True)
    rp = restore.script(t)
    assert "M.forEach" in rp
    subprocess.run(["bash", "-n", "-c", rp], check=True)


def test_no_extra_steps_for_one_monitor(tmp_path):
    t = spec.Theme(name="One")
    assert build.panel_monitor_lines(t) == []
    sh = (build.build(t, tmp_path / "o") / "install.sh").read_text()
    assert "panels on their monitors" not in sh and "other monitors" not in sh


def test_panel_moves_run_against_a_fake_plasma(tmp_path):
    """The bash step itself: waits for the panels, moves the second one to screen 1 in the appletsrc."""
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    log = tmp_path / "log"
    stubs = {"qdbus6": 'case "$*" in *screenCount*) echo 2 ;; *panels*) echo "7 9" ;; esac',
             "kquitapp6": f'echo quit >> {log}', "pgrep": "exit 1",
             "kwriteconfig6": f'echo "kw $*" >> {log}', "systemctl": f'echo "start" >> {log}'}
    for name, body in stubs.items():
        (bin_ / name).write_text(f"#!/bin/sh\n{body}\n")
        (bin_ / name).chmod(0o755)
    t = _theme(tmp_path)
    script = "\n".join(build.panel_monitor_lines(t))
    subprocess.run(["bash", "-c", script], check=True, env={**os.environ, "PATH": f"{bin_}:{os.environ['PATH']}"})
    lines = log.read_text().splitlines()
    assert lines[0] == "quit" and lines[-1] == "start"
    assert any("--group 9 --key lastScreen 1" in line for line in lines)
    assert not any("--group 7" in line for line in lines)
