"""New versions: find out (once a day in the GUI, About › Check for updates, `kdec update --check`), then download
and replace this copy (`update()`), however it was installed:
- AppImage: the new one is verified and swapped in at the same path ($APPIMAGE), so menus and services keep working;
- tarball (`update-check` marker next to python/): its release .tar.gz is unpacked and its install.sh run (as root
  through pkexec for a system install in /opt);
- our .deb / .rpm / Arch package: downloaded, verified and installed with the package manager (pkexec);
- a source checkout or pip install: nothing to download — `how()` says what to run.
Every download is checked against the release's SHA256SUMS. Nothing is sent but the requests themselves."""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
from pathlib import Path

from . import __version__

REPO = "RJCogburn/kde-customizer"
API = f"https://api.github.com/repos/{REPO}/releases/latest"
PAGE = f"https://github.com/{REPO}/releases/latest"


def self_managed(prefix: str | Path | None = None) -> bool:
    """True for the AppImage and the tarball (its runtime has an `update-check` marker next to python/)."""
    if os.environ.get("APPIMAGE"):
        return True
    return (Path(prefix or sys.prefix).parent / "update-check").is_file()


def parse(version: str) -> tuple[int, ...]:
    return tuple(int(x) for x in re.findall(r"\d+", version)[:4])


def newer(candidate: str, current: str = __version__) -> bool:
    return parse(candidate) > parse(current)


class UpdateError(RuntimeError):
    pass


def _get(url: str, timeout: float):
    return urllib.request.urlopen(urllib.request.Request(
        url, headers={"Accept": "application/vnd.github+json", "User-Agent": "kde-customizer-update-check"}),
        timeout=timeout)


def release(timeout: float = 6.0, url: str | None = None) -> dict:
    """The newest release: {"version", "page", "assets": {file name: download URL}}."""
    with _get(url or API, timeout) as r:
        data = json.load(r)
    return {"version": str(data.get("tag_name", "")).lstrip("v"), "page": str(data.get("html_url") or PAGE),
            "assets": {a["name"]: a["browser_download_url"] for a in data.get("assets", [])
                       if "name" in a and "browser_download_url" in a}}


def notes_since(old: str, new: str = __version__, timeout: float = 8.0, url: str | None = None) \
        -> list[tuple[str, str]]:
    """[(version, release notes as Markdown)] of the releases after `old` up to `new`, newest first."""
    with _get(url or API.removesuffix("/latest") + "?per_page=30", timeout) as r:
        data = json.load(r)
    out = []
    for rel in data:
        v = str(rel.get("tag_name", "")).lstrip("v")
        if v and newer(v, old) and not newer(v, new) and not rel.get("draft") and not rel.get("prerelease"):
            out.append((v, str(rel.get("body") or "")))
    return sorted(out, key=lambda vb: parse(vb[0]), reverse=True)


def latest(timeout: float = 6.0, url: str | None = None) -> tuple[str, str]:
    """(version, release page) of the newest release."""
    r = release(timeout, url)
    return r["version"], r["page"]


def check(current: str = __version__, url: str | None = None) -> tuple[str, str] | None:
    """The newer release, or None (also when offline)."""
    try:
        version, page = latest(url=url)
    except Exception:       # offline, rate-limited, unexpected reply: no notice
        return None
    return (version, page) if version and newer(version, current) else None


# ---- how this copy was installed, and replacing it ----------------------------------------------------------------

def _owner(path: str) -> str | None:
    """Which package manager owns `path` ("pacman" | "dpkg" | "rpm"), if one does."""
    for tool, args in (("pacman", ["-Qqo"]), ("dpkg", ["-S"]), ("rpm", ["-qf"])):
        if shutil.which(tool):
            try:
                if subprocess.run([tool, *args, path], capture_output=True, timeout=10).returncode == 0:
                    return tool
            except (OSError, subprocess.TimeoutExpired):
                pass
    return None


def kind(prefix: str | Path | None = None, here: str | None = None) -> str:
    """"flatpak" (from Flathub: it updates itself) | "flatpak-bundle" (our release's .flatpak file) | "appimage" |
    "tarball" | "deb" | "rpm" | "arch" | "source" (a checkout, `pip install -e`) | "pip"."""
    from . import hostbridge
    if hostbridge.in_flatpak():
        return "flatpak" if _flatpak_origin(hostbridge.app_id()) == "flathub" else "flatpak-bundle"
    if os.environ.get("APPIMAGE"):
        return "appimage"
    if self_managed(prefix):
        return "tarball"
    here = here or __file__
    if not ("site-packages" in here or "dist-packages" in here):
        return "source"
    owner = _owner(here)
    return {"pacman": "arch", "dpkg": "deb", "rpm": "rpm"}.get(owner or "", "pip")


KIND_NAMES = {"flatpak": "Flatpak", "flatpak-bundle": "Flatpak bundle", "appimage": "AppImage", "tarball": "tarball",
              "deb": ".deb package", "rpm": ".rpm package", "arch": "Arch package", "source": "from source",
              "pip": "pip install"}


def _flatpak_origin(app_id: str) -> str:
    """The remote a Flatpak app came from ("<name>-origin" for one installed from a bundle file)."""
    try:
        r = subprocess.run(["flatpak", "info", "--show-origin", app_id], capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return r.stdout.strip()


def asset_for(k: str, version: str) -> str | None:
    """The release file that updates an install of kind `k` (None: not one we download)."""
    return {"appimage": f"KDE_Customizer-{version}-x86_64.AppImage",
            "flatpak-bundle": f"KDE_Customizer-{version}-x86_64.flatpak",
            "tarball": f"kde-customizer-{version}-x86_64.tar.gz",
            "deb": f"kde-customizer_{version}-1_amd64.deb",
            "rpm": f"kde-customizer-{version}-1.x86_64.rpm",
            "arch": f"kde-customizer-{version}-1-any.pkg.tar.zst"}.get(k)


def how(k: str) -> str:
    """For installs we don't replace ourselves: what to do instead."""
    return {"flatpak": "Flatpak keeps it up to date: Discover's Updates, or `flatpak update`",
            "source": "this copy runs from source: update it with `git pull` (then `pip install -e .` if needed)",
            "pip": "update it the way you installed it, e.g. `pip install -U kde-customizer`"}.get(k, "")


def _sums(rel: dict, timeout: float) -> dict[str, str]:
    url = rel["assets"].get("SHA256SUMS")
    if not url:
        raise UpdateError("this release has no SHA256SUMS, so the download can't be checked")
    with _get(url, timeout) as r:
        text = r.read().decode()
    return {name.strip().lstrip("*"): h for h, _, name in (line.partition(" ") for line in text.splitlines()) if h}


def download(rel: dict, name: str, dest_dir: Path, progress=lambda done, total: None, timeout: float = 60) -> Path:
    """Download release file `name` into dest_dir and check its SHA-256; returns its path."""
    url = rel["assets"].get(name)
    if not url:
        raise UpdateError(f"the {rel['version']} release has no {name}")
    want = _sums(rel, timeout).get(name)
    if not want:
        raise UpdateError(f"{name} isn't listed in SHA256SUMS, so it can't be checked")
    out = Path(dest_dir) / name
    h = hashlib.sha256()
    try:
        with _get(url, timeout) as r, open(out, "wb") as f:
            total = int(r.headers.get("Content-Length") or 0)
            done = 0
            while chunk := r.read(1 << 20):
                f.write(chunk)
                h.update(chunk)
                done += len(chunk)
                progress(done, total)
    except OSError as e:
        out.unlink(missing_ok=True)
        raise UpdateError(f"download failed: {e}") from None
    if h.hexdigest() != want:
        out.unlink(missing_ok=True)
        raise UpdateError(f"{name} doesn't match its checksum (damaged download?) — nothing was changed")
    return out


def _run(cmd: list[str], **kw) -> None:
    r = subprocess.run(cmd, capture_output=True, text=True, **kw)
    if r.returncode:
        raise UpdateError(f"`{' '.join(cmd[:3])}…` failed: {(r.stderr or r.stdout).strip()[-400:] or r.returncode}")


def _package_command(k: str, pkg: Path) -> list[str]:
    if k == "deb":
        return ["pkexec", "apt-get", "install", "-y", str(pkg)] if shutil.which("apt-get") else \
            ["pkexec", "dpkg", "-i", str(pkg)]
    if k == "rpm":
        for tool in ("dnf", "zypper"):
            if shutil.which(tool):
                return ["pkexec", tool, "install", "-y", *(["--allow-unsigned-rpm"] if tool == "zypper" else []),
                        str(pkg)]
        return ["pkexec", "rpm", "-U", str(pkg)]
    return ["pkexec", "pacman", "-U", "--noconfirm", str(pkg)]


def update(rel: dict | None = None, k: str | None = None, progress=lambda done, total: None,
           log=lambda s: None, prefix: str | Path | None = None) -> str:
    """Download the newest release and replace this copy with it. Returns what to start to run the new one
    (an AppImage path, or a command name). Raises UpdateError (nothing changed) when it can't."""
    rel = rel or release()
    k = k or kind(prefix)
    name = asset_for(k, rel["version"])
    if not name:
        raise UpdateError(how(k) or "this copy can't update itself")
    if k == "appimage":
        target = Path(os.environ["APPIMAGE"])
        if not os.access(target.parent, os.W_OK):
            raise UpdateError(f"can't write to {target.parent}: download it yourself from {rel['page']}")
        # a versioned file name gets the new version; launchers that point at the old path are pointed at it
        dest = target.with_name(target.name.replace(__version__, rel["version"])) if __version__ in target.name \
            else target
        with tempfile.TemporaryDirectory(dir=target.parent, prefix=".kdec-update-") as tmp:
            log(f"downloading {name}")
            new = download(rel, name, Path(tmp), progress)
            new.chmod(0o755)
            os.replace(new, dest)           # atomic; the running copy keeps its (now unlinked) file
        if dest != target:
            target.unlink(missing_ok=True)
            _repoint(str(target), str(dest))
        _restart_services()
        return str(dest)
    cache = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "kde-customizer"
    cache.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=cache, prefix="update-") as tmp:
        log(f"downloading {name}")
        got = download(rel, name, Path(tmp), progress)
        if k == "tarball":
            log("unpacking")
            with tarfile.open(got) as tf:
                tf.extractall(tmp, filter="data")
            src = next((p for p in Path(tmp).iterdir() if p.is_dir() and (p / "install.sh").is_file()), None)
            if not src:
                raise UpdateError(f"{name} has no install.sh")
            # installed by install.sh (user: ~/.local/opt, system: /opt); run from an unpacked folder -> user install
            system = Path(prefix or sys.prefix).parent == Path("/opt/kde-customizer")
            log("installing" + (" (asks for the admin password)" if system else ""))
            _run((["pkexec", "sh", str(src / "install.sh"), "--system"] if system
                  else ["sh", str(src / "install.sh")]), timeout=600)
            new = str((Path("/opt") if system else Path.home() / ".local/opt") / "kde-customizer/bin/kdec-gui")
        elif k == "flatpak-bundle":
            # the host's flatpak (through hostbridge) installs the new bundle over this one, for this user
            log("installing the new Flatpak")
            _run(["flatpak", "install", "--user", "-y", "--noninteractive", "--bundle", str(got)], timeout=900)
            from . import hostbridge
            new = f"flatpak run {hostbridge.app_id()}"
        else:
            log("installing (asks for the admin password)")
            os.chmod(tmp, 0o755)            # the package manager runs as root but some drop privileges to read it
            got.chmod(0o644)
            _run(_package_command(k, got), timeout=900)
            new = shutil.which("kdec-gui") or "kdec-gui"
    _restart_services()
    return new


def _repoint(old: str, new: str) -> None:
    """Menu entries (AppImageLauncher, Gear Lever, ours) and the panel keeper's unit that start `old` -> `new`."""
    data = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
    conf = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    reload = False
    for f in [*data.glob("applications/*.desktop"), conf / "systemd/user/kdec-panel-keeper.service"]:
        try:
            text = f.read_text()
        except OSError:
            continue
        if old in text:
            f.write_text(text.replace(old, new))
            reload |= f.suffix == ".service"
    if reload and shutil.which("systemctl"):
        subprocess.run(["systemctl", "--user", "daemon-reload"], capture_output=True)


def _restart_services() -> None:
    """The panel keeper runs this program too: restart it so it runs the new version."""
    if shutil.which("systemctl"):
        subprocess.run(["systemctl", "--user", "try-restart", "kdec-panel-keeper.service"], capture_output=True)
