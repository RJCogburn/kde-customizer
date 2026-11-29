"""Theme spec: the single source of truth a theme is built from (TOML on disk)."""
from __future__ import annotations

import copy

import re
import tomllib
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path
from typing import Any

from . import color


@dataclass
class Palette:
    """The theme's colors; empty optional ones (link, visited…) are derived by resolved()."""

    background: str = "#1e1f29"
    surface: str = "#282a36"
    foreground: str = "#e6e6f0"
    accent: str = "#7c6cf0"
    positive: str = "#3fb950"
    neutral: str = "#d29922"
    negative: str = "#f85149"
    link: str = ""      # defaults to accent
    visited: str = ""   # defaults to a mix of accent + negative

    def resolved(self) -> "Palette":
        p = Palette(**asdict(self))
        p.link = p.link or p.accent
        p.visited = p.visited or color.to_hex(color.mix(p.accent, p.negative, 0.4))
        return p


@dataclass
class Panel:
    """One Plasma panel and its widgets (plugin ids, in order)."""

    location: str = "bottom"          # top | bottom | left | right
    height: int = 44
    floating: bool = True
    alignment: str = "center"         # left | center | right
    length_mode: str = "fill"         # fill | fit
    widgets: list[str] = field(default_factory=lambda: [
        "org.kde.plasma.kickoff",
        "org.kde.plasma.icontasks",
        "org.kde.plasma.marginsseparator",
        "org.kde.plasma.systemtray",
        "org.kde.plasma.digitalclock",
        "org.kde.plasma.showdesktop",
    ])


@dataclass
class Decoration:
    """Window decoration: title bar buttons, and the generated Aurorae theme's shape."""

    library: str = "org.kde.breeze"   # installed decoration (ignored if generate)
    theme: str = "Breeze"
    buttons_left: str = "M"           # KWin button codes: M menu, S on-all-desktops, H help,
    buttons_right: str = "IAX"        # I minimize, A maximize, X close, F keep-above, B keep-below
    generate: bool = False            # build an Aurorae title bar from the palette; overrides library/theme
    radius: int = 8                   # top corner radius (px) of generated title bars
    title_height: int = 30            # title bar height (px)
    title_align: str = "center"       # left | center | right
    border: int = 2                   # side/bottom border (px); 0 = borderless
    button_style: str = "glyph"       # glyph (symbols, round hover) | dots (colored circles)

    TITLE_ALIGNS = ("left", "center", "right")
    BUTTON_STYLES = ("glyph", "dots")


@dataclass
class PlasmaStyle:
    """Generated Plasma style: blur, transparency, corner radius, outline."""

    generate: bool = False            # build a palette-matched Plasma style; overrides `plasma_style`
    blur: bool = True                 # blur + contrast behind translucent panels/popups
    adaptive_transparency: bool = True  # panels go opaque when a window is maximized
    radius: int = 6                   # corner radius (px) of floating panels, popups, tooltips, desktop widgets
    opacity: float = 0.85             # fill opacity of panels/popups (1.0 = solid); 0.85 = Breeze
    outline: bool = False             # thin edge in the text color around panels and popups

    BREEZE_SHAPE = (6, 0.85, False)   # Breeze's own SVGs already look like this

    @property
    def custom_shapes(self) -> bool:
        """True when the style needs its own SVGs instead of falling back to Breeze's."""
        return (self.radius, round(self.opacity, 3), self.outline) != self.BREEZE_SHAPE


@dataclass
class Widgets:
    generate: bool = False            # build a Kvantum app style from the palette (needs Kvantum installed;
                                      # without it, apps keep `widget_style`)
    radius: int = 4                   # corner radius (px) of buttons, fields, menus, tabs, check boxes


@dataclass
class SplashScreen:
    generate: bool = False            # build a splash screen in the palette; overrides `splash`
    background: str = "gradient"      # gradient | wallpaper (the theme's, dimmed) | solid
    text: str = ""                    # big text in the middle; "" = the theme name

    BACKGROUNDS = ("gradient", "wallpaper", "solid")


@dataclass
class CursorSet:
    generate: bool = False            # build a cursor theme in the palette; overrides `cursors`
    base: str = "breeze_cursors"      # installed cursor theme with SVG cursors to recolor and inherit from
    fill: str = "background"          # cursor body color: background | foreground | accent (outline contrasts)

    FILLS = ("background", "foreground", "accent")


@dataclass
class Apps:
    """Other terminals/editors in the theme; each only when that app is installed."""

    kitty: bool = True
    alacritty: bool = True            # comments out alacritty.toml's own [colors] tables (restored without this)
    wezterm: bool = True              # installs a color scheme; select it in wezterm.lua (config.color_scheme)
    ghostty: bool = True
    vscode: bool = True               # VS Code / VSCodium / Code-OSS extension; pick it in Color Theme
    firefox: bool = True              # Firefox / LibreWolf: userChrome.css import (restart the browser to see it)
    thunderbird: bool = True          # Thunderbird: userChrome.css import


@dataclass
class LightDark:
    auto: bool = False                # also build the opposite (light/dark) version from this palette and let Plasma
                                      # switch between the two by time of day (Night Light's sunrise/sunset schedule)


@dataclass
class BootSplash:
    generate: bool = False            # Plymouth boot splash in the palette (admin password + initramfs rebuild)
    background: str = "gradient"      # gradient | solid
    text: str = ""                    # big text in the middle; "" = the theme name

    BACKGROUNDS = ("gradient", "solid")


@dataclass
class Gtk:
    generate: bool = True             # GTK 4 / libadwaita (GNOME) apps in the palette, via ~/.config/gtk-4.0
    flatpak: bool = False             # also let Flatpak apps read it (flatpak override --user, read-only)


@dataclass
class LoginScreen:
    generate: bool = False            # put the theme on the Plasma Login screen (asks for the admin password once)
    background: str = "wallpaper"     # wallpaper (the theme's) | color (palette background)
    clock: bool = True                # show the clock
    sddm_theme: str = "generated"     # with SDDM: generated (our own greeter theme) | breeze (Breeze, recolored)

    BACKGROUNDS = ("wallpaper", "color")
    SDDM_THEMES = ("generated", "breeze")


@dataclass
class IconSet:
    """Generated icon theme: base, signature icons, app icon restyling, your own icons."""

    generate: bool = False            # build an icon theme matched to the palette; overrides `icons`
    base: str = "Papirus-Dark"        # installed SVG icon theme to recolor and inherit from
    signature: str = "none"           # custom "signature" icons on top: none | svg (AI-drawn) | image (local image AI)
    style: str = ""                   # look of the signature icons, e.g. "brushed gold metal, dark glass"
    signature_dir: str = ""           # folder of generated signature icons (relative to the spec file)
    app_icons: str = "keep"           # keep | recolor (every app's own logo on a graphite plate + accent rim)
    custom_dir: str = ""              # folder of your own icons, <icon-name>.svg|png (relative to the spec); they win

    APP_ICONS = ("keep", "recolor")


@dataclass
class Fonts:
    general: str = ""                 # e.g. "Inter,10" — empty = leave as is
    fixed: str = ""
    small: str = ""
    toolbar: str = ""
    menu: str = ""
    window_title: str = ""


@dataclass
class Theme:
    """A whole theme = one spec file. Derived names (slug, *_name) are properties."""

    id: str = "org.kdecustomizer.untitled"
    name: str = "Untitled"
    author: str = ""
    description: str = ""
    version: str = "1.0"
    palette: Palette = field(default_factory=Palette)
    icons: str = "breeze"
    cursors: str = "breeze_cursors"   # installed cursor theme (ignored if cursorset.generate)
    cursorset: CursorSet = field(default_factory=CursorSet)
    widget_style: str = "Breeze"      # Qt style; with [widgets] generate, the fallback when Kvantum is missing
    plasma_style: str = "default"     # installed Plasma style to use (ignored if plasma.generate)
    plasma: PlasmaStyle = field(default_factory=PlasmaStyle)
    iconset: IconSet = field(default_factory=IconSet)
    widgets: Widgets = field(default_factory=Widgets)
    splash: str = "org.kde.Breeze"    # installed splash (ignored if splash_screen.generate)
    splash_screen: SplashScreen = field(default_factory=SplashScreen)
    login_screen: LoginScreen = field(default_factory=LoginScreen)
    gtk: Gtk = field(default_factory=Gtk)
    boot_splash: BootSplash = field(default_factory=BootSplash)
    apps: Apps = field(default_factory=Apps)
    light_dark: LightDark = field(default_factory=LightDark)
    wallpaper: str = ""               # path to image; copied into the package
    decoration: Decoration = field(default_factory=Decoration)
    fonts: Fonts = field(default_factory=Fonts)
    panels: list[Panel] = field(default_factory=lambda: [Panel()])
    konsole: bool = True
    # Arbitrary config writes applied at install time: {file: {group: {key: value}}}
    # Nested groups use "/" — e.g. "Plugins" or "Effect-blur".
    tweaks: dict[str, dict[str, dict[str, Any]]] = field(default_factory=dict)

    @property
    def dark(self) -> bool:
        return color.is_dark(self.palette.background)

    @property
    def slug(self) -> str:
        return re.sub(r"[^A-Za-z0-9]+", "", self.name.title()) or "Untitled"

    @property
    def plasma_style_name(self) -> str:
        """The Plasma style actually applied: our generated one, or the named installed one."""
        return self.slug if self.plasma.generate else self.plasma_style

    @property
    def decoration_name(self) -> str:
        """Folder name of the generated Aurorae theme."""
        return f"{self.slug}-Decoration"

    @property
    def decoration_kwin(self) -> tuple[str, str]:
        """(library, theme) as KWin's kwinrc [org.kde.kdecoration2] wants them."""
        if self.decoration.generate:
            return "org.kde.kwin.aurorae", f"__aurorae__svg__{self.decoration_name}"
        return self.decoration.library, self.decoration.theme

    @property
    def splash_name(self) -> str:
        """The splash actually used: our Look-and-Feel package's own, or the named installed one."""
        return self.id if self.splash_screen.generate else self.splash

    @property
    def kvantum_name(self) -> str:
        """Folder/theme name of the generated Kvantum theme."""
        return self.slug

    @property
    def cursors_name(self) -> str:
        """The cursor theme actually applied: our generated one, or the named installed one."""
        return f"{self.slug}-Cursors" if self.cursorset.generate else self.cursors

    @property
    def icons_name(self) -> str:
        """The icon theme actually applied: our generated one, or the named installed one."""
        return f"{self.slug}-Icons" if self.iconset.generate else self.icons


# Names the app gives themes it creates; saving one asks for a real name first.
PLACEHOLDER_NAMES = {"", "untitled", "new theme", "my desktop"}


def is_placeholder_name(name: str) -> bool:
    return name.strip().lower() in PLACEHOLDER_NAMES


def id_for(name: str) -> str:
    return "org.kdecustomizer." + (re.sub(r"[^a-z0-9]+", "", name.lower()) or "untitled")


def is_placeholder_id(theme_id: str) -> bool:
    return theme_id in {id_for(n) for n in PLACEHOLDER_NAMES} | {"org.kdecustomizer.untitled"}


def default_path(theme: "Theme") -> Path:
    """<themes folder>/<Name>/<slug>.toml — the theme's own folder."""
    from .system import themes_dir
    folder = re.sub(r'[/\\:*?"<>|]+', "-", theme.name.strip()).strip(" .-") or theme.slug
    return themes_dir() / folder / f"{theme.slug.lower()}.toml"


def _build(cls, data: dict[str, Any]):
    known = {f.name: f for f in fields(cls)}
    unknown = set(data) - set(known)
    if unknown:
        raise ValueError(f"unknown keys in [{cls.__name__.lower()}]: {', '.join(sorted(unknown))}")
    return cls(**data)


def from_dict(data: dict[str, Any]) -> Theme:
    """A Theme from parsed TOML: nested tables to dataclasses, unknown keys rejected, values checked."""
    data = dict(data)
    sub = {
        "palette": lambda d: _build(Palette, d),
        "decoration": lambda d: _build(Decoration, d),
        "fonts": lambda d: _build(Fonts, d),
        "plasma": lambda d: _build(PlasmaStyle, d),
        "iconset": lambda d: _build(IconSet, d),
        "cursorset": lambda d: _build(CursorSet, d),
        "widgets": lambda d: _build(Widgets, d),
        "splash_screen": lambda d: _build(SplashScreen, d),
        "login_screen": lambda d: _build(LoginScreen, d),
        "gtk": lambda d: _build(Gtk, d),
        "boot_splash": lambda d: _build(BootSplash, d),
        "apps": lambda d: _build(Apps, d),
        "light_dark": lambda d: _build(LightDark, d),
        "panels": lambda lst: [_build(Panel, p) for p in lst],
    }
    for key, fn in sub.items():
        if key in data:
            data[key] = fn(data[key])
    theme = _build(Theme, data)
    p = theme.plasma
    if not 0 <= p.radius <= 32:
        raise ValueError(f"[plasma] radius must be 0..32, got {p.radius}")
    if not 0.3 <= p.opacity <= 1.0:
        raise ValueError(f"[plasma] opacity must be 0.3..1.0, got {p.opacity}")
    if theme.splash_screen.background not in SplashScreen.BACKGROUNDS:
        raise ValueError(f"[splash_screen] background must be one of {', '.join(SplashScreen.BACKGROUNDS)}")
    if theme.boot_splash.background not in BootSplash.BACKGROUNDS:
        raise ValueError(f"[boot_splash] background must be one of {', '.join(BootSplash.BACKGROUNDS)}")
    if theme.login_screen.background not in LoginScreen.BACKGROUNDS:
        raise ValueError(f"[login_screen] background must be one of {', '.join(LoginScreen.BACKGROUNDS)}")
    if theme.login_screen.sddm_theme not in LoginScreen.SDDM_THEMES:
        raise ValueError(f"[login_screen] sddm_theme must be one of {', '.join(LoginScreen.SDDM_THEMES)}")
    if theme.iconset.app_icons not in IconSet.APP_ICONS:
        raise ValueError(f"[iconset] app_icons must be one of {', '.join(IconSet.APP_ICONS)}")
    if theme.cursorset.fill not in CursorSet.FILLS:
        raise ValueError(f"[cursorset] fill must be one of {', '.join(CursorSet.FILLS)}")
    if not 0 <= theme.widgets.radius <= 12:
        raise ValueError(f"[widgets] radius must be 0..12, got {theme.widgets.radius}")
    d = theme.decoration
    if d.title_align not in d.TITLE_ALIGNS:
        raise ValueError(f"[decoration] title_align must be one of {', '.join(d.TITLE_ALIGNS)}")
    if d.button_style not in d.BUTTON_STYLES:
        raise ValueError(f"[decoration] button_style must be one of {', '.join(d.BUTTON_STYLES)}")
    if not 20 <= d.title_height <= 60:
        raise ValueError(f"[decoration] title_height must be 20..60, got {d.title_height}")
    if not 0 <= d.radius <= min(16, d.title_height // 2):
        raise ValueError(f"[decoration] radius must be 0..{min(16, d.title_height // 2)}, got {d.radius}")
    if not 0 <= d.border <= 12:
        raise ValueError(f"[decoration] border must be 0..12, got {d.border}")
    return theme


def load(path: str | Path) -> Theme:
    """Read a spec file; relative paths in it resolve against its folder; colors are validated."""
    path = Path(path)
    with path.open("rb") as f:
        theme = from_dict(tomllib.load(f))
    if theme.wallpaper:
        wp = Path(theme.wallpaper).expanduser()
        if not wp.is_absolute():
            wp = path.parent / wp
        theme.wallpaper = str(wp.resolve())
    for attr in ("signature_dir", "custom_dir"):
        if val := getattr(theme.iconset, attr):
            sd = Path(val).expanduser()
            setattr(theme.iconset, attr, str((sd if sd.is_absolute() else path.parent / sd).resolve()))
    for c in asdict(theme.palette).values():
        if c:
            color.parse(c)  # validate early
    return fix_id(theme)


# --- minimal TOML writer (stdlib has no tomllib.dump) -------------------------

def _val(v: Any) -> str:
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return str(v)
    if isinstance(v, list):
        return "[" + ", ".join(_val(x) for x in v) + "]"
    s = str(v).replace("\\", "\\\\").replace('"', '\\"')
    return f'"{s}"'


def _key(k: str) -> str:
    return k if re.fullmatch(r"[A-Za-z0-9_-]+", k) else _val(k)


def dumps(theme: Theme) -> str:
    """The theme as TOML (top-level keys, then each table, panels, tweaks)."""
    d = asdict(theme)
    out: list[str] = []
    tables: dict[str, dict] = {}
    for k, v in d.items():
        if isinstance(v, dict):
            tables[k] = v
        elif k == "panels":
            continue
        else:
            out.append(f"{_key(k)} = {_val(v)}")
    for name in ("palette", "plasma", "iconset", "cursorset", "widgets", "decoration", "splash_screen", "login_screen",
                 "boot_splash", "gtk", "apps", "light_dark", "fonts"):
        out.append(f"\n[{name}]")
        out += [f"{_key(k)} = {_val(v)}" for k, v in tables[name].items()]
    for p in d["panels"]:
        out.append("\n[[panels]]")
        out += [f"{_key(k)} = {_val(v)}" for k, v in p.items()]
    for file, groups in d["tweaks"].items():
        for group, kv in groups.items():
            out.append(f"\n[tweaks.{_key(file)}.{_key(group)}]")
            out += [f"{_key(k)} = {_val(v)}" for k, v in kv.items()]
    return "\n".join(out) + "\n"


def save(theme: Theme, path: str | Path) -> None:
    """Write the spec. Absolute paths to files inside the spec's folder are stored relative to it, so the folder
    can be moved or shared (load() resolves them again)."""
    fix_id(theme)
    folder = Path(path).resolve().parent
    out = copy.deepcopy(theme)
    for obj, attr in ((out, "wallpaper"), (out.iconset, "signature_dir"), (out.iconset, "custom_dir")):
        val = getattr(obj, attr)
        if val and Path(val).is_absolute():
            try:
                setattr(obj, attr, str(Path(val).resolve().relative_to(folder)))
            except ValueError:
                pass
    Path(path).write_text(dumps(out))


def fix_id(theme: Theme) -> Theme:
    """A named theme still carrying a placeholder id (`org.kdecustomizer.untitled`) gets one from its name, so two
    such themes don't install over each other's Look-and-Feel package."""
    if is_placeholder_id(theme.id) and not is_placeholder_name(theme.name):
        theme.id = id_for(theme.name)
    return theme
