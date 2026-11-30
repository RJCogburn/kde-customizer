"""Theme playlist window (kdecustomizer.playlist): the themes, the schedule, on/off, next now."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QProcess, QTime
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QHBoxLayout, QLabel, QListWidget,
    QListWidgetItem, QMessageBox, QPushButton, QTimeEdit, QVBoxLayout,
)

from .. import playlist, spec, system


class PlaylistDialog(QDialog):
    def __init__(self, parent=None, current: str | None = None):
        super().__init__(parent)
        self.setWindowTitle("Theme playlist")
        self.resize(560, 460)
        self.current = current
        self.d = playlist.load()
        v = QVBoxLayout(self)
        intro = QLabel("Your themes take turns: the next one is applied on the schedule below (panels and the "
                       "login screen stay as they are). A setting of this computer.")
        intro.setWordWrap(True)
        v.addWidget(intro)
        row = QHBoxLayout()
        self.list = QListWidget()
        row.addWidget(self.list, 1)
        btns = QVBoxLayout()
        for text, icon, fn in (("Add…", "list-add", self._add), ("Add this theme", "document-save", self._add_current),
                               ("Remove", "list-remove", self._remove), ("Up", "go-up", lambda: self._move(-1)),
                               ("Down", "go-down", lambda: self._move(1))):
            b = QPushButton(QIcon.fromTheme(icon), text)
            b.clicked.connect(fn)
            btns.addWidget(b)
            if fn == self._add_current:
                b.setEnabled(bool(current))
                b.setToolTip("The theme open in the editor (save it first)")
        btns.addStretch()
        row.addLayout(btns)
        v.addLayout(row)
        f = QFormLayout()
        self.every = QComboBox()
        for k, label in playlist.EVERY.items():
            self.every.addItem(label.capitalize(), k)
        self.every.setCurrentIndex(max(0, self.every.findData(self.d["every"])))
        self.at = QTimeEdit(QTime.fromString(self.d["at"], "HH:mm"))
        self.at.setDisplayFormat("HH:mm")
        self.every.currentIndexChanged.connect(lambda: self.at.setEnabled(self.every.currentData() in ("day", "week")))
        self.at.setEnabled(self.d["every"] in ("day", "week"))
        f.addRow("Change", self.every)
        f.addRow("At", self.at)
        self.on = QCheckBox("Playlist on")
        self.on.setChecked(playlist.enabled())
        f.addRow(self.on)
        v.addLayout(f)
        bb = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        nxt = QPushButton(QIcon.fromTheme("media-skip-forward"), "Next theme now")
        nxt.clicked.connect(self._next_now)
        bb.addButton(nxt, QDialogButtonBox.ActionRole)
        bb.accepted.connect(self._save)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)
        self._fill()

    def _fill(self):
        self.list.clear()
        for p in self.d["themes"]:
            try:
                name = spec.load(p).name
            except Exception:  # noqa: BLE001 — a moved or broken file
                name = f"{Path(p).parent.name} (missing)"
            item = QListWidgetItem(name)
            item.setToolTip(p)
            self.list.addItem(item)

    def _add(self):
        files, _ = QFileDialog.getOpenFileNames(self, "Add themes", str(system.themes_dir()), "Theme (*.toml)")
        self._add_paths(files)

    def _add_current(self):
        self._add_paths([self.current] if self.current else [])

    def _add_paths(self, paths):
        for p in paths:
            p = str(Path(p).resolve())
            if p not in self.d["themes"]:
                self.d["themes"].append(p)
        self._fill()

    def _remove(self):
        row = self.list.currentRow()
        if row >= 0:
            self.d["themes"].pop(row)
            self._fill()

    def _move(self, step: int):
        row = self.list.currentRow()
        new = row + step
        if row >= 0 and 0 <= new < len(self.d["themes"]):
            t = self.d["themes"]
            t[row], t[new] = t[new], t[row]
            self._fill()
            self.list.setCurrentRow(new)

    def _store(self) -> bool:
        self.d["every"] = self.every.currentData()
        self.d["at"] = self.at.time().toString("HH:mm")
        try:
            playlist.save(self.d)
            if self.on.isChecked() and not playlist.enabled():
                playlist.enable()
            elif not self.on.isChecked() and playlist.enabled():
                playlist.disable()
        except (ValueError, RuntimeError) as e:
            QMessageBox.warning(self, "Theme playlist", str(e))
            return False
        return True

    def _save(self):
        if self._store():
            self.accept()

    def _next_now(self):
        if self._store():
            QProcess.startDetached(*_next_command())
            self.accept()


def _next_command() -> tuple[str, list[str]]:
    cmd = playlist._command()
    return cmd[0], cmd[1:]
