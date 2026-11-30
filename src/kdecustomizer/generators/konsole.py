"""Konsole color scheme + profile — go to ~/.local/share/konsole/."""
from __future__ import annotations

from ..color import RGB, lighten, mix, parse, shift, to_kde
from ..spec import Theme

# ANSI slots derived from the palette; hues fixed, tuned toward fg/bg for cohesion.
_ANSI = {
    "Color0": None,          # black  -> background-ish
    "Color1": "#e5534b",     # red
    "Color2": "#57ab5a",     # green
    "Color3": "#c69026",     # yellow
    "Color4": "#539bf5",     # blue
    "Color5": "#b083f0",     # magenta
    "Color6": "#39c5cf",     # cyan
    "Color7": None,          # white  -> foreground-ish
}


def ansi(theme: Theme) -> dict[str, RGB]:
    """Terminal colors in .colorscheme order. Used by colorscheme() and the GUI preview."""
    p = theme.palette.resolved()
    dark = theme.dark
    c: dict[str, RGB] = {
        "Background": parse(p.background),
        "BackgroundIntense": shift(p.background, 0.05, dark),
        "Foreground": parse(p.foreground),
        "ForegroundIntense": lighten(p.foreground, 0.2) if dark else parse(p.foreground),
    }
    for slot, hue in _ANSI.items():
        if slot == "Color0":
            base = shift(p.background, 0.15, dark)
        elif slot == "Color7":
            base = mix(p.foreground, p.background, 0.15)
        else:
            base = mix(hue, p.foreground, 0.1)
        c[slot] = base
        c[slot + "Intense"] = lighten(base, 0.2)
    return c


def colorscheme(theme: Theme) -> str:
    tr = theme.terminals
    out = ["[General]", f"Description={theme.name}", f"Opacity={round(tr.opacity, 2):g}",
           *([f"Blur={'true' if tr.blur else 'false'}"] if tr.opacity < 1 else []), "Wallpaper=", ""]
    for name, c in ansi(theme).items():
        out.extend([f"[{name}]", f"Color={to_kde(c)}", ""])
    return "\n".join(out)


def profile(theme: Theme) -> str:
    font = theme.fonts.fixed or ""
    lines = ["[Appearance]", f"ColorScheme={theme.slug}"]
    if font:
        lines.append(f"Font={_qfont(font)}")
    lines += ["", "[General]", f"Name={theme.name}", "Parent=FALLBACK/", ""]
    return "\n".join(lines)


def _qfont(spec: str) -> str:
    """'Family,10' -> full QFont string Plasma 6 expects."""
    family, _, size = spec.partition(",")
    size = size.strip() or "10"
    return f"{family.strip()},{size},-1,5,400,0,0,0,0,0,0,0,0,0,0,1"
