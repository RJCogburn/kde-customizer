"""About: the version (also in the window title, on the start page and on the toolbar's version button), how this
copy was installed, links, and "Copy version info" for bug reports."""
from __future__ import annotations

import html
import platform
import subprocess

from PySide6 import __version__ as pyside_version
from PySide6.QtCore import qVersion, Qt
from PySide6.QtGui import QGuiApplication, QIcon
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from .. import __version__, doctor, updates

REPO = "https://github.com/RJCogburn/kde-customizer"


def install_kind() -> str:
    return updates.KIND_NAMES.get(updates.kind(), "unknown")


def plasma_version() -> str:
    try:
        out = subprocess.run(["plasmashell", "--version"], capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.TimeoutExpired):
        return "unknown"
    return out.strip().rpartition(" ")[2] or "unknown"


def version_info() -> str:
    """Plain text for a bug report."""
    return "\n".join([f"KDE Customizer {__version__} ({install_kind()})",
                      f"Plasma {plasma_version()}, Qt {qVersion()}, PySide6 {pyside_version}",
                      f"Python {platform.python_version()}, {doctor.distro()[0]}"])


class AboutDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.main = parent
        self.setWindowTitle("About KDE Customizer")
        v = QVBoxLayout(self)
        head = QHBoxLayout()
        icon = QLabel()
        icon.setPixmap(QIcon.fromTheme("kde-customizer", QIcon.fromTheme("preferences-desktop-theme-global"))
                       .pixmap(64, 64))
        head.addWidget(icon, 0, Qt.AlignTop)
        text = QLabel(
            f"<h2 style='margin:0'>KDE Customizer {html.escape(__version__)}</h2>"
            f"<p>Complete KDE Plasma 6 themes from one set of colors.</p>"
            f"<p style='white-space:pre'>{html.escape(version_info())}</p>"
            f"<p><a href='{REPO}/releases/tag/v{__version__}'>What's new in this version</a> · "
            f"<a href='{REPO}/releases/latest'>Latest release</a> · "
            f"<a href='{REPO}/issues/new/choose'>Report a problem</a> · <a href='{REPO}'>Source code</a></p>"
            "<p>License: GPL-3.0-or-later</p>")
        text.setTextFormat(Qt.RichText)
        text.setOpenExternalLinks(True)
        text.setTextInteractionFlags(Qt.TextBrowserInteraction)
        head.addWidget(text, 1)
        v.addLayout(head)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        copy = QPushButton(QIcon.fromTheme("edit-copy"), "Copy version info")
        copy.setToolTip("For a bug report: this version, how it's installed, Plasma, Qt, Python and your distro")
        copy.clicked.connect(lambda: (QGuiApplication.clipboard().setText(version_info()),
                                      copy.setText("Copied")))
        bb.addButton(copy, QDialogButtonBox.ActionRole)
        check = QPushButton(QIcon.fromTheme("update-none", QIcon.fromTheme("view-refresh")), "Check for updates")
        check.setToolTip("See if there's a newer version, and update to it")
        check.clicked.connect(self.check_updates)
        bb.addButton(check, QDialogButtonBox.ActionRole)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)

    def check_updates(self):
        self.accept()
        if self.main is not None and hasattr(self.main, "update_app"):
            self.main.update_app()
