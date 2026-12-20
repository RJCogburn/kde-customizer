"""What's installed on this machine — for editor dropdowns and AI prompts. Read-only, no Qt."""
from __future__ import annotations

import os
from pathlib import Path


def _data_dirs() -> list[Path]:
    home = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share"))
    rest = os.environ.get("XDG_DATA_DIRS", "/usr/local/share:/usr/share").split(":")
    return [home, *(Path(d) for d in rest if d)]


def _dirs(sub: str) -> list[Path]:
    seen: dict[str, Path] = {}
    for base in [Path.home() / ".icons", *(_d / sub for _d in _data_dirs())] if sub == "icons" else \
            [d / sub for d in _data_dirs()]:
        if base.is_dir():
            for d in base.iterdir():
                if d.is_dir() and d.name not in seen:
                    seen[d.name] = d
    return sorted(seen.values(), key=lambda p: p.name.lower())


def icon_themes() -> list[str]:
    return [d.name for d in _dirs("icons")
            if (d / "index.theme").is_file() and not (d / "cursors").is_dir() and d.name != "default"]


def cursor_themes() -> list[str]:
    return [d.name for d in _dirs("icons") if (d / "cursors").is_dir()]


def plasma_styles() -> list[str]:
    return [d.name for d in _dirs("plasma/desktoptheme")]


def color_schemes() -> list[str]:
    return sorted({p.stem for d in _data_dirs() for p in (d / "color-schemes").glob("*.colors")})


def sound_themes() -> list[str]:
    """Installed freedesktop sound themes (folders with an index.theme under sounds/)."""
    return [d.name for d in _dirs("sounds") if (d / "index.theme").is_file()]


def widget_styles() -> list[str]:
    styles = ["Breeze", "Fusion"]
    if any((d / "Kvantum").is_dir() for d in _data_dirs()):
        styles.append("kvantum")
    return styles


def documents_dir() -> Path:
    """The user's Documents folder (XDG user dirs: localized names, moved folders), else ~/Documents."""
    env = os.environ.get("XDG_DOCUMENTS_DIR")
    if env:
        return Path(os.path.expandvars(env)).expanduser()
    cfg = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "user-dirs.dirs"
    try:
        for line in cfg.read_text().splitlines():
            if line.startswith("XDG_DOCUMENTS_DIR="):
                val = line.split("=", 1)[1].strip().strip('"')
                val = val.replace("$HOME", str(Path.home()))
                if val and Path(val) != Path.home():
                    return Path(val)
    except OSError:
        pass
    return Path.home() / "Documents"


def themes_dir() -> Path:
    """Where new themes are saved: one folder per theme (spec, signature icons, builds). A synced folder chosen with
    themesync.set_folder() wins."""
    from . import themesync
    return themesync.folder() or documents_dir() / "KDE Themes"


def kvantum_installed() -> bool:
    """Kvantum's Qt 6 style plugin (or its manager) is on this machine."""
    import shutil
    plugin_dirs = [Path("/usr/lib/qt6/plugins/styles"), Path("/usr/lib64/qt6/plugins/styles"),
                   *Path("/usr/lib").glob("*/qt6/plugins/styles")]
    return shutil.which("kvantummanager") is not None or any((d / "libkvantum.so").exists() for d in plugin_dirs)


def login_manager_installed() -> bool:
    """A greeter `login_screen` can theme is set up (Plasma Login Manager or SDDM): its user exists. In a Flatpak
    the sandbox has its own user list, so the host's is asked (getent, through hostbridge)."""
    import pwd
    import shutil
    import subprocess
    from . import hostbridge
    for user in ("plasmalogin", "sddm"):
        try:
            pwd.getpwnam(user)
            return True
        except KeyError:
            pass
        if hostbridge.in_flatpak() and shutil.which("getent") and subprocess.run(
                ["getent", "passwd", user], capture_output=True, timeout=10).returncode == 0:
            return True
    return False


def summary() -> dict[str, list[str]]:
    return {
        "icons": icon_themes(),
        "cursors": cursor_themes(),
        "plasma_style": plasma_styles(),
        "widget_style": widget_styles(),
        "sounds": sound_themes(),
    }
