"""Real screenshots for previews: Spectacle (faked) saves screenshot.png next to the spec; it then replaces the drawn
preview in the gallery picture and the Global Theme previews."""
import os

import pytest

from kdecustomizer import screenshots, spec


@pytest.fixture
def fake_spectacle(tmp_path, monkeypatch):
    bin_ = tmp_path / "sbin"
    bin_.mkdir()
    (bin_ / "spectacle").write_text('#!/bin/sh\nwhile [ $# -gt 0 ]; do [ "$1" = --output ] && cp "$PIC" "$2"; '
                                    'shift; done\n')
    (bin_ / "spectacle").chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_}:{os.environ['PATH']}")


def _pic(path, color="red", w=1600, h=900):
    from PySide6.QtGui import QColor, QImage
    img = QImage(w, h, QImage.Format_RGB32)
    img.fill(QColor(color))
    img.save(str(path))


@pytest.mark.skipif(not __import__("conftest").pyside6(), reason="needs PySide6")
def test_take_and_use(qapp, tmp_path, monkeypatch, fake_spectacle):
    _pic(tmp_path / "pic.png")
    monkeypatch.setenv("PIC", str(tmp_path / "pic.png"))
    src = tmp_path / "theme" / "theme.toml"
    src.parent.mkdir()
    spec.save(spec.Theme(name="Shot"), src)
    assert screenshots.path_for(src) is None
    screenshots.take(src.parent / screenshots.NAME)
    assert screenshots.path_for(src) == src.parent / "screenshot.png"
    from kdecustomizer import previews
    from PySide6.QtGui import QImage
    png = previews.gallery_png(spec.load(src))
    img = QImage.fromData(png)
    assert (img.width(), img.height()) == (640, 400) and img.pixelColor(320, 200).red() > 200
    out = tmp_path / "prev"
    assert previews.render(spec.load(src), out)
    assert QImage(str(out / "preview.png")).pixelColor(10, 10).red() > 200


def test_errors(tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", "/nonexistent")
    with pytest.raises(RuntimeError, match="isn't installed"):
        screenshots.take(tmp_path / "x.png")


def test_guarded_spectacle_saves_nothing(tmp_path):
    with pytest.raises(RuntimeError, match="didn't save"):            # the test guard stands in for spectacle
        screenshots.take(tmp_path / "x.png")
