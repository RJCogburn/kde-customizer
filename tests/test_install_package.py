"""One-click installs of packages a theme needs (Kvantum…): doctor.install_argv and the GUI's InstallDialog,
start-page banner, Setup check button. The package manager is always a fake script here (pkexec is guarded)."""
import time

import pytest

from conftest import pyside6
from kdecustomizer import doctor, system

gui = pytest.mark.skipif(not pyside6(), reason="needs PySide6")


def _which(present):
    return lambda name: f"/usr/bin/{name}" if name in present else None


@pytest.mark.parametrize("family, argv", [
    ("arch", ["pkexec", "pacman", "-S", "--needed", "--noconfirm", "kvantum"]),
    ("debian", ["pkexec", "apt-get", "install", "-y", "qt6-style-kvantum"]),
    ("fedora", ["pkexec", "dnf", "install", "-y", "kvantum"]),
    ("suse", ["pkexec", "zypper", "--non-interactive", "install", "kvantum-qt6"]),
])
def test_install_argv(monkeypatch, family, argv):
    monkeypatch.setattr(doctor.shutil, "which", _which({"pkexec", argv[1]}))
    assert doctor.install_argv("kvantum", family) == argv


def test_install_argv_only_where_it_can_work(monkeypatch):
    monkeypatch.setattr(doctor.shutil, "which", _which({"pkexec", "pacman"}))
    assert doctor.install_argv("kvantum", "") is None               # unknown distribution
    assert doctor.install_argv("sddm", "arch") is None              # a login manager needs more than a package
    assert doctor.install_argv("pkexec", "arch") is None
    monkeypatch.setattr(doctor.shutil, "which", _which({"pacman"}))
    assert doctor.install_argv("kvantum", "arch") is None           # no pkexec
    monkeypatch.setattr(doctor.shutil, "which", _which({"pkexec"}))
    assert doctor.install_argv("kvantum", "arch") is None           # not this distribution's package manager


def test_doctor_marks_installable_checks(tmp_path, monkeypatch):
    (tmp_path / "os-release").write_text("ID=arch\n")
    monkeypatch.setattr(doctor.shutil, "which", lambda name: None)
    monkeypatch.setattr(system, "kvantum_installed", lambda: False)
    by = {c.key: c for c in doctor.run(["http://127.0.0.1:9"], os_release=tmp_path / "os-release")}
    assert by["kvantum"].package == "kvantum" and by["plasma"].package == ""
    monkeypatch.setattr(system, "kvantum_installed", lambda: True)
    by = {c.key: c for c in doctor.run(["http://127.0.0.1:9"], os_release=tmp_path / "os-release")}
    assert by["kvantum"].ok and by["kvantum"].package == ""


def _wait(qapp, cond, seconds=5):
    deadline = time.monotonic() + seconds
    while not cond() and time.monotonic() < deadline:
        qapp.processEvents()
        time.sleep(0.01)


def _fake_manager(tmp_path, code):
    script = tmp_path / "fake-pm"
    script.write_text(f"#!/bin/sh\necho installing \"$@\"\ntouch {tmp_path}/done\nexit {code}\n")
    script.chmod(0o755)
    return [str(script), "kvantum"]


@gui
def test_install_dialog_success(qapp, tmp_path, monkeypatch):
    from kdecustomizer.gui import install_package
    monkeypatch.setattr(doctor, "install_argv", lambda p, f=None: _fake_manager(tmp_path, 0))
    monkeypatch.setattr(system, "kvantum_installed", lambda: (tmp_path / "done").exists())
    d = install_package.InstallDialog(None, "kvantum")
    _wait(qapp, lambda: d.proc is None)
    assert d.ok and "is installed" in d.text.text()
    assert "installing kvantum" in d.log.toPlainText()


@gui
def test_install_dialog_cancelled_password(qapp, tmp_path, monkeypatch):
    from kdecustomizer.gui import install_package
    monkeypatch.setattr(doctor, "install_argv", lambda p, f=None: _fake_manager(tmp_path, 126))
    monkeypatch.setattr(system, "kvantum_installed", lambda: False)
    d = install_package.InstallDialog(None, "kvantum")
    _wait(qapp, lambda: d.proc is None)
    assert not d.ok and "password window" in d.text.text()


@gui
def test_install_dialog_without_a_way(qapp, monkeypatch):
    """Unknown distribution / no pkexec: the command to run instead, nothing started."""
    from kdecustomizer.gui import install_package
    monkeypatch.setattr(doctor, "install_argv", lambda p, f=None: None)
    monkeypatch.setattr(doctor, "distro", lambda: ("Arch Linux", "arch"))
    d = install_package.InstallDialog(None, "kvantum")
    assert d.proc is None and not d.ok
    assert "sudo pacman -S --needed kvantum" in d.text.text()


@gui
def test_start_page_asks_for_kvantum(qapp, monkeypatch):
    from kdecustomizer.gui.start import StartPage
    monkeypatch.setattr(system, "kvantum_installed", lambda: False)
    page = StartPage()
    assert not page.kvantum_bar.isHidden()
    asked = []
    page.install_kvantum.connect(lambda: asked.append(1))
    from PySide6.QtWidgets import QPushButton
    next(b for b in page.kvantum_bar.findChildren(QPushButton) if b.text() == "Install Kvantum").click()
    assert asked
    page._no_kvantum()                                   # "Not now" is remembered
    assert page.kvantum_bar.isHidden()
    assert StartPage().kvantum_bar.isHidden()


@gui
def test_start_page_quiet_with_kvantum(qapp, monkeypatch):
    from kdecustomizer.gui.start import StartPage
    monkeypatch.setattr(system, "kvantum_installed", lambda: True)
    assert StartPage().kvantum_bar.isHidden()


@gui
def test_setup_dialog_install_button(qapp, monkeypatch):
    from PySide6.QtWidgets import QPushButton
    from kdecustomizer.gui.setup_dialog import SetupDialog

    def checks(urls=None):
        yield doctor.Check("kvantum", "Kvantum", "app style", False, "missing", "sudo pacman -S --needed kvantum",
                           package="kvantum")
        yield doctor.Check("greeter", "Login screen manager", "login", False, "none", "sudo pacman -S sddm",
                           package="sddm")
    monkeypatch.setattr(doctor, "run_iter", checks)
    monkeypatch.setattr(doctor, "install_argv", lambda p, f=None: ["true"] if p == "kvantum" else None)
    d = SetupDialog()
    _wait(qapp, lambda: d.checking is None)
    buttons = [b for b in d.area.widget().findChildren(QPushButton)]
    assert [b.text() for b in buttons] == ["Install"]           # Kvantum only: SDDM needs more than a package
    assert d.grid.indexOf(buttons[0]) >= 0 and d.grid.getItemPosition(d.grid.indexOf(buttons[0]))[0] == \
        d.row_of["kvantum"]


@gui
def test_apply_summary_offers_kvantum(qapp, midnight, monkeypatch):
    from kdecustomizer.gui import install_package
    from kdecustomizer.gui.apply_summary import ApplySummary
    midnight.widgets.generate = True
    monkeypatch.setattr(system, "kvantum_installed", lambda: False)
    d = ApplySummary(None, midnight, layout=False)
    assert d.kvantum_btn.text() == "Install Kvantum"
    monkeypatch.setattr(install_package, "install", lambda parent, p: True)
    d.kvantum_btn.click()
    assert d.kvantum_btn.isHidden()
