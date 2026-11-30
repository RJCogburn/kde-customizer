"""Sync themes window (kdecustomizer.themesync): a synced folder or a git repository, Sync now, after each save."""
from __future__ import annotations

import html

from PySide6.QtCore import QObject, QThread, Qt, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QCheckBox, QDialog, QDialogButtonBox, QFileDialog, QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout,
)

from .. import system, themesync


class _Job(QObject):
    done = Signal(bool, str)

    def __init__(self, fn):
        super().__init__()
        self.fn = fn

    def run(self):
        try:
            self.done.emit(True, self.fn())
        except (themesync.SyncError, OSError) as e:
            self.done.emit(False, str(e))


class SyncDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Sync themes")
        self.setMinimumWidth(560)
        self._thread = None
        v = QVBoxLayout(self)
        intro = QLabel("Have your themes on every computer: keep the themes folder in a synced folder (Nextcloud, "
                       "Syncthing, Dropbox…), or in a git repository such as a private GitHub repository.")
        intro.setWordWrap(True)
        v.addWidget(intro)
        self.where = QLabel(wordWrap=True, textFormat=Qt.RichText)
        v.addWidget(self.where)
        b = QPushButton(QIcon.fromTheme("folder-sync"), "Use a synced folder…")
        b.setToolTip("Choose a folder inside your synced folder; your themes move there")
        b.clicked.connect(self._folder)
        v.addWidget(b, 0, Qt.AlignLeft)
        row = QHBoxLayout()
        self.remote = QLineEdit(themesync.load().get("remote", ""))
        self.remote.setPlaceholderText("git repository, e.g. git@github.com:you/my-kde-themes.git")
        setup = QPushButton(QIcon.fromTheme("vcs-normal", QIcon.fromTheme("folder-git")), "Set up")
        setup.clicked.connect(self._setup)
        row.addWidget(self.remote, 1)
        row.addWidget(setup)
        v.addLayout(row)
        self.auto = QCheckBox("Sync after each save")
        self.auto.setChecked(bool(themesync.load().get("auto")))
        self.auto.toggled.connect(self._auto)
        v.addWidget(self.auto)
        self.result = QLabel(wordWrap=True)
        v.addWidget(self.result)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        self.now = QPushButton(QIcon.fromTheme("view-refresh"), "Sync now")
        self.now.clicked.connect(lambda: self._run(themesync.sync))
        bb.addButton(self.now, QDialogButtonBox.ActionRole)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)
        self._show()

    def _show(self):
        d = themesync.load()
        self.where.setText(f"Themes folder: <b>{html.escape(str(system.themes_dir()))}</b>"
                           + (f"<br>Git: {html.escape(d['remote'])}" if themesync.configured() else ""))
        self.now.setEnabled(themesync.configured())
        self.auto.setEnabled(themesync.configured())

    def _folder(self):
        d = QFileDialog.getExistingDirectory(self, "Themes folder (inside your synced folder)",
                                             str(system.themes_dir().parent))
        if d:
            try:
                themesync.set_folder(d)
                self._say(True, "Themes moved there.")
            except (themesync.SyncError, OSError) as e:
                self._say(False, str(e))
            self._show()

    def _setup(self):
        url = self.remote.text().strip()
        if url:
            self._run(lambda: themesync.setup(url))

    def _auto(self, on: bool):
        d = themesync.load()
        d["auto"] = on
        themesync.save(d)

    def _run(self, fn):
        self.result.setText("Working…")
        self._thread = QThread(self)
        self._job = _Job(fn)
        self._job.moveToThread(self._thread)
        self._thread.started.connect(self._job.run)
        self._job.done.connect(self._say)
        self._job.done.connect(self._thread.quit)
        self._thread.start()

    def _say(self, ok: bool, text: str):
        self.result.setStyleSheet("" if ok else "color:#d4351c;")
        self.result.setText(text[:1].upper() + text[1:])
        self._show()

    def done(self, r):
        if self._thread:
            self._thread.quit()
            self._thread.wait(5000)
        super().done(r)
