"""One-click install of a package the theme needs (Kvantum, Plymouth…): pkexec + the distribution's package
manager (`doctor.install_argv`), run in a QProcess while a small window waits. Where we don't know how (unknown
distribution, no pkexec), the window shows the command to run instead."""
from __future__ import annotations

import html

from PySide6.QtCore import QProcess, Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QLabel, QPlainTextEdit, QProgressBar, QVBoxLayout

from .. import doctor, system
from ..i18n import _

NAMES = {"kvantum": "Kvantum", "plymouth": "Plymouth", "flatpak": "Flatpak", "papirus": "Papirus icons"}


def installed(package: str) -> bool:
    """Is it there now (checked again after installing)?"""
    import shutil
    if package == "kvantum":
        return system.kvantum_installed()
    if package == "plymouth":
        return bool(shutil.which("plymouth-set-default-theme"))
    if package == "flatpak":
        return bool(shutil.which("flatpak"))
    if package == "papirus":
        return any(n.lower().startswith("papirus") for n in system.icon_themes())
    return False


class InstallDialog(QDialog):
    """Runs the install command; ok = the package is installed afterwards."""

    def __init__(self, parent, package: str):
        super().__init__(parent)
        self.package = package
        self.ok = False
        name = NAMES.get(package, package)
        self.setWindowTitle(_("Install {}").format(name))
        self.resize(560, 200)
        v = QVBoxLayout(self)
        self.text = QLabel()
        self.text.setWordWrap(True)
        self.text.setTextInteractionFlags(Qt.TextSelectableByMouse)
        v.addWidget(self.text)
        self.bar = QProgressBar(minimum=0, maximum=0)
        v.addWidget(self.bar)
        self.log = QPlainTextEdit(readOnly=True)
        self.log.hide()
        v.addWidget(self.log, 1)
        self.buttons = QDialogButtonBox(QDialogButtonBox.Close)
        self.buttons.rejected.connect(self.reject)
        v.addWidget(self.buttons)
        self.proc: QProcess | None = None
        argv = doctor.install_argv(package)
        if not argv:
            self._manual(name)
            return
        self.text.setText(_("Installing {} with your package manager. Enter your password when asked.")
                          .format(html.escape(name)))
        self.buttons.button(QDialogButtonBox.Close).setEnabled(False)
        self.proc = QProcess(self)
        self.proc.setProcessChannelMode(QProcess.MergedChannels)
        self.proc.readyReadStandardOutput.connect(self._read)
        self.proc.finished.connect(self._finished)
        self.proc.errorOccurred.connect(self._error)
        self.proc.start(argv[0], argv[1:])

    def _manual(self, name: str) -> None:
        cmd = doctor.install_command(self.package, doctor.distro()[1]) if self.package in doctor.PACKAGES else ""
        self.bar.hide()
        self.text.setText(_("{} can't be installed from here on this system. Run this in a terminal, then try "
                            "again:").format(html.escape(name))
                          + f"<br><br><code style='white-space:pre'>{html.escape(cmd)}</code>")
        if cmd.startswith("sudo "):
            copy = self.buttons.addButton(_("Copy command"), QDialogButtonBox.ActionRole)
            copy.clicked.connect(lambda: QGuiApplication.clipboard().setText(cmd))

    def _read(self) -> None:
        self.log.appendPlainText(bytes(self.proc.readAllStandardOutput()).decode(errors="replace").rstrip())

    def _error(self, err) -> None:
        if err == QProcess.FailedToStart:
            self._finished(-1, QProcess.CrashExit)

    def _finished(self, code: int, status) -> None:
        if self.proc is None:
            return
        self.proc = None
        self.bar.hide()
        self.buttons.button(QDialogButtonBox.Close).setEnabled(True)
        name = NAMES.get(self.package, self.package)
        self.ok = code == 0 and installed(self.package)
        if self.ok:
            self.text.setText(_("{} is installed.").format(html.escape(name)))
            self.accept()
            return
        # 126/127: pkexec's password window was closed, or authorization was refused
        why = (_("The password window was closed.") if code in (126, 127)
               else _("The package manager stopped with an error (shown below)."))
        self.text.setText(_("{} wasn't installed.").format(html.escape(name)) + " " + why)
        self.log.setVisible(bool(self.log.toPlainText().strip()))

    def reject(self) -> None:
        if self.proc is not None:       # still installing: don't leave a half-done package manager run behind
            return
        super().reject()


def install(parent, package: str) -> bool:
    """Ask the package manager to install `package`; True when it's installed afterwards."""
    d = InstallDialog(parent, package)
    if d.ok:
        return True
    d.exec()
    return d.ok
