"""Starship palette (edited into the user's starship.toml) and fastfetch colors (only its own config)."""
import os
import shutil
import subprocess
import tomllib

import pytest

from kdecustomizer import spec
from kdecustomizer.generators import shell


def _run(theme, conf, tmp_path):
    bin_ = tmp_path / "bin"
    bin_.mkdir(exist_ok=True)
    for tool in ("starship", "fastfetch"):
        (bin_ / tool).write_text("#!/bin/sh\nexit 0\n")
        (bin_ / tool).chmod(0o755)
    out = tmp_path / "build"
    for rel, text in shell.files(theme).items():
        (out / "apps" / rel).parent.mkdir(parents=True, exist_ok=True)
        (out / "apps" / rel).write_text(text)
    script = "\n".join([f'DIR="{out}"', f'CONF="{conf}"', *shell.lines(theme)])
    env = {**os.environ, "PATH": f"{bin_}:{os.environ['PATH']}"}
    env.pop("STARSHIP_CONFIG", None)
    return subprocess.run(["bash", "-c", script], capture_output=True, text=True, env=env, check=True).stdout


@pytest.mark.parametrize("before", ["", 'add_newline = false\npalette = "mine"\n\n[character]\nsuccess_symbol = "[>](bold green)"\n'])
def test_starship_palette(tmp_path, before):
    conf = tmp_path / "conf"
    conf.mkdir()
    if before:
        (conf / "starship.toml").write_text(before)
    t = spec.Theme(name="Shell")
    _run(t, conf, tmp_path)
    _run(t, conf, tmp_path)                                   # twice: still one palette table
    text = (conf / "starship.toml").read_text()
    data = tomllib.loads(text)
    assert data["palette"] == "kde_customizer" and text.count("[palettes.kde_customizer]") == 1
    assert data["palettes"]["kde_customizer"]["accent"] == t.palette.accent
    assert set(shell._NAMES) <= set(data["palettes"]["kde_customizer"])
    if before:
        assert data["add_newline"] is False and data["character"]["success_symbol"] == "[>](bold green)"


def test_fastfetch_only_its_own_config(tmp_path):
    conf = tmp_path / "conf"
    t = spec.Theme(name="Shell")
    _run(t, conf, tmp_path)
    ff = conf / "fastfetch/config.jsonc"
    assert ff.read_text().startswith(shell.MARK)
    ff.write_text('{"display": {"color": "red"}}\n')            # the user's own
    assert "left as it is" in _run(t, conf, tmp_path)
    assert ff.read_text() == '{"display": {"color": "red"}}\n'


@pytest.mark.skipif(not shutil.which("fastfetch"), reason="needs fastfetch")
def test_real_fastfetch_reads_it(tmp_path):
    cfg = tmp_path / "config.jsonc"
    cfg.write_text(shell.fastfetch(spec.Theme(name="Shell")))
    r = subprocess.run(["fastfetch", "--config", str(cfg), "--structure", "Title:OS", "--logo", "none"],
                       capture_output=True, text=True, timeout=30)
    assert r.returncode == 0 and "OS" in r.stdout and "Error" not in r.stderr, r.stderr
