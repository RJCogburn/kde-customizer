"""Theme gallery: the repo's gallery/ folder (served locally), listing, install into the themes folder, unsafe
entries, and every gallery theme being a valid, readable theme."""
import functools
import http.server
import json
import threading
from pathlib import Path

import pytest

from conftest import pyside6
from kdecustomizer import ai, gallery, spec

GALLERY = Path(__file__).resolve().parent.parent / "gallery"


@pytest.fixture
def served(tmp_path):
    def serve(folder):
        handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(folder))
        handler.log_message = lambda *a: None
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        servers.append(srv)
        return f"http://127.0.0.1:{srv.server_port}/"
    servers = []
    yield serve
    for s in servers:
        s.shutdown()


def test_every_gallery_theme_is_valid():
    index = json.loads((GALLERY / "index.json").read_text())["themes"]
    folders = {p.name for p in GALLERY.iterdir() if p.is_dir()}
    assert {e["folder"] for e in index} == folders
    for e in index:
        t = spec.load(GALLERY / e["folder"] / "theme.toml")
        assert t.name == e["name"] and not ai.check(t), e["folder"]
        assert (GALLERY / e["folder"] / "preview.png").is_file()
        assert all((GALLERY / e["folder"] / f).is_file() for f in e["files"])


def test_list_and_install(served, tmp_path, monkeypatch):
    base = served(GALLERY)
    monkeypatch.setattr(gallery, "BASE", base)
    entries = gallery.themes(base)
    assert [e["name"] for e in entries][:1] and gallery.preview(entries[0])[:4] == b"\x89PNG"
    dest = tmp_path / "themes"
    p1 = gallery.install(entries[0], dest, base)
    p2 = gallery.install(entries[0], dest, base)                 # again: a new folder, nothing overwritten
    assert p1.parent.name == entries[0]["folder"] and p2.parent.name == entries[0]["folder"] + " 2"
    assert spec.load(p1).name == entries[0]["name"]


def test_unsafe_or_broken_entries(served, tmp_path):
    root = tmp_path / "g"
    (root / "ok").mkdir(parents=True)
    (root / "ok" / "theme.toml").write_text('name = "Fine"\n')
    (root / "bad").mkdir()
    (root / "bad" / "theme.toml").write_text("this is not toml [[[")
    (root / "index.json").write_text(json.dumps({"themes": [
        {"folder": "../etc", "files": ["theme.toml"]}, {"folder": "ok", "files": ["theme.toml", "../x"]},
        {"folder": "ok", "name": "Fine"}, {"folder": "bad", "name": "Bad"}, "junk"]}))
    base = served(root)
    entries = gallery.themes(base)
    assert [e["name"] for e in entries] == ["Fine", "Bad"]
    with pytest.raises(gallery.GalleryError, match="isn't valid"):
        gallery.install(entries[1], tmp_path / "themes", base)
    assert not (tmp_path / "themes" / "bad").exists()
    with pytest.raises(gallery.GalleryError, match="couldn't reach"):
        gallery.themes("http://127.0.0.1:9/")


def test_cli(served, monkeypatch, capsys):
    from kdecustomizer import cli, system
    monkeypatch.setattr(gallery, "BASE", served(GALLERY))
    monkeypatch.setattr(gallery.themes, "__defaults__", (gallery.BASE, 10))
    monkeypatch.setattr(gallery.install, "__defaults__", (gallery.BASE, 30))
    assert cli.main(["gallery"]) == 0 and "theme(s)" in capsys.readouterr().out
    assert cli.main(["gallery", "neon-arcade"]) == 0
    assert (system.themes_dir() / "neon-arcade" / "theme.toml").is_file()


@pytest.mark.skipif(not pyside6(), reason="needs PySide6")
def test_gallery_window(qapp, served, monkeypatch):
    import time
    from PySide6.QtCore import QCoreApplication
    from kdecustomizer.gui.gallery_dialog import GalleryDialog
    base = served(GALLERY)
    monkeypatch.setattr(gallery.themes, "__defaults__", (base, 10))
    monkeypatch.setattr(gallery.install, "__defaults__", (base, 30))
    d = GalleryDialog()
    got = []
    d.installed.connect(got.append)

    def wait(cond):
        for _ in range(250):
            QCoreApplication.processEvents()
            if cond():
                return
            time.sleep(0.02)
        raise AssertionError(d.info.text())
    wait(lambda: d.list.count() == 4 and d.go.isEnabled())
    d.list.setCurrentRow(2)
    d.go.click()
    wait(lambda: got)
    assert got[0].endswith("theme.toml")
    d.done(0)
