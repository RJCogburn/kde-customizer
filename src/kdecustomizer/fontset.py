"""Fonts that travel with a theme (`[fonts] bundle`, on by default): the families a theme names are fetched from
the Google Fonts collection (github.com/google/fonts: open licenses, free to share) when the theme is built, and
bundled in build/<Slug>/fonts/<family dir>/. install.sh installs a family only where it's missing
(fc-match doesn't resolve it) into $DATA/fonts/kde-customizer/ and refreshes the font cache.

Downloads are cached in ~/.cache/kde-customizer/fonts/ (a family that isn't in the collection is remembered for a
week). Fonts nearly every Linux desktop has are skipped. No network: the theme is built without them.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import time
import urllib.request
from pathlib import Path

from .spec import Theme

API = "https://api.github.com/repos/google/fonts/contents/{lic}/{dir}"
LICENSES = ("ofl", "apache", "ufl")
COMMON = {"noto sans", "noto serif", "noto sans mono", "dejavu sans", "dejavu sans mono", "dejavu serif", "hack",
          "liberation sans", "liberation mono", "liberation serif", "cantarell", "oxygen", "ubuntu", "monospace",
          "sans serif", "serif", "sans-serif"}
MISSING_DAYS = 7
MAX_FILES = 8
_STYLE_ORDER = ("Regular", "Bold", "Italic", "BoldItalic", "Medium", "SemiBold", "Light", "MediumItalic")


def _priority(name: str) -> tuple[int, int, str]:
    """Variable fonts (one file, every weight) first, then the styles apps use most, then the rest."""
    stem = name.rsplit(".", 1)[0]
    if "[" in stem:
        return (0, 0, name)
    style = stem.rsplit("-", 1)[-1] if "-" in stem else "Regular"
    return (1, _STYLE_ORDER.index(style) if style in _STYLE_ORDER else len(_STYLE_ORDER), name)


def families(theme: Theme) -> list[str]:
    """The font families the theme names (first part of "Family,size,…"), without duplicates."""
    out: list[str] = []
    for val in vars(theme.fonts).values():
        if isinstance(val, str) and val:
            fam = val.split(",")[0].strip()
            if fam and fam not in out:
                out.append(fam)
    return out


def folder_name(family: str) -> str:
    """Google Fonts' folder for a family: lowercase, letters and digits only ("JetBrains Mono" -> jetbrainsmono)."""
    return re.sub(r"[^a-z0-9]", "", family.lower())


def cache_dir() -> Path:
    return Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "kde-customizer" / "fonts"


def _get(url: str, timeout: float) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "kde-customizer-fonts",
                                               "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def fetch(family: str, timeout: float = 15, api: str = API) -> list[Path]:
    """The family's font files (from the cache, else downloaded); [] when it isn't in the collection or offline."""
    d = cache_dir() / folder_name(family)
    have = sorted(p for p in d.glob("*") if p.suffix.lower() in (".ttf", ".otf")) if d.is_dir() else []
    if have:
        return have
    miss = d / ".missing"
    if miss.is_file() and time.time() - miss.stat().st_mtime < MISSING_DAYS * 86400:
        return []
    if os.environ.get("KDEC_NO_FONT_DOWNLOAD"):     # tests (and anyone offline on purpose): the cache only
        return []
    for lic in LICENSES:
        try:
            listing = json.loads(_get(api.format(lic=lic, dir=folder_name(family)), timeout))
        except (OSError, ValueError):
            continue
        files = [e for e in listing if isinstance(e, dict) and str(e.get("name", "")).lower().endswith((".ttf", ".otf"))
                 and e.get("download_url")]
        if not files:
            continue
        d.mkdir(parents=True, exist_ok=True)
        for e in sorted(files, key=lambda e: _priority(str(e["name"])))[:MAX_FILES]:
            try:
                (d / Path(e["name"]).name).write_bytes(_get(e["download_url"], timeout))
            except OSError:
                pass
        for extra in ("OFL.txt", "LICENSE.txt"):
            if any(e.get("name") == extra for e in listing if isinstance(e, dict)):
                try:
                    (d / extra).write_bytes(_get(api.format(lic=lic, dir=folder_name(family)).replace(
                        "api.github.com/repos", "raw.githubusercontent.com").replace("/contents/", "/main/")
                        + "/" + extra, timeout))
                except OSError:
                    pass
        return sorted(p for p in d.glob("*") if p.suffix.lower() in (".ttf", ".otf"))
    d.mkdir(parents=True, exist_ok=True)
    miss.touch()
    return []


def bundle(theme: Theme, out: Path, fetcher=None) -> dict[str, str]:
    """Copy the theme's not-so-common families into out/fonts/<dir>/; returns {family: dir}."""
    if not theme.fonts.bundle:
        return {}
    fetcher = fetcher or fetch
    done: dict[str, str] = {}
    for fam in families(theme):
        if fam.lower() in COMMON:
            continue
        files = fetcher(fam)
        if not files:
            continue
        dest = out / "fonts" / folder_name(fam)
        dest.mkdir(parents=True, exist_ok=True)
        for f in files:
            shutil.copy2(f, dest / f.name)
        for lic in ("OFL.txt", "LICENSE.txt"):
            if (files[0].parent / lic).is_file():
                shutil.copy2(files[0].parent / lic, dest / lic)
        done[fam] = folder_name(fam)
    if done:
        (out / "fonts" / "families.json").write_text(json.dumps(done, indent=1))
    return done


def bundled(out: Path) -> dict[str, str]:
    """{family: folder} of a built theme's fonts/."""
    try:
        return json.loads((out / "fonts" / "families.json").read_text())
    except (OSError, ValueError):
        return {}


def lines(bundled: dict[str, str]) -> list[str]:
    """install.sh: each bundled family that this computer doesn't have goes into $DATA/fonts/kde-customizer/."""
    if not bundled:
        return []
    import shlex
    s = ['echo "==> fonts"', "NEWFONTS=0"]
    for fam, d in bundled.items():
        s += [f"if [[ \"$(fc-match -f '%{{family[0]}}' {shlex.quote(fam)} 2>/dev/null | tr A-Z a-z)\" != "
              f"{shlex.quote(fam.lower())} ]]; then",
              f'  mkdir -p "$DATA/fonts/kde-customizer/{d}"',
              f'  cp "$DIR/fonts/{d}/"* "$DATA/fonts/kde-customizer/{d}/"',
              f'  echo "  installed {fam}"; NEWFONTS=1',
              "fi"]
    s += ["(( NEWFONTS )) && fc-cache -f \"$DATA/fonts\" >/dev/null 2>&1 || true"]
    return s
