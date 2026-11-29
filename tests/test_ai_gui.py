"""Choosing an AI in the GUI: first-run prompts, the settings dialog (saved to ai.json, shared with `kdec ai`),
moving old QSettings over."""
import pytest

from conftest import pyside6
from kdecustomizer import ai

pytestmark = pytest.mark.skipif(not pyside6(), reason="needs PySide6")


def _settle(dlg):
    from PySide6.QtCore import QCoreApplication
    import time
    for _ in range(100):                     # detection runs on a thread
        QCoreApplication.processEvents()
        if dlg.found:
            break
        time.sleep(0.02)


def test_first_run_asks_to_choose(qapp, monkeypatch):
    from kdecustomizer.gui import ai_panel
    from kdecustomizer.gui.app import Main
    w = Main(None)
    try:
        assert w.start.ai_bar.isVisibleTo(w.start)
        assert "Choose an AI" in w.ai.provider_label.text()
        opened = []
        monkeypatch.setattr(ai_panel.SettingsDialog, "exec", lambda self: opened.append(self) or 0)
        w.ai.generate()                      # nothing chosen: the dialog comes first, nothing is sent
        assert opened and w.ai.thread is None
        w.start._no_ai()
        w.start.show_ai_bar()
        assert not w.start.ai_bar.isVisibleTo(w.start)
    finally:
        w.close()


def test_dialog_saves_each_providers_fields(qapp):
    from kdecustomizer.gui.ai_panel import SettingsDialog
    d = SettingsDialog(None, first_run=True)
    try:
        _settle(d)
        d.provider.setCurrentIndex(d.provider.findData("agent"))
        assert d.command.isVisibleTo(d) and not d.base_url.isVisibleTo(d)
        d.command.setText("my-ai --print {prompt}")
        d.provider.setCurrentIndex(d.provider.findData("custom"))    # switching away keeps what was typed
        assert d.base_url.isVisibleTo(d) and not d.command.isVisibleTo(d)
        d.base_url.setText("http://127.0.0.1:9/v1")
        d.model.setEditText("big-model")
        d.provider.setCurrentIndex(d.provider.findData("agent"))
        assert d.command.text() == "my-ai --print {prompt}"
        d._save()
    finally:
        d.done(0)
    s = ai.load_settings()
    assert s["provider"] == "agent"
    assert s["providers"]["agent"] == {"command": "my-ai --print {prompt}"}
    assert s["providers"]["custom"] == {"base_url": "http://127.0.0.1:9/v1", "model": "big-model"}
    assert ai.provider()[0].command == "my-ai --print {prompt}"


def test_old_qsettings_move_to_ai_json(qapp):
    from PySide6.QtCore import QSettings
    from kdecustomizer.gui import ai_panel
    q = QSettings("kdecustomizer", "kdec-gui")
    q.setValue("ai/provider", "gemini")
    q.setValue("ai/gemini/model", "gemini-2.5-pro")
    q.setValue("ai/gemini/api_key", "k")
    prov, key = ai_panel.current_provider()
    assert (prov.name, prov.model, key) == ("Google Gemini API", "gemini-2.5-pro", "k")
    assert not q.value("ai/provider", "") and ai.load_settings()["provider"] == "gemini"


def test_version_is_easy_to_find(qapp, capsys):
    from kdecustomizer import __version__, cli
    from kdecustomizer.gui import about
    from kdecustomizer.gui.app import Main
    w = Main(None)
    try:
        assert __version__ in w.windowTitle()
        assert __version__ in w.start.version.text()
        assert w.about_act.text() == f"v{__version__}"
        assert about.version_info().startswith(f"KDE Customizer {__version__} (")
        d = about.AboutDialog(w)
        d.close()
    finally:
        w.close()
    with pytest.raises(SystemExit):
        cli.main(["--version"])
    assert capsys.readouterr().out.strip() == f"kde-customizer {__version__}"
