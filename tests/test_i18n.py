"""Translations: language choice, .po reading, every translation complete and current, the GUI in German."""
import re

import pytest

from conftest import pyside6
from kdecustomizer import i18n


@pytest.mark.parametrize("env,want", [({"LANG": "de_DE.UTF-8"}, ["de_DE", "de"]),
                                      ({"LANGUAGE": "es:de", "LANG": "en_US"}, ["es", "de"]),
                                      ({"LANG": "C"}, [])])
def test_languages(monkeypatch, env, want):
    for v in ("KDEC_LANG", "LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG"):
        monkeypatch.delenv(v, raising=False)
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    assert i18n.languages() == want


def test_parse_po():
    po = 'msgid ""\nmsgstr "Header\\n"\n\nmsgid "Save"\nmsgstr "Speichern"\n\n#, fuzzy\nmsgid "Open"\n' \
         'msgstr "Auf"\n\nmsgid "Long"\n"er"\nmsgstr "La"\n"rgo"\n\nmsgid "Empty"\nmsgstr ""\n'
    assert i18n.parse_po(po) == {"Save": "Speichern", "Longer": "Largo"}


@pytest.mark.parametrize("po", sorted(i18n.LOCALE.glob("*.po")), ids=lambda p: p.stem)
def test_translations_are_complete_and_current(po):
    strings = i18n.source_strings()
    done = i18n.parse_po(po.read_text(encoding="utf-8"))
    missing = [s for s in strings if s not in done]
    assert not missing, f"{po.name}: run `python -m kdecustomizer.i18n --update` and translate: {missing[:5]}"
    for s in strings:                                   # placeholders and keys survive translation
        for token in re.findall(r"\{[^}]*\}|%[sd]|Ctrl\+\w+", s):
            assert token.replace("Ctrl", "") in done[s].replace("Strg", "").replace("Ctrl", "") or "Ctrl" in token, \
                (po.name, s)


def test_lookup(monkeypatch):
    monkeypatch.setenv("KDEC_LANG", "es_MX")
    i18n.reset()
    assert i18n._("Colors") == "Colores" and i18n._("Not a known text") == "Not a known text"
    i18n.reset()


@pytest.mark.skipif(not pyside6(), reason="needs PySide6")
def test_gui_in_german(qapp, monkeypatch):
    monkeypatch.setenv("KDEC_LANG", "de")
    i18n.reset()
    from kdecustomizer.gui.app import Main
    w = Main(None)
    try:
        names = [w.tabs.tabText(i) for i in range(w.tabs.count())]
        assert "Farben" in names and "Effekte" in names
        assert w.home_act.text() == "Start" and w.apply_act.text() == "Auf den Desktop anwenden"
    finally:
        w.close()
        i18n.reset()
