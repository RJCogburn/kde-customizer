"""Your themes on every computer (`kdec sync`, start page › Sync themes…). Two ways, both a setting of this computer
(~/.config/kdecustomizer/sync.json):

- a synced folder (Nextcloud, Syncthing, Dropbox…): `set_folder()` makes it the themes folder (system.themes_dir())
  and moves the themes there;
- a git repository (e.g. a private GitHub repo): `setup(url)` makes the themes folder a repository with that remote;
  `sync()` saves local changes as a commit, takes the other computers' changes (rebase) and pushes. Builds and
  caches are left out (.gitignore). With `auto`, the GUI syncs in the background after each save.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

IGNORE = ["build/", "*/build/", "*/raw/", "*.tmp", ".directory", ""]       # builds are made again anywhere


def config_path() -> Path:
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "kdecustomizer" / "sync.json"


def load() -> dict:
    try:
        d = json.loads(config_path().read_text())
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def save(d: dict) -> None:
    config_path().parent.mkdir(parents=True, exist_ok=True)
    config_path().write_text(json.dumps(d, indent=1))


def folder() -> Path | None:
    """The themes folder chosen here ("" = the default in Documents)."""
    f = load().get("folder")
    return Path(f).expanduser() if f else None


class SyncError(RuntimeError):
    pass


def set_folder(new: str | Path, move: bool = True) -> Path:
    """Use `new` (e.g. inside a Nextcloud/Syncthing folder) as the themes folder; the themes move there."""
    from . import system
    old = system.themes_dir()
    new = Path(new).expanduser().resolve()
    new.mkdir(parents=True, exist_ok=True)
    if move and old.is_dir() and old.resolve() != new:
        for item in old.iterdir():
            target = new / item.name
            if target.exists():
                raise SyncError(f"{target} already exists: move or rename it first")
        for item in old.iterdir():
            shutil.move(str(item), str(new / item.name))
    d = load()
    d["folder"] = str(new)
    save(d)
    return new


def _git(*args: str, cwd: Path, check: bool = True) -> str:
    if not shutil.which("git"):
        raise SyncError("git isn't installed (the git package)")
    r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, timeout=120,
                       env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
    if check and r.returncode:
        raise SyncError(f"git {args[0]}: {(r.stderr or r.stdout).strip()[-400:]}")
    return r.stdout


def _who(repo: Path) -> list[str]:
    """A committer name for computers where git has none set up."""
    if _git("config", "user.email", cwd=repo, check=False).strip():
        return []
    return ["-c", "user.name=KDE Customizer", "-c", "user.email=kde-customizer@localhost"]


def _commit(repo: Path, message: str) -> bool:
    _git("add", "-A", cwd=repo)
    if not _git("status", "--porcelain", cwd=repo).strip():
        return False
    _git(*_who(repo), "commit", "-q", "-m", message, cwd=repo)
    return True


def _pull(repo: Path) -> None:
    """Take the other computers' changes (ours replayed on top); a clash is undone and reported."""
    _git(*_who(repo), "pull", "-q", "--rebase", "origin", "main", cwd=repo, check=False)
    if (repo / ".git" / "rebase-merge").exists() or (repo / ".git" / "rebase-apply").exists():
        _git("rebase", "--abort", cwd=repo, check=False)
        raise SyncError("the same theme changed here and on another computer: open the themes folder and run "
                        "`git pull --rebase` to choose")


def setup(remote: str) -> str:
    """Make the themes folder a git repository with `remote`, merge what's there, push."""
    from . import system
    repo = system.themes_dir()
    repo.mkdir(parents=True, exist_ok=True)
    if not (repo / ".git").is_dir():
        _git("init", "-q", "-b", "main", cwd=repo)
    gi = repo / ".gitignore"
    if not gi.is_file():
        gi.write_text("\n".join(IGNORE))
    remotes = _git("remote", cwd=repo).split()
    _git("remote", "set-url" if "origin" in remotes else "add", "origin", remote, cwd=repo)
    _commit(repo, "Themes from KDE Customizer")
    has_remote = bool(_git("ls-remote", "--heads", "origin", "main", cwd=repo).strip())
    if has_remote:
        _pull(repo)
    _git("push", "-q", "-u", "origin", "main", cwd=repo)
    d = load()
    d["remote"] = remote
    save(d)
    return f"themes synced with {remote}"


def configured() -> bool:
    from . import system
    return bool(load().get("remote")) and (system.themes_dir() / ".git").is_dir()


def sync() -> str:
    """Commit local changes, rebase onto the remote, push. Returns what happened."""
    from . import system
    if not configured():
        raise SyncError("not set up: kdec sync setup <git repository URL>")
    repo = system.themes_dir()
    made = _commit(repo, "Themes changed on " + os.uname().nodename)
    _pull(repo)
    _git("push", "-q", "origin", "main", cwd=repo)
    return "themes synced" + (" (your changes sent)" if made else "")


def status() -> str:
    from . import system
    d = load()
    lines = [f"themes folder: {system.themes_dir()}" + ("  (chosen here)" if d.get("folder") else "")]
    if configured():
        lines.append(f"git: {d['remote']}" + ("  (after each save)" if d.get("auto") else ""))
    else:
        lines.append("git: not set up (kdec sync setup <repository URL>)")
    return "\n".join(lines)
