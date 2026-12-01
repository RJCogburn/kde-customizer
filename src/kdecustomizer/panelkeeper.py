"""Panel keeper: keeps each Plasma panel on its own monitor (`kdec panel-keeper`, Panels › Multiple monitors).

Monitors that power down can disconnect completely (the cable "unplugged" as far as the system knows). Plasma then
shows that screen's panels on a remaining screen and, after the monitor comes back, often leaves them there: two
panels on one screen, none on the other. This is a setting of this computer, not of a theme (a shared theme never
installs a background service): a systemd user unit runs `kdec panel-keeper run`. It reads the display
connectors in /sys every few seconds, and asks KScreen and Plasma only while something is changing, or once a minute.

Every panel gets a *home* monitor (by its EDID name, e.g. "DELL S3422DWG", so cables and ports don't matter):
- a panel on a monitor while all monitors have been stable for a while -> that monitor is its home (so moving a
  panel yourself is respected);
- a panel found away from its home while the home monitor is gone -> *displaced*;
- once the home monitor is back and the panel is still away for `SETTLE` checks in a row -> moved back.
Plasma reads a panel's screen when it starts, so moving = quit plasmashell, set `lastScreen` in the appletsrc,
start it again (through plasma-plasmashell.service when that's how it runs). State: $XDG_STATE_HOME/kde-customizer/
panel-keeper.json. `decide()` is the whole policy as a pure function (tests drive it with made-up snapshots).
"""
from __future__ import annotations

import glob
import json
import os
import shlex
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

UNIT = "kdec-panel-keeper"
APPLETSRC = "plasma-org.kde.plasma.desktop-appletsrc"
INTERVAL = 10.0         # seconds between checks
FULL_EVERY = 60.0       # seconds between full checks while no monitor is coming or going
SETTLE = 3              # checks in a row a displaced panel must be away (its monitor back) before it's moved
STABLE = 90.0           # seconds without monitor changes before a move is taken as the user's own


# ---- reading the desktop ---------------------------------------------------------------------------------------

def _run(*cmd: str, timeout: float = 10) -> str:
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""


def edid_name(path: str | Path) -> str:
    """The monitor name in an EDID (descriptor 0xFC), or ""."""
    try:
        b = Path(path).read_bytes()
    except OSError:
        return ""
    for i in range(54, 126, 18):
        blk = b[i:i + 18]
        if len(blk) == 18 and blk[:3] == b"\0\0\0" and blk[3] == 0xFC:
            return blk[5:].split(b"\n")[0].decode(errors="replace").strip()
    return ""


def monitors() -> dict[str, tuple[int, int]]:
    """Connected, enabled monitors: name -> top-left position (logical px, as Plasma's screens have it). Two
    monitors of the same model get " #2"… after their names, in connector order."""
    names: dict[str, str] = {}          # connector -> name
    for d in sorted(glob.glob("/sys/class/drm/card*-*")):
        try:
            if Path(d, "status").read_text().strip() != "connected":
                continue
        except OSError:
            continue
        connector = os.path.basename(d).split("-", 1)[1]
        names[connector] = edid_name(Path(d, "edid")) or connector
    try:
        outputs = json.loads(_run("kscreen-doctor", "-j"))["outputs"]
    except (ValueError, KeyError):
        return {}
    out: dict[str, tuple[int, int]] = {}
    for o in outputs:
        if not o.get("enabled") or not o.get("connected", True):
            continue
        name = names.get(o.get("name"), o.get("name", "?"))
        n, base = 2, name
        while name in out:
            name, n = f"{base} #{n}", n + 1
        out[name] = (o["pos"]["x"], o["pos"]["y"])
    return out


def connectors() -> tuple[tuple[str, ...], ...]:
    """Each display connector's status, enabled and power state, straight from /sys (no programs run): a cheap
    way to notice a monitor coming, going or sleeping between full checks."""
    out = []
    for d in sorted(glob.glob("/sys/class/drm/card*-*")):
        vals = [os.path.basename(d)]
        for f in ("status", "enabled", "dpms"):
            try:
                vals.append(Path(d, f).read_text().strip())
            except OSError:
                vals.append("")
        out.append(tuple(vals))
    return tuple(out)


_SHELL_JS = ("var s = []; for (var i = 0; i < screenCount; i++) { var g = screenGeometry(i); s.push([g.x, g.y]); } "
             "var p = {}; panels().forEach(function (q) { p[q.id] = q.screen; }); "
             "print(JSON.stringify({screens: s, panels: p}));")


def shell_state() -> tuple[list[tuple[int, int]], dict[int, int]] | None:
    """([(x, y) of each Plasma screen], {panel id: screen}), or None when plasmashell doesn't answer."""
    out = _run("qdbus6", "org.kde.plasmashell", "/PlasmaShell", "org.kde.PlasmaShell.evaluateScript", _SHELL_JS)
    try:
        d = json.loads(out.strip())
    except ValueError:
        return None
    return [tuple(x) for x in d["screens"]], {int(k): int(v) for k, v in d["panels"].items()}


# ---- the policy ----------------------------------------------------------------------------------------------------

@dataclass
class State:
    home: dict[int, str] = field(default_factory=dict)      # panel id -> monitor name
    displaced: set[int] = field(default_factory=set)        # seen away while its home monitor was gone
    wrong: dict[int, int] = field(default_factory=dict)     # panel id -> checks in a row it should move
    present: tuple[str, ...] = ()                           # monitors at the last check
    changed: float = 0.0                                    # when that set last changed (time.monotonic)

    def to_json(self) -> dict:
        return {"home": {str(k): v for k, v in self.home.items()}, "displaced": sorted(self.displaced)}

    @classmethod
    def from_json(cls, d: dict) -> "State":
        return cls(home={int(k): v for k, v in d.get("home", {}).items()},
                   displaced={int(i) for i in d.get("displaced", [])})


def decide(st: State, mons: dict[str, tuple[int, int]], screens: list[tuple[int, int]], panels: dict[int, int],
           now: float) -> dict[int, int]:
    """Update `st` from one look at the desktop; return {panel id: screen} to move now (empty most of the time)."""
    if any(pos not in screens for pos in mons.values()):
        return {}                       # Plasma hasn't caught up with the monitors yet
    screen_of = {name: screens.index(pos) for name, pos in mons.items()}
    name_of = {i: name for name, i in screen_of.items()}
    present = tuple(sorted(mons))
    if present != st.present:
        st.present, st.changed = present, now
    stable = now - st.changed >= STABLE
    moves: dict[int, int] = {}
    for pid in list(st.home):
        # gone while its monitor is here and nothing changed lately = removed (a sleeping monitor's panel can be
        # missing from the list for a while)
        if pid not in panels and st.home[pid] in screen_of and stable:
            st.home.pop(pid)
            st.displaced.discard(pid)
            st.wrong.pop(pid, None)
    for pid, screen in panels.items():
        cur = name_of.get(screen)
        home = st.home.get(pid)
        if cur is None:
            continue
        if home is None or home == cur:
            st.home[pid] = cur
            st.displaced.discard(pid)
            st.wrong.pop(pid, None)
        elif home not in screen_of:     # its monitor is gone: it's only visiting
            st.displaced.add(pid)
            st.wrong.pop(pid, None)
        elif pid in st.displaced or not stable:
            st.wrong[pid] = st.wrong.get(pid, 0) + 1
            if st.wrong[pid] >= SETTLE:
                moves[pid] = screen_of[home]
        else:                           # everything stable and you moved it: its new home
            st.home[pid] = cur
            st.wrong.pop(pid, None)
    return moves


# ---- acting --------------------------------------------------------------------------------------------------------

def move(moves: dict[int, int]) -> None:
    """Quit the panel shell, set each panel's screen, start it again (via its systemd service when there)."""
    _run("kquitapp6", "plasmashell", timeout=20)
    for _ in range(50):
        if not _run("pgrep", "-x", "plasmashell"):
            break
        time.sleep(0.2)
    for pid, screen in moves.items():
        _run("kwriteconfig6", "--file", APPLETSRC, "--group", "Containments", "--group", str(pid),
             "--key", "lastScreen", str(screen))
    if not shutil.which("systemctl") or subprocess.run(
            ["systemctl", "--user", "start", "plasma-plasmashell.service"], capture_output=True).returncode:
        subprocess.Popen(["plasmashell"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=True)


def state_file() -> Path:
    return Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "kde-customizer" / \
        "panel-keeper.json"


def load_state() -> State:
    try:
        return State.from_json(json.loads(state_file().read_text()))
    except (OSError, ValueError):
        return State()


def save_state(st: State) -> None:
    f = state_file()
    text = json.dumps(st.to_json(), indent=1)
    try:
        if f.read_text() == text:
            return
    except OSError:
        pass
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(text)


def check_once(st: State, now: float, dry_run: bool = False) -> dict[int, int]:
    mons, shell = monitors(), shell_state()
    if not mons or shell is None:
        return {}
    moves = decide(st, mons, *shell, now)
    if moves and not dry_run:
        move(moves)
        st.wrong.clear()
    return moves


def full_check_due(st: State, now: float, last_full: float, busy_until: float) -> bool:
    """A full check (kscreen-doctor plus a script in plasmashell) every `INTERVAL` while it can matter: monitors
    changed lately (by /sys or by the last full check) or a panel is waiting to go back; else every `FULL_EVERY`,
    which still notices panels you move."""
    return bool(st.wrong) or now < busy_until or now - st.changed < STABLE + SETTLE * INTERVAL \
        or now - last_full >= FULL_EVERY


def run(dry_run: bool = False, interval: float = INTERVAL) -> None:
    """The service: check forever, reading /sys every `interval` and the desktop when `full_check_due()`."""
    st = load_state()
    st.changed = time.monotonic()           # treat startup (login, wake-up) as a monitor change
    seen, last_full, busy_until = connectors(), float("-inf"), 0.0
    while True:
        now, cur = time.monotonic(), connectors()
        if cur != seen:                     # a monitor came, went or slept: check closely until it settles
            seen, busy_until = cur, now + STABLE + SETTLE * interval
        if not full_check_due(st, now, last_full, busy_until):
            time.sleep(interval)
            continue
        last_full = now
        moves = check_once(st, now, dry_run)
        save_state(st)
        if moves:
            print("moved " + ", ".join(f"panel {p} to screen {s}" for p, s in moves.items()), flush=True)
            time.sleep(30)                  # let the shell come back up
        else:
            time.sleep(interval)


def status() -> str:
    """What the keeper knows: each panel, where it is and its home."""
    st, mons, shell = load_state(), monitors(), shell_state()
    lines = [f"service: {'on' if enabled() else 'off'} ({UNIT}.service)"]
    if shell is None:
        return "\n".join(lines + ["plasmashell isn't answering"])
    screens, panels = shell
    name_of = {screens.index(p): n for n, p in mons.items() if p in screens}
    for pid, s in sorted(panels.items()):
        home = st.home.get(pid, "(not seen yet)")
        lines.append(f"panel {pid}: on {name_of.get(s, f'screen {s}')}, home {home}"
                     + (" — displaced" if pid in st.displaced else ""))
    return "\n".join(lines)


# ---- the systemd user unit -----------------------------------------------------------------------------------------

def command() -> list[str]:
    """How the unit starts the keeper: the AppImage, else this Python running our CLI."""
    from . import hostbridge
    if hostbridge.in_flatpak():
        return hostbridge.self_command("panel-keeper", "run")
    if os.environ.get("APPIMAGE"):
        return [os.environ["APPIMAGE"], "panel-keeper", "run"]
    return [sys.executable, "-m", "kdecustomizer.cli", "panel-keeper", "run"]


def unit_text() -> str:
    return "\n".join([
        "[Unit]",
        "Description=kde-customizer: keep each Plasma panel on its own monitor",
        "After=plasma-plasmashell.service",
        "PartOf=graphical-session.target",
        "",
        "[Service]",
        "ExecStart=" + " ".join(shlex.quote(c) for c in command()),
        "Restart=on-failure",
        "RestartSec=10",
        "",
        "[Install]",
        "WantedBy=plasma-workspace.target",
        "",
    ])


def unit_path() -> Path:
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "systemd" / "user" / f"{UNIT}.service"


def enabled() -> bool:
    return unit_path().is_file() and \
        _run("systemctl", "--user", "is-enabled", f"{UNIT}.service").strip() == "enabled"


def enable() -> str:
    """Write the unit and start it now and with every Plasma session. Returns what happened."""
    if not shutil.which("systemctl"):
        raise RuntimeError("systemd isn't available here: the panel keeper needs a systemd user session")
    p = unit_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(unit_text())
    _run("systemctl", "--user", "daemon-reload")
    r = subprocess.run(["systemctl", "--user", "enable", "--now", f"{UNIT}.service"], capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(r.stderr.strip() or "systemctl couldn't start the panel keeper")
    _run("systemctl", "--user", "restart", f"{UNIT}.service")      # picks up a changed command line
    return f"panel keeper on: {p}"


def disable() -> str:
    p = unit_path()
    if shutil.which("systemctl"):
        _run("systemctl", "--user", "disable", "--now", f"{UNIT}.service")
    if p.is_file():
        p.unlink()
        _run("systemctl", "--user", "daemon-reload")
    return "panel keeper off"
