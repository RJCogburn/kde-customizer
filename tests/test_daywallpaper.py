"""[day_wallpaper]: the time-of-day choice (Python and the package's own QML), the build bundle and install steps."""
import shutil
import subprocess

import pytest

from conftest import pyside6
from kdecustomizer import build, spec
from kdecustomizer.generators import daywallpaper as dwp


def _theme(tmp_path):
    for n, c in (("dawn.png", "red"), ("night.jpg", "blue"), ("main.png", "green")):
        (tmp_path / n).write_bytes(b"x")
    t = spec.Theme(name="Day", wallpaper=str(tmp_path / "main.png"))
    t.day_wallpaper.generate = True
    t.day_wallpaper.dawn = str(tmp_path / "dawn.png")
    t.day_wallpaper.night = str(tmp_path / "night.jpg")
    return t


def test_current_slot():
    times = [("dawn", 360), ("day", 540), ("dusk", 1080), ("night", 1260)]
    assert [dwp.current(times, m) for m in (0, 359, 360, 600, 1100, 1300)] == \
        ["night", "night", "dawn", "day", "dusk", "night"]


def test_build_and_install(tmp_path):
    t = _theme(tmp_path)
    out = build.build(t, tmp_path / "out")
    pkg = out / "plasma-wallpaper" / dwp.ID
    imgs = sorted(p.name for p in (pkg / "contents/images").iterdir())
    assert imgs == ["dawn.png", "day.png", "dusk.png", "night.jpg"]          # empty slots: the theme wallpaper
    assert '["night", 1260, "night.jpg"]' in (pkg / "contents/ui/main.qml").read_text()
    shared = spec.load(out / "theme.toml")
    assert shared.day_wallpaper.dawn.endswith(f"{dwp.ID}/contents/images/dawn.png")
    sh = (out / "install.sh").read_text()
    assert "==> wallpaper through the day" in sh and dwp.ID in sh
    subprocess.run(["bash", "-n", str(out / "install.sh")], check=True)


def test_validation(tmp_path):
    with pytest.raises(ValueError, match="dusk_at"):
        spec.from_dict({"name": "x", "day_wallpaper": {"dusk_at": "6pm"}})
    with pytest.raises(ValueError, match="can't both"):
        spec.from_dict({"name": "x", "wallpaper": "", "day_wallpaper": {"generate": True, "dawn": "/x.png"},
                        "live_wallpaper": {"generate": True}})


@pytest.mark.skipif(not pyside6(), reason="needs PySide6")
def test_qml_picks_and_fades(qapp, tmp_path):
    """The package's QML with WallpaperItem as a plain Item: it loads the slot for now and fades it in."""
    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QColor, QImage
    from PySide6.QtQuick import QQuickView
    t = _theme(tmp_path)
    for n, c in (("dawn.png", "red"), ("night.jpg", "blue"), ("main.png", "green")):
        img = QImage(64, 40, QImage.Format_RGB32)
        img.fill(QColor(c))
        img.save(str(tmp_path / n))
    import datetime
    now = datetime.datetime.now()
    if now.hour == 23 and now.minute > 50:
        pytest.skip("too close to midnight for this test's times")
    later = (now + datetime.timedelta(minutes=5)).strftime("%H:%M")
    for slot in ("dawn", "day", "dusk"):                     # night started now, the others later today
        setattr(t.day_wallpaper, f"{slot}_at", later)
    t.day_wallpaper.night_at = now.strftime("%H:%M")
    pkg = tmp_path / "pkg"
    for rel, data in dwp.files(t).items():
        (pkg / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(data, pkg / rel) if not isinstance(data, str) else (pkg / rel).write_text(data)
    qml = pkg / "contents/ui/main.qml"
    qml.write_text(qml.read_text().replace("import org.kde.plasma.plasmoid\n", "")
                   .replace("WallpaperItem {", "Item {"))
    view = QQuickView()
    view.setResizeMode(QQuickView.SizeRootObjectToView)
    view.setSource(QUrl.fromLocalFile(str(qml)))
    assert not view.errors(), view.errors()
    view.resize(64, 40)
    root = view.rootObject()
    import time
    from PySide6.QtCore import QCoreApplication
    view.show()
    end = time.time() + 6                                   # the 4 s fade
    while time.time() < end:
        QCoreApplication.processEvents()
        time.sleep(0.05)
    assert root.property("shown") == "night.jpg"
    px = view.grabWindow().pixelColor(32, 20)
    assert px.blue() > 150 and px.red() < 80, px.name()
