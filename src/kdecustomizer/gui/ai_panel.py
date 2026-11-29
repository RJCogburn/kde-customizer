"""AI panel: describe a theme, the preview updates when the AI answers. Logic lives in kdecustomizer.ai."""
from __future__ import annotations

import copy
import html
from pathlib import Path

from PySide6.QtCore import QObject, QSettings, Qt, QThread, Signal
from PySide6.QtGui import QAction, QGuiApplication, QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QHBoxLayout, QInputDialog, QLabel,
    QLineEdit, QListWidget, QListWidgetItem, QMenu, QMessageBox, QPlainTextEdit, QPushButton, QToolButton, QVBoxLayout,
    QWidget,
)

from .. import ai


def _settings() -> QSettings:
    return QSettings("kdecustomizer", "kdec-gui")


def _migrate() -> None:
    """AI settings used to live in the GUI's QSettings; move them to ai.json (shared with `kdec ai`) once."""
    s = _settings()
    key = s.value("ai/provider", "")
    if not key or ai.settings_path().exists():
        return
    d = {"provider": key, "providers": {}}
    for k in ai.PRESETS:
        saved = {f: s.value(f"ai/{k}/{f}", "") for f in ("model", "base_url", "api_key")}
        if any(saved.values()):
            d["providers"][k] = {f: v for f, v in saved.items() if v}
    ai.save_settings(d)
    s.remove("ai")


def current_provider() -> tuple[ai.Provider, str | None]:
    _migrate()
    return ai.provider()


class _Probe(QObject):
    """ai.detect() (it asks local servers) and a model list, off the GUI thread."""

    found = Signal(dict)
    models = Signal(str, list)

    def __init__(self, settings: dict, key: str | None = None):
        super().__init__()
        self.settings, self.key = settings, key

    def run(self):
        if self.key is None:
            self.found.emit(ai.detect(self.settings))
        else:
            prov, api_key = ai.provider(self.key, self.settings)
            self.models.emit(self.key, ai.list_models(prov, api_key, timeout=5))


class _Tester(QObject):
    """One tiny request, so you know the chosen AI answers before designing with it."""

    done = Signal(bool, str)

    def __init__(self, prov, key):
        super().__init__()
        self.prov, self.key = prov, key

    def run(self):
        try:
            reply = ai.call_provider(self.prov, "You are a test. Reply with the single word OK.",
                                     [{"role": "user", "content": "Reply with OK."}], self.key)
        except ai.AIError as e:
            self.done.emit(False, str(e))
        except Exception as e:  # noqa: BLE001 — SDK/network surprises
            self.done.emit(False, f"{type(e).__name__}: {e}")
        else:
            self.done.emit(True, reply.strip()[:80] or "(an empty answer)")


class SettingsDialog(QDialog):
    """Choose the AI: what's found on this computer is marked; each provider keeps its own model, URL, command and
    key (in ai.json, shared with `kdec ai`)."""

    GROUPS = [("Command-line AI agents (use their own sign-in)", ("claude-code", "codex", "gemini-cli", "copilot",
                                                                  "opencode", "agent")),
              ("AI services (API key)", ("claude", "gemini", "openai", "openrouter")),
              ("On this computer", ("ollama", "lmstudio", "llamacpp", "custom"))]

    def __init__(self, parent=None, first_run: bool = False):
        super().__init__(parent)
        self.setWindowTitle("Choose an AI")
        self.setMinimumWidth(560)
        _migrate()
        self.data = ai.load_settings()
        self.data.setdefault("providers", {})
        self.found: dict[str, tuple[bool, str]] = {}
        self._threads: list[QThread] = []
        v = QVBoxLayout(self)
        intro = QLabel(("<b>Design with AI</b> turns a description (“cozy autumn, dock at the bottom”) into a theme. "
                        if first_run else "")
                       + "Pick any AI you have: an agent you're signed in to, an API key, or a model running on "
                         "this computer. No AI? Use the ☰ menu's “Copy prompt for any chat AI” instead.")
        intro.setWordWrap(True)
        v.addWidget(intro)
        f = self.form = QFormLayout()
        v.addLayout(f)
        self.provider = QComboBox()
        for title, keys in self.GROUPS:
            self.provider.addItem(title)
            item = self.provider.model().item(self.provider.count() - 1)
            item.setEnabled(False)
            fnt = item.font()
            fnt.setBold(True)
            item.setFont(fnt)
            for k in keys:
                self.provider.addItem("    " + ai.PRESETS[k].name, k)
        self.status = QLabel("Looking for AIs on this computer…", wordWrap=True)
        self.model = QComboBox(editable=True)
        self.model.setInsertPolicy(QComboBox.NoInsert)
        self.refresh_models = QToolButton(icon=QIcon.fromTheme("view-refresh"), toolTip="List this server's models")
        self.refresh_models.clicked.connect(self._list_models)
        mrow = QHBoxLayout()
        mrow.addWidget(self.model, 1)
        mrow.addWidget(self.refresh_models)
        self.command = QLineEdit()
        self.command.setPlaceholderText("e.g.  my-agent --model X --print {prompt}   (no {prompt}: it's sent on stdin)")
        self.base_url = QLineEdit()
        self.base_url.setPlaceholderText("e.g. http://localhost:8000/v1")
        self.key = QLineEdit(echoMode=QLineEdit.Password)
        self.hint = QLabel(wordWrap=True)
        self.hint.setTextFormat(Qt.RichText)
        self.hint.setOpenExternalLinks(True)
        self.hint.setTextInteractionFlags(Qt.TextBrowserInteraction)
        self.hint.setStyleSheet("color: palette(placeholder-text);")
        f.addRow("AI", self.provider)
        f.addRow("", self.status)
        self.rows = {}
        for label, w in (("Model", mrow), ("Command", self.command), ("API URL", self.base_url),
                         ("API key", self.key)):
            f.addRow(label, w)
            self.rows[label] = w
        f.addRow(self.hint)
        brow = QHBoxLayout()
        self.test_btn = QPushButton(QIcon.fromTheme("network-connect"), "Test")
        self.test_btn.setToolTip("Send one tiny request to check that it answers")
        self.test_btn.clicked.connect(self._test)
        self.test_result = QLabel(wordWrap=True)
        self.test_result.setTextFormat(Qt.PlainText)
        brow.addWidget(self.test_btn)
        brow.addWidget(self.test_result, 1)
        v.addLayout(brow)
        bb = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Save).setText("Use this AI")
        bb.accepted.connect(self._save)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)
        self.provider.currentIndexChanged.connect(self._load)
        self._shown = None
        start = self.data.get("provider") or "claude-code"
        self.provider.setCurrentIndex(max(1, self.provider.findData(start)))
        self._load()
        self._run(_Probe(dict(self.data)), "found", self._found)

    # --- helpers --------------------------------------------------------------------
    def _run(self, worker: QObject, signal: str, slot):
        th = QThread(self)
        worker.moveToThread(th)
        th.started.connect(worker.run)
        getattr(worker, signal).connect(slot)
        getattr(worker, signal).connect(th.quit)
        th.finished.connect(lambda: self._threads.remove(th) if th in self._threads else None)
        self._threads.append(th)
        th._worker = worker  # keep it alive
        th.start()

    def done(self, r):
        for th in list(self._threads):
            th.quit()
            th.wait(3000)
        super().done(r)

    def _key(self) -> str:
        return self.provider.currentData() or "claude-code"

    def _remember(self):
        """Keep the fields of the provider being left, so switching back and forth doesn't lose them."""
        if self._shown is None:
            return
        self.data["providers"][self._shown] = {k: v for k, v in {
            "model": self.model.currentText().strip(), "base_url": self.base_url.text().strip(),
            "api_key": self.key.text().strip(), "command": self.command.text().strip()}.items()
            if v and v != getattr(ai.PRESETS[self._shown], k, "")}

    def _found(self, found: dict):
        self.found = found
        for i in range(self.provider.count()):
            k = self.provider.itemData(i)
            if k:
                ok = found.get(k, (False,))[0]
                self.provider.setItemText(i, f"    {ai.PRESETS[k].name}{'   ✓ ready' if ok else ''}")
        ready = [ai.PRESETS[k].name for k in ai._PREFERENCE if found.get(k, (False,))[0]]
        if not self.data.get("provider"):
            best = ai.recommended(found)
            if best:
                self.provider.setCurrentIndex(self.provider.findData(best))
        self.status.setText(("Ready on this computer: " + ", ".join(ready)) if ready else
                            "No AI found on this computer yet — install one below, or add an API key.")
        self._load()

    def _load(self, *_):
        """Show the selected provider's saved settings; only the fields it uses are shown."""
        if self.provider.currentData() is None:     # a group title
            self.provider.setCurrentIndex(self.provider.currentIndex() + 1)
            return
        self._remember()
        k = self._key()
        self._shown = k
        p, key = ai.provider(k, self.data)
        self.model.clear()
        self.model.setEditText(p.model)
        self.command.setText(p.command)
        self.base_url.setText(p.base_url)
        self.key.setText(key or "")
        uses = {"Model": p.kind != "agent" or bool(p.model_flag),
                "Command": p.kind == "agent", "API URL": p.kind == "openai",
                "API key": p.kind in ("anthropic", "openai") and not p.base_url.startswith("http://localhost")}
        for label, w in self.rows.items():
            self.form.setRowVisible(w, uses[label])
        self.refresh_models.setVisible(p.kind == "openai")
        self.model.lineEdit().setPlaceholderText(
            {"claude-code": "its default (or: opus, sonnet, haiku)", "agent": "its default"}.get(
                p.kind, "required: pick one (↻ lists them) or type its id"))
        ok, what = self.found.get(k, (None, ""))
        lines = [html.escape(p.cost)] if p.cost else []
        if ok is not None:
            lines.append(("✓ " if ok else "✗ ") + html.escape(what))
        if not ok and p.install and p.install.startswith("http"):
            lines.append(f'Get it: <a href="{p.install}">{p.install}</a>')
        elif not ok and p.install:
            lines.append(f"Install: <code>{html.escape(p.install)}</code>, then run it once in a terminal to sign in.")
        if p.kind in ("anthropic", "openai") and p.key_env:
            lines.append(f"Leave the key empty to use ${p.key_env}. A key entered here is saved in "
                         f"{html.escape(str(ai.settings_path()))} (readable by you only).")
        self.hint.setText("<br>".join(lines))
        self.test_result.clear()
        if p.kind == "openai" and ok:
            self._list_models()

    def _list_models(self):
        self._remember()
        self._run(_Probe(dict(self.data), self._key()), "models", self._got_models)

    def _got_models(self, key: str, models: list):
        if key != self._key() or not models:
            return
        text = self.model.currentText()
        self.model.clear()
        self.model.addItems(models)
        self.model.setEditText(text or (models[0] if len(models) == 1 else ""))

    def _chosen(self) -> tuple[ai.Provider, str | None]:
        self._remember()
        return ai.provider(self._key(), self.data)

    def _test(self):
        self.test_btn.setEnabled(False)
        self.test_result.setStyleSheet("")
        self.test_result.setText("Asking…")
        self._run(_Tester(*self._chosen()), "done", self._tested)

    def _tested(self, ok: bool, text: str):
        self.test_btn.setEnabled(True)
        self.test_result.setStyleSheet("" if ok else "color:#d4351c;")
        self.test_result.setText(("✓ It answered: " if ok else "✗ ") + text)

    def _save(self):
        self._remember()
        self.data["provider"] = self._key()
        self.data["providers"] = {k: v for k, v in self.data["providers"].items() if v}
        ai.save_settings(self.data)
        self.accept()


class _Worker(QObject):
    """Runs ai.generate() on a worker thread."""

    progress = Signal(str)
    done = Signal(object, str, list)
    failed = Signal(str)

    def __init__(self, request, theme, prov, key, use_wp, refs):
        super().__init__()
        self.args = (request, theme, prov, key, use_wp, refs)

    def run(self):
        """Emit done(theme, note, problems), or failed(message) for any error."""
        request, theme, prov, key, use_wp, refs = self.args
        try:
            result = ai.generate(request, theme, prov, api_key=key, use_wallpaper=use_wp, references=refs,
                                 log=self.progress.emit)
        except ai.AIError as e:
            self.failed.emit(str(e))
        except Exception as e:  # network/SDK surprises shouldn't kill the GUI
            self.failed.emit(f"{type(e).__name__}: {e}")
        else:
            self.done.emit(*result)


class AIPanel(QWidget):
    """Emits `theme_ready(theme)`; the main window applies it (and keeps undo history)."""

    theme_ready = Signal(object)

    def __init__(self, get_theme):
        super().__init__()
        self.get_theme = get_theme
        self.thread: QThread | None = None
        v = QVBoxLayout(self)
        v.setContentsMargins(12, 10, 12, 4)
        v.setSpacing(6)

        head = QHBoxLayout()
        title = QLabel("<b>Design with AI</b>")
        self.provider_label = QLabel(textFormat=Qt.RichText)
        self.provider_label.linkActivated.connect(lambda _: self.settings())
        gear = QToolButton(icon=QIcon.fromTheme("configure"), toolTip="AI settings")
        gear.clicked.connect(self.settings)
        more = QToolButton(icon=QIcon.fromTheme("application-menu"), toolTip="Use any AI without an API key")
        more.setPopupMode(QToolButton.InstantPopup)
        menu = QMenu(more)
        menu.addAction(QAction("Copy prompt for any chat AI", self, triggered=self.copy_prompt))
        menu.addAction(QAction("Paste AI reply…", self, triggered=self.paste_reply))
        menu.addSeparator()
        menu.addAction(QAction("Copy spec guide (for coding agents)", self,
                               triggered=lambda: self._copy(ai.reference(), "Spec guide copied")))
        more.setMenu(menu)
        head.addWidget(title)
        head.addStretch()
        head.addWidget(self.provider_label)
        head.addWidget(gear)
        head.addWidget(more)
        v.addLayout(head)

        self.prompt = QPlainTextEdit(placeholderText="Describe a theme or a change… e.g. “cozy autumn, warm browns, "
                                                     "dock-style bottom panel” or “make the accent teal”")
        self.prompt.setFixedHeight(64)
        v.addWidget(self.prompt)

        self.refs: list[str] = []
        self.refs_list = QListWidget()
        self.refs_list.setFixedHeight(58)
        self.refs_list.setToolTip("Reference files the AI builds the theme from — select and press Delete to remove")
        self.refs_list.hide()
        v.addWidget(self.refs_list)
        QShortcut(QKeySequence.Delete, self.refs_list, activated=self._remove_selected_refs)
        self.setAcceptDrops(True)

        row = QHBoxLayout()
        attach = QPushButton(QIcon.fromTheme("mail-attachment"), "Attach")
        attach.setToolTip("Add images, PDFs (brochure, brand guide, mood board…), Word or text files — or a\n"
                          "link to one — to design from. You can also drag files or links onto this panel.")
        attach_menu = QMenu(attach)
        attach_menu.addAction(QAction(QIcon.fromTheme("document-open"), "Files…", self, triggered=self.pick_refs))
        attach_menu.addAction(QAction(QIcon.fromTheme("link"), "Link (URL)…", self, triggered=self.pick_link))
        attach.setMenu(attach_menu)
        row.addWidget(attach)
        self.use_wp = QCheckBox("Match wallpaper")
        self.use_wp.setToolTip("Send the wallpaper image so the palette is drawn from it")
        self.use_wp.setChecked(True)
        self.go = QPushButton(QIcon.fromTheme("tools-wizard"), "Generate")
        self.go.setDefault(True)
        self.go.clicked.connect(self.generate)
        # icon only (the toolbar's Undo / Ctrl+Z is the same): leaves room for "Match wallpaper" in a narrow pane
        self.undo = QToolButton(icon=QIcon.fromTheme("edit-undo"), toolTip="Undo the AI's change (Ctrl+Z)")
        self.undo.setAutoRaise(False)
        self.undo.setEnabled(False)
        row.addWidget(self.use_wp)
        row.addStretch()
        row.addWidget(self.undo)
        row.addWidget(self.go)
        v.addLayout(row)

        self.status = QLabel(wordWrap=True)
        self.status.setTextFormat(Qt.PlainText)
        self.status.hide()
        v.addWidget(self.status)
        self._show_provider()

    def _show_provider(self):
        """The chosen AI (click it to change), or a link to choose one when none is chosen yet."""
        _migrate()
        if not ai.configured():
            self.provider_label.setText('<a href="setup">Choose an AI…</a>')
            self.provider_label.setToolTip("No AI chosen yet: pick an agent, an API key or a local model")
            return
        prov, _ = current_provider()
        self.provider_label.setText(f'<a href="setup" style="color: palette(placeholder-text); text-decoration: none;">'
                                    f'{html.escape(prov.name)}{" · " + html.escape(prov.model) if prov.model else ""}'
                                    "</a>")
        self.provider_label.setToolTip("Change the AI")

    # --- reference attachments ------------------------------------------------------
    def add_refs(self, paths: list[str]):
        """Attach files or links for the AI to design from; unsupported file types are reported, not added."""
        bad = []
        for path in paths:
            ext = Path(path).suffix.lower()
            if ai.is_url(path):
                if path not in self.refs:
                    self.refs.append(path)  # type is checked when it's downloaded
            elif ext not in ai.IMAGE_EXT | ai.TEXT_EXT | {".pdf", ".docx"}:
                bad.append(Path(path).name)
            elif path not in self.refs:
                self.refs.append(path)
        self._show_refs()
        if bad:
            self._say("Can't use: " + ", ".join(bad) + " — attach images, PDFs, .docx or text files.", True)

    def _show_refs(self):
        """List the attachments with a type icon."""
        self.refs_list.clear()
        for path in self.refs:
            p = Path(path.split("?")[0])
            icon = ("image-x-generic" if p.suffix.lower() in ai.IMAGE_EXT else
                    "application-pdf" if p.suffix.lower() == ".pdf" else "text-x-generic")
            label = p.name or path
            if ai.is_url(path):
                icon, label = ("application-pdf" if icon == "application-pdf" else "link"), f"{label}  (link)"
            item = QListWidgetItem(QIcon.fromTheme(icon), label)
            item.setToolTip(path)
            self.refs_list.addItem(item)
        self.refs_list.setVisible(bool(self.refs))

    def _remove_selected_refs(self):
        for item in self.refs_list.selectedItems():
            self.refs.remove(item.toolTip())
        self._show_refs()

    def pick_refs(self):
        files, _ = QFileDialog.getOpenFileNames(self, "Attach reference files", str(Path.home()),
                                                ai.ATTACH_FILTER + ";;All files (*)")
        if files:
            self.add_refs(files)

    def pick_link(self):
        clip = QGuiApplication.clipboard().text().strip()
        url, ok = QInputDialog.getText(self, "Attach a link", "URL of a PDF, image or page to design from:",
                                       text=clip if ai.is_url(clip) else "")
        if ok and url.strip():
            if not ai.is_url(url):
                self._say("That doesn't look like an http(s) link.", True)
                return
            self.add_refs([url.strip()])

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        self.add_refs([u.toLocalFile() if u.isLocalFile() else u.toString()
                       for u in e.mimeData().urls() if u.isLocalFile() or u.scheme() in ("http", "https")])

    def _say(self, text: str, error: bool = False):
        self.status.setStyleSheet("color:#d4351c;" if error else "")
        self.status.setText(text)
        self.status.setVisible(bool(text))

    def _copy(self, text: str, msg: str):
        QGuiApplication.clipboard().setText(text)
        self._say(msg)

    def settings(self) -> bool:
        ok = bool(SettingsDialog(self, first_run=not ai.configured()).exec())
        self._show_provider()
        return ok

    def copy_prompt(self):
        self._copy(ai.prompt_text(self.prompt.toPlainText(), self.get_theme(), self.refs),
                   "Prompt copied — paste it into any chat AI"
                   + (" and attach your reference files there too" if self.refs else "")
                   + ", then use “Paste AI reply…” with its answer.")

    def paste_reply(self):
        """Paste a chat AI's answer (the TOML block is found in it) and use it as the theme."""
        dlg = QDialog(self)
        dlg.setWindowTitle("Paste AI reply")
        lay = QVBoxLayout(dlg)
        box = QPlainTextEdit(placeholderText="Paste the AI's whole answer (the ```toml block is found automatically)")
        box.setPlainText(QGuiApplication.clipboard().text())
        lay.addWidget(box)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(dlg.accept)
        bb.rejected.connect(dlg.reject)
        lay.addWidget(bb)
        dlg.resize(560, 420)
        if not dlg.exec():
            return
        try:
            theme = ai.parse_reply(box.toPlainText(), self.get_theme())
        except ValueError as e:
            QMessageBox.warning(self, "Couldn't read the reply", str(e))
            return
        self.theme_ready.emit(theme)
        problems = ai.check(theme)
        self._say("Applied pasted theme." + ("\n⚠ " + "\n⚠ ".join(problems) if problems else ""), bool(problems))

    def generate(self):
        """Send the request to the chosen provider on a worker thread."""
        if self.thread:
            return
        if not ai.configured() and not self.settings():
            return
        prov, key = current_provider()
        theme = copy.deepcopy(self.get_theme())
        self.go.setEnabled(False)
        self.go.setText("Working…")
        self._say(f"Asking {prov.name}…")
        self.thread = QThread(self)
        self.worker = _Worker(self.prompt.toPlainText(), theme, prov, key, self.use_wp.isChecked(), list(self.refs))
        self.worker.moveToThread(self.thread)
        self.thread.started.connect(self.worker.run)
        # Bound methods of this widget (not lambdas) so Qt queues them onto the GUI thread.
        self.worker.progress.connect(self._progress)
        self.worker.done.connect(self._done)
        self.worker.failed.connect(self._failed)
        self.thread.start()

    def _progress(self, s: str):
        self._say(s[:1].upper() + s[1:])

    def _failed(self, msg: str):
        self._finish(msg, True)

    def _done(self, theme, note, problems):
        self.theme_ready.emit(theme)
        text = note or "Theme updated."
        if problems:
            text += "\n⚠ " + "\n⚠ ".join(problems)
        self._finish(text, bool(problems))

    def _finish(self, text: str, error: bool):
        self._say(text, error)
        self.go.setEnabled(True)
        self.go.setText("Generate")
        self.thread.quit()
        self.thread.wait()
        self.thread = None
