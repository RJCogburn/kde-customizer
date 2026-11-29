"""Accessible version of a theme: AAA text contrast, readable roles, larger fonts/cursor, solid outlined panels,
calmer motion; CLI and GUI."""
from pathlib import Path

import pytest

from conftest import pyside6
from kdecustomizer import accessible, ai, color, spec

STARTERS = sorted((Path(spec.__file__).parent / "starters").glob("*.toml"))


@pytest.mark.parametrize("path", STARTERS, ids=lambda p: p.stem)
def test_every_starter_gets_aaa_text(path):
    t = accessible.make(spec.load(path))
    p = t.palette
    for bg in (p.background, p.surface):
        assert color.contrast(p.foreground, bg) >= 7.0
    for role in ("accent", "positive", "neutral", "negative"):
        assert color.contrast(getattr(p, role), p.background) >= 4.5, role
    assert not ai.check(t)


def test_sizes_panels_and_motion():
    t = spec.Theme(name="Busy")
    t.fonts.general, t.fonts.fixed = "Inter,10", "JetBrains Mono,9.5"
    t.animations.generate, t.animations.open_close, t.animations.wobbly = True, "glitch", True
    t.live_wallpaper.generate = True
    a = accessible.make(t)
    assert (a.name, a.fonts.general, a.fonts.fixed, a.fonts.small) == ("Busy Accessible", "Inter,12",
                                                                      "JetBrains Mono,11.5", "Noto Sans,10")
    assert a.id != t.id and a.tweaks["kcminputrc"]["Mouse"]["cursorSize"] == 36
    assert (a.plasma.opacity, a.plasma.outline, a.plasma.blur) == (1.0, True, False)
    assert (a.animations.open_close, a.animations.wobbly, a.live_wallpaper.generate) == ("fade", False, False)
    assert a.decoration.title_height == t.decoration.title_height + 6
    assert t.fonts.general == "Inter,10"                       # the original is untouched


def test_cli(tmp_path, capsys):
    from kdecustomizer import cli
    src = tmp_path / "x.toml"
    spec.save(spec.Theme(name="Calm"), src)
    assert cli.main(["accessible", str(src)]) == 0
    out = tmp_path / "calmaccessible.toml"
    assert out.is_file() and spec.load(out).name == "Calm Accessible"
    assert cli.main(["accessible", str(src)]) == 1           # exists


@pytest.mark.skipif(not pyside6(), reason="needs PySide6")
def test_gui_opens_it_as_a_new_theme(qapp):
    from kdecustomizer.gui.app import Main
    w = Main(None)
    try:
        w.accessible_version()
        assert w.theme.name.endswith("Accessible") and w.path is None and w.dirty
    finally:
        w.dirty = False
        w.close()
