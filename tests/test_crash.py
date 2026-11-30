"""Uncaught errors: logged, shown once, and a pre-filled (never auto-sent) GitHub bug report link."""
import sys
import threading
import urllib.parse

import pytest

from conftest import pyside6
from kdecustomizer.gui import crash


def _boom():
    raise ValueError("palette went sideways")


def _exc():
    try:
        _boom()
    except ValueError:
        return sys.exc_info()


def test_report_url_is_prefilled_and_short():
    tb = "Traceback (most recent call last):\n" + "  frame\n" * 3000 + "ValueError: boom"
    url = crash.report_url("ValueError: boom", tb, "KDE Customizer 9.9 (AppImage)\nPlasma 6.8, Qt 6.10")
    assert len(url) <= crash.MAX_URL
    q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
    assert q["template"] == ["bug_report.yml"] and q["title"][0].startswith("Crash: ValueError")
    assert q["log"][0].endswith("ValueError: boom") and q["system"] == ["Plasma 6.8, Qt 6.10"]


@pytest.mark.skipif(not pyside6(), reason="needs PySide6")
def test_logged_and_shown_once(qapp, monkeypatch):
    shown = []
    monkeypatch.setattr(crash, "CrashDialog", lambda e, d: type("D", (), {"exec": lambda self: shown.append(e)})())
    crash._seen.clear()
    crash.handle(*_exc())
    crash.handle(*_exc())                                   # the same error again: no second window
    assert shown == ["ValueError: palette went sideways"]
    assert "palette went sideways" in crash.log_path().read_text()


@pytest.mark.skipif(not pyside6(), reason="needs PySide6")
def test_worker_thread_errors_are_only_logged(qapp, monkeypatch):
    shown = []
    monkeypatch.setattr(crash, "CrashDialog", lambda e, d: shown.append(e))
    crash._seen.clear()
    th = threading.Thread(target=lambda: crash.handle(*_exc()))
    th.start()
    th.join()
    assert shown == [] and "palette went sideways" in crash.log_path().read_text()


@pytest.mark.skipif(not pyside6(), reason="needs PySide6")
def test_dialog_builds(qapp):
    d = crash.CrashDialog("ValueError: x", "Traceback…\nValueError: x")
    assert d.windowTitle() == "Something went wrong" and "ValueError: x" in d.details_box.toPlainText()
    d.close()
