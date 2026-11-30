"""Share in the gallery: the folder (portable theme.toml, wallpaper, preview, entry) and the pull request through a
fake GitHub CLI (fork, branch, one commit per file, index.json entry, pr create)."""
import base64
import json
import os

import pytest

from conftest import pyside6
from kdecustomizer import gallery, spec

FAKE_GH = r"""#!/bin/bash
echo "$*" >> "$LOG"
case "$*" in
  "auth status") exit 0 ;;
  "api user --jq .login") echo tester ;;
  "repo fork"*) ;;
  *"git/ref/heads/main"*) echo base123 ;;
  "api repos/tester/kde-customizer --jq .full_name") echo tester/kde-customizer ;;
  *"-X POST"*"git/refs"*) ;;
  *"contents/gallery/index.json?ref="*"--jq .content"*) printf '%s' "$INDEX_B64" ;;
  *"contents/"*"?ref="*) exit 1 ;;
  *"-X PUT"*) cat >> "$LOG.put"; echo >> "$LOG.put" ;;
  "pr create"*) echo "https://github.com/RJCogburn/kde-customizer/pull/99" ;;
  *) echo "unexpected: $*" >&2; exit 1 ;;
esac
"""


@pytest.fixture
def fake_gh(tmp_path, monkeypatch):
    bin_ = tmp_path / "ghbin"
    bin_.mkdir()
    (bin_ / "gh").write_text(FAKE_GH)
    (bin_ / "gh").chmod(0o755)
    log = tmp_path / "gh.log"
    monkeypatch.setenv("PATH", f"{bin_}:{os.environ['PATH']}")
    monkeypatch.setenv("LOG", str(log))
    monkeypatch.setenv("INDEX_B64", base64.b64encode(json.dumps(
        {"themes": [{"folder": "old", "name": "Old"}]}).encode()).decode())
    return log


def _theme(tmp_path):
    (tmp_path / "pic.jpg").write_bytes(b"JPEG")
    t = spec.Theme(name="My Shared Theme!", description="warm", wallpaper=str(tmp_path / "pic.jpg"))
    t.iconset.custom_dir = str(tmp_path)              # local-only: dropped
    t.screens.wallpaper_2 = str(tmp_path / "pic.jpg")
    return t


def test_package(tmp_path):
    folder, entry = gallery.package(_theme(tmp_path), tmp_path / "out", b"\x89PNG")
    assert folder.name == "my-shared-theme" and entry["files"] == ["theme.toml", "wallpaper.jpg"]
    assert sorted(p.name for p in folder.iterdir()) == ["preview.png", "theme.toml", "wallpaper.jpg"]
    text = (folder / "theme.toml").read_text()
    assert 'wallpaper = "wallpaper.jpg"' in text and str(tmp_path) not in text
    t = spec.load(folder / "theme.toml")
    assert t.iconset.custom_dir == "" and t.screens.wallpaper_2 == ""


def test_pull_request(tmp_path, fake_gh):
    folder, entry = gallery.package(_theme(tmp_path), tmp_path / "out", b"\x89PNG")
    assert gallery.can_open_pr()
    url = gallery.open_pr(folder, entry)
    assert url.endswith("/pull/99")
    log = fake_gh.read_text()
    assert "repo fork RJCogburn/kde-customizer --clone=false" in log
    assert "ref=refs/heads/gallery-my-shared-theme" in log and "sha=base123" in log
    assert "--head tester:gallery-my-shared-theme" in log
    puts = [json.loads(line) for line in (tmp_path / "gh.log.put").read_text().splitlines() if line.strip()]
    paths = [p["message"] for p in puts]
    assert len(puts) == 4 and all(p["branch"] == "gallery-my-shared-theme" for p in puts)
    index = json.loads(base64.b64decode(puts[-1]["content"]))
    assert [e["folder"] for e in index["themes"]] == ["old", "my-shared-theme"] and "Gallery: add" in paths[-1]


def test_cli_without_gh(tmp_path, capsys):
    from kdecustomizer import cli
    src = tmp_path / "t.toml"
    spec.save(_theme(tmp_path), src)
    assert cli.main(["gallery", "--share", str(src), "-o", str(tmp_path / "share")]) == 0   # gh is a test guard
    out = capsys.readouterr().out
    assert "theme_submission" in out and (tmp_path / "share/my-shared-theme/theme.toml").is_file()


@pytest.mark.skipif(not pyside6(), reason="needs PySide6")
def test_dialog(qapp, tmp_path, fake_gh):
    import time
    from PySide6.QtCore import QCoreApplication
    from kdecustomizer.gui.share_dialog import ShareDialog
    d = ShareDialog(None, _theme(tmp_path))
    assert d.pr_ok and (d.folder / "preview.png").read_bytes()[:4] == b"\x89PNG"
    d.go.click()
    for _ in range(250):
        QCoreApplication.processEvents()
        if "pull/99" in d.text.text():
            break
        time.sleep(0.02)
    assert "pull/99" in d.text.text()
    d.done(0)
