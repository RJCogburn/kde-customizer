"""Generated SDDM greeter theme: files, build output, and Main.qml running against stand-ins for SDDM's API."""
from dataclasses import replace

import pytest

from kdecustomizer import build, spec
from kdecustomizer.generators import sddmtheme


@pytest.fixture
def theme(midnight, tmp_path):
    wall = tmp_path / "wall.jpg"
    wall.write_bytes(b"\xff\xd8\xff")
    t = replace(midnight, wallpaper=str(wall))
    t.login_screen = replace(t.login_screen, generate=True)
    return t


def test_metadata_names_the_theme(theme):
    meta = sddmtheme.metadata(theme)
    assert "Theme-Id=kdec-midnight" in meta and "MainScript=Main.qml" in meta
    assert "QtVersion=6" in meta and "Theme-API=2.0" in meta
    assert sddmtheme.name(theme) == "kdec-midnight"


def test_qml_uses_only_qtquick_and_sddm(theme):
    q = sddmtheme.qml(theme)
    imports = sorted(line for line in q.splitlines() if line.startswith("import "))
    assert imports == ["import QtQuick", "import SddmComponents 2.0 as Sddm"]
    p = theme.palette
    for c in (p.background, p.accent, p.foreground):
        assert c.lower() in q.lower()
    assert '"background.jpg"' in q
    assert "sddm.login(" in q and "function onLoginFailed" in q


def test_color_background_and_no_clock(midnight):
    t = replace(midnight)
    t.login_screen = replace(t.login_screen, generate=True, background="color", clock=False)
    q = sddmtheme.qml(t)
    assert "Image {" not in q and sddmtheme.background_file(t) is None
    assert "running: false" in q
    assert "type=color" in sddmtheme.theme_conf(t)


def test_build_writes_a_complete_theme_folder(theme, tmp_path):
    out = build.build(theme, tmp_path / "b")
    d = out / "login/sddm/kdec-midnight"
    assert sorted(p.name for p in d.iterdir()) == ["Main.qml", "background.jpg", "metadata.desktop", "theme.conf"]


def test_breeze_mode_writes_no_sddm_folder(theme, tmp_path):
    t = replace(theme)
    t.login_screen = replace(t.login_screen, sddm_theme="breeze")
    out = build.build(t, tmp_path / "b")
    assert not (out / "login/sddm").exists()


def test_bad_sddm_theme_value_is_refused(tmp_path):
    f = tmp_path / "t.toml"
    f.write_text('name = "X"\n[login_screen]\ngenerate = true\nsddm_theme = "fancy"\n')
    with pytest.raises(ValueError, match="sddm_theme"):
        spec.load(f)


# --- Main.qml running for real (QtQuick, offscreen) against stand-ins for the greeter's context properties ---

def _quick():
    try:
        from PySide6 import QtQuick  # noqa: F401
        return True
    except ImportError:
        return False


qml = pytest.mark.skipif(not _quick(), reason="needs PySide6 with QtQuick")


@pytest.fixture
def greeter(theme, tmp_path, qapp):
    import sddm_mock
    out = build.build(theme, tmp_path / "b")
    imports = sddm_mock.fake_components(tmp_path / "imports")
    views = []

    def show(**kw):
        errors, view, sddm, keep = sddm_mock.render(out / "login/sddm/kdec-midnight", imports, settle_ms=300, **kw)
        assert errors == []
        views.append((view, keep))
        return view.rootObject(), sddm

    yield show
    from PySide6.QtCore import QUrl
    for v, _ in views:           # unload the QML before the stand-ins it reads go away
        v.setSource(QUrl())
        v.close()


def _child(root, name):
    from PySide6.QtCore import QObject
    return root.findChild(QObject, name)


def _wait(ms=100):
    from PySide6.QtCore import QEventLoop, QTimer
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


@qml
def test_login_with_the_listed_user(greeter):
    root, sddm = greeter()
    assert root.property("listUsers") and not root.property("typingName")
    _child(root, "passwordInput").setProperty("text", "hunter2")
    root.metaObject().invokeMethod(root, "login")
    assert sddm.calls == [("login", "alex", "hunter2", 0)]
    assert root.property("busy")


@qml
def test_failed_login_clears_password_and_says_so(greeter):
    root, sddm = greeter()
    _child(root, "passwordInput").setProperty("text", "wrong")
    root.metaObject().invokeMethod(root, "login")
    sddm.loginFailed.emit()
    _wait()
    assert root.property("message") == "Login failed"
    assert _child(root, "passwordInput").property("text") == ""
    assert not root.property("busy")


@qml
def test_no_listed_users_asks_for_a_name(greeter):
    root, sddm = greeter(users=[])
    assert root.property("typingName")
    root.metaObject().invokeMethod(root, "login")
    assert sddm.calls == []                         # no name typed: nothing sent
    _child(root, "nameInput").setProperty("text", " jo ")
    _child(root, "passwordInput").setProperty("text", "pw")
    root.metaObject().invokeMethod(root, "login")
    assert sddm.calls == [("login", "jo", "pw", 0)]


@qml
def test_form_only_on_the_primary_screen(greeter):
    root, _ = greeter(primary=False)
    assert not root.property("showForm")
    assert not _child(root, "card").property("visible")


@qml
def test_screenshot_is_not_blank(greeter, tmp_path):
    from PySide6.QtGui import QImage
    root, _ = greeter()
    img = root.window().grabWindow()
    assert isinstance(img, QImage) and not img.isNull()
    colors = {img.pixel(x, y) for x in range(0, img.width(), 37) for y in range(0, img.height(), 29)}
    assert len(colors) > 3


def test_store_export_has_the_sddm_theme(theme, tmp_path):
    import tarfile

    from kdecustomizer import store
    files = store.export(theme, tmp_path / "store", tmp_path / "b")
    path, category, _ = files["sddm"]
    assert category == "SDDM Login Themes" and path.name == "Midnight-sddm.tar.gz"
    with tarfile.open(path) as tar:
        assert "kdec-midnight/metadata.desktop" in tar.getnames()
    assert "SDDM Login Themes" in (tmp_path / "store" / "UPLOAD.md").read_text()
