"""Running as a Flatpak: the sandbox has none of the host's KDE tools, so `setup()` (first thing in the CLI and GUI)

- puts a folder of stand-ins first on PATH: for every host tool KDE Customizer uses that the host has, a script
  `exec flatpak-spawn --host <tool> "$@"` — install.sh, restore points, the panel keeper… then run unchanged, and
  `command -v <app>` checks still mean "installed on this computer";
- points the XDG folders at the real ones (~/.config, ~/.local/share…; the app has --filesystem=home), so themes,
  settings and installed parts are the same as a non-Flatpak install;
- adds the host's /usr/share (--filesystem=host-os:ro → /run/host/usr/share) to XDG_DATA_DIRS for installed
  themes, icons and cursors.
Outside a Flatpak it does nothing. `KDEC_FLATPAK_INFO` (tests) = another path for /.flatpak-info.
"""
from __future__ import annotations

import os
import shlex
import subprocess
from pathlib import Path

TOOLS = [
    # Plasma / KDE / session
    "kwriteconfig6", "kreadconfig6", "qdbus6", "qdbus", "plasma-apply-lookandfeel", "plasma-apply-colorscheme",
    "plasma-apply-desktoptheme", "plasma-apply-cursortheme", "plasma-apply-wallpaperimage", "plasma-changeicons",
    "kpackagetool6", "kquitapp6", "plasmashell", "kscreen-doctor", "dbus-send", "systemctl", "pkexec", "getent",
    "pgrep", "pkill", "spectacle", "ksplashqml", "ksyntaxhighlighter6", "kbuildsycoca6", "update-desktop-database",
    # system parts
    "plymouth-set-default-theme", "grub-mkconfig", "grub2-mkconfig", "update-grub", "limine", "runuser",
    # sound, fonts, lighting
    "pw-play", "paplay", "aplay", "canberra-gtk-play", "fc-match", "fc-cache", "darkmount", "openrgb",
    # apps whose themes we install (presence checks + their own commands)
    "code", "codium", "code-oss", "flatpak", "kitty", "alacritty", "wezterm", "ghostty", "nvim", "hx", "helix",
    "kate", "kwrite", "kdevelop", "firefox", "thunderbird", "librewolf", "spicetify", "starship", "fastfetch",
    "telegram-desktop", "Telegram", "vesktop", "obsidian", "konsole", "kvantummanager",
    # AI agents and services that live on the host
    "claude", "codex", "gemini", "copilot", "opencode", "ollama", "gh",
]


def info_path() -> Path:
    return Path(os.environ.get("KDEC_FLATPAK_INFO", "/.flatpak-info"))


def in_flatpak() -> bool:
    return info_path().is_file()


def app_id() -> str:
    return os.environ.get("FLATPAK_ID", "io.github.RJCogburn.KDECustomizer")


def host_tools(spawn: str = "flatpak-spawn") -> list[str]:
    """The TOOLS the host has (one round trip)."""
    script = "for c in " + " ".join(shlex.quote(t) for t in TOOLS) + \
        '; do command -v "$c" >/dev/null 2>&1 && echo "$c"; done'
    try:
        r = subprocess.run([spawn, "--host", "sh", "-c", script], capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.TimeoutExpired):
        return []
    return [t for t in r.stdout.split() if t in TOOLS]


def setup(spawn: str = "flatpak-spawn") -> bool:
    """Prepare the sandbox (see module doc). True when running as a Flatpak."""
    if not in_flatpak() or os.environ.get("KDEC_HOSTBRIDGE_DONE"):
        return in_flatpak()
    home = Path.home()
    for var, rel in (("XDG_CONFIG_HOME", ".config"), ("XDG_DATA_HOME", ".local/share"),
                     ("XDG_STATE_HOME", ".local/state"), ("XDG_CACHE_HOME", ".cache")):
        os.environ[var] = str(home / rel)
    dirs = os.environ.get("XDG_DATA_DIRS", "/usr/share").split(":")
    for host in ("/run/host/usr/share", "/run/host/usr/local/share"):
        if host not in dirs and Path(host).is_dir():
            dirs.insert(0, host)
    os.environ["XDG_DATA_DIRS"] = ":".join(dirs)
    run = Path(os.environ.get("XDG_RUNTIME_DIR") or "/tmp") / "kdec-host-bin"
    run.mkdir(parents=True, exist_ok=True)
    for old in run.iterdir():
        old.unlink()
    for tool in host_tools(spawn):
        w = run / tool
        w.write_text(f'#!/bin/sh\nexec {spawn} --host --watch-bus {shlex.quote(tool)} "$@"\n')
        w.chmod(0o755)
    os.environ["PATH"] = f"{run}:{os.environ.get('PATH', '/app/bin:/usr/bin')}"
    os.environ["KDEC_HOSTBRIDGE_DONE"] = "1"
    return True


def self_command(*args: str) -> list[str]:
    """How a host-side service (systemd unit) starts this program's CLI."""
    return ["flatpak", "run", "--command=kdec", app_id(), *args]
