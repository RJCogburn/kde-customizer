"""[lighting]: Dark Mount keyboard + OpenRGB in the theme's color, installed by install.sh and switched by follow.sh."""
import os
import subprocess

import pytest

from conftest import pyside6
from kdecustomizer import build, spec
from kdecustomizer.generators import lighting, lightdark


def _fake_tools(tmp_path, monkeypatch, openrgb_server=True):
    bin_ = tmp_path / "rgb-bin"
    bin_.mkdir(exist_ok=True)
    log = tmp_path / "rgb.log"
    (bin_ / "darkmount").write_text(f'#!/bin/sh\necho "darkmount $*" >> {log}\n')
    (bin_ / "openrgb").write_text(f'#!/bin/sh\necho "openrgb $*" >> {log}\n'
                                  + ("" if openrgb_server else 'case "$*" in *--client*) exit 1 ;; esac\n'))
    for f in bin_.iterdir():
        f.chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_}:{os.environ['PATH']}")
    return log


def test_colors_and_validation():
    t = spec.Theme(name="L")
    t.palette.accent = "#3daee9"
    t.lighting.generate = True
    assert lighting.hex_color(t) == "3daee9"
    assert lighting.gradient(t).split(",")[0] == "3daee9" and len(lighting.gradient(t).split(",")) == 3
    t.lighting.color, t.lighting.custom = "custom", "#FF0080"
    assert lighting.args(t).startswith("static ff0080 ")
    with pytest.raises(ValueError, match="effect"):
        spec.from_dict({"name": "x", "lighting": {"effect": "disco"}})
    with pytest.raises(ValueError, match="custom"):
        spec.from_dict({"name": "x", "lighting": {"color": "custom"}})


@pytest.mark.parametrize("effect", ["static", "breathing", "wave"])
def test_install_step_drives_both_tools(tmp_path, monkeypatch, effect):
    log = _fake_tools(tmp_path, monkeypatch, openrgb_server=effect != "breathing")
    t = spec.Theme(name="L")
    t.lighting.generate, t.lighting.effect = True, effect
    subprocess.run(["bash", "-c", "\n".join(lighting.lines(t))], check=True)
    calls = log.read_text().splitlines()
    hexc = lighting.hex_color(t)
    if effect == "wave":
        assert calls[0] == f"darkmount light set --effect colorwave --gradient {lighting.gradient(t)}"
    else:
        assert calls[0] == f"darkmount light set --effect {effect} --color {hexc}"
    mode = "breathing" if effect == "breathing" else "static"
    assert calls[1] == f"openrgb --client -m {mode} -c {hexc}"
    if effect == "breathing":                          # no OpenRGB server: talks to the devices itself
        assert calls[2] == f"openrgb --noautoconnect -m breathing -c {hexc}"


def test_tools_can_be_left_out_and_skipped(tmp_path, monkeypatch):
    log = _fake_tools(tmp_path, monkeypatch)
    t = spec.Theme(name="L")
    t.lighting.generate, t.lighting.openrgb = True, False
    subprocess.run(["bash", "-c", "\n".join(lighting.lines(t))], check=True)
    assert all(c.startswith("darkmount") for c in log.read_text().splitlines())
    sh = (build.build(t, tmp_path / "out") / "install.sh").read_text()
    assert "--no-lighting" in sh and "keyboard and RGB lighting" in sh
    assert lighting.lines(spec.Theme(name="Off")) == []


def test_follow_switches_the_lighting(tmp_path, monkeypatch):
    log = _fake_tools(tmp_path, monkeypatch)
    t = spec.Theme(name="L")
    t.lighting.generate = True
    t.light_dark.auto = True
    out = build.build(t, tmp_path / "out")
    sh = (out / "install.sh").read_text()
    assert "/lighting; fi" in sh
    script = lightdark.follow_script()
    folder = tmp_path / "follow"
    (folder / "org.x").mkdir(parents=True)
    (folder / "org.x" / "lighting").write_text("breathing 112233 112233,aabbcc,000000\n")
    (folder / "follow.sh").write_text(script)
    kread = tmp_path / "rgb-bin" / "kreadconfig6"
    kread.write_text("#!/bin/sh\necho org.x\n")
    kread.chmod(0o755)
    subprocess.run(["bash", str(folder / "follow.sh")], check=True, env={**os.environ, "XDG_CONFIG_HOME": str(tmp_path)})
    assert "darkmount light set --effect breathing --color 112233" in log.read_text()


@pytest.mark.skipif(not pyside6(), reason="needs PySide6")
def test_gui_round_trip(qapp):
    from kdecustomizer.gui.app import Main
    w = Main(None)
    try:
        w.li_generate.setChecked(True)
        w.li_color.setCurrentIndex(1)
        w.li_custom.setText("#00ff88")
        w.li_effect.setCurrentText("wave")
        t = w.from_form()
        assert (t.lighting.generate, t.lighting.color, t.lighting.custom, t.lighting.effect) == \
            (True, "custom", "#00ff88", "wave")
    finally:
        w.dirty = False                 # no "discard changes?" question
        w.close()
