"""Theme playlist: your themes take turns on a schedule (`kdec playlist`, start page › Theme playlist…).

A setting of this computer, like the panel keeper: the list and schedule live in
$XDG_CONFIG_HOME/kdecustomizer/playlist.json ({"themes": [spec paths], "every": hour|6h|day|week, "at": "HH:MM"}),
the position in $XDG_STATE_HOME/kde-customizer/playlist.json. A systemd user timer (kdec-playlist.timer,
Persistent=true so a missed turn runs after login) starts kdec-playlist.service = `kdec playlist next`: it builds the
next theme and runs its install.sh with --no-login --no-boot (never a password prompt in the background; those parts
stay as the last manual Apply left them). Panels are never replaced.
"""
from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

UNIT = "kdec-playlist"
EVERY = {"hour": "every hour", "6h": "every 6 hours", "day": "every day", "week": "every week"}


def config_path() -> Path:
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "kdecustomizer" / "playlist.json"


def state_path() -> Path:
    return Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "kde-customizer" / "playlist.json"


def load() -> dict:
    try:
        d = json.loads(config_path().read_text())
    except (OSError, ValueError):
        d = {}
    d.setdefault("themes", [])
    d.setdefault("every", "day")
    d.setdefault("at", "07:00")
    return d


def save(d: dict) -> None:
    if d.get("every") not in EVERY:
        raise ValueError(f"every must be one of {', '.join(EVERY)}")
    if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", d.get("at", "")):
        raise ValueError("at must be HH:MM (24-hour)")
    config_path().parent.mkdir(parents=True, exist_ok=True)
    config_path().write_text(json.dumps(d, indent=1))
    if enabled():                       # a changed schedule takes effect right away
        _write_units(d)
        _systemctl("daemon-reload")
        _systemctl("restart", f"{UNIT}.timer")


def add(paths: list[str]) -> dict:
    d = load()
    for p in paths:
        p = str(Path(p).expanduser().resolve())
        if not Path(p).is_file():
            raise ValueError(f"not a file: {p}")
        if p not in d["themes"]:
            d["themes"].append(p)
    save(d)
    return d


def remove(index: int) -> dict:
    d = load()
    if not 0 <= index < len(d["themes"]):
        raise ValueError(f"no theme number {index + 1} in the playlist")
    d["themes"].pop(index)
    save(d)
    return d


def on_calendar(d: dict) -> str:
    h, m = d["at"].split(":")
    return {"hour": "hourly", "6h": f"*-*-* 00/6:{m}:00", "day": f"*-*-* {h}:{m}:00",
            "week": f"Mon *-*-* {h}:{m}:00"}[d["every"]]


def _position() -> int:
    try:
        return int(json.loads(state_path().read_text()).get("next", 0))
    except (OSError, ValueError, AttributeError):
        return 0


def next_theme(d: dict | None = None, advance: bool = True) -> str | None:
    """The theme whose turn it is (missing files are skipped); moves the position on."""
    d = d or load()
    themes = d["themes"]
    if not themes:
        return None
    i = _position()
    for k in range(len(themes)):
        path = themes[(i + k) % len(themes)]
        if Path(path).is_file():
            if advance:
                state_path().parent.mkdir(parents=True, exist_ok=True)
                state_path().write_text(json.dumps({"next": (i + k + 1) % len(themes), "last": path}))
            return path
    return None


def apply_next(out_root: str | Path | None = None, run=subprocess.run) -> tuple[str | None, int]:
    """Build and install the next theme (no panels, no password prompts). Returns (spec path or None, exit code)."""
    from . import build, spec
    path = next_theme()
    if not path:
        return None, 0
    out_root = Path(out_root or Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache")
                    / "kde-customizer" / "playlist-build")
    out = build.build(spec.load(path), out_root)
    r = run(["bash", str(out / "install.sh"), *build.skip_args(["login", "boot"])])
    return path, r.returncode


# ---- systemd user units ----------------------------------------------------------------------------------------

def _command() -> list[str]:
    from . import hostbridge
    if hostbridge.in_flatpak():
        return hostbridge.self_command("playlist", "next")
    if os.environ.get("APPIMAGE"):
        return [os.environ["APPIMAGE"], "playlist", "next"]
    return [sys.executable, "-m", "kdecustomizer.cli", "playlist", "next"]


def unit_dir() -> Path:
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "systemd" / "user"


def _write_units(d: dict) -> None:
    unit_dir().mkdir(parents=True, exist_ok=True)
    (unit_dir() / f"{UNIT}.service").write_text("\n".join([
        "[Unit]", "Description=kde-customizer: the next theme of the playlist", "", "[Service]", "Type=oneshot",
        "ExecStart=" + " ".join(shlex.quote(c) for c in _command()), ""]))
    (unit_dir() / f"{UNIT}.timer").write_text("\n".join([
        "[Unit]", f"Description=kde-customizer theme playlist ({EVERY[d['every']]})", "", "[Timer]",
        f"OnCalendar={on_calendar(d)}", "Persistent=true", "", "[Install]", "WantedBy=timers.target", ""]))


def _systemctl(*args: str) -> subprocess.CompletedProcess | None:
    if not shutil.which("systemctl"):
        return None
    return subprocess.run(["systemctl", "--user", *args], capture_output=True, text=True)


def enabled() -> bool:
    r = _systemctl("is-enabled", f"{UNIT}.timer") if (unit_dir() / f"{UNIT}.timer").is_file() else None
    return bool(r) and r.stdout.strip() == "enabled"


def enable() -> str:
    d = load()
    if len(d["themes"]) < 2:
        raise RuntimeError("add at least two themes to the playlist first")
    if not shutil.which("systemctl"):
        raise RuntimeError("the playlist needs a systemd user session")
    _write_units(d)
    _systemctl("daemon-reload")
    r = _systemctl("enable", "--now", f"{UNIT}.timer")
    if r and r.returncode:
        raise RuntimeError(r.stderr.strip() or "systemctl couldn't start the playlist timer")
    return f"playlist on: {len(d['themes'])} themes, {EVERY[d['every']]}" + \
        (f" at {d['at']}" if d["every"] in ("day", "week") else "")


def disable() -> str:
    _systemctl("disable", "--now", f"{UNIT}.timer")
    for u in (f"{UNIT}.timer", f"{UNIT}.service"):
        (unit_dir() / u).unlink(missing_ok=True)
    _systemctl("daemon-reload")
    return "playlist off"


def status() -> str:
    d = load()
    lines = [f"playlist: {'on' if enabled() else 'off'}, {EVERY[d['every']]}"
             + (f" at {d['at']}" if d["every"] in ("day", "week") else "")]
    nxt = next_theme(d, advance=False)
    for i, p in enumerate(d["themes"]):
        mark = "→" if p == nxt else " "
        lines.append(f"{mark} {i + 1}. {p}" + ("" if Path(p).is_file() else "  (missing)"))
    return "\n".join(lines) if d["themes"] else lines[0] + "\n(empty: kdec playlist add THEME.toml …)"
