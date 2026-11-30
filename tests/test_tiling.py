"""[tiling]: column widths per monitor -> a one-off KWin script (checked for real in a nested KWin), install step,
validation, GUI."""
import subprocess

import pytest

from conftest import pyside6
from kdecustomizer import build, spec
from kdecustomizer.generators import tiling


def test_columns_and_script():
    assert tiling.columns("25,50,25") == [0.25, 0.5, 0.25] and tiling.columns("1,1") == [0.5, 0.5]
    assert tiling.columns("") == []
    t = spec.Theme(name="T")
    t.tiling.generate, t.tiling.monitor_2, t.tiling.padding = True, "60%, 40%", 8
    js = tiling.script(t)
    assert "const LAYOUTS = [[], [0.6, 0.4], [], []];" in js and "const PADDING = 8;" in js


def test_install_step(tmp_path):
    t = spec.Theme(name="T")
    assert tiling.lines(t) == []
    t.tiling.generate, t.tiling.monitor_1 = True, "25,50,25"
    sh = (build.build(t, tmp_path / "o") / "install.sh").read_text()
    assert "==> window tiling layouts" in sh and "loadScript" in sh
    subprocess.run(["bash", "-n", str(tmp_path / "o" / t.slug / "install.sh")], check=True)


def test_validation():
    with pytest.raises(ValueError, match="column widths"):
        spec.from_dict({"name": "x", "tiling": {"monitor_1": "wide"}})
    with pytest.raises(ValueError, match="padding"):
        spec.from_dict({"name": "x", "tiling": {"padding": 200}})


@pytest.mark.skipif(not pyside6(), reason="needs PySide6")
def test_gui(qapp):
    from kdecustomizer.gui.app import Main
    w = Main(None)
    try:
        w.ti_generate.setChecked(True)
        w.ti_mon[0].setCurrentIndex(w.ti_mon[0].findData("25,50,25"))
        w.ti_mon[1].setEditText("70,30")
        t = w.from_form()
        assert (t.tiling.generate, t.tiling.monitor_1, t.tiling.monitor_2) == (True, "25,50,25", "70,30")
    finally:
        w.dirty = False
        w.close()
