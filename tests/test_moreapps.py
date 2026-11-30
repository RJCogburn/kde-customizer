"""Discord / Spotify (Spicetify) / Obsidian / Telegram themes and their install steps (against fake app folders)."""
import json
import os
import subprocess
import zipfile
import io

from kdecustomizer import build, spec
from kdecustomizer.generators import moreapps


def test_generated_files():
    t = spec.Theme(name="Chat")
    f = moreapps.files(t)
    assert "@name Chat (KDE Customizer)" in f["discord/kde-customizer.theme.css"]
    assert "--background-primary" in f["discord/kde-customizer.theme.css"]
    ini = f["spicetify/color.ini"]
    assert ini.startswith("[Chat]") and "button" in ini and "#" not in ini.split("\n", 1)[1]
    assert ".theme-dark" in f["obsidian/kde-customizer.css"]
    with zipfile.ZipFile(io.BytesIO(f["telegram/Chat.tdesktop-theme"])) as z:
        text = z.read("colors.tdesktop-theme").decode()
    assert text.startswith("windowBg: #") and "activeButtonBg" in text
    t.apps.discord = t.apps.spotify = t.apps.obsidian = t.apps.telegram = t.apps.heroic = False
    assert moreapps.files(t) == {} and moreapps.lines(t) == []


def test_install_into_fake_apps(tmp_path):
    t = spec.Theme(name="Chat")
    out = build.build(t, tmp_path / "out")
    conf, data = tmp_path / "conf", tmp_path / "data"
    (conf / "vesktop/settings").mkdir(parents=True)
    (conf / "vesktop/settings/settings.json").write_text(json.dumps({"enabledThemes": ["other.css"], "x": 1}))
    (conf / "BetterDiscord").mkdir()
    vault = tmp_path / "Notes"
    (vault / ".obsidian").mkdir(parents=True)
    (conf / "obsidian").mkdir()
    (conf / "obsidian/obsidian.json").write_text(json.dumps({"vaults": {"a": {"path": str(vault)},
                                                                        "b": {"path": "/nonexistent"}}}))
    (conf / "spicetify").mkdir()
    (data / "TelegramDesktop").mkdir(parents=True)
    script = "\n".join(["set -e", f'DIR="{out}"', f'CONF="{conf}"', f'DATA="{data}"', *moreapps.lines(t)])
    r = subprocess.run(["bash", "-c", script], capture_output=True, text=True, env={**os.environ, "PATH": os.environ["PATH"]})
    assert r.returncode == 0, r.stderr
    assert (conf / "vesktop/themes/kde-customizer.theme.css").is_file()
    assert json.loads((conf / "vesktop/settings/settings.json").read_text())["enabledThemes"] == \
        ["other.css", "kde-customizer.theme.css"]
    assert (conf / "BetterDiscord/themes/kde-customizer.theme.css").is_file()
    assert not (conf / "Vencord").exists()                       # not installed: left alone
    assert (vault / ".obsidian/snippets/kde-customizer.css").is_file()
    assert json.loads((vault / ".obsidian/appearance.json").read_text())["enabledCssSnippets"] == ["kde-customizer"]
    assert (conf / "spicetify/Themes/KDECustomizer/color.ini").is_file()
    assert (data / "kde-customizer/Chat.tdesktop-theme").is_file() and "open" in r.stdout
    sh = (out / "install.sh").read_text()
    assert "--no-apps" in sh
    subprocess.run(["bash", "-n", str(out / "install.sh")], check=True)


def test_heroic(tmp_path):
    t = spec.Theme(name="Games")
    css = moreapps.heroic(t)
    assert "body.kde-customizer {" in css and "--accent:" in css and "--body-background:" in css
    out = build.build(t, tmp_path / "out")
    conf, data = tmp_path / "conf", tmp_path / "data"
    (conf / "heroic").mkdir(parents=True)
    own = tmp_path / "mythemes"
    own.mkdir()
    (conf / "heroic/config.json").write_text(json.dumps({"defaultSettings": {"customThemesPath": str(own)}}))
    script = "\n".join([f'DIR="{out}"', f'CONF="{conf}"', f'DATA="{data}"', f'HOME="{tmp_path}"', *moreapps.lines(t)])
    r = subprocess.run(["bash", "-c", script], capture_output=True, text=True, check=True)
    assert (own / "kde-customizer.css").is_file() and "pick kde-customizer" in r.stdout
