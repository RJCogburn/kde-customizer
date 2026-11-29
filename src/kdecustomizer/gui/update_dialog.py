"""Check for a new version, download it and replace this copy (logic: kdecustomizer.updates)."""
from __future__ import annotations

import html

from PySide6.QtCore import QObject, QThread, QUrl, Qt, Signal
from PySide6.QtGui import QDesktopServices, QIcon
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QLabel, QProgressBar, QPushButton, QVBoxLayout

from .. import __version__, updates


class _Check(QObject):
    done = Signal(object, str)          # release dict or None, install kind
    failed = Signal(str)

    def run(self):
        try:
            k = updates.kind()
            self.done.emit(updates.release(timeout=10), k)
        except Exception as e:  # noqa: BLE001 — offline, rate-limited, odd reply
            self.failed.emit(f"Couldn't reach GitHub ({type(e).__name__}: {e}).")


class _Update(QObject):
    progress = Signal(int, int)
    log = Signal(str)
    done = Signal(str)
    failed = Signal(str)

    def __init__(self, rel: dict, kind: str):
        super().__init__()
        self.rel, self.kind = rel, kind

    def run(self):
        try:
            new = updates.update(self.rel, self.kind, progress=self.progress.emit, log=self.log.emit)
        except updates.UpdateError as e:
            self.failed.emit(str(e))
        except Exception as e:  # noqa: BLE001
            self.failed.emit(f"{type(e).__name__}: {e}")
        else:
            self.done.emit(new)


class UpdateDialog(QDialog):
    """Checks right away; then Update now → progress → Restart now. `restart(command)` is emitted when the user
    wants the new version started (the main window closes itself first)."""

    restart = Signal(str)

    def __init__(self, parent=None, release: dict | None = None):
        super().__init__(parent)
        self.setWindowTitle("Update KDE Customizer")
        self.setMinimumWidth(460)
        self.rel: dict | None = None
        self.kind = ""
        self.new = ""
        self._thread: QThread | None = None
        v = QVBoxLayout(self)
        self.text = QLabel(wordWrap=True, textFormat=Qt.RichText, openExternalLinks=True)
        self.text.setTextInteractionFlags(Qt.TextBrowserInteraction)
        v.addWidget(self.text)
        self.bar = QProgressBar()
        self.bar.hide()
        v.addWidget(self.bar)
        self.buttons = QDialogButtonBox(QDialogButtonBox.Close)
        self.buttons.rejected.connect(self.reject)
        self.go = QPushButton(QIcon.fromTheme("update-none", QIcon.fromTheme("download")), "Update now")
        self.go.clicked.connect(self._update)
        self.page = QPushButton(QIcon.fromTheme("internet-web-browser"), "Download page")
        self.page.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(self.rel["page"] if self.rel
                                                                        else updates.PAGE)))
        self.again = QPushButton(QIcon.fromTheme("system-reboot", QIcon.fromTheme("view-refresh")), "Restart now")
        self.again.clicked.connect(lambda: (self.accept(), self.restart.emit(self.new)))
        for b in (self.go, self.page, self.again):
            self.buttons.addButton(b, QDialogButtonBox.ActionRole)
            b.hide()
        v.addWidget(self.buttons)
        self._say(f"Checking for a new version… (you have {__version__})")
        self._start(_Check(), {"done": self._checked, "failed": self._failed})

    def _say(self, text: str, error: bool = False):
        self.text.setStyleSheet("color:#d4351c;" if error else "")
        self.text.setText(text)
        self.adjustSize()               # a longer message needs a taller window

    def _start(self, worker: QObject, slots: dict):
        th = QThread(self)
        worker.moveToThread(th)
        th.started.connect(worker.run)
        for sig, slot in slots.items():
            getattr(worker, sig).connect(slot)
        for sig in ("done", "failed"):
            getattr(worker, sig).connect(th.quit)
        self._worker, self._thread = worker, th
        th.start()

    def done(self, r):
        if self._thread:
            self._thread.quit()
            self._thread.wait(2000)
        super().done(r)

    def reject(self):
        if self.bar.isVisible() and not self.again.isVisible():
            return                      # don't close in the middle of replacing the program
        super().reject()

    def _checked(self, rel, kind: str):
        self.rel, self.kind = rel, kind
        v = rel["version"]
        if not v or not updates.newer(v):
            self._say(f"<b>You have the latest version</b> ({html.escape(__version__)}).")
            return
        news = f'<a href="{html.escape(rel["page"])}">What\'s new</a>'
        how = updates.how(kind)
        if updates.asset_for(kind, v) and rel["assets"].get(updates.asset_for(kind, v)):
            self._say(f"<b>KDE Customizer {html.escape(v)} is available</b> (you have {html.escape(__version__)}). "
                      f"{news}<br><br>Update now downloads it, checks it and replaces this copy "
                      f"({html.escape(updates.KIND_NAMES.get(kind, kind))})"
                      + (". It asks for the admin password." if kind in ("deb", "rpm", "arch") else ".")
                      + " Your themes and settings stay.")
            self.go.show()
            self.go.setDefault(True)
        else:
            self._say(f"<b>KDE Customizer {html.escape(v)} is available</b> (you have {html.escape(__version__)}). "
                      f"{news}<br><br>{html.escape(how or 'Download it from the release page.')}")
        self.page.show()
        self.adjustSize()

    def _failed(self, msg: str):
        self.bar.hide()
        self._say(html.escape(msg) + "<br>Nothing was changed.", True)
        self.go.setEnabled(True)
        self.page.show()
        self.adjustSize()

    def _update(self):
        self.go.setEnabled(False)
        self.bar.setRange(0, 0)
        self.bar.show()
        self._start(_Update(self.rel, self.kind), {"progress": self._progress, "log": self._log,
                                                   "done": self._updated, "failed": self._failed})

    def _log(self, s: str):
        self._say(html.escape(s[:1].upper() + s[1:]) + "…")

    def _progress(self, done: int, total: int):
        if total:
            self.bar.setRange(0, 1000)
            self.bar.setValue(int(done * 1000 / total))
            self.bar.setFormat(f"{done / 1e6:.0f} of {total / 1e6:.0f} MB")

    def _updated(self, new: str):
        self.new = new
        self.bar.hide()
        self.go.hide()
        self.page.hide()
        self._say(f"<b>Updated to {html.escape(self.rel['version'])}.</b> Restart KDE Customizer to use it "
                  "(you'll be asked about unsaved changes).")
        self.again.show()
        self.again.setDefault(True)
