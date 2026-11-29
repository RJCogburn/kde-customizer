"""Renders a generated SDDM theme's Main.qml offscreen with stand-ins for the greeter's context properties.

`render(theme_dir, out_png, ...)` -> (errors, root item). The stand-ins follow SDDM 0.21's API (sddm, userModel,
sessionModel, keyboard, screenModel, primaryScreen) and a fake SddmComponents module with English TextConstants,
so no SDDM install is needed. Needs PySide6 with QtQuick and the QApplication's thread.
"""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import (
    Property, QAbstractListModel, QByteArray, QModelIndex, QObject, QSize, QUrl, Qt, Signal, Slot,
)

# SDDM 0.21's English TextConstants
TEXTS = {
    "capslockWarning": "Warning, Caps Lock is ON!", "layout": "Layout", "login": "Login",
    "loginFailed": "Login failed", "loginSucceeded": "Login succeeded", "password": "Password",
    "promptSelectUser": "Select your user and enter password", "promptUser": "Enter your username",
    "reboot": "Reboot", "session": "Session", "shutdown": "Shutdown", "suspend": "Suspend",
    "hibernate": "Hibernate", "userName": "Username", "welcomeText": "Welcome to %1",
}


def fake_components(root: Path) -> Path:
    """An import path holding a SddmComponents module with just TextConstants."""
    d = root / "SddmComponents"
    d.mkdir(parents=True, exist_ok=True)
    (d / "qmldir").write_text("module SddmComponents\nTextConstants 2.0 TextConstants.qml\n")
    props = "\n".join(f'    readonly property string {k}: "{v}"' for k, v in TEXTS.items())
    (d / "TextConstants.qml").write_text(f"import QtQuick\nQtObject {{\n{props}\n}}\n")
    return root


class ListModel(QAbstractListModel):
    """A list of dicts with role names; plus the extra properties SDDM's models have."""

    def __init__(self, rows: list[dict], roles: list[str], last_index: int = 0, last_user: str = ""):
        super().__init__()
        self.rows, self.role_names = rows, roles
        self._last_index, self._last_user = last_index, last_user

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)

    def data(self, index, role=Qt.DisplayRole):
        name = self.role_names[role - Qt.UserRole - 1] if role > Qt.UserRole else None
        return self.rows[index.row()].get(name, "") if name else None

    def roleNames(self):
        return {Qt.UserRole + 1 + i: QByteArray(n.encode()) for i, n in enumerate(self.role_names)}

    count = Property(int, lambda self: len(self.rows), constant=True)
    lastIndex = Property(int, lambda self: self._last_index, constant=True)
    lastUser = Property(str, lambda self: self._last_user, constant=True)
    disableAvatarsThreshold = Property(int, lambda self: 7, constant=True)


class Layout(QObject):
    def __init__(self, short: str, long: str):
        super().__init__()
        self._s, self._l = short, long

    shortName = Property(str, lambda self: self._s, constant=True)
    longName = Property(str, lambda self: self._l, constant=True)


class Keyboard(QObject):
    changed = Signal()

    def __init__(self, layouts, caps=False):
        super().__init__()
        self._layouts, self._current, self._caps = [Layout(*x) for x in layouts], 0, caps

    def _set_current(self, v):
        self._current = v
        self.changed.emit()

    layouts = Property("QVariantList", lambda self: self._layouts, constant=True)
    currentLayout = Property(int, lambda self: self._current, _set_current, notify=changed)
    capsLock = Property(bool, lambda self: self._caps, notify=changed)


class Sddm(QObject):
    loginFailed = Signal()
    loginSucceeded = Signal()
    informationMessage = Signal(str)

    def __init__(self):
        super().__init__()
        self.calls: list[tuple] = []

    hostName = Property(str, lambda self: "workstation", constant=True)
    canPowerOff = Property(bool, lambda self: True, constant=True)
    canReboot = Property(bool, lambda self: True, constant=True)
    canSuspend = Property(bool, lambda self: True, constant=True)
    canHibernate = Property(bool, lambda self: False, constant=True)

    @Slot(str, str, int)
    def login(self, user, password, session):
        self.calls.append(("login", user, password, session))

    @Slot()
    def powerOff(self):
        self.calls.append(("powerOff",))

    @Slot()
    def reboot(self):
        self.calls.append(("reboot",))

    @Slot()
    def suspend(self):
        self.calls.append(("suspend",))


def view(theme_dir: Path, import_dir: Path, users=None, sessions=None, layouts=(("us", "English (US)"),),
         caps=False, size=(1280, 800), primary=True):
    """A QQuickView showing the theme with stand-ins; returns (view, sddm stand-in, keep-alive list)."""
    from PySide6.QtQuick import QQuickView

    users = users if users is not None else [
        {"name": "alex", "realName": "Alex Doe", "icon": "", "homeDir": "/home/alex", "needsPassword": True},
        {"name": "sam", "realName": "Sam", "icon": "", "homeDir": "/home/sam", "needsPassword": True},
    ]
    sessions = sessions if sessions is not None else [{"name": "Plasma (Wayland)"}, {"name": "Plasma (X11)"}]
    sddm = Sddm()
    keep = [sddm,
            ListModel(users, ["name", "realName", "homeDir", "icon", "needsPassword"],
                      last_user=users[0]["name"] if users else ""),
            ListModel(sessions, ["name", "file", "type", "exec", "comment"]),
            Keyboard(layouts, caps),
            ListModel([{"geometry": None}], ["geometry"])]
    v = QQuickView()
    v.engine().addImportPath(str(import_dir))
    ctx = v.rootContext()
    for name, obj in zip(("sddm", "userModel", "sessionModel", "keyboard", "screenModel"), keep):
        ctx.setContextProperty(name, obj)
    ctx.setContextProperty("primaryScreen", primary)
    v.setResizeMode(QQuickView.SizeRootObjectToView)
    v.resize(QSize(*size))
    v.setSource(QUrl.fromLocalFile(str(theme_dir / "Main.qml")))
    return v, sddm, keep


def render(theme_dir: Path, import_dir: Path, out_png: Path | None = None, settle_ms: int = 400, **kw):
    """Load, show, wait, optionally save a screenshot. Returns (errors, view, sddm stand-in, keep-alive)."""
    from PySide6.QtCore import QEventLoop, QTimer

    v, sddm, keep = view(theme_dir, import_dir, **kw)
    errors = [e.toString() for e in v.errors()]
    if not errors:
        v.show()
        loop = QEventLoop()
        QTimer.singleShot(settle_ms, loop.quit)
        loop.exec()
        if out_png:
            v.grabWindow().save(str(out_png))
    return errors, v, sddm, keep
