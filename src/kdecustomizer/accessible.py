"""An accessible version of any theme (`kdec accessible`, Colors › Accessible version…): stronger contrast, larger
text and cursor, solid panels with clear edges, calmer motion.

- colors: text >= 7:1 on the background and on surfaces (WCAG AAA), accent and status colors >= 4.5:1, background and
  surfaces moved further from the text (variations._contrast), hues kept (variant._readable);
- fonts: every font 2 points larger (the general font defaults to Noto Sans 12 when the theme leaves fonts alone);
- cursor 36 px (kcminputrc [Mouse] cursorSize, a tweak), title bars 6 px taller;
- Plasma style: solid (opacity 1), outlined, no blur; generated decoration and widget style follow the palette;
- motion: animations at half length, glitch/wobbly/animated wallpaper off.
"""
from __future__ import annotations

import copy
import re
from dataclasses import replace

from . import color, spec
from .variant import _readable
from .variations import _contrast

TEXT, ROLE = 7.0, 4.5
DEFAULT_SIZES = {"general": 12, "fixed": 12, "small": 10, "toolbar": 12, "menu": 12, "window_title": 12}
DEFAULT_FAMILIES = {"fixed": "Hack"}


def palette(p: spec.Palette) -> spec.Palette:
    base = replace(p.resolved(), link="", visited="")
    dark = color.is_dark(base.background)
    q = _contrast(base, dark, 0.08)
    light = not dark
    fg = q.foreground
    for bg in (q.background, q.surface):
        fg = _readable(fg, bg, TEXT, light)
    return replace(q, foreground=fg, **{k: _readable(getattr(q, k), q.background, ROLE, light)
                                        for k in ("accent", "positive", "neutral", "negative")})


def _bigger(font: str, field: str) -> str:
    """"Family,size[,…]" two points larger; an empty font gets a readable default."""
    if not font:
        return f"{DEFAULT_FAMILIES.get(field, 'Noto Sans')},{DEFAULT_SIZES[field]}"
    parts = font.split(",")
    if len(parts) > 1 and re.fullmatch(r"\d+(\.\d+)?", parts[1].strip()):
        parts[1] = str(round(float(parts[1]) + 2, 1)).removesuffix(".0")
    return ",".join(parts)


def make(theme: spec.Theme) -> spec.Theme:
    """The accessible version of `theme` (a new theme: its own name and id)."""
    t = copy.deepcopy(theme)
    t.name = f"{theme.name} Accessible"
    t.id = spec.id_for(t.name)
    t.description = (f"{theme.description} — " if theme.description else "") + \
        "accessible version: stronger contrast, larger text and cursor, calmer motion"
    t.palette = palette(theme.palette)
    for field in DEFAULT_SIZES:
        setattr(t.fonts, field, _bigger(getattr(theme.fonts, field), field))
    t.tweaks.setdefault("kcminputrc", {}).setdefault("Mouse", {})["cursorSize"] = 36
    t.decoration.title_height = min(60, theme.decoration.title_height + 6)
    t.plasma = replace(theme.plasma, opacity=1.0, outline=True, blur=False)
    a = t.animations
    if a.generate:
        a.length = round(min(a.length, 1.0) * 0.5, 2)
        a.wobbly = False
        if a.open_close == "glitch":
            a.open_close = "fade"
    t.live_wallpaper.generate = False
    return t
