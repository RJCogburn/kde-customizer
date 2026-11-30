"""Errors nobody caught: logged, then a window with the details and Report on GitHub (the bug form, pre-filled
with the error and the version info; you read it and press Submit yourself). Each distinct error is shown once per
session, so a repeating error can't stack windows."""
from __future__ import annotations

import datetime
import os
import sys
import threading
import traceback
import urllib.parse
from pathlib import Path

ISSUE = "https://github.com/RJCogburn/kde-customizer/issues/new"
MAX_URL = 7000
_seen: set[str] = set()


def log_path() -> Path:
    return Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "kde-customizer" / "crash.log"


def _log(text: str) -> None:
    try:
        p = log_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        old = p.read_text()[-200_000:] if p.is_file() else ""      # keep it small
        p.write_text(old + f"\n=== {datetime.datetime.now().isoformat(timespec='seconds')}\n{text}")
    except OSError:
        pass


def report_url(error: str, details: str, info: str) -> str:
    """The bug form with the error filled in (trimmed so the link stays short enough for browsers)."""
    title = f"Crash: {error}"[:120]
    tb = details
    while True:
        q = urllib.parse.urlencode({"template": "bug_report.yml", "labels": "bug", "title": title,
                                    "what": "(What were you doing when this happened?)\n\nThe app showed: " + error,
                                    "log": tb, "system": info.splitlines()[1] if "\n" in info else info,
                                    "doctor": info})
        url = f"{ISSUE}?{q}"
        if len(url) <= MAX_URL or len(tb) < 200:
            return url
        tb = "…\n" + tb[len(tb) // 3:]                 # the end of a traceback says the most


def handle(exc_type, exc, tb) -> None:
    if issubclass(exc_type, KeyboardInterrupt):
        sys.__excepthook__(exc_type, exc, tb)
        return
    details = "".join(traceback.format_exception(exc_type, exc, tb))
    _log(details)
    sys.__stderr__ and sys.__stderr__.write(details)
    key = f"{exc_type.__name__}:{traceback.extract_tb(tb)[-1][:3] if tb else ''}"
    if key in _seen:
        return
    _seen.add(key)
    try:
        from PySide6.QtCore import QThread
        from PySide6.QtWidgets import QApplication
        app = QApplication.instance()
        if app is None or QThread.currentThread() is not app.thread():
            return                      # a worker thread: logged; the GUI thread can't be touched from here
        CrashDialog(f"{exc_type.__name__}: {exc}", details).exec()
    except Exception:                   # noqa: BLE001 — never crash while reporting a crash
        pass


def install() -> None:
    sys.excepthook = handle
    threading.excepthook = lambda a: handle(a.exc_type, a.exc_value, a.exc_traceback)


def _info() -> str:
    try:
        from .about import version_info
        return version_info()
    except Exception:                   # noqa: BLE001
        from .. import __version__
        return f"KDE Customizer {__version__}"




def CrashDialog(error: str, details: str):   # noqa: N802 — built lazily so importing needs no Qt
    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QDesktopServices, QGuiApplication, QIcon
    from PySide6.QtWidgets import QDialog, QDialogButtonBox, QLabel, QPlainTextEdit, QPushButton, QVBoxLayout
    info = _info()
    d = QDialog()
    d.setWindowTitle("Something went wrong")
    d.resize(620, 420)
    v = QVBoxLayout(d)
    msg = QLabel(f"<b>KDE Customizer ran into an error it didn't expect.</b> Your theme is still open; saving "
                 f"it now is a good idea.<br><br><code>{error[:300]}</code><br><br>Reporting it helps fix it: "
                 "<b>Report on GitHub</b> opens the bug form with the details below filled in (nothing is sent "
                 "until you press Submit there).")
    msg.setWordWrap(True)
    v.addWidget(msg)
    box = QPlainTextEdit(f"{info}\n\n{details}")
    box.setReadOnly(True)
    box.setVisible(False)
    v.addWidget(box, 1)
    bb = QDialogButtonBox(QDialogButtonBox.Close)
    more = QPushButton("Details")
    more.setCheckable(True)
    more.toggled.connect(box.setVisible)
    report = QPushButton(QIcon.fromTheme("tools-report-bug"), "Report on GitHub")
    report.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(report_url(error, details, info))))
    cp = QPushButton(QIcon.fromTheme("edit-copy"), "Copy details")
    cp.clicked.connect(lambda: QGuiApplication.clipboard().setText(f"{info}\n\n{details}"))
    for b in (more, cp, report):
        bb.addButton(b, QDialogButtonBox.ActionRole)
    bb.rejected.connect(d.reject)
    v.addWidget(bb)
    d.report, d.details_box = report, box
    return d
