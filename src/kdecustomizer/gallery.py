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
