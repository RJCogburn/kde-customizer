"""Theme gallery: themes other people shared, browsed and installed from inside the app (`kdec gallery`, start page ›
Theme gallery…).

The gallery is the `gallery/` folder of this project's GitHub repository: `index.json` lists the themes, and each
theme is a folder with its `theme.toml`, an optional wallpaper and a `preview.png`. Only those files are downloaded
(no scripts); the theme is saved into the themes folder and built here, like a shared theme. People add themes with a
pull request (CONTRIBUTING.md). index.json: {"themes": [{"folder", "name", "author", "description", "dark",
"files": [theme.toml, wallpaper…]}]}.
"""
from __future__ import annotations

import json
import re
import urllib.request
from pathlib import Path

BASE = "https://raw.githubusercontent.com/RJCogburn/kde-customizer/main/gallery/"
_SAFE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._ -]{0,80}$")
MAX_FILE = 40 * 1024 * 1024


class GalleryError(RuntimeError):
    pass


def _get(url: str, timeout: float, limit: int = MAX_FILE) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "kde-customizer-gallery"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = r.read(limit + 1)
    except OSError as e:
        raise GalleryError(f"couldn't reach the gallery ({e})") from None
    if len(data) > limit:
        raise GalleryError(f"{url.rsplit('/', 1)[-1]} is too big")
    return data


def themes(base: str = BASE, timeout: float = 10) -> list[dict]:
    """The gallery's themes (entries with unsafe folder or file names are left out)."""
    try:
        data = json.loads(_get(base + "index.json", timeout, 2 * 1024 * 1024))
    except ValueError:
        raise GalleryError("the gallery's index isn't valid") from None
    out = []
    for e in data.get("themes", []) if isinstance(data, dict) else []:
        if not isinstance(e, dict):
            continue
        files = e.get("files") or ["theme.toml"]
        if not _SAFE.match(str(e.get("folder", ""))) or not isinstance(files, list) or "theme.toml" not in files \
                or not all(_SAFE.match(str(f)) for f in files):
            continue
        out.append({"folder": e["folder"], "name": str(e.get("name") or e["folder"]),
                    "author": str(e.get("author", "")), "description": str(e.get("description", "")),
                    "dark": bool(e.get("dark", True)), "files": [str(f) for f in files],
                    "preview": base + e["folder"] + "/preview.png"})
    return out


def preview(entry: dict, timeout: float = 10) -> bytes:
    return _get(entry["preview"], timeout, 4 * 1024 * 1024)


def install(entry: dict, dest_root: Path, base: str = BASE, timeout: float = 30) -> Path:
    """Download the theme's files into `dest_root/<folder>/` (a new folder name if taken); returns its theme.toml.
    The spec is checked before anything is kept."""
    from . import spec
    folder = entry["folder"]
    dest = Path(dest_root) / folder
    n = 2
    while dest.exists():
        dest = Path(dest_root) / f"{folder} {n}"
        n += 1
    files = {f: _get(f"{base}{folder}/{f}", timeout) for f in entry["files"]}
    dest.mkdir(parents=True)
    for name, data in files.items():
        (dest / name).write_bytes(data)
    try:
        spec.load(dest / "theme.toml")
    except Exception as e:
        import shutil
        shutil.rmtree(dest, ignore_errors=True)
        raise GalleryError(f"{entry['name']}: the theme file isn't valid ({e})") from None
    return dest / "theme.toml"


# ---- sharing a theme in the gallery ---------------------------------------------------------------------------

REPO = "RJCogburn/kde-customizer"
ISSUE_URL = f"https://github.com/{REPO}/issues/new?template=theme_submission.yml"


def folder_for(theme) -> str:
    return re.sub(r"[^a-z0-9]+", "-", theme.name.lower()).strip("-") or "theme"


def package(theme, dest: Path, preview: bytes | None = None) -> tuple[Path, dict]:
    """The gallery folder for `theme` in dest/<folder>/ (theme.toml pointing at its bundled wallpaper, the wallpaper,
    preview.png) and its index.json entry."""
    import copy
    import shutil
    from . import spec
    t = copy.deepcopy(theme)
    folder = folder_for(t)
    d = Path(dest) / folder
    if d.exists():
        shutil.rmtree(d)
    d.mkdir(parents=True)
    files = ["theme.toml"]
    if t.wallpaper and Path(t.wallpaper).expanduser().is_file():
        src = Path(t.wallpaper).expanduser()
        name = "wallpaper" + src.suffix.lower()
        shutil.copy2(src, d / name)
        t.wallpaper = str(d / name)
        files.append(name)
    else:
        t.wallpaper = ""
    # local-only parts don't travel: own icon/sound folders, other monitors' and time-of-day pictures
    t.iconset.signature_dir = t.iconset.custom_dir = t.sounds.custom_dir = t.light_dark.wallpaper = ""
    for n in (2, 3, 4):
        setattr(t.screens, f"wallpaper_{n}", "")
    for s in ("dawn", "day", "dusk", "night"):
        setattr(t.day_wallpaper, s, "")
    t.day_wallpaper.generate = t.day_wallpaper.generate and bool(t.wallpaper)
    spec.save(t, d / "theme.toml")
    if preview:
        (d / "preview.png").write_bytes(preview)
    entry = {"folder": folder, "name": t.name, "author": t.author, "description": t.description,
             "dark": t.dark, "files": files}
    return d, entry


def _gh(*args: str, input: str | None = None) -> str:
    import subprocess
    r = subprocess.run(["gh", *args], capture_output=True, text=True, input=input, timeout=120)
    if r.returncode:
        raise GalleryError(f"gh {args[0]} {args[1] if len(args) > 1 else ''}: {(r.stderr or r.stdout).strip()[-300:]}")
    return r.stdout


def can_open_pr() -> bool:
    """The GitHub CLI is installed and signed in."""
    import shutil
    import subprocess
    if not shutil.which("gh"):
        return False
    return subprocess.run(["gh", "auth", "status"], capture_output=True, timeout=30).returncode == 0


def open_pr(folder: Path, entry: dict, log=lambda s: None) -> str:
    """Fork the repository (if needed), commit the theme's folder + its index.json entry to a new branch of the fork
    through the GitHub API, open the pull request. Returns its URL."""
    import base64
    user = _gh("api", "user", "--jq", ".login").strip()
    log("making your copy (fork) of the repository")
    if user.lower() != REPO.split("/")[0].lower():
        _gh("repo", "fork", REPO, "--clone=false")
    fork = f"{user}/{REPO.split('/')[1]}"
    for _ in range(10):                 # a new fork takes a moment
        try:
            base = _gh("api", f"repos/{REPO}/git/ref/heads/main", "--jq", ".object.sha").strip()
            _gh("api", f"repos/{fork}", "--jq", ".full_name")
            break
        except GalleryError:
            import time
            time.sleep(3)
    branch = f"gallery-{entry['folder']}"
    log(f"creating the branch {branch}")
    try:
        _gh("api", "-X", "POST", f"repos/{fork}/git/refs", "-f", f"ref=refs/heads/{branch}", "-f", f"sha={base}")
    except GalleryError:
        _gh("api", "-X", "PATCH", f"repos/{fork}/git/refs/heads/{branch}", "-f", f"sha={base}", "-F", "force=true")

    def put(path: str, data: bytes, message: str):
        sha = ""
        try:
            sha = _gh("api", f"repos/{fork}/contents/{path}?ref={branch}", "--jq", ".sha").strip()
        except GalleryError:
            pass
        body = {"message": message, "branch": branch, "content": base64.b64encode(data).decode()}
        if sha:
            body["sha"] = sha
        _gh("api", "-X", "PUT", f"repos/{fork}/contents/{path}", "--input", "-", input=json.dumps(body))

    for f in sorted(folder.iterdir()):
        log(f"uploading {f.name}")
        put(f"gallery/{entry['folder']}/{f.name}", f.read_bytes(), f"Gallery: {entry['name']} ({f.name})")
    index = json.loads(base64.b64decode(_gh("api", f"repos/{fork}/contents/gallery/index.json?ref={branch}",
                                            "--jq", ".content")))
    index["themes"] = [e for e in index.get("themes", []) if e.get("folder") != entry["folder"]] + [entry]
    put("gallery/index.json", (json.dumps(index, indent=1) + "\n").encode(), f"Gallery: add {entry['name']}")
    log("opening the pull request")
    return _gh("pr", "create", "--repo", REPO, "--head", f"{user}:{branch}", "--base", "main",
               "--title", f"Gallery: {entry['name']}",
               "--body", f"Adds **{entry['name']}** to the theme gallery"
                         + (f" — {entry['description']}" if entry["description"] else "")
                         + ".\n\nSent from KDE Customizer's *Share in the gallery*.").strip().splitlines()[-1]
