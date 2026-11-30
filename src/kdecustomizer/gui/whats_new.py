"""What's new: after an update, the release notes of every version since the one you last ran (once)."""
from __future__ import annotations

import html

from PySide6.QtCore import QObject, QSettings, QThread, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QLabel, QPushButton, QTextBrowser, QVBoxLayout

from .. import __version__, updates

KEY = "updates/seen_version"


def pending() -> str | None:
    """The version last run, when this one is newer (then it's time for What's new); remembers this version."""
    s = QSettings("kdecustomizer", "kdec-gui")
    seen = str(s.value(KEY, "") or "")
    s.setValue(KEY, __version__)
    return seen if seen and updates.newer(__version__, seen) else None


class _Fetch(QObject):
    done = Signal(list)
    failed = Signal(str)

    def __init__(self, old: str):
        super().__init__()
        self.old = old

    def run(self):
        try:
            self.done.emit(updates.notes_since(self.old))
        except Exception as e:  # noqa: BLE001 — offline: just the link
            self.failed.emit(str(e))


class WhatsNewDialog(QDialog):
    def __init__(self, old: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"What's new in KDE Customizer {__version__}")
        self.resize(620, 520)
        v = QVBoxLayout(self)
        v.addWidget(QLabel(f"<b>Updated from {html.escape(old)} to {html.escape(__version__)}.</b>"))
        self.text = QTextBrowser(openExternalLinks=True)
        self.text.setPlainText("Loading the release notes…")
        v.addWidget(self.text)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        page = QPushButton("All releases")
        page.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(updates.PAGE.removesuffix("/latest"))))
        bb.addButton(page, QDialogButtonBox.ActionRole)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)
        self._thread = QThread(self)
        self._worker = _Fetch(old)
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.run)
        self._worker.done.connect(self._show)
        self._worker.failed.connect(self._offline)
        self._worker.done.connect(self._thread.quit)
        self._worker.failed.connect(self._thread.quit)
        self._thread.start()

    def _show(self, notes: list):
        if not notes:
            return self._offline("")
        self.text.setMarkdown("\n\n".join(f"## {v}\n\n{body}" for v, body in notes))

    def _offline(self, _msg: str):
        self.text.setHtml(f'Couldn\'t load the release notes. They\'re on <a href="{updates.PAGE}">the releases '
                          "page</a>.")

    def done(self, r):
        self._thread.quit()
        self._thread.wait(2000)
        super().done(r)
