"""Effects section: system sounds ([sounds], with a Listen button), window animations ([animations], with
a small animated preview) and the animated wallpaper ([live_wallpaper]). `_motion_to_form` / `_motion_from_form`
are called by Editing.to_form / from_form."""
from __future__ import annotations

import copy
import shutil
import tempfile
from pathlib import Path

from PySide6.QtCore import QEasingCurve, QRectF, QSize, Qt, QVariantAnimation
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDoubleSpinBox, QFileDialog, QHBoxLayout, QLabel, QLineEdit, QPushButton, QSpinBox,
    QWidget,
)

from ... import soundset, spec
from ...generators import colors as colors_gen
from ..fields import combo, scroll
from ..preview import _q
from . import FormHelpers

OPEN_CLOSE_TIPS = {
    "pop": "Scale up with a little bounce (ours)", "slide": "Rise into place, sink on close (ours)",
    "zoom": "Grow from the middle, settle fast (ours)", "glitch": "Flicker in with a sideways jitter (ours)",
    "scale": "KWin's own default", "glide": "KWin's own: tilt in from below", "fade": "KWin's own: fade only",
}


class AnimationPreview(QWidget):
    """A mock window on the desktop color, opening and closing the way [animations] says (Play)."""

    def __init__(self):
        super().__init__()
        self.setMinimumHeight(150)
        self.theme = spec.Theme()
        self.t, self.opening = 1.0, True
        self.anim = QVariantAnimation(self, startValue=0.0, endValue=1.0)
        self.anim.valueChanged.connect(self._step)
        self.anim.finished.connect(self._next)
        self._queue: list[bool] = []

    def sizeHint(self) -> QSize:
        return QSize(320, 160)

    def show_theme(self, theme: spec.Theme) -> None:
        self.theme = theme
        self.update()

    def play(self) -> None:
        self.anim.stop()
        self._queue = [True, False, True]
        self._next()

    def _next(self) -> None:
        if not self._queue:
            return
        self.opening = self._queue.pop(0)
        a = self.theme.animations
        length = a.length if a.generate else 1.0
        ms = max(1, round((a.duration if a.open_close in a.OURS else 200) * length)) if length else 1
        style = a.open_close
        curve = {"pop": QEasingCurve.OutBack, "zoom": QEasingCurve.OutQuint}.get(style, QEasingCurve.OutCubic)
        if not self.opening:
            curve = QEasingCurve.InCubic if style != "zoom" else QEasingCurve.InQuint
        if style == "glitch":
            curve = QEasingCurve.Linear
        self.anim.setEasingCurve(curve)
        self.anim.setDuration(ms)
        # a pause between closing and opening again
        self.anim.setStartValue(0.0)
        self.anim.start()

    def _step(self, v) -> None:
        self.t = float(v) if self.opening else 1.0 - float(v)
        self.update()

    def paintEvent(self, _) -> None:
        s = colors_gen.scheme(self.theme)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        bg = QColor(self.theme.palette.background).darker(130 if self.theme.dark else 108)
        p.fillRect(self.rect(), bg)
        t = max(0.0, self.t)
        a = self.theme.animations
        style = a.open_close if a.generate else "scale"
        w, h = self.width() * 0.6, self.height() * 0.66
        cx, cy = self.width() / 2, self.height() / 2
        scale, dx, dy, opacity = 1.0, 0.0, 0.0, t
        if style in ("pop", "scale"):
            scale = (0.85 if style == "pop" else 0.8) + (1 - (0.85 if style == "pop" else 0.8)) * t
        elif style == "zoom":
            scale = 0.5 + 0.5 * t
        elif style == "slide":
            dy = 40 * (1 - t)
        elif style == "glide":
            dy, scale = 30 * (1 - t), 0.9 + 0.1 * t
        elif style == "glitch":
            step = min(3, int((1 - t if self.opening else t) * 6)) if t < 1 else 4
            dx = [-14, 10, -6, 3, 0][step] if t < 1 else 0
            opacity = t * (0.6 if int(t * 20) % 3 == 0 and t < 0.9 else 1)
        p.setOpacity(max(0.0, min(1.0, opacity)))
        p.translate(cx + dx, cy + dy)
        p.scale(scale, scale)
        r = QRectF(-w / 2, -h / 2, w, h)
        path = QPainterPath()
        path.addRoundedRect(r, 8, 8)
        p.fillPath(path, QColor(self.theme.palette.surface))
        win = s["Colors:Window"]["BackgroundNormal"]
        body = QPainterPath()
        body.addRoundedRect(r.adjusted(0, 24, 0, 0), 8, 8)
        p.fillPath(body, _q(win))
        p.setPen(QColor(self.theme.palette.foreground))
        p.drawText(QRectF(r.left(), r.top(), r.width(), 24), Qt.AlignCenter, self.theme.name or "Window")
        acc = QColor(self.theme.palette.accent)
        p.fillRect(QRectF(r.left() + 16, r.top() + 40, r.width() * 0.4, 8), acc)
        for i in range(3):
            p.fillRect(QRectF(r.left() + 16, r.top() + 60 + i * 16, r.width() * (0.7 - i * 0.15), 6),
                       QColor(self.theme.palette.foreground).darker(160 if self.theme.dark else 60))
        p.end()


class MotionPage(FormHelpers):
    """The Effects section (a mixin of app.Main)."""

    def _motion_tab(self) -> QWidget:
        page, v = self._form_page()
        self._motion_sounds(v)
        self._motion_animations(v)
        self._motion_live_wallpaper(v)
        self._motion_day_wallpaper(v)
        self._motion_lighting(v)
        v.addStretch()
        return scroll(page)

    # ---- sounds ----
    def _motion_sounds(self, v) -> None:
        f = self._group("System sounds", v)
        self.so_generate = QCheckBox("Make a sound theme for this theme")
        self.so_generate.setToolTip("Short chimes for logging in, notifications, warnings, errors, devices, battery, "
                                    "trash and screenshots, synthesized to fit the palette")
        self.so_generate.toggled.connect(self.changed)
        self.so_generate.toggled.connect(self._sounds_generate_toggled)
        f.addRow(self.so_generate)
        self.so_style = QComboBox()
        self.so_style.addItems(list(spec.Sounds.STYLES))
        self.so_style.setToolTip("auto = from the palette · soft = bells · crisp = mallets · retro = chiptune · "
                                 "ambient = slow pads")
        self.so_style.currentTextChanged.connect(self.changed)
        f.addRow("Style", self.so_style)
        self.so_volume = QSpinBox(minimum=10, maximum=100, suffix=" %", toolTip="Loudness of the generated sounds")
        self.so_volume.valueChanged.connect(self.changed)
        f.addRow("Volume", self.so_volume)
        row = QHBoxLayout()
        self.so_custom = QLineEdit(placeholderText="none — a folder of <event>.wav / .ogg files")
        self.so_custom.setToolTip("Your own sounds, named after the event (desktop-login.ogg, "
                                  "message-new-instant.wav, …); they replace the generated ones")
        self.so_custom.textChanged.connect(self.changed)
        browse = QPushButton("…")
        browse.setToolTip("Choose folder…")
        browse.clicked.connect(self._pick_sound_folder)
        row.addWidget(self.so_custom)
        row.addWidget(browse)
        f.addRow("Your own sounds", row)
        self.so_theme = combo([""] + self.installed.get("sounds", []))
        self.so_theme.setToolTip("Installed sound theme to use when none is made (empty = leave yours as is)")
        self.so_theme.currentTextChanged.connect(self.changed)
        f.addRow("Installed theme", self.so_theme)
        row = QHBoxLayout()
        self.so_event = QComboBox()
        for name, (what, _score) in soundset.EVENTS.items():
            self.so_event.addItem(f"{what[:1].upper()}{what[1:]}  ({name})", name)
        self.so_play = QPushButton("▶ Listen")
        self.so_play.clicked.connect(self.play_sound)
        if not soundset.player():
            self.so_play.setEnabled(False)
            self.so_play.setToolTip("No sound player found (pw-play, paplay or aplay)")
        for c in (self.so_event, self.so_theme):     # long entries mustn't widen the whole page
            c.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            c.setMinimumContentsLength(10)
        row.addWidget(self.so_event, 1)
        row.addWidget(self.so_play)
        f.addRow("Hear", row)

    def _sounds_generate_toggled(self, on: bool) -> None:
        for w in (self.so_style, self.so_volume, self.so_custom):
            w.setEnabled(on)
        self.so_theme.setEnabled(not on)

    def _pick_sound_folder(self) -> None:
        d = QFileDialog.getExistingDirectory(self, "Folder with your sounds (named desktop-login.ogg, bell.wav, …)",
                                             self.so_custom.text() or str(Path.home()))
        if d:
            self.so_custom.setText(d)

    def sound_file(self, event: str) -> Path | None:
        """The file this theme plays for `event`: own sound, generated one (cached), or the installed theme's."""
        t = self.theme
        own = soundset.own_sounds(t.sounds.custom_dir) if t.sounds.generate else {}
        if event in own:
            return own[event]
        if t.sounds.generate:
            out = Path(tempfile.gettempdir()) / f"kdec-sound-{event}.wav"
            out.write_bytes(soundset.event_wav(copy.deepcopy(t), event))
            return out
        from ... import system
        name = t.sounds.theme or "ocean"
        for d in system._data_dirs():
            for ext in soundset.EXTS:
                f = d / "sounds" / name / "stereo" / f"{event}{ext}"
                if f.is_file():
                    return f
        return None

    def play_sound(self) -> None:
        event = self.so_event.currentData()
        f = self.sound_file(event)
        if not f or not soundset.play(f):
            self.statusBar().showMessage(f"No sound for {event} in this theme", 5000)

    # ---- animations ----
    def _motion_animations(self, v) -> None:
        f = self._group("Window animations", v)
        self.an_generate = QCheckBox("Set window animations")
        self.an_generate.setToolTip("Off = KWin's animations stay as they are")
        self.an_generate.toggled.connect(self.changed)
        self.an_generate.toggled.connect(self._animations_generate_toggled)
        f.addRow(self.an_generate)
        self.an_open = QComboBox()
        for name in spec.Animations.OURS + spec.Animations.KWIN:
            self.an_open.addItem(name)
            self.an_open.setItemData(self.an_open.count() - 1, OPEN_CLOSE_TIPS[name], Qt.ToolTipRole)
        self.an_open.setToolTip("How windows open and close. pop, slide, zoom and glitch are installed as a KWin "
                                "effect; scale, glide and fade are KWin's own")
        self.an_open.currentTextChanged.connect(self.changed)
        f.addRow("Open / close", self.an_open)
        self.an_duration = QSpinBox(minimum=50, maximum=1500, singleStep=20, suffix=" ms",
                                    toolTip="Length of our open/close animation")
        self.an_duration.valueChanged.connect(self.changed)
        f.addRow("Duration", self.an_duration)
        self.an_minimize = QComboBox()
        self.an_minimize.addItems(list(spec.Animations.MINIMIZE))
        self.an_minimize.currentTextChanged.connect(self.changed)
        f.addRow("Minimize", self.an_minimize)
        self.an_desktop = QComboBox()
        self.an_desktop.addItems(list(spec.Animations.DESKTOP_SWITCH))
        self.an_desktop.setToolTip("Switching virtual desktops")
        self.an_desktop.currentTextChanged.connect(self.changed)
        f.addRow("Desktop switch", self.an_desktop)
        self.an_wobbly = QCheckBox("Wobbly windows while dragging")
        self.an_wobbly.toggled.connect(self.changed)
        f.addRow(self.an_wobbly)
        self.an_length = QDoubleSpinBox(minimum=0, maximum=4, singleStep=0.25, decimals=2, suffix=" ×")
        self.an_length.setToolTip("Every Plasma animation (System Settings › Animation speed): 0 = none, "
                                  "0.5 = twice as fast, 2 = twice as slow")
        self.an_length.valueChanged.connect(self.changed)
        f.addRow("Animation length", self.an_length)
        self.an_preview = AnimationPreview()
        play = QPushButton("▶ Play")
        play.setToolTip("Open, close and open the window again")
        play.clicked.connect(lambda: (self.an_preview.show_theme(self.theme), self.an_preview.play()))
        f.addRow(self.an_preview)
        f.addRow(play)

    def _animations_generate_toggled(self, on: bool) -> None:
        for w in (self.an_open, self.an_duration, self.an_minimize, self.an_desktop, self.an_wobbly,
                  self.an_length):
            w.setEnabled(on)

    # ---- live wallpaper ----
    def _motion_live_wallpaper(self, v) -> None:
        f = self._group("Animated wallpaper", v)
        self.lw_generate = QCheckBox("Animated wallpaper in the palette")
        self.lw_generate.setToolTip("Replaces the picture on the desktop (the picture stays the fallback, e.g. for "
                                    "the lock screen). Follows light/dark switching.")
        self.lw_generate.toggled.connect(self.changed)
        self.lw_generate.toggled.connect(self._live_generate_toggled)
        f.addRow(self.lw_generate)
        self.lw_style = QComboBox()
        self.lw_style.addItems(list(spec.LiveWallpaper.STYLES))
        self.lw_style.setToolTip("aurora = drifting color clouds · particles = glowing dots rising · grid = lines "
                                 "and a scan line · waves = rolling layers")
        self.lw_style.currentTextChanged.connect(self.changed)
        f.addRow("Style", self.lw_style)
        self.lw_speed = QDoubleSpinBox(minimum=0.25, maximum=3, singleStep=0.25, decimals=2, suffix=" ×")
        self.lw_speed.valueChanged.connect(self.changed)
        f.addRow("Speed", self.lw_speed)
        self.lw_pause = QCheckBox("Stand still while a window is maximized or fullscreen")
        self.lw_pause.setToolTip("Saves power and GPU time when the desktop can't be seen")
        self.lw_pause.toggled.connect(self.changed)
        f.addRow(self.lw_pause)
        note = QLabel("The preview shows a still frame.")
        note.setStyleSheet("color: palette(placeholder-text)")
        f.addRow(note)

    def _live_generate_toggled(self, on: bool) -> None:
        for w in (self.lw_style, self.lw_speed, self.lw_pause):
            w.setEnabled(on)

    # ---- wallpaper through the day ----
    def _motion_day_wallpaper(self, v) -> None:
        from PySide6.QtCore import QTime
        from PySide6.QtWidgets import QTimeEdit
        f = self._group("Wallpaper through the day", v)
        self.dw_generate = QCheckBox("A different picture for dawn, day, dusk and night")
        self.dw_generate.setToolTip("The pictures fade into each other at the times below. An empty one uses the "
                                    "theme's wallpaper. (Not together with the animated wallpaper.)")
        self.dw_generate.toggled.connect(self.changed)
        self.dw_generate.toggled.connect(self._day_generate_toggled)
        f.addRow(self.dw_generate)
        self.dw: dict[str, tuple] = {}
        for slot in spec.DayWallpaper.SLOTS:
            row = QHBoxLayout()
            at = QTimeEdit()
            at.setDisplayFormat("HH:mm")
            at.timeChanged.connect(self.changed)
            pic = QLineEdit(placeholderText="the theme's wallpaper")
            pic.setMinimumWidth(60)
            pic.textChanged.connect(self.changed)
            browse = QPushButton(QIcon.fromTheme("document-open"), "")
            browse.setToolTip("Choose image…")
            browse.clicked.connect(lambda _=False, e=pic: self.pick_wallpaper(e))
            row.addWidget(at)
            row.addWidget(pic, 1)
            row.addWidget(browse)
            f.addRow(slot.capitalize(), row)
            self.dw[slot] = (at, pic, browse)
        self._qtime = QTime

    def _day_generate_toggled(self, on: bool) -> None:
        for w in (w for trio in self.dw.values() for w in trio):
            w.setEnabled(on)

    # ---- keyboard / RGB lighting ----
    def _motion_lighting(self, v) -> None:
        f = self._group("Keyboard and RGB lighting", v)
        self.li_generate = QCheckBox("Light the keyboard and RGB devices in the theme's color")
        self.li_generate.setToolTip("A be quiet! Dark Mount keyboard (darkmount) and anything OpenRGB drives: "
                                    "keyboards, mice, RAM, fans, LED strips. Switches with light/dark.")
        self.li_generate.toggled.connect(self.changed)
        self.li_generate.toggled.connect(self._lighting_generate_toggled)
        f.addRow(self.li_generate)
        self.li_color = QComboBox()
        self.li_color.addItems(["The accent color", "Another color"])
        self.li_color.currentIndexChanged.connect(self.changed)
        self.li_color.currentIndexChanged.connect(lambda i: self.li_custom.setEnabled(i == 1
                                                                                      and self.li_generate.isChecked()))
        f.addRow("Color", self.li_color)
        self.li_custom = QLineEdit(placeholderText="#rrggbb")
        self.li_custom.textChanged.connect(self.changed)
        f.addRow("Other color", self.li_custom)
        self.li_effect = QComboBox()
        self.li_effect.addItems(list(spec.Lighting.EFFECTS))
        self.li_effect.setToolTip("static = steady · breathing = slowly fading in and out · wave = shades of the "
                                  "color moving across the keyboard (OpenRGB devices stay steady)")
        self.li_effect.currentTextChanged.connect(self.changed)
        f.addRow("Effect", self.li_effect)
        row = QHBoxLayout()
        self.li_darkmount = QCheckBox("Dark Mount keyboard")
        self.li_openrgb = QCheckBox("OpenRGB devices")
        for w in (self.li_darkmount, self.li_openrgb):
            w.toggled.connect(self.changed)
            row.addWidget(w)
        self.li_try = QPushButton(QIcon.fromTheme("games-hint"), "Try it now")
        self.li_try.setToolTip("Light them up in this color right away (Apply sets it for good)")
        self.li_try.clicked.connect(self._lighting_try)
        row.addStretch()
        f.addRow(row)
        try_row = QHBoxLayout()
        try_row.addWidget(self.li_try)
        try_row.addStretch()
        f.addRow(try_row)
        found = [n for n, exe in (("darkmount", "darkmount"), ("OpenRGB", "openrgb")) if shutil.which(exe)]
        note = QLabel(("Found here: " + ", ".join(found)) if found else
                      "Neither darkmount nor openrgb is installed here; the theme still carries the setting.")
        note.setStyleSheet("color: palette(placeholder-text)")
        f.addRow(note)

    def _lighting_generate_toggled(self, on: bool) -> None:
        for w in (self.li_color, self.li_effect, self.li_darkmount, self.li_openrgb, self.li_try):
            w.setEnabled(on)
        self.li_custom.setEnabled(on and self.li_color.currentIndex() == 1)

    def _lighting_try(self) -> None:
        from PySide6.QtCore import QProcess
        from ...generators import lighting
        t = copy.deepcopy(self.theme)
        self._motion_from_form(t)
        t.lighting.generate = True
        try:
            script = "\n".join(lighting.lines(t)[1:])
        except ValueError as e:
            self.statusBar().showMessage(f"Lighting: {e}", 6000)
            return
        QProcess.startDetached("bash", ["-c", script])
        self.statusBar().showMessage("Lighting sent (OpenRGB can take a few seconds)…", 5000)

    # ---- form <-> theme ----
    def _motion_to_form(self, t: spec.Theme) -> None:
        so, an, lw = t.sounds, t.animations, t.live_wallpaper
        self.so_generate.setChecked(so.generate)
        self.so_style.setCurrentText(so.style)
        self.so_volume.setValue(round(so.volume * 100))
        self.so_custom.setText(so.custom_dir)
        self.so_theme.setCurrentText(so.theme)
        self._sounds_generate_toggled(so.generate)
        self.an_generate.setChecked(an.generate)
        self.an_open.setCurrentText(an.open_close)
        self.an_duration.setValue(an.duration)
        self.an_minimize.setCurrentText(an.minimize)
        self.an_desktop.setCurrentText(an.desktop_switch)
        self.an_wobbly.setChecked(an.wobbly)
        self.an_length.setValue(an.length)
        self._animations_generate_toggled(an.generate)
        self.an_preview.show_theme(t)
        self.lw_generate.setChecked(lw.generate)
        self.lw_style.setCurrentText(lw.style)
        self.lw_speed.setValue(lw.speed)
        self.lw_pause.setChecked(lw.pause)
        self._live_generate_toggled(lw.generate)
        dw = t.day_wallpaper
        self.dw_generate.setChecked(dw.generate)
        for slot, (at, pic, _) in self.dw.items():
            at.setTime(self._qtime.fromString(getattr(dw, f"{slot}_at"), "HH:mm"))
            pic.setText(getattr(dw, slot))
        self._day_generate_toggled(dw.generate)
        li = t.lighting
        self.li_generate.setChecked(li.generate)
        self.li_color.setCurrentIndex(1 if li.color == "custom" else 0)
        self.li_custom.setText(li.custom)
        self.li_effect.setCurrentText(li.effect)
        self.li_darkmount.setChecked(li.darkmount)
        self.li_openrgb.setChecked(li.openrgb)
        self._lighting_generate_toggled(li.generate)

    def _motion_from_form(self, t: spec.Theme) -> None:
        so, an, lw = t.sounds, t.animations, t.live_wallpaper
        so.generate = self.so_generate.isChecked()
        so.style = self.so_style.currentText()
        so.volume = self.so_volume.value() / 100
        so.custom_dir = self.so_custom.text().strip()
        so.theme = self.so_theme.currentText().strip()
        an.generate = self.an_generate.isChecked()
        an.open_close = self.an_open.currentText()
        an.duration = self.an_duration.value()
        an.minimize = self.an_minimize.currentText()
        an.desktop_switch = self.an_desktop.currentText()
        an.wobbly = self.an_wobbly.isChecked()
        an.length = round(self.an_length.value(), 2)
        lw.generate = self.lw_generate.isChecked()
        lw.style = self.lw_style.currentText()
        lw.speed = round(self.lw_speed.value(), 2)
        lw.pause = self.lw_pause.isChecked()
        dw = t.day_wallpaper
        dw.generate = self.dw_generate.isChecked()
        for slot, (at, pic, _) in self.dw.items():
            setattr(dw, f"{slot}_at", at.time().toString("HH:mm"))
            setattr(dw, slot, pic.text().strip())
        li = t.lighting
        li.generate = self.li_generate.isChecked()
        li.custom = self.li_custom.text().strip()
        li.color = "custom" if self.li_color.currentIndex() == 1 and li.custom else "accent"
        li.effect = self.li_effect.currentText()
        li.darkmount = self.li_darkmount.isChecked()
        li.openrgb = self.li_openrgb.isChecked()
        self.an_preview.show_theme(t)
