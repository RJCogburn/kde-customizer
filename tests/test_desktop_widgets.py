"""[desktop_widgets]: the layout script adds a column of widgets (same kinds removed first); checked for real in a
nested plasmashell. Validation and GUI."""
import pytest

from conftest import pyside6
from kdecustomizer import spec
from kdecustomizer.generators import layout


def test_layout_js():
    t = spec.Theme(name="W")
    assert "addWidget(i[0]" not in layout.generate(t)
    t.desktop_widgets.widgets, t.desktop_widgets.side = ["clock", "weather"], "left"
    js = layout.generate(t)
    assert '"org.kde.plasma.digitalclock"' in js and '"org.kde.plasma.weather"' in js
    assert "w.remove()" in js and "var x = m;" in js


def test_validation():
    with pytest.raises(ValueError, match="unknown widgets"):
        spec.from_dict({"name": "x", "desktop_widgets": {"widgets": ["toaster"]}})


@pytest.mark.skipif(not pyside6(), reason="needs PySide6")
def test_gui(qapp):
    from kdecustomizer.gui.app import Main
    w = Main(None)
    try:
        w.dw_boxes["cpu"].setChecked(True)
        w.dw_boxes["media"].setChecked(True)
        assert w.from_form().desktop_widgets.widgets == ["cpu", "media"]
    finally:
        w.dirty = False
        w.close()
