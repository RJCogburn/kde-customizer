"""Share in the gallery: shows what will be shared, then opens a pull request with the GitHub CLI (signed in), or
saves the folder and opens the pre-filled "Theme for the gallery" issue."""
from __future__ import annotations

import html
import tempfile
from pathlib import Path

from PySide6.QtCore import QObject, QThread, QUrl, Qt, Signal
from PySide6.QtGui import QDesktopServices, QIcon, QPixmap
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QLabel, QPushButton, QVBoxLayout

from .. import gallery, previews


class _PR(QObject):
    log = Signal(str)
    done = Signal(str)
    failed = Signal(str)

    def __init__(self, folder: Path, entry: dict):
        super().__init__()
        self.folder, self.entry = folder, entry

    def run(self):
        try:
            self.done.emit(gallery.open_pr(self.folder, self.entry, log=self.log.emit))
        except gallery.GalleryError as e:
            self.failed.emit(str(e))


class ShareDialog(QDialog):
    def __init__(self, parent, theme):
        super().__init__(parent)
        self.setWindowTitle("Share in the gallery")
        self.setMinimumWidth(560)
        png = previews.gallery_png(theme)
        self.folder, self.entry = gallery.package(theme, Path(tempfile.mkdtemp(prefix="kdec-gallery-")), png)
        self.pr_ok = gallery.can_open_pr()
        v = QVBoxLayout(self)
        if png:
            pic = QLabel()
            pm = QPixmap()
            pm.loadFromData(png)
            pic.setPixmap(pm.scaledToWidth(360, Qt.SmoothTransformation))
            v.addWidget(pic, 0, Qt.AlignHCenter)
        files = ", ".join(sorted(p.name for p in self.folder.iterdir()))
        self.text = QLabel(wordWrap=True, textFormat=Qt.RichText, openExternalLinks=True)
        how = ("<b>Open a pull request</b> adds it on GitHub with your account (the GitHub CLI is signed in): a "
               "copy of the project under your name, a branch with these files, and the request to add them."
               if self.pr_ok else
               "Without the GitHub CLI (<code>gh</code>, signed in), share it by hand: <b>Show the folder</b>, zip "
               "it, and attach the zip to the form that opens.")
        self.text.setText(f"<b>{html.escape(self.entry['name'])}</b> — shared: {html.escape(files)}.<br>"
                          "Only share a wallpaper you may share, and say where it's from in the theme's "
                          f"description.<br><br>{how}")
        v.addWidget(self.text)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        if self.pr_ok:
            self.go = QPushButton(QIcon.fromTheme("document-share"), "Open a pull request")
            self.go.clicked.connect(self._pr)
            bb.addButton(self.go, QDialogButtonBox.ActionRole)
        show = QPushButton(QIcon.fromTheme("folder-open"), "Show the folder")
        show.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.folder.parent))))
        bb.addButton(show, QDialogButtonBox.ActionRole)
        form = QPushButton(QIcon.fromTheme("internet-web-browser"), "Open the form")
        form.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(gallery.ISSUE_URL)))
        bb.addButton(form, QDialogButtonBox.ActionRole)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)
        self._thread = None

    def _pr(self):
        self.go.setEnabled(False)
        self._thread = QThread(self)
        self._worker = _PR(self.folder, self.entry)
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.run)
        self._worker.log.connect(self._log)
        self._worker.done.connect(self._done)
        self._worker.failed.connect(self._failed)
        self._worker.done.connect(self._thread.quit)
        self._worker.failed.connect(self._thread.quit)
        self._thread.start()

    def _log(self, s: str):
        self.text.setText(html.escape(s[:1].upper() + s[1:]) + "…")

    def _done(self, url: str):
        self.text.setText(f'Pull request opened: <a href="{html.escape(url)}">{html.escape(url)}</a>. Thanks for '
                          "sharing! It shows up in the gallery once it's merged.")

    def _failed(self, msg: str):
        self.go.setEnabled(True)
        self.text.setText(f'<span style="color:#d4351c">{html.escape(msg)}</span><br>You can share it by hand: '
                          "Show the folder, zip it, Open the form.")

    def done(self, r):
        if self._thread:
            self._thread.quit()
            self._thread.wait(3000)
        super().done(r)
