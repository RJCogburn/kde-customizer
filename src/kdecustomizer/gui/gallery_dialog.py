"""Theme gallery window: themes other people shared (kdecustomizer.gallery), with previews; Install opens one."""
from __future__ import annotations

import html

from PySide6.QtCore import QObject, QSize, Qt, QThread, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QIcon, QPixmap
from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QLabel, QListView, QListWidget, QListWidgetItem, QPushButton, QVBoxLayout,
)

from .. import gallery, system

CONTRIBUTE = "https://github.com/RJCogburn/kde-customizer/blob/main/CONTRIBUTING.md#share-a-theme-in-the-gallery"


class _Load(QObject):
    listed = Signal(list)
    preview = Signal(int, bytes)
    failed = Signal(str)
    over = Signal()

    def run(self):
        try:
            entries = gallery.themes()
        except gallery.GalleryError as e:
            self.failed.emit(str(e))
            self.over.emit()
            return
        self.listed.emit(entries)
        for i, e in enumerate(entries):
            try:
                self.preview.emit(i, gallery.preview(e))
            except gallery.GalleryError:
                pass
        self.over.emit()


class _Install(QObject):
    done = Signal(str)
    failed = Signal(str)
    over = Signal()

    def __init__(self, entry: dict):
        super().__init__()
        self.entry = entry

    def run(self):
        try:
            self.done.emit(str(gallery.install(self.entry, system.themes_dir())))
        except gallery.GalleryError as e:
            self.failed.emit(str(e))
        self.over.emit()


class GalleryDialog(QDialog):
    """`installed(path)` = the downloaded theme.toml, for the main window to open."""

    installed = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Theme gallery")
        self.resize(900, 640)
        self.entries: list[dict] = []
        self._threads: list[QThread] = []
        v = QVBoxLayout(self)
        intro = QLabel("Themes other people made with KDE Customizer. Install downloads the theme file (and its "
                       "wallpaper) into your themes folder and opens it; nothing runs until you Apply it. "
                       f'<a href="{CONTRIBUTE}">Share yours</a>.')
        intro.setWordWrap(True)
        intro.setOpenExternalLinks(True)
        v.addWidget(intro)
        self.list = QListWidget(viewMode=QListView.IconMode, resizeMode=QListView.Adjust, movement=QListView.Static)
        self.list.setIconSize(QSize(256, 160))
        self.list.setGridSize(QSize(280, 210))
        self.list.setWordWrap(True)
        self.list.currentRowChanged.connect(self._selected)
        self.list.itemDoubleClicked.connect(lambda _: self._install())
        v.addWidget(self.list, 1)
        self.info = QLabel(wordWrap=True, textFormat=Qt.RichText)
        self.info.setText("Loading the gallery…")
        v.addWidget(self.info)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        self.go = QPushButton(QIcon.fromTheme("download"), "Install")
        self.go.setEnabled(False)
        self.go.clicked.connect(self._install)
        bb.addButton(self.go, QDialogButtonBox.ActionRole)
        web = QPushButton(QIcon.fromTheme("internet-web-browser"), "On GitHub")
        web.clicked.connect(lambda: QDesktopServices.openUrl(
            QUrl("https://github.com/RJCogburn/kde-customizer/tree/main/gallery")))
        bb.addButton(web, QDialogButtonBox.ActionRole)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)
        self._start(_Load(), {"listed": self._listed, "preview": self._preview, "failed": self._failed})

    def _start(self, worker: QObject, slots: dict):
        th = QThread(self)
        worker.moveToThread(th)
        th.started.connect(worker.run)
        for sig, slot in slots.items():
            getattr(worker, sig).connect(slot)
        worker.over.connect(th.quit)
        th._worker = worker
        th.finished.connect(lambda: self._threads.remove(th) if th in self._threads else None)
        self._threads.append(th)
        th.start()

    def done(self, r):
        for th in list(self._threads):
            th.quit()
            th.wait(3000)
        super().done(r)

    def _listed(self, entries: list):
        self.entries = entries
        for e in entries:
            item = QListWidgetItem(QIcon.fromTheme("preferences-desktop-theme-global"), e["name"])
            item.setToolTip(e["description"])
            self.list.addItem(item)
        self.info.setText(f"{len(entries)} theme{'s' if len(entries) != 1 else ''}." if entries else
                          "The gallery is empty for now.")
        if entries:
            self.list.setCurrentRow(0)

    def _preview(self, i: int, data: bytes):
        pm = QPixmap()
        if pm.loadFromData(data) and i < self.list.count():
            self.list.item(i).setIcon(QIcon(pm))

    def _failed(self, msg: str):
        self.info.setStyleSheet("color:#d4351c;")
        self.info.setText(html.escape(msg[:1].upper() + msg[1:]))
        self.go.setEnabled(bool(self.entries) and self.list.currentRow() >= 0)

    def _selected(self, row: int):
        if not 0 <= row < len(self.entries):
            return
        e = self.entries[row]
        self.info.setStyleSheet("")
        self.info.setText(f"<b>{html.escape(e['name'])}</b>"
                          + (f" by {html.escape(e['author'])}" if e["author"] else "")
                          + (" · dark" if e["dark"] else " · light")
                          + (f"<br>{html.escape(e['description'])}" if e["description"] else ""))
        self.go.setEnabled(True)

    def _install(self):
        row = self.list.currentRow()
        if not 0 <= row < len(self.entries):
            return
        self.go.setEnabled(False)
        self.info.setText(f"Downloading {html.escape(self.entries[row]['name'])}…")
        self._start(_Install(self.entries[row]), {"done": self._installed, "failed": self._failed})

    def _installed(self, path: str):
        self.accept()
        self.installed.emit(path)
